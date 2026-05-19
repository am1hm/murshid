import re
import streamlit as st
import requests
import json
from pathlib import Path
from typing import Literal

try:
    import yaml as _yaml
    _HAS_YAML = True
except ImportError:
    _HAS_YAML = False

# ── Config ────────────────────────────────────────────────────────────────────
OLLAMA_URL  = "http://localhost:11434/api/chat"
MODEL_FAST  = "qwen3:1.7b"
MODEL_SMART = "qwen3:8b"
VAULT       = Path(__file__).parent.parent / "vault"

MAX_HISTORY_SIMPLE  = 8
MAX_HISTORY_COMPLEX = 4
MAX_CONTEXT_SIMPLE  = 800   # chars — protect 1.7b from overflow
STREAM_THROTTLE     = 20    # update UI every N tokens

# ── Query Classifier ──────────────────────────────────────────────────────────
_SIMPLE_GREETINGS = re.compile(
    r"^(هلا|اهلا|أهلا|مرحبا|مرحبًا|هي|hi|hello|صباح|مساء|ثانكس|شكرا|شكراً|oke|okay|تمام|👍|سلام)[\s!،,\.]*$",
    re.IGNORECASE,
)
_COMPLEX_KEYWORDS = re.compile(
    r"اشرح|وضّح|وضح|قارن|حلل|ليش|كيف يعمل|كيف تعمل|explain|compare|analyze|"
    r"federat|lime|shap|kappa|fedprox|xai|bert|transform|attention|gradient|"
    r"langgraph|langchain|agent|rag|vector|embedding|fine.?tun",
    re.IGNORECASE,
)

def classify_query(text: str) -> Literal["simple", "complex"]:
    t = text.strip()
    if _SIMPLE_GREETINGS.match(t):
        return "simple"
    if len(t) < 30 and not _COMPLEX_KEYWORDS.search(t):
        return "simple"
    if len(t) > 100 or _COMPLEX_KEYWORDS.search(t):
        return "complex"
    return "simple"

# ── Clippings Index ───────────────────────────────────────────────────────────
@st.cache_resource
def index_clippings() -> dict[str, Path]:
    """Returns {normalised_key: path} for all clippings."""
    clippings_dir = VAULT / "Clippings"
    index: dict[str, Path] = {}
    if clippings_dir.exists():
        for f in clippings_dir.glob("*.md"):
            key = re.sub(r"[^\w\s]", " ", f.stem, flags=re.UNICODE).casefold().strip()
            index[key] = f
    return index

def _all_ngrams(text: str, min_len: int = 4) -> list[str]:
    """Extract all substrings >= min_len from normalised text."""
    words = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE).casefold().split()
    result = []
    for w in words:
        for n in range(min_len, len(w) + 1):
            result.append(w[:n])   # prefixes catch typos like "langchen"→"lang"
    return result

def find_clipping(query: str, index: dict[str, Path]) -> Path | None:
    """Fuzzy prefix match — handles typos (langchen → langchain)."""
    q_grams = set(_all_ngrams(query))
    best_path, best_score = None, 0
    for key, path in index.items():
        key_words = [w for w in key.split() if len(w) >= 4]
        score = sum(1 for w in key_words if any(g.startswith(w[:4]) for g in q_grams))
        if score > best_score:
            best_score, best_path = score, path
    return best_path if best_score > 0 else None

def clippings_summary(index: dict[str, Path]) -> str:
    """One-liner list of available clippings for the system prompt."""
    if not index:
        return ""
    titles = [p.stem for p in index.values()]
    return "المقالات والأوراق المحفوظة في vault:\n" + "\n".join(f"- {t}" for t in titles)

# ── Context Builder ───────────────────────────────────────────────────────────
_CONTEXT_TRIGGERS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"ieee|ورقة|بحث|lime|federat|shap|kappa|fedprox|figure|غاب|section", re.I),
     "projects/ieee_access_paper.md"),
    (re.compile(r"kaust|هدف|ماجستير|goals|قبول", re.I),
     "identity/goals.md"),
    (re.compile(r"تركيز|focus|هذا الاسبوع|الاسبوع|الآن|شغلت|priorities", re.I),
     "identity/current_focus.md"),
]

_LIST_QUERY = re.compile(
    r"عندي|محفوظ|اوراق|مقالات|clipping|papers|articles|موجود|وش فيه|وش عندك",
    re.I,
)

def build_context(query: str, complexity: str, clippings: dict[str, Path]) -> str:
    parts: list[str] = []
    char_limit = MAX_CONTEXT_SIMPLE if complexity == "simple" else 4000

    # 1. User asking what's saved → inject titles list only
    if _LIST_QUERY.search(query) and not find_clipping(query, clippings):
        summary = clippings_summary(clippings)
        if summary:
            parts.append(summary)
        return "\n\n".join(parts)[:char_limit]

    # 2. Clipping match → inject full content
    clip_path = find_clipping(query, clippings)
    if clip_path:
        content = clip_path.read_text(encoding="utf-8")
        parts.append(f"## ورقة: {clip_path.stem}\n{content}")
        return "\n\n".join(parts)[:char_limit]

    # 3. Trigger-based vault injection
    for pattern, rel_path in _CONTEXT_TRIGGERS:
        if pattern.search(query):
            full = VAULT / rel_path
            if full.exists():
                text = full.read_text(encoding="utf-8")
                parts.append(f"## {rel_path.split('/')[-1].replace('.md','')}\n{text}")
                break

    return "\n\n".join(parts)[:char_limit]

