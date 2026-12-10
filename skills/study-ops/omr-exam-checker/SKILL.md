---
name: omr-exam-checker
description: End-to-end reliable grading and mistake analysis for filled OMR sheets + scanned bilingual MCQ exam booklets (WBPSC, RRB, SSC).
tags: [omr, exam, pdf, wbpsc, rrb, ssc, grading, verification]
version: 1.1
author: study-ops
license: MIT
metadata:
  hermes:
    tags: [omr, exam, pdf, wbpsc, rrb, ssc, grading, verification]
    related_skills: [exam-pdf-quiz, sarvam-doc-vision, mistake-forensics]
---

# OMR Sheet & Scanned Question Paper Evaluator

## When to Use
- Kanad attaches or references a **filled OMR sheet image/PDF** (`jpg/png/pdf`) with or without a **scanned question paper booklet PDF** or **official answer key**.
- Kanad asks to check OMR answers, calculate score with negative marking, verify wrong/blank questions, or review mistakes from an offline test paper.

## Non-Negotiable Rules
1. **Never eyeball 100×4 OMR bubbles with a VLM.** Vision models swap adjacent rows/columns on dense bubble grids. Always run `/home/saman/.hermes/omr_grade.py` first for deterministic geometry, timing-mark skew tracking, and color/luminance fill measurement.
2. **Never dump an un-inspected 20–80 page scanned PDF directly into `sarvam_media.py doc parse`.** Multi-series PDFs combine Series A/B/C/D and often contain 90°/270° landscape or 180° upside-down pages. Always run `/home/saman/.hermes/exam_pdf_prep.py inspect` first.
3. **Never read Cover Page metadata or negative marking from `sheet_*.png` contact thumbnails!** Contact thumbnails are low-res layout maps ONLY. Always verify Series (`A/B/C/D`), Booklet Code, Subject, and exact Negative Marking (`0.25` vs `1/3`) from the full-res `prep/cover.pdf` (`doc parse`) AND `prep/cover_p1.png` (`sarvam_media.py vision --verify`).
4. **Never run multiline `python3 -c` in `terminal` or `execute_code` to parse Doc-AI logs.** Use `exam_pdf_prep.py extract-log` instead — it handles column sorting and QR-noise stripping cleanly in one command.
5. **Keep workspace tidy.** Put all intermediate crops, overlays, chunks, and JSONs in `WORKDIR=$(mktemp -d /tmp/omr_eval_XXXXXX)`.

---

## Mandatory 5-Stage Pipeline

### Stage 0 — Resolve Paths & Temp Workspace
```bash
WORKDIR=$(mktemp -d /tmp/omr_eval_XXXXXX)
```
If files were uploaded in Hermes WebUI (`:8787`) and only filenames appear, check `/home/saman/.hermes/webui/attachments/` for the active session.

### Stage 1 — Deterministic OMR Extraction & Overlay Verification
Run the deterministic OMR detector:
```bash
python3 /home/saman/.hermes/omr_grade.py \
  --input "<omr_path>" \
  --overlay "$WORKDIR/omr_overlay.png" \
  --header-crop "$WORKDIR/omr_head.png" \
  --crop-flagged-dir "$WORKDIR/flagged" \
  --out-json "$WORKDIR/omr.json" \
  --compact
```
Then **verify visually** (mandatory!):
1. Check the `applied_rotation_cw` field in `$WORKDIR/omr.json`; `--header-crop` already saves the upright 2x zoomed header (`$WORKDIR/omr_head.png`). Run:
   ```bash
   python3 /home/saman/.hermes/sarvam_media.py vision --image "$WORKDIR/omr_head.png" --model glm5.3-flash --verify --prompt "Read exact Exam Name, Class & Sec. text, which letter circle (A-J) is darkened in the SECTION column, and Candidate Name."
   ```
   Also inspect `$WORKDIR/omr_overlay.png` to confirm green boxes align cleanly on darkened ink bubbles.
2. If `flagged` is non-empty (`AMBIGUOUS` or `MULTI` rows), inspect every cropped row image inside `$WORKDIR/flagged/` using `sarvam_media.py vision --verify` before finalizing candidate marks.

