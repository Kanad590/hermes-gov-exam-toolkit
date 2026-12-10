---
name: gov-vault-microscope
description: Microscopic exact word, phrase, line-number, emoji, heading, and full-note verification across /home/saman/Documents/obsidian/Gov-Exam-Prep (Active notes, Archive 🗃️, .canvas JSON boards, .base views, _AI_Workspace instructions, and 13k+ line notes) using vault_search.py v5 with Unicode NFC + FE0F normalization. Mandatory for all Gov-Exam-Prep verification and microscopic lookup tasks.
version: 1.0.0
metadata:
  hermes:
    tags: [obsidian, gov-exam-prep, auditor, microscopic-search, unicode-nfc, verification]
---

# Gov-Exam-Prep Microscopic Audit & Verification (`auditor`)

Use this skill whenever Kanad or another profile asks you to **audit, find, count, verify exact lines, words, phrases, emojis, headings, or differences between Active and Archive notes** inside `/home/saman/Documents/obsidian/Gov-Exam-Prep`.

## Known Vault Failure Modes (Never Fall Into These Traps)
1. **Path vs Content Bug in Ad-Hoc Scripts:** Never write custom Python/grep filters checking `'Polity ⚖️' in content` or forgetting `os.walk` exclusions. Use `--folder "Polity ⚖️"` in `vault_search.py` v5, which checks exact normalized path prefixes and cleanly excludes `.obsidian/`, `.git/`, and broken symlinks.
2. **Mixed NFD/NFC Bengali (`1,453+` files):** Words with `য়` (`\u09af\u09bc` vs `\u09df`), `ড়` (`\u09a1\u09bc` vs `\u09dc`), or `ঢ়` fail raw `grep` and `search_files` (~64% missed matches on words like `"অধ্যায়"`).
3. **Variation Selectors (`\ufe0f` / `\ufe0e`):** Emojis like `'👉'`, `'⚠️'`/`'⚠'`, `'⚖️'`/`'⚖'`, `'🏛️'`/`'🏛'` require normalized matching.
4. **12 KB Cap & Large Files (`183+` files `> 12 KB`):** Files like `History 📜/📜 Modern Indian History.md` (`13,366` lines) cannot be audited from truncated snippets.
5. **`.canvas` JSON Lines & `Archive 🗃️/` Contamination:** `38` active + `26` archive `.canvas` JSON boards hold real syllabus text/emojis (e.g. `Polity ⚖️/🏛️ Indian Polity Complete.canvas L27`). Always audit Active separately from `Archive 🗃️/` (`1,539` active vs `1,592` archive files).

> **MANDATORY AUDIT RULE:** Run `/home/saman/Ai/scripts/vault_search.py` (v5) via `terminal` FIRST, and confirm every reported line number and verbatim quote with `read_file` or `--note ... --lines`. Never guess line numbers or claim `0` matches without checking `--scope active`, `--folder`, and `--types` properly.

---

## Vault Structure Summary
- **Active (`1,539` files):** `Polity ⚖️/`, `History 📜/`, `Math 🧮/`, `Reasoning 🧠/`, `English 📖/`, `Economy 💰/`, `Science 🔬/`, `Geography 🌍/`, `GK & GS 🌍/`, `Art & Culture 🎨/`, `Sports 🏅/`, `Current Affairs 📰/`, `Mechanical & Applied Tech ⚙️/`, `Books 📚/`, `Exams 📝/`, `Dashboard 📊/`, `Audits/`, `Templates 📄/`, `_scripts ⚙️/`, `.agents/skills/`, root (`GEMINI.md`, `README.md`, `vault_health_audit.py`).
- **Archive (`1,592` files):** `Archive 🗃️/` (snapshots & pre-edit backups — keep strictly isolated from `[ACTIVE]` findings unless the audit explicitly covers archive history).

---

## Exact Command Reference (`vault_search.py` v5)

```bash
# 1. Exact phrase/word search with unlimited files & lines inside a folder (Active only)
python3 /home/saman/Ai/scripts/vault_search.py --exact "অধ্যায়" --folder "Polity ⚖️" --scope active --max-files 0 --max-lines 0

# 2. Exact emoji search across Active (or specific folder, including .canvas & .base)
python3 /home/saman/Ai/scripts/vault_search.py --emoji "👉" --folder "Polity ⚖️" --scope active --max-files 0 --max-lines 0

# 3. Top emojis in vault or folder
python3 /home/saman/Ai/scripts/vault_search.py --emoji list --scope active --top 35

# 4. Separate Active vs Archive audit across all files (or restrict --types md / md,canvas)
python3 /home/saman/Ai/scripts/vault_search.py --exact "To make the deaf hear" --scope all --max-files 0 --max-lines 0
python3 /home/saman/Ai/scripts/vault_search.py --exact "অধ্যায়" --types md --count-only

# 5. Single-note headings, emojis, line finder, and exact line slices
python3 /home/saman/Ai/scripts/vault_search.py --note "Anti-Trap Cognitive Protocol" --headings --emojis --find "🎯"
python3 /home/saman/Ai/scripts/vault_search.py --note "History 📜/📜 Modern Indian History.md" --lines 9495-9515

# 6. Regex, JSON output, and vault inventory stats
python3 /home/saman/Ai/scripts/vault_search.py --regex "Article\s+35[260]" --scope active --max-files 0
python3 /home/saman/Ai/scripts/vault_search.py --stats
```

## Auditor Verification Protocol (Strict Evidence Standard)
1. **Unbounded Check Before Totals:** Never report totals from clipped output (`... more files`). Pass `--max-files 0 --max-lines 0` or `--count-only` (and `--json` when aggregating).
2. **State `--scope` and `--types` honestly:** Never say `Archive = 0` when you only ran `--scope active` (only claim `Archive = 0` after running `--scope all` or `--scope archive`). Always clarify whether counts include `.md, .canvas, .base, .py, .txt` or `--types md` only.
3. **Verbatim `read_file` Check & Matched Lines (Not YAML Header):** Run `--find "<q>"` (or `--exact`/`--emoji`) to find the exact lines containing a target word/emoji, then confirm with `--note ... --lines` or `read_file`. When asked for "first 3 lines" of a word/emoji inside a note, give the first 3 lines *containing that match*, NOT `L1-L3` YAML frontmatter! Copy every file path & folder emoji (`Tricks 🪄`, `Polity ⚖️`) verbatim without altering characters.
4. **Multilingual Concept Queries:** For concept-level audits (not exact strings/emojis), use `--primary "en,বাংলা,हिन्दी,संस्कृतम्" --secondary "..."`.
5. **Exact English Digits Only (`0-9`):** Always write all line numbers (`L178`), counts (`13`, `161`), and dates in **ASCII English digits (`0-9`)** — never transliterate them to Bengali numerals.