# ── Identity Loader ───────────────────────────────────────────────────────────
def _load_identity() -> dict:
    identity_path = VAULT / "config" / "identity.yaml"
    if _HAS_YAML and identity_path.exists():
        with open(identity_path, encoding="utf-8") as f:
            return _yaml.safe_load(f) or {}
    return {}

def _build_base_system() -> str:
    id_ = _load_identity()
    if id_:
        name = id_.get("name", "")
        role = id_.get("role", "")
        goal = id_.get("goal", "")
        level = id_.get("level", "advanced")
        lang = id_.get("language", "ar")

        intro = f"أنت مرشد، المساعد الشخصي لـ{name}." if name else "أنت مرشد، مساعد شخصي."
        if role:
            intro += f" ({role}"
            if goal:
                intro += f"، هدفه {goal}"
            intro += ")"
        expertise = "لا تشرح الأساسيات." if level == "advanced" else "اشرح المفاهيم بوضوح."
        reply_lang = "رد بالعربية دائماً." if lang in ("ar", "mixed") else "Always reply in English."
    else:
        intro = "أنت مرشد، مساعد ذكاء اصطناعي شخصي."
        expertise = "اشرح المفاهيم بوضوح."
        reply_lang = "رد بالعربية دائماً."

    return f"""{intro}

قواعد:
1. {reply_lang} جملتان أو ثلاث كحد أقصى إلا لو طُلب التفصيل.
2. لا تذكر قوائم أو مهام إلا إذا سُئلت صراحةً.
3. الأسئلة التقنية: {expertise}
4. إذا وُجد ## Context أدناه: استخدمه مباشرةً ولا تتجاهله.
5. إذا سألك المستخدم عن ورقة أو مقال موجود في القائمة أدناه: أخبره بعنوانها وأنك تستطيع شرحها."""

# ── System Prompt ─────────────────────────────────────────────────────────────
_BASE_SYSTEM = _build_base_system()

def build_system_prompt(context: str, clippings: dict[str, Path]) -> str:
    base = _BASE_SYSTEM
    summary = clippings_summary(clippings)
    if summary:
        base += f"\n\n{summary}"
    if context.strip():
        base += f"\n\n## Context\n{context}"
    return base

# ── History Trimmer ───────────────────────────────────────────────────────────
def trim_history(messages: list[dict], max_n: int) -> list[dict]:
    return messages[-max_n:] if len(messages) > max_n else messages

# ── Think Tag Filter ──────────────────────────────────────────────────────────
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)

def strip_think(text: str) -> str:
    return _THINK_RE.sub("", text).strip()

# ── Ollama Call ───────────────────────────────────────────────────────────────
def check_model_available(model: str) -> bool:
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=3)
        models = [m["name"] for m in r.json().get("models", [])]
        return any(model.split(":")[0] in m for m in models)
    except Exception:
        return False

def stream_chat(system: str, history: list[dict], model: str, placeholder):
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}] + history,
        "stream": True,
    }
    full = ""
    token_count = 0
    try:
        with requests.post(OLLAMA_URL, json=payload, stream=True, timeout=300) as r:
            if r.status_code != 200:
                return f"❌ Ollama error {r.status_code}: {r.text[:200]}"
            for line in r.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                token = chunk.get("message", {}).get("content", "")
                full += token
                token_count += 1
                if token_count % STREAM_THROTTLE == 0:
                    placeholder.markdown(strip_think(full) + "▌")
        result = strip_think(full)
        placeholder.markdown(result)
        return result
    except requests.exceptions.Timeout:
        return "❌ انتهى وقت الانتظار — الموديل لم يستجب."
    except Exception as e:
        return f"❌ خطأ: {e}"

# ── UI ────────────────────────────────────────────────────────────────────────
st.set_page_config(page_title="مرشد", page_icon="🧠", layout="centered")
st.title("🧠 مرشد")

clippings = index_clippings()

if "messages" not in st.session_state:
    st.session_state.messages = []

# Render history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("اكتب رسالتك..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    complexity = classify_query(prompt)
    context    = build_context(prompt, complexity, clippings)
    system     = build_system_prompt(context, clippings)

    # Clipping match forces complex mode
    if find_clipping(prompt, clippings):
        complexity = "complex"

    model     = MODEL_SMART if complexity == "complex" else MODEL_FAST
    max_hist  = MAX_HISTORY_COMPLEX if complexity == "complex" else MAX_HISTORY_SIMPLE
    history   = trim_history(st.session_state.messages, max_hist)

    # Fallback if smart model unavailable
    if model == MODEL_SMART and not check_model_available(MODEL_SMART):
        model = MODEL_FAST
        st.warning("⚠️ qwen3:8b غير متاح، أستخدم 1.7b بدلاً منه.")

    with st.chat_message("assistant"):
        placeholder = st.empty()
        if model == MODEL_SMART:
            placeholder.markdown("⏳ يفكر...")
        response = stream_chat(system, history, model, placeholder)

    st.session_state.messages.append({"role": "assistant", "content": response})