> ⚠️ Pitfall: `omr_grade.py` may report `applied_rotation_cw: 180` when the sheet is scanned upside-down; always confirm the overlay orientation matches the candidate's actual mark sheet before trusting the compact answers.

### Stage 2 — Inspect & Prep Scanned Question Booklet PDF
1. Inspect structure, contact sheets, and cover candidates:
   ```bash
   python3 /home/saman/.hermes/exam_pdf_prep.py inspect --pdf "<question_pdf>" --out-dir "$WORKDIR/sheets"
   ```
2. Check `$WORKDIR/sheets/sheet_*.png` (using `sarvam_media.py vision`) ONLY to find:
   - Which page range corresponds to the candidate's **Booklet Series** (`1-20` = A, `21-40` = B, `41-60` = C, `61-80` = D),
   - Any **180° upside-down** pages (add them to `--rotate-map`, e.g. `"48:180,56:180"`). Landscape (`W > H`) pages are auto-rotated upright automatically.
3. Extract clean, upright chunks + separate cover + split English/Bengali column PNGs:
   ```bash
   python3 /home/saman/.hermes/exam_pdf_prep.py prep \
     --pdf "<question_pdf>" \
     --pages "<start>-<end>" \
     --cover-page "<series_start_page>" \
     --rotate-map "<rotate_map_if_any>" \
     --skip-blank \
     --split-cols \
     --chunk-size 5 \
     --out-dir "$WORKDIR/prep"
   ```
   *(If you only test a subset like `--pages 2-4`, ALWAYS pass `--cover-page 1` so `cover_p1.png` and `cover.pdf` hold the true front cover!)*
4. Extract exact Cover Rules from BOTH Doc-AI OCR and Vision double-check:
   ```bash
   python3 /home/saman/.hermes/sarvam_media.py doc parse --file "$WORKDIR/prep/cover.pdf" --language en-IN > "$WORKDIR/cover.log" 2>&1
   python3 /home/saman/.hermes/exam_pdf_prep.py extract-log --log "$WORKDIR/cover.log" --out "$WORKDIR/cover_clean.txt"
   python3 /home/saman/.hermes/sarvam_media.py vision --image "$WORKDIR/prep/cover_p1.png" --verify --prompt "Read exact booklet code (top right), Exam title, Series letter (A/B/C/D), total questions, and exact negative marking rule from Instruction 6 word-for-word."
   ```
   Read `$WORKDIR/cover_clean.txt` (`read_file`) to confirm exact negative marking (`1/3` vs `0.25`) before proceeding!

> ⚠️ Pitfall: Cover-page `doc parse` output often embeds large image-description blocks (e.g., the Series letter graphic); always pipe through `exam_pdf_prep.py extract-log` to strip them before reading rules.

### Stage 3 — Extract Questions & Build Verified Answer Key
- **If an official Answer Key PDF/table is provided:**
  1. Never transcribe a 100×4 Series `Q | A | B | C | D` key table manually with a VLM when deterministic parsing works! Verify the **Series letter (`A/B/C/D`)** from `$WORKDIR/omr_head.png` (`Class & Sec.` + darkened `SECTION` bubble) and verify **negative marking** carefully:
     - If a Question Paper cover is present, take exact Instruction #6 (`0.25` vs `1/3`).
     - If only the Official Key PDF is present (no question paper cover): **WBPSC Clerkship 2023 (Exam `16.11.2024`, Advt `13/2023`) uses `-0.25`** (while 2019 `BDA/19` / `DBF/19` used `-1/3`). If the exam year/penalty is ambiguous, state the exact assumption clearly.
  2. Run `exam_pdf_prep.py extract-key`:
     ```bash
     python3 /home/saman/.hermes/exam_pdf_prep.py extract-key \
       --pdf "<answer_key_pdf>" \
       --series "<A|B|C|D>" \
       --pos 1.0 \
       --neg "0.25" \
       --out "$WORKDIR/verified_key.json"
     ```
     *(If the official key PDF is scanned with no text layer, run `sarvam_media.py doc parse` -> `extract-log`, verify table alignment visually via `sarvam_media.py vision`, then pass `--text "$WORKDIR/key_clean.txt"` to `extract-key`.)*
  3. **Series Mismatch Sanity Guard:** Confirm `"count": 100` and `"missing": []`. After grading in Stage 4, if accuracy is suspiciously low near random chance (`< 35%`), immediately test the other Series letters (`A/B/C/D`) from the key PDF in `$WORKDIR` to verify you did not apply the wrong Series!
