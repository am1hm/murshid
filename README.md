# Murshid — Local AI Knowledge Assistant

Murshid (مرشد, "guide") is a fully local, privacy-first personal AI assistant that runs on your own machine using [Ollama](https://ollama.com). It combines a chat interface with an [Obsidian](https://obsidian.md) knowledge vault, letting you ask questions about your saved research papers, notes, and personal goals — without sending anything to the cloud.

---

## How it works

```
Obsidian Vault
 └── Clippings/   ←  saved articles & papers (Markdown)
 └── identity/    ←  your goals, focus, context
 └── projects/    ←  project notes
 └── config/      ←  identity.yaml (personalises the prompt)

Streamlit UI  ←→  Ollama  (qwen3:1.7b / qwen3:8b)
```

- **Smart routing**: short/simple queries use the fast `qwen3:1.7b` model; complex or research queries automatically switch to `qwen3:8b`.
- **Vault-aware context**: when you ask about a paper or project, relevant vault content is injected into the system prompt automatically.
- **Fully offline**: no API keys, no internet required after setup.

---

## Requirements

- Python 3.11+
- [Ollama](https://ollama.com) installed and running
- At least one Qwen3 model pulled:
  ```
  ollama pull qwen3:1.7b
  ollama pull qwen3:8b   # optional, for complex queries
  ```
- Python packages:
  ```
  pip install streamlit requests pyyaml
  ```

---

## Installation

```bash
git clone https://github.com/am1hm/murshid.git
cd murshid

# Install dependencies
pip install streamlit requests pyyaml

# Set up your identity (optional but recommended)
cp vault/config/identity.yaml.example vault/config/identity.yaml
# Edit vault/config/identity.yaml with your details

# Start Ollama (in a separate terminal)
ollama serve

# Launch Murshid
streamlit run scripts/chat.py
```

Open `http://localhost:8501` in your browser.

---

## Personalising Murshid

Copy the example identity file and fill it in:

```bash
cp vault/config/identity.yaml.example vault/config/identity.yaml
```

```yaml
# vault/config/identity.yaml
name: "Your Name"
role: "Data & AI Engineer"
goal: "Get into X program"
level: "advanced"   # beginner | intermediate | advanced
language: "ar"      # ar | en | mixed
```

If this file is absent Murshid falls back to a generic assistant prompt.

---

## Filling your vault

| Folder | Purpose |
|--------|---------|
| `vault/inbox/` | Drop anything here for later processing |
| `vault/Clippings/` | Saved articles and research papers (Markdown) |
| `vault/identity/` | Your goals, current focus, bio (gitignored) |
| `vault/projects/` | Per-project notes (gitignored) |
| `vault/atoms/` | Atomic knowledge notes (gitignored) |
| `vault/raw/` | Read-only source material (gitignored) |

Open the `vault/` folder in Obsidian for a full note-taking experience alongside the chat UI.

---

## Model configuration

Edit the constants at the top of `scripts/chat.py`:

```python
MODEL_FAST  = "qwen3:1.7b"   # used for simple / short queries
MODEL_SMART = "qwen3:8b"     # used for complex / research queries
```

Any model available in Ollama works.

---

## Privacy

- All data stays on your machine.
- Personal vault folders (`identity/`, `projects/`, `atoms/`, `raw/`, `memory/`) are gitignored and never committed.
- `vault/config/identity.yaml` is gitignored — only the `.example` file is tracked.

---

## License

MIT
