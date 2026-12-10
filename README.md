# Hermes Gov-Exam-Prep Toolkit (`Kanad590`)

Upgrade-safe backup & plugin/skill toolkit for Hermes Agent (`study-ops` & `auditor` profiles) tuned for Government Exam Preparation (`RRB JE/ALP`, `WBPSC Clerkship`, `SSC`) and Obsidian `Gov-Exam-Prep`.

## What's Inside

- **`tools/vault_search.py` (v5):** Microscopic + Pan-Indian multilingual FTS5 search engine across Obsidian vaults (`1,453+` mixed NFD/NFC Bengali files safe, `\ufe0f` emoji variation-selector normalized, `0` 12 KB truncation, `.canvas`/`.base`/`.py`/`.txt` support, Active vs `Archive 🗃️/` separation, `--exact`, `--emoji`, `--note`, `--regex`).
- **`tools/omr_grade.py` & `tools/exam_pdf_prep.py`:** Automated 100-question OMR bubble grader (orientation, alignment, flagged-crop visual verification, negative marking `-0.25` / `-1/3`) and multi-column/series exam PDF prep & answer-key parser.
- **`tools/sarvam_media.py`:** Wrapper for Sarvam Document Intelligence (`doc parse`) and Vision (`glm5.3-flash`) reading credentials strictly from `~/.hermes/.env` (`SARVAM_API_KEY`).
- **`skills/`:**
  - `gov-vault-microscope` (`study-ops` & `auditor`)
  - `omr-exam-checker` (`study-ops`)
  - `mistake-forensics` (`study-ops`)
- **`prompts/`:** `AGENTS.md`, `study-ops.SOUL.md`, `auditor.SOUL.md`.

## Quick Restore

```bash
./install.sh
```