- **If solving questions directly from the Question Paper:**
  1. Parse each upright chunk (`$WORKDIR/prep/chunk_*.pdf`, ~5 pages each) cleanly and extract clean column-sorted text:
     ```bash
     python3 /home/saman/.hermes/sarvam_media.py doc parse --file "$WORKDIR/prep/chunk_01_p002-p004.pdf" --language indic > "$WORKDIR/chunk_01.log" 2>&1
     python3 /home/saman/.hermes/exam_pdf_prep.py extract-log --log "$WORKDIR/chunk_01.log" --out "$WORKDIR/chunk_01_clean.txt"
     ```
     Read `$WORKDIR/chunk_01_clean.txt` with `read_file`.
  2. Cross-check unclear scans, small fonts, or missing fractions/diagrams directly from `$WORKDIR/prep/cols/pXXX_L.png` and `pXXX_R.png` using `sarvam_media.py vision --verify` (or `--crop ... --upscale`). Never guess mangled OCR numbers (`3/4` vs `34`).
  3. **Verify Every Answer Deliberately Before Locking Key:**
     - **Arithmetic/Math:** Write a short clean Python verification script via `write_file` to `$WORKDIR/verify_math.py` and run `python3 "$WORKDIR/verify_math.py"` (or compute step-by-step and match option `(A)-(D)`).
     - **GK / History / Polity / Science / Geography:** Read BOTH English and Bengali columns carefully, watch for negative phrasing (`not`, `incorrect`, `except`), verify historical firsts/policy founders/dates carefully (use `web_search` if available and uncertain — NEVER rush or match the candidate's OMR mark without verifying facts!).
     - **English Grammar/Vocab:** Verify tense, preposition, active/passive, and idiom rules carefully.
  4. Save verified key JSON via `write_file` to `$WORKDIR/verified_key.json`:
     ```json
     {
       "exam": "WBPSC Clerkship 2019 (BDA/19)",
       "series": "A",
       "pos": 1.0,
       "neg": "1/3",
       "answers": {"1": "C", "2": "D"}
     }
     ```

### Stage 4 — Final Score Calculation & Bengali Diagnostic Report
Run final grading against `$WORKDIR/verified_key.json`. The script accepts a **partial key** (only the questions present in the JSON are graded), which is useful when Kanad requests a subset like Q1–Q15:
```bash
python3 /home/saman/.hermes/omr_grade.py \
  --input "<omr_path>" \
  --key "$WORKDIR/verified_key.json" \
  --overlay "$WORKDIR/final_graded_overlay.png" \
  --out-json "$WORKDIR/final_grade.json" \
  --compact
```
Verify internally that:
- `correct + wrong + blank == graded_questions`,
- Negative mark fraction/decimal matches Instruction #6 verbatim (`1/3` or `0.25`),
- `net_score == round(correct * pos - wrong * neg, 4)`.

Present output in **Bengali script with English numerals (`0-9`)**:
1. **পরীক্ষা ও শীট সামারি:** Booklet Code, Exam Name, Series (`A/B/C/D`), Marking (`+1 / -1/3` বা `+1 / -0.25`), Checked OMR overlay file path (`$WORKDIR/final_graded_overlay.png`).
2. **স্কোরকার্ড টেবিল:** Total, Attempted, Unattempted/Blank, Correct, Wrong, Multi/Invalid, Positive Marks, Negative Deduction, **Net Score**, Accuracy (%).
3. **ভুল ও বাদ পড়া প্রশ্নের বিশ্লেষণ (Wrong & Key Blank Review):** `| Q# | OMR | Correct | বিষয় ও সঠিক ব্যাখ্যা / সমাধান |`
4. **সতর্কবার্তা (Ambiguous / Multi Marks):** Explicitly report any `AMBIGUOUS` or `MULTI` rows found (or confirm `0 ambiguous / 0 multi`).
5. Offer to log confirmed Concept Gaps / Silly Mistakes using `mistake-forensics` when Kanad wants vault tracking.
