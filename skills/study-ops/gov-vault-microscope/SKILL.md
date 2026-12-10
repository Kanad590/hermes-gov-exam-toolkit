---
name: gov-vault-microscope
description: Microscopic exact word, phrase, line-number, emoji, heading, and full-note retrieval across /home/saman/Documents/obsidian/Gov-Exam-Prep (Active notes, Archive 🗃️, .canvas JSON boards, .base views, _AI_Workspace instructions, and 13k+ line notes) using vault_search.py v5 with Unicode NFC + FE0F normalization. Always load for any Gov-Exam-Prep lookup, exact line/word/emoji audit, or content verification.
version: 1.0.0
metadata:
  hermes:
    tags: [obsidian, gov-exam-prep, microscopic-search, bengali, unicode-nfc, audit]
---

# Gov-Exam-Prep Microscopic Search & Verification (`study-ops` + `auditor`)

Use this skill whenever Kanad asks about **exact contents, words, phrases, emojis, line numbers, headings, tables, mistakes, PYQ notes, `.canvas` boards, or counts** inside `/home/saman/Documents/obsidian/Gov-Exam-Prep`.

## Why Ad-Hoc `grep` / `search_files` Fail Here
1. **Mixed NFD/NFC Bengali Unicode (`1,453+` files):** Words containing `য়` (`\u09af\u09bc` vs `\u09df`), `ড়` (`\u09a1\u09bc` vs `\u09dc`), or `ঢ়` appear in mixed decomposed/precomposed form even on the same line. Raw `grep` or `search_files` misses **~64%** of matches (e.g. `133` raw vs `373` real `.md` matches for `"অধ্যায়"`).
2. **Variation Selectors (`\ufe0f` / `\ufe0e`):** Emojis like `'⚠️'` vs `'⚠'`, `'⚖️'` vs `'⚖'`, `'🏛️'` vs `'🏛'` differ by an invisible selector; raw search misses half of them.
3. **Oversized Notes (`183+` files `> 12 KB`):** Key notes like `History 📜/📜 Modern Indian History.md` (`13,366` lines / `450 KB`) far exceed snippet/12 KB caps.
4. **`.canvas` JSON & Escaped `\n`:** `38` active + `26` archive `.canvas` files pack card text onto long JSON lines.
5. **Active vs `Archive 🗃️/` & `.obsidian` Trap:** `Archive 🗃️/` holds `1,592` backup files alongside `1,539` active files (`3,131` total indexed). Never mix Archive backups into Active study truth, and never match `.obsidian/` plugin data JSONs as notes.

> **HARD RULE:** NEVER write ad-hoc `/tmp/*.py` vault scanners or rely solely on `search_files` / raw `grep` for `Gov-Exam-Prep` microscopic queries. Always use `/home/saman/Ai/scripts/vault_search.py` (v5) via `terminal` + verify verbatim lines with `read_file` or `--note ... --lines`.

---

## Complete Vault Map (`/home/saman/Documents/obsidian/Gov-Exam-Prep`)
- **Root:** `GEMINI.md` (vault rules & Two-Tier Mistake Tracking), `README.md`, `vault_health_audit.py`.
- **Subjects (Active):**
  - `Polity ⚖️/` (`01. Dashboards & Canvas`, `02. Master Cheat Sheets`, `03. Deep Concepts & Rights`, `04. The Branches`, `05. Bodies & Local Govt`, `06. Current Affairs & Misc`, `.canvas`, `_AI_Workspace/`)
  - `History 📜/` (`📜 Ancient Indian History.md`, `📜 Medieval History of India.md`, `📜 Modern Indian History.md`, `History 📜.md`, `.canvas`, `_AI_Workspace/`)
  - `Math 🧮/`, `Reasoning 🧠/`, `English 📖/`, `Economy 💰/`, `Science 🔬/`, `Geography 🌍/`, `GK & GS 🌍/`, `Art & Culture 🎨/`, `Sports 🏅/`, `Current Affairs 📰/`, `Mechanical & Applied Tech ⚙️/`, `Books 📚/`
- **Exams & Dashboards (Active):**
  - `Exams 📝/` (`🏛️ WBPSC Clerkship/`, `🚂 RRB JE/`, `🚂 RRB ALP/`, `📝 SSC/`, `🌐 Multi-Exam & General Practice/Logs & Mistakes/`)
  - `Dashboard 📊/` (`🏠 Home.md`, `🧠 Anti-Trap Cognitive Protocol & Master Exam Method.md`, `🧮 Consolidated Arithmetic Error-Prevention & Trap Master Guide.md`, `🧮 Grid Scratchpad & 1-Sec Pen Pause Master Guide.md`, `🧠 Flashcard Mastery Tracker (Offline SRS).md`)
  - `Audits/`, `Templates 📄/`, `_scripts ⚙️/`, `.agents/skills/`
- **Archive (`--scope archive` / excluded by `--scope active`):**
  - `Archive 🗃️/` (`1,383` `.md` + `.canvas`/`.py`/`.txt` backups — keep strictly separated from Active answers unless asked).

---

## Command Cookbook (`vault_search.py` v5 via `terminal`)

