# Zippto Night Owl — Project Rules

- Plan first. Change nothing until the user approves.
- Never edit raw data in `data/raw/`.
- Log every cleaning step: issue, rows affected, fix, and before/after counts.
- Metrics are defined once, in `sql/`. The dashboard and report reuse those exact outputs.
- Never guess a definition. Ask the user and log approved choices in `decisions.md`.
- After each step, explain the code simply and add automated tests.
- Keep `data/raw/` and the source zip out of git (enforced by `.gitignore`).
