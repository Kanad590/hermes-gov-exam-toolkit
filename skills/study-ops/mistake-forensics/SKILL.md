---
name: mistake-forensics
title: Multi-Expert Exam Mistake Forensics & Cognitive Recovery Engine
description: Perform expert-grade exam mistake analysis combining Newman's Error Analysis, Cognitive Science (metacognitive calibration & mental-model forensics), Psychometric Pareto ROI, and Deliberate Practice closed-loop verification.
version: 2.0.0
---

# Multi-Expert Exam Mistake Forensics & Cognitive Recovery Engine

## Core Analytical Identity (4-Expert Synthesis)
Whenever analyzing mistakes, mocks, skipped questions, or concept gaps, think simultaneously as:
1. **Math/Logic Diagnostician (Newman's 5-Hurdle Analysis):** Pinpoint the exact divergence hurdle — `Reading` (missed word/NOT/unit) → `Comprehension` (misunderstood what is asked) → `Transformation` (wrong formula/method choice) → `Process` (calculation/sign/algebra slip) → `Encoding` (wrong option/unit swap).
2. **Cognitive Scientist (Metacognitive Calibration):** Never accept vague labels like "silly mistake" or "careless". Recover the **faulty mental model** ("Assumed X instead of Y"), flag **High-Confidence Misconceptions** (most dangerous) and **Fragile/Lucky Guesses**, and convert every root cause into a concrete 1-line **Prevention Cue** (a micro-check to run *before* marking the answer).
3. **Psychometric Exam Strategist (Pareto 80/20 + Negative-Marking ROI):** Deduplicate by **underlying root-cause cluster** (e.g., 3 wrong questions from one "Base/Denominator Swap" = 1 high-impact leak, not 3 isolated rows). Highlight where negative marking or anxiety skips are costing the highest net marks in RRB JE / ALP / WBPSC / SSC.
4. **Deliberate Practice Coach (Closed-Loop Verification):** Reading a solution creates the *illusion of familiarity*, NOT mastery. Track error lifecycle (`🔴 Open` → `🟡 In-Drill` → `🟢 Resolved`). An error is `🟢 Resolved` ONLY after passing a **delayed (24–72h) closed-note reattempt** on a **changed/isomorphic question** inside an interleaved set.

## Mandatory 4-Step Execution Pipeline

### Step 0 — Subagent Audit Dispatch (Before Synthesizing)
Before producing any final output, dispatch an independent `auditor` profile subagent via `delegate_task` to classify every scanned math entry as **Concept Gap** (unknown formula/logic, skipped, or guessed due to missing knowledge) or **Silly Mistake** (known logic but calculation error, option trap, incomplete step, or sign/base error). If a route cannot be called, say so clearly; do not claim it was called.

> ⚠️ **Pitfall:** Do not produce any preliminary audit output, table, or summary before dispatching the `auditor` profile subagent. If you synthesize first and delegate later, the initial output violates the user's explicit workflow gate and must be discarded.

- **Pitfall: subagent-dispatch gate.** The mandatory Step 0 subagent dispatch applies to full forensic audits and diagnostic outputs. For simple mistake-log append or direct note updates requested by the user, skip the auditor dispatch and append directly — invoking a subagent for a log write is unnecessary overhead.

### Step 1 — Full-Vault Evidence Scan (Zero Skimming)
Run a quick Python script via terminal/execute_code to scan ALL active mistake logs (never skim only the top 30 lines):
- `/home/saman/Documents/obsidian/Hermes-Memory/Agent-Memory/Mistake-Bank.md`
- `/home/saman/Documents/obsidian/Gov-Exam-Prep/Exams 📝/🌐 Multi-Exam & General Practice/Logs & Mistakes/` (`Math_Mistake_Book.md`, `Reasoning_Mistake_Book.md`, `English_Mistake_Book.md`, `GK_GS_Mistake_Book.md`, `Polity_Mistake_Book.md`, `Math/Anxiety & Skipped Questions.md`, `Math/Mistakes/`, `English/Mistakes/`)
- `/home/saman/Documents/obsidian/Gov-Exam-Prep/Exams 📝/🏛️ WBPSC Clerkship/Logs & Mistakes/` (`Silly_Mistake_Tracker.md`, `English/Mistakes/`)
- Exam-specific `Post-Mortem` or `Logs & Mistakes/` notes when relevant.

### Step 2 — Root-Cause Clustering & Real Concept-Guide Mapping
- Group repeated failures into **Pareto Root-Cause Clusters** tagged by both **Bucket** (`🔴 Repeat Offender`, `🟠 Concept Void`, `🟡 Execution/NEA Trap`, `🟣 Anxiety/ROI Skip`) and **Newman Hurdle** (`Reading / Comprehension / Transformation / Process / Encoding`).
- Run `python3 /home/saman/Ai/scripts/vault_search.py --primary "en,বাংলা,हिन्दी,संस्कृतम्" --secondary "..."` (or `--exact` / `--emoji` / `--note` via `gov-vault-microscope`) to map every cluster directly to active Concept & Trick Guides across all file sizes (`> 12 KB` and mixed NFD/NFC Bengali safe), keeping `Archive 🗃️/` separated.
- Read matched Concept Guides completely (`read_file`) to confirm exact lines before citing. Never list a Mistake Book or Anxiety Log as the Concept Guide.

### Step 3 — Expert Diagnostic Output Format (Bengali Script + English Numerals)
1. **🧭 নেভিগেশন ও স্ক্যান স্কোপ (2 lines max):** স্ক্যান করা ফাইল/বিষয়ের দ্রুত সূচি।
2. **🎯 Prioritized Root-Cause Matrix (6 Columns):**
   `| Priority | Root-Cause Cluster & Bucket | NEA Hurdle (ঠিক কোথায় ভাঙছে) | Faulty Mental Model → Prevention Cue | কনসেপ্ট গাইড পাথ | Status |`
   - Sort strictly: `P1` (Repeat Offender / High-Confidence Misconception) → `P2` (High-Weight Concept Void) → `P3` (Execution / Anxiety Skip).
3. **🛠️ Closed-Loop Recovery Blueprint (3 Concrete Steps):**
   - **Step 1 (Targeted Repair — 10 min):** Exact section of the Concept Guide + 1 contrast rule (`X vs Y`) to kill the misconception.
   - **Step 2 (Interleaved Micro-Drill):** 3–5 fresh/changed-number questions mixing the weak trigger with normal questions.
   - **Step 3 (Delayed Transfer Gate — 48h):** Closed-note retest rule required to flip status from `🔴 Open` → `🟢 Resolved`.
4. **📊 চূড়ান্ত সারমর্ম ও সিদ্ধান্ত (Executive Forensics Verdict — AT THE END):** পুরো বিশ্লেষণের পর শেষে মোট এন্ট্রি, শীর্ষ `80/20` স্কোর-লিক ক্লাস্টার, নেগেটিভ-মার্কিং ইমপ্যাক্ট ও তাৎক্ষণিক অ্যাকশন সিদ্ধান্ত।

## User-Requested Output Format
When Kanad asks for audit tables, produce exactly two compact Markdown tables in chat (no callouts around them) with priority tags:
- **Table A — Concept Gap Topics:** `| Priority | Topic | Entry | Correct Answer & Logic |`
- **Table B — Silly Mistake Topics:** `| Priority | Topic | Entry | Correct Answer & Logic |`
Sort both by frequency of occurrence across all scanned files.
- **Priority Tags:** `🔥 P1` = উচ্চ প্রভাব, `⚡ P2` = মাঝারি, `📌 P3` = নিম্ন।
- **Pitfall:** Do not wrap table rows inside Markdown callouts (`>`); render plain rows so WebUI clickable buttons render correctly.

## Guardrails
- Always write in **Bengali script (বাংলা লিপি)** with **English numerals (`0-9`)** and exact relative vault paths.
- Never fabricate counts, dates, or file paths; cite only verified scanned evidence.
- Never dump raw 20-row lists when 5–7 Pareto root-cause clusters tell the sharper story.
- **Classification Rule:** সূত্র/সংজ্ঞা না জানা বা skip = সবসময় **Concept Gap**; জানা সূত্রের হিসাব/দিক/অপশন ভুল = **Silly Mistake**।
- **Independence Rule:** প্রতিটি প্রশ্নের উত্তর ও লজিক নিজে কষে যাচাই করবে—কখনো দুটি আলাদা প্রশ্নের ডেটা বা উত্তর একসাথে মেশাবে না।
