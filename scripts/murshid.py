"""
Murshid — local LLM engine using Ollama
Usage:
    python scripts/murshid.py ingest       # process vault/inbox/
    python scripts/murshid.py query        # interactive Q&A
    python scripts/murshid.py lint         # health check
"""

import sys
import os
import json
import datetime
import requests
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────
VAULT     = Path(__file__).parent.parent / "vault"
INBOX     = VAULT / "inbox"
RAW       = VAULT / "raw" / "manual"
ATOMS     = VAULT / "atoms"
WIKI      = VAULT / "wiki"
INDEX     = VAULT / "index.md"
LOG       = VAULT / "log.md"
SCHEMA    = Path(__file__).parent.parent / "CLAUDE.md"

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL      = "qwen3:8b"

# ── Helpers ───────────────────────────────────────────────────────────────────
def read_file(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""

def write_file(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

def append_log(message: str):
    today = datetime.date.today().isoformat()
    entry = f"\n## [{today}] {message}\n"
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(entry)

def system_prompt() -> str:
    return read_file(SCHEMA)

def ask_ollama(system: str, user: str) -> str:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        "stream": False,
        "options": {"temperature": 0.2},
    }
    try:
        r = requests.post(OLLAMA_URL, json=payload, timeout=120)
        r.raise_for_status()
        return r.json()["message"]["content"]
    except requests.exceptions.ConnectionError:
        print("ERROR: Ollama not running. Start with: ollama serve")
        sys.exit(1)

def now_id() -> str:
    return datetime.datetime.now().strftime("atom_%Y%m%d_%H%M%S")

# ── Commands ──────────────────────────────────────────────────────────────────
def ingest():
    files = [f for f in INBOX.iterdir() if f.is_file() and f.name != ".gitkeep"]
    if not files:
        print("inbox is empty.")
        return

    sys_prompt = system_prompt()
    index_content = read_file(INDEX)

    for file in files:
        print(f"\nProcessing: {file.name}")
        raw_text = read_file(file)

        # Step 1 — move to raw/manual
        dest = RAW / file.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        file.rename(dest)
        print(f"  Moved → raw/manual/{file.name}")

        # Step 2 — atomize
        prompt = f"""
Current index (existing knowledge):
{index_content[:3000]}

New source file: {file.name}
Content:
{raw_text[:6000]}

Task:
1. Extract all distinct claims/ideas from the source.
2. For each, output a markdown atom file with this exact frontmatter:

---
id: {now_id()}
title: "..."
date: {datetime.date.today().isoformat()}
type: fact|idea|summary|decision|assumption
domain: "..."
source: "[[raw/manual/{file.name}]]"
tags: [tag1, tag2]
---

Body (under 200 words, one claim only).

Output each atom as a separate markdown block.
Separate atoms with: ===ATOM===
"""
        response = ask_ollama(sys_prompt, prompt)
        atom_blocks = [b.strip() for b in response.split("===ATOM===") if b.strip()]

        atom_ids = []
        for block in atom_blocks:
            if "---" not in block:
                continue
            atom_id = now_id()
            atom_path = ATOMS / f"{atom_id}.md"
            # fix id in frontmatter if model wrote a placeholder
            block = block.replace("atom_YYYYMMDD_HHMMSS", atom_id)
            write_file(atom_path, block)
            atom_ids.append(atom_id)
            print(f"  Atom → {atom_id}.md")

        # Step 3 — create wiki summary page
        wiki_prompt = f"""
Based on these atoms from source '{file.name}', write a concise wiki summary page.
Use transclusions: ![[atom_id]] for each atom.
Atom IDs: {', '.join(atom_ids)}

Output valid Obsidian markdown only.
"""
        wiki_content = ask_ollama(sys_prompt, wiki_prompt)
        wiki_name = file.stem.replace(" ", "_")
        wiki_path = WIKI / "topics" / f"{wiki_name}.md"
        write_file(wiki_path, wiki_content)
        print(f"  Wiki → wiki/topics/{wiki_name}.md")

        # Step 4 — update log
        append_log(f"ingest | {file.name} → {len(atom_ids)} atoms")
        print(f"  Done. {len(atom_ids)} atoms created.")


def query():
    sys_prompt = system_prompt()
    index_content = read_file(INDEX)

    # load last 20 atoms as context
    atom_files = sorted(ATOMS.glob("*.md"))[-20:]
    atoms_context = "\n\n---\n\n".join(read_file(a) for a in atom_files)

    print("Murshid Query — type your question (Ctrl+C to exit)\n")
    while True:
        try:
            question = input("You: ").strip()
        except KeyboardInterrupt:
            print("\nExiting.")
            break
        if not question:
            continue

        prompt = f"""
Index:
{index_content[:2000]}

Recent atoms:
{atoms_context[:5000]}

Question: {question}

Answer based only on the atoms above. Cite atom IDs.
If the answer isn't in the atoms, say so clearly.
"""
        answer = ask_ollama(sys_prompt, prompt)
        print(f"\nMurshid: {answer}\n")


def lint():
    sys_prompt = system_prompt()
    print("Running health check...\n")

    atom_files = list(ATOMS.glob("*.md"))
    wiki_files  = list(WIKI.rglob("*.md"))

    # find orphan atoms (not linked in any wiki page)
    wiki_content = "\n".join(read_file(w) for w in wiki_files)
    orphans = [a.stem for a in atom_files if a.stem not in wiki_content]

    # find old assumptions
    today = datetime.date.today()
    old_assumptions = []
    for a in atom_files:
        content = read_file(a)
        if "type: assumption" in content:
            try:
                date_line = [l for l in content.split("\n") if l.startswith("date:")][0]
                atom_date = datetime.date.fromisoformat(date_line.split(":", 1)[1].strip())
                if (today - atom_date).days > 30:
                    old_assumptions.append(a.name)
            except Exception:
                pass

    print(f"Total atoms: {len(atom_files)}")
    print(f"Orphan atoms ({len(orphans)}): {orphans or 'none'}")
    print(f"Old assumptions >30d ({len(old_assumptions)}): {old_assumptions or 'none'}")

    if orphans or old_assumptions:
        prompt = f"""
Lint report for Murshid vault:
- Orphan atoms (not linked anywhere): {orphans}
- Assumptions older than 30 days: {old_assumptions}

Suggest specific actions to fix each issue.
"""
        advice = ask_ollama(sys_prompt, prompt)
        print(f"\nSuggestions:\n{advice}")

    append_log("lint | health check complete")


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "query"

    if cmd == "ingest":
        ingest()
    elif cmd == "query":
        query()
    elif cmd == "lint":
        lint()
    else:
        print(__doc__)