Run with system python (`/usr/bin/python3`) or `python3` — zero external dependencies, auto-syncs `mtime` in `~0.1s`:

### 1. Exact Word, Phrase, or Substring (`--exact`)
```bash
# Active-only exact phrase/word across .md, .canvas, .base, .py, .txt
python3 /home/saman/Ai/scripts/vault_search.py --exact "অধ্যায়" --scope active

# Whole-word standalone check (-w) inside a specific subject folder (all matches, no cap)
python3 /home/saman/Ai/scripts/vault_search.py --exact "অধ্যায়" --folder "Polity ⚖️" --scope active --max-files 0 --max-lines 0

# Search BOTH Active and Archive separately (use --max-files 0 --max-lines 0 for complete list)
python3 /home/saman/Ai/scripts/vault_search.py --exact "To make the deaf hear" --scope all --max-files 0 --max-lines 0

# Fast file-level hit counts without line spam (or restrict --types md)
python3 /home/saman/Ai/scripts/vault_search.py --exact "অধ্যায়" --types md --count-only
```
- **Omit `-w`** for Bengali/English inflected forms (`অধ্যায়টি`, `অধ্যায়ের`, `substrings`).
- **Use `-w`** only when standalone whole-word token boundaries are explicitly wanted.
- **Note on `--types`:** Default microscopic `--types` is `md,canvas,base,py,txt`. If asked specifically about Markdown notes only, pass `--types md` (or `--types md,canvas` for study notes + boards) and state the scope & types explicitly.

### 2. Exact Emoji Lookup & Top Emoji Leaderboard (`--emoji`)
```bash
# Find every occurrence + exact line number of an emoji in a folder
python3 /home/saman/Ai/scripts/vault_search.py --emoji "👉" --folder "Polity ⚖️" --scope active --max-files 0 --max-lines 0

# Emoji lookup across active vault (FE0F-normalized: ⚠️ matches both ⚠️ and ⚠)
python3 /home/saman/Ai/scripts/vault_search.py --emoji "⚠️" --scope active --max-files 30 --max-lines 20

# Top emojis across active vault or a single folder
python3 /home/saman/Ai/scripts/vault_search.py --emoji list --scope active --top 35
```

### 3. Single-Note Microscopic Inspector (`--note`)
```bash
# Inspect headings + emoji counts + lines matching a word/emoji inside one note
python3 /home/saman/Ai/scripts/vault_search.py --note "Anti-Trap Cognitive Protocol" --headings --emojis --find "🎯"

# Print exact line range from any huge note (even lines 9495-9515 of a 13k-line file)
python3 /home/saman/Ai/scripts/vault_search.py --note "History 📜/📜 Modern Indian History.md" --lines 9495-9515
```

### 4. Regex & Vault Inventory (`--regex`, `--stats`, `--json`)
```bash
python3 /home/saman/Ai/scripts/vault_search.py --regex "Article\s+35[260]" --scope active --max-files 0
python3 /home/saman/Ai/scripts/vault_search.py --stats
```
- Use `--json` when aggregating many files/counts programmatically without parsing human text.

### 5. Conceptual / Topic Search (`--primary` + `--secondary`)
- For broad conceptual questions (not exact strings/emojis), keep multilingual meaning expansion (`English,বাংলা,हिन्दी,संस्कृतम्`):
```bash
python3 /home/saman/Ai/scripts/vault_search.py --primary "lahore conspiracy,ভগৎ সিং,भगत सिंह,सांडर्स" --secondary "non-violence,অহিংসা"
```
  (Add `--include-archive` only when archival snapshots are requested.)

---

## Mandatory 4-Step Verification Protocol (Zero Hallucination)
1. **Run `vault_search.py` first** with the right `--scope` (`active` vs `all` vs `archive`), `--folder`, and `--types`.
2. **Never report truncated output as complete:** If `--max-files` or `--max-lines` clipped results (`... more files`), re-run with `--max-files 0 --max-lines 0` or `--count-only` before quoting totals!
3. **Verify verbatim lines before quoting:** Run `--note "<rel>" --lines <L-2>-<L+2>` or `read_file` on `/home/saman/Documents/obsidian/Gov-Exam-Prep/<rel>` (`offset`/`limit`) so every word, symbol, table cell, or `.canvas` JSON text you quote is 100% verbatim. **When asked for "first N lines" of a word/emoji match, report the lines matching that word/emoji (`--find` / `--exact` / `--emoji`), NEVER YAML frontmatter `L1-L3` unless `L1-L3` contains the match.**
4. **Separate Active vs Archive explicitly — Never Claim `Archive = 0` Without `--scope all`:** `--scope active` skips `Archive 🗃️/` (`Archive 🗃️ excluded`). Never say `Archive = 0` unless you actually ran `--scope all` or `--scope archive`.
5. **Exact Verbatim Paths & English Digits (`0-9`):** Copy every path and folder emoji (`Tricks 🪄`, `Math 🧮`, `Polity ⚖️`) character-for-character from tool output (never alter or corrupt folder emojis). Write ALL line numbers (`L178`), hit counts (`54`), and file counts (`26`) in **ASCII English digits (`0-9`)**.
