# Murshid Workflows

Standard Operating Procedures. Edit this as the system evolves.

---

## Ingestion Pipeline

**Trigger:** User drops file in `inbox/` and says "process inbox"

1. List files in `inbox/`
2. For each file: determine subcategory → move to `raw/<subcategory>/`
3. Read `index.md` to find related existing atoms
4. Atomize: create files in `atoms/` per `config/atom_schema.yaml`
5. Synthesize: create/update wiki page with transclusions
6. Update `index.md`
7. Append to `log.md`
8. Report summary to user

---

## Query

**Trigger:** User asks a question

1. Read `index.md` to scope relevant pages/atoms
2. Grep atoms by domain/type/tags
3. Synthesize answer citing atom IDs
4. Offer to create new atom if a novel connection is found

---

## Problem Retrieval

**Trigger:** User mentions error, bug, or blocker

1. Search `memory/problems_solutions.md`
2. Search atoms with `type: decision` and `tags: [debug, fix]`
3. If found → surface the prior solution with date and project
4. If new → solve it, then document in `memory/` + create `fact` atom

---

## Lint / Health Check

**Trigger:** User asks for "lint" or "health check"

1. Orphan atoms (not linked anywhere)
2. Broken `[[ ]]` links
3. `assumption` atoms older than 30 days
4. Thin domains (fewer than 3 atoms)
5. Report only — no auto-fixes without user confirmation

---

## Future Integrations (not yet active)

- `scripts/ocr/` — will route image → text → `inbox/`
- `scripts/bots/` — Telegram bot will route messages → `inbox/`
- `scripts/integrations/` — GitHub/LinkedIn API → `inbox/`

All integrations use `inbox/` as the single entry point.
The wiki pipeline does not change regardless of source.
