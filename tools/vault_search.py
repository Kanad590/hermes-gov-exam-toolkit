#!/usr/bin/env python3
"""Microscopic + Pan-Indian Multilingual Vault Search & Inspector (v5) for Gov-Exam-Prep.

Key guarantees:
- Full-file indexing & line-level storage (zero 12 KB truncation; reads 100% of 13k+ line notes).
- Unicode NFC + Emoji Variation-Selector (FE0F/FE0E) normalization so Bengali NFD/NFC
  (`য়`/`ড়`/`ঢ়`) and emojis (`⚠️`/`⚠`, `⚖️`/`⚖`, `🏛️`/`🏛`) always match deterministically.
- Indexes Active notes, Archive backups, .canvas JSON boards, .base views, and _scripts cleanly,
  excluding .obsidian/.git/broken symlinks and tagging Active vs Archive separately.
- Incremental mtime sync on every run (~0.1s) so edits made seconds ago are reflected live.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from pathlib import Path

VAULT = Path.home() / "Documents/obsidian/Gov-Exam-Prep"
DB_PATH = Path.home() / ".hermes/cache/gov_exam_vault_fts.db"
INDEXED_EXTS = {".md", ".canvas", ".base", ".py", ".txt", ".html", ".sh"}
SKIP_TOP_OR_ANY = {".obsidian", ".git", "node_modules", "__pycache__", ".pytest_cache", "Assets 📦"}

SCRIPT_RANGES = [
    ("Latin (English/Rom)", 0x0041, 0x024F),
    ("Bengali/Assamese", 0x0980, 0x09FF),
    ("Devanagari (Hindi/Sanskrit/Marathi/Nepali)", 0x0900, 0x097F),
    ("Arabic/Urdu/Kashmiri/Sindhi", 0x0600, 0x06FF),
    ("Gurmukhi (Punjabi)", 0x0A00, 0x0A7F),
    ("Gujarati", 0x0A80, 0x0AFF),
    ("Odia", 0x0B00, 0x0B7F),
    ("Tamil", 0x0B80, 0x0BFF),
    ("Telugu", 0x0C00, 0x0C7F),
    ("Kannada", 0x0C80, 0x0CFF),
    ("Malayalam", 0x0D00, 0x0D7F),
]

DIGIT_MAP = {}
for base in (0x09E6, 0x0966, 0x0A66, 0x0AE6, 0x0B66, 0x0BE6, 0x0C66, 0x0CE6, 0x0D66):
    for i in range(10):
        DIGIT_MAP[base + i] = ord("0") + i
DIGIT_TRANS = str.maketrans(DIGIT_MAP)

_VS_STRIP_RE = re.compile(r"[\ufe0e\ufe0f]")


def norm_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def norm_micro(text: str) -> str:
    """Normalize Bengali NFD->NFC AND strip emoji variation selectors for microscopic matching."""
    return _VS_STRIP_RE.sub("", unicodedata.normalize("NFC", text))


def has_indic_script(text: str) -> bool:
    for ch in text:
        cp = ord(ch)
        for _, lo, hi in SCRIPT_RANGES[1:]:
            if lo <= cp <= hi:
                return True
    return False


_EMOJI_CLUSTER_RE = re.compile(
    r"(?:[\U0001F1E6-\U0001F1FF]{2}"
    r"|[0-9#*]\ufe0f?\u20e3"
    r"|[\U0001F000-\U0001FAFF\u2600-\u27BF\u2300-\u23FF\u2B00-\u2BFF])"
)


def extract_emojis(text: str) -> list[str]:
    return _EMOJI_CLUSTER_RE.findall(norm_micro(text))


def has_emoji_or_symbol(text: str) -> bool:
    if _EMOJI_CLUSTER_RE.search(text):
        return True
    for ch in text:
        if unicodedata.category(ch) == "So" and ord(ch) >= 0x2190:
            return True
    return False


def detect_scripts(text: str, counter: Counter):
    for ch in text:
        cp = ord(ch)
        if cp < 0x0041:
            continue
        for name, lo, hi in SCRIPT_RANGES:
            if lo <= cp <= hi:
                counter[name] += 1
                break


def normalize_fts_text(text: str) -> str:
    text = norm_nfc(text).translate(DIGIT_TRANS)
    cleaned = [
        ch if (unicodedata.category(ch)[0] in ("L", "M", "N", "S") or ch in (" ", "\n", "\t")) else " "
        for ch in text
    ]
    return re.sub(r"\s+", " ", "".join(cleaned)).strip().lower()


def is_archive_rel(rel: str) -> int:
    low = norm_micro(rel).lower()
    parts = Path(low).parts
    if any(p.startswith("archive") or p in ("backup", "pre_edit_backup", "archived_sources", "archived_notes") for p in parts):
        return 1
    return 0


def classify_path(rel: str) -> str:
    if is_archive_rel(rel):
        return "ARCHIVE"
    low = rel.lower()
    if any(k in low for k in ("logs & mistakes", "/solved/", "/mock/", "mistake", "anxiety")):
        return "MISTAKE_OR_PRACTICE"
    if rel.startswith(("_scripts", ".agents")):
        return "SCRIPT_OR_AGENT"
    return "CORE_GUIDE"


def iter_vault_files():
    for root, dirs, files in os.walk(VAULT, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP_TOP_OR_ANY and not d.startswith(".") or d == ".agents"]
        # Keep .agents/skills docs searchable, skip .obsidian/.git/.pytest_cache
        dirs[:] = [d for d in dirs if d not in (".obsidian", ".git", ".pytest_cache", "node_modules", "__pycache__", ".antigravity", ".githooks", "home")]
        for fn in files:
            fp = Path(root) / fn
            if not fp.exists():
                continue
            ext = fp.suffix.lower()
            if ext not in INDEXED_EXTS:
                continue
            yield fp, str(fp.relative_to(VAULT)), ext


def init_schema(conn: sqlite3.Connection):
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, val TEXT)")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS vault_files (
            rel TEXT PRIMARY KEY,
            ext TEXT NOT NULL,
            is_archive INTEGER NOT NULL,
            ntype TEXT NOT NULL,
            mtime REAL NOT NULL,
            size_bytes INTEGER NOT NULL,
            line_count INTEGER NOT NULL,
            raw_nfc TEXT NOT NULL
        )"""
    )
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS notes USING fts5(rel UNINDEXED, is_archive UNINDEXED, ntype UNINDEXED, title, headings, body, tokenize='unicode61')"
    )


def _index_one(conn: sqlite3.Connection, fp: Path, rel: str, ext: str, mtime: float, scripts: Counter | None = None):
    raw = fp.read_text(encoding="utf-8", errors="replace")
    nfc_raw = norm_nfc(raw)
    arch = is_archive_rel(rel)
    ntype = classify_path(rel)
    n_lines = len(nfc_raw.splitlines())
    if scripts is not None and not arch and ext == ".md":
        detect_scripts(nfc_raw[:6000], scripts)
    headings = " ".join(re.findall(r"^#{1,6}\s+(.+)$", nfc_raw, flags=re.M)) if ext == ".md" else ""

    conn.execute("DELETE FROM vault_files WHERE rel=?", (rel,))
    conn.execute("DELETE FROM notes WHERE rel=?", (rel,))
    conn.execute(
        "INSERT INTO vault_files (rel, ext, is_archive, ntype, mtime, size_bytes, line_count, raw_nfc) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (rel, ext, arch, ntype, mtime, len(raw.encode("utf-8", errors="replace")), n_lines, nfc_raw),
    )
    if ext in (".md", ".canvas", ".base"):
        conn.execute(
            "INSERT INTO notes (rel, is_archive, ntype, title, headings, body) VALUES (?, ?, ?, ?, ?, ?)",
            (rel, arch, ntype, normalize_fts_text(Path(rel).stem), normalize_fts_text(headings), normalize_fts_text(nfc_raw)),
        )


def rebuild_index():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    init_schema(conn)
    scripts = Counter()
    active_cnt = 0
    arch_cnt = 0
    for fp, rel, ext in iter_vault_files():
        try:
            st = fp.stat()
            _index_one(conn, fp, rel, ext, st.st_mtime, scripts)
            if is_archive_rel(rel):
                arch_cnt += 1
            else:
                active_cnt += 1
        except Exception:
            continue

    detected = [f"{k} ({v})" for k, v in scripts.most_common() if v >= 30]
    conn.execute("INSERT OR REPLACE INTO meta (key, val) VALUES ('scripts', ?)", (", ".join(detected) or "Latin",))
    conn.execute("INSERT OR REPLACE INTO meta (key, val) VALUES ('schema_v', '5')")
    conn.commit()
    conn.close()
    print(f"✅ Indexed {active_cnt} active + {arch_cnt} archived files ({active_cnt + arch_cnt} total) | Scripts: {', '.join(detected)}")


def ensure_fresh_conn() -> sqlite3.Connection:
    if not DB_PATH.exists():
        rebuild_index()
    conn = sqlite3.connect(DB_PATH)
    try:
        sv = conn.execute("SELECT val FROM meta WHERE key='schema_v'").fetchone()
        if not sv or sv[0] != "5":
            conn.close()
            rebuild_index()
            conn = sqlite3.connect(DB_PATH)
    except sqlite3.DatabaseError:
        conn.close()
        rebuild_index()
        conn = sqlite3.connect(DB_PATH)

    # Fast incremental mtime sync
    existing = dict(conn.execute("SELECT rel, mtime FROM vault_files").fetchall())
    seen = set()
    dirty = False
    for fp, rel, ext in iter_vault_files():
        seen.add(rel)
        try:
            mtime = fp.stat().st_mtime
        except OSError:
            continue
        if rel not in existing or abs(existing[rel] - mtime) > 1e-3:
            _index_one(conn, fp, rel, ext, mtime)
            dirty = True
    for dead_rel in set(existing) - seen:
        conn.execute("DELETE FROM vault_files WHERE rel=?", (dead_rel,))
        conn.execute("DELETE FROM notes WHERE rel=?", (dead_rel,))
        dirty = True
    if dirty:
        conn.commit()
    return conn


def _scope_filter_sql(scope: str, folder: str | None, types: str | None) -> tuple[str, list]:
    clauses = []
    params = []
    if scope == "active":
        clauses.append("is_archive = 0")
    elif scope == "archive":
        clauses.append("is_archive = 1")
    if types:
        exts = [("." + e.strip().lstrip(".")).lower() for e in types.split(",") if e.strip()]
        if exts:
            clauses.append(f"ext IN ({','.join('?' * len(exts))})")
            params.extend(exts)
    if folder:
        clauses.append("1=1")  # folder filtered in Python with norm_micro for emoji safety
    sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return sql, params


def _folder_matches(rel: str, folder: str | None) -> bool:
    if not folder:
        return True
    return norm_micro(folder).lower() in norm_micro(rel).lower()


def _format_snippet(line: str, ext: str, max_len: int = 220) -> str:
    s = line.strip()
    if ext == ".canvas" and len(s) > max_len:
        s = s.replace("\\n", " ↵ ")
    if len(s) > max_len:
        return s[:max_len] + "…"
    return s


def cmd_micro_search(conn: sqlite3.Connection, query: str, *, mode: str, scope: str, folder: str | None,
                     types: str | None, whole_word: bool, case_sensitive: bool,
                     max_per_file: int, max_files: int, count_only: bool, as_json: bool):
    sql, params = _scope_filter_sql(scope, folder, types or "md,canvas,base,py,txt")
    rows = conn.execute(f"SELECT rel, ext, is_archive, raw_nfc FROM vault_files {sql} ORDER BY is_archive, rel", params)

    q_norm = norm_micro(query)
    if not case_sensitive and mode != "regex":
        q_cmp = q_norm.lower()
    else:
        q_cmp = q_norm

    pat = None
    if mode == "regex":
        flags = 0 if case_sensitive else re.IGNORECASE
        pat = re.compile(q_norm, flags)
    elif whole_word:
        flags = 0 if case_sensitive else re.IGNORECASE
        pat = re.compile(rf"(?<!\w){re.escape(q_norm)}(?!\w)", flags)

    active_hits = []
    archive_hits = []

    for rel, ext, is_arch, raw_nfc in rows:
        if not _folder_matches(rel, folder):
            continue
        norm_body = norm_micro(raw_nfc)
        body_check = norm_body if (case_sensitive or pat is not None) else norm_body.lower()
        if pat is None:
            if q_cmp not in body_check:
                continue
        else:
            if not pat.search(norm_body):
                continue

        total_occ = 0
        matched_lines = []
        raw_lines = raw_nfc.splitlines()
        for lno, rline in enumerate(raw_lines, 1):
            nline = norm_micro(rline)
            if pat is None:
                hay = nline if case_sensitive else nline.lower()
                c = hay.count(q_cmp)
            else:
                c = len(pat.findall(nline))
            if c > 0:
                total_occ += c
                if not count_only and (max_per_file <= 0 or len(matched_lines) < max_per_file):
                    matched_lines.append({"line": lno, "count": c, "text": _format_snippet(rline, ext)})

        entry = {"rel": rel, "ext": ext, "occurrences": total_occ, "line_matches": len(matched_lines), "lines": matched_lines}
        if is_arch:
            archive_hits.append(entry)
        else:
            active_hits.append(entry)

    active_hits.sort(key=lambda x: (-x["occurrences"], x["rel"]))
    archive_hits.sort(key=lambda x: (-x["occurrences"], x["rel"]))

    summary = {
        "query": query,
        "mode": mode,
        "scope": scope,
        "folder": folder,
        "active_files": len(active_hits),
        "active_occurrences": sum(h["occurrences"] for h in active_hits),
        "archive_files": len(archive_hits),
        "archive_occurrences": sum(h["occurrences"] for h in archive_hits),
    }

    if as_json:
        if scope == "active":
            summary.pop("archive_files", None)
            summary.pop("archive_occurrences", None)
        elif scope == "archive":
            summary.pop("active_files", None)
            summary.pop("active_occurrences", None)
        print(json.dumps({
            "summary": summary,
            "active": active_hits[:max_files] if max_files > 0 else active_hits,
            "archive": archive_hits[:max_files] if max_files > 0 else archive_hits,
        }, indent=2, ensure_ascii=False))
        return

    if scope == "active":
        print(
            f"🔎 Query: {query!r} [{mode}, scope=active] | Active: {summary['active_occurrences']} hits across {summary['active_files']} files"
            f" (Archive 🗃️ excluded — run with --scope all to check Archive)"
        )
    elif scope == "archive":
        print(
            f"🔎 Query: {query!r} [{mode}, scope=archive] | Archive: {summary['archive_occurrences']} hits across {summary['archive_files']} files"
            f" (Active excluded)"
        )
    else:
        print(
            f"🔎 Query: {query!r} [{mode}, scope=all] | Active: {summary['active_occurrences']} hits across {summary['active_files']} files"
            f" | Archive: {summary['archive_occurrences']} hits across {summary['archive_files']} files"
        )
    for label, group in (("ACTIVE MATCHES", active_hits), ("ARCHIVE MATCHES", archive_hits)):
        if not group:
            continue
        print(f"\n=== {label} ===")
        shown = group[:max_files] if max_files > 0 else group
        for h in shown:
            print(f"• {h['rel']} ({h['occurrences']} hits)")
            for ln in h["lines"]:
                print(f"    L{ln['line']}: {ln['text']}")
        if max_files > 0 and len(group) > max_files:
            print(f"  ... ({len(group) - max_files} more files; re-run with --max-files 0 or --folder to see all)")


def cmd_emoji_list(conn: sqlite3.Connection, scope: str, folder: str | None, types: str | None, top_n: int):
    sql, params = _scope_filter_sql(scope, folder, types or "md,canvas,base,py,txt")
    rows = conn.execute(f"SELECT rel, is_archive, raw_nfc FROM vault_files {sql}", params)
    counts = Counter()
    file_spread = Counter()
    files_scanned = 0
    for rel, _, raw_nfc in rows:
        if not _folder_matches(rel, folder):
            continue
        files_scanned += 1
        emojis_in_file = extract_emojis(raw_nfc)
        for ch in emojis_in_file:
            counts[ch] += 1
        for ch in set(emojis_in_file):
            file_spread[ch] += 1
    print(f"📊 Top {top_n} Emojis across {files_scanned} files (scope={scope}, folder={folder or 'ALL'}):")
    for ch, cnt in counts.most_common(top_n):
        print(f"  {ch}  | {cnt:6d} occurrences across {file_spread[ch]:4d} files")


def cmd_note_inspect(conn: sqlite3.Connection, note_query: str, lines_spec: str | None,
                     find_q: str | None, headings: bool, emojis: bool):
    q_norm = norm_micro(note_query).lower()
    rows = conn.execute("SELECT rel, ext, is_archive, line_count, raw_nfc FROM vault_files ORDER BY is_archive, length(rel)").fetchall()
    matches = [r for r in rows if q_norm in norm_micro(r[0]).lower()]
    if not matches:
        print(f"❌ No file matching {note_query!r}")
        return
    # Prefer exact basename/path match if multiple
    exact_m = [r for r in matches if norm_micro(Path(r[0]).name).lower() == q_norm or norm_micro(r[0]).lower() == q_norm]
    target = exact_m[0] if exact_m else matches[0]
    if len(matches) > 1 and not exact_m:
        print(f"ℹ️ Inspecting best match: {target[0]} (other matches: {[m[0] for m in matches[1:6]]})")
    rel, ext, is_arch, n_lines, raw_nfc = target
    raw_lines = raw_nfc.splitlines()
    print(f"📄 {rel} | lines={n_lines} | archive={bool(is_arch)}")

    if headings:
        print("=== HEADINGS TOC ===")
        for lno, ln in enumerate(raw_lines, 1):
            if re.match(r"^\s*#{1,6}\s+", ln):
                print(f"  L{lno}: {ln.strip()}")

    if emojis:
        ec = Counter(extract_emojis(raw_nfc))
        print("=== EMOJIS IN NOTE ===")
        print("  ", ec.most_common(30))

    if find_q:
        fq = norm_micro(find_q).lower()
        hits = [(lno, ln) for lno, ln in enumerate(raw_lines, 1) if fq in norm_micro(ln).lower()]
        print(f"=== LINE MATCHES FOR {find_q!r} ({len(hits)} lines) ===")
        for lno, ln in hits[:80]:
            print(f"  L{lno}: {_format_snippet(ln, ext, 240)}")
        if len(hits) > 80:
            print(f"  ... ({len(hits) - 80} more matched lines)")

    if lines_spec:
        a, b = (lines_spec.split("-", 1) + [lines_spec])[:2]
        start = max(1, int(a))
        end = min(n_lines, int(b))
        print(f"=== LINES {start}-{end} ===")
        for lno in range(start, end + 1):
            print(f"{lno:5d}| {raw_lines[lno - 1]}")


def cmd_stats(conn: sqlite3.Connection):
    rows = conn.execute("SELECT ext, is_archive, COUNT(*), SUM(line_count), SUM(size_bytes) FROM vault_files GROUP BY ext, is_archive ORDER BY is_archive, COUNT(*) DESC").fetchall()
    print("=== VAULT INVENTORY (EXCLUDING .obsidian / .git) ===")
    for ext, arch, cnt, lns, sz in rows:
        tag = "ARCHIVE" if arch else "ACTIVE "
        print(f"  [{tag}] {ext:8s}: {cnt:5d} files | {lns or 0:7d} lines | {(sz or 0)//1024:6d} KB")


def expand_terms(raw_list):
    out = []
    for item in raw_list:
        for part in re.split(r"[,;|]+", item):
            norm = normalize_fts_text(part)
            if norm and norm not in out:
                out.append(norm)
    return out


def fts_match_expr(terms):
    parts = []
    for t in terms:
        toks = t.split()
        if not toks:
            continue
        if len(toks) == 1 and len(toks[0]) >= 3:
            parts.append(f'"{toks[0]}"*')
        else:
            parts.append(f'"{t}"')
    return " OR ".join(parts)


def score_notes(conn, primary_terms, secondary_terms, include_archive: bool = False):
    scores = {}
    meta = {}
    all_terms = primary_terms + secondary_terms
    if not all_terms:
        return [], []
    expr = fts_match_expr(all_terms)
    arch_sql = "" if include_archive else "AND is_archive = 0"
    rows = conn.execute(
        f"SELECT rel, ntype, title, headings, body FROM notes WHERE notes MATCH ? {arch_sql} LIMIT 400",
        (expr,),
    ).fetchall()

    for rel, ntype, title, headings, body in rows:
        s = 0.0
        th = f"{title} {headings}"
        for t in primary_terms:
            if t in title:
                s += 12.0
            elif t in headings:
                s += 7.0
            elif t in body:
                s += 2.5
        for t in secondary_terms:
            if t in th:
                s += 3.0
            elif t in body:
                s += 1.0
        if s > 0:
            scores[rel] = s
            meta[rel] = (ntype, headings[:140])

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    core = [(r, sc, meta[r][1]) for r, sc in ranked if meta[r][0] not in ("MISTAKE_OR_PRACTICE", "ARCHIVE")][:15]
    mistakes = [(r, sc, meta[r][1]) for r, sc in ranked if meta[r][0] == "MISTAKE_OR_PRACTICE"][:12]
    return core, mistakes


def main():
    ap = argparse.ArgumentParser(description="Microscopic + Pan-Indian Multilingual Vault Search & Inspector (v5)")
    ap.add_argument("query", nargs="*", help="Concept query (or plain query with --exact)")
    ap.add_argument("--rebuild", action="store_true", help="Force full index rebuild")
    ap.add_argument("--langs", action="store_true", help="Show detected scripts in vault")
    ap.add_argument("--stats", action="store_true", help="Show active vs archive vault file/line inventory")

    # Conceptual FTS5 flags (backward compatible)
    ap.add_argument("--primary", default="", help="Comma-separated multilingual concept terms")
    ap.add_argument("--secondary", default="", help="Contrast/supporting terms")
    ap.add_argument("--single-lang", action="store_true", help="Bypass multilingual gate for codes/IDs/symbols")
    ap.add_argument("--include-archive", action="store_true", help="Include Archive folders in FTS concept results")

    # Microscopic flags
    ap.add_argument("--exact", help="Microscopic line-level exact word/phrase search (NFC + FE0F normalized)")
    ap.add_argument("--regex", help="Microscopic line-level Unicode regex search")
    ap.add_argument("--emoji", help="Microscopic emoji search (variation-selector safe) or 'list' for top emojis")
    ap.add_argument("--note", help="Inspect a specific note (partial path or filename)")
    ap.add_argument("--lines", help="Line range e.g. 9495-9515 (with --note)")
    ap.add_argument("--find", help="Find exact word/emoji lines inside --note")
    ap.add_argument("--headings", action="store_true", help="List headings with line numbers inside --note")
    ap.add_argument("--emojis", action="store_true", help="List emoji counts inside --note")

    ap.add_argument("--scope", default="all", choices=["all", "active", "archive"], help="Filter scope (default: all)")
    ap.add_argument("--folder", help="Restrict search to a subfolder e.g. 'Polity ⚖️' or 'Exams 📝'")
    ap.add_argument("--types", help="Comma-separated extensions e.g. 'md,canvas' (default: md,canvas,base,py,txt)")
    ap.add_argument("-w", "--whole-word", action="store_true", help="Whole-word boundary matching for --exact")
    ap.add_argument("--case-sensitive", action="store_true", help="Case-sensitive matching for --exact/--regex")
    ap.add_argument("--max-lines", type=int, default=15, help="Max matched lines printed per file (0=all, default: 15)")
    ap.add_argument("--max-files", type=int, default=40, help="Max files printed per section (0=all, default: 40)")
    ap.add_argument("--count-only", action="store_true", help="Print per-file counts without individual line snippets")
    ap.add_argument("--json", action="store_true", help="JSON output for microscopic searches")
    args = ap.parse_args()

    if args.rebuild:
        rebuild_index()
        if not any([args.langs, args.stats, args.exact, args.regex, args.emoji, args.note, args.primary, args.query]):
            return

    conn = ensure_fresh_conn()
    try:
        if args.stats:
            cmd_stats(conn)
            return
        if args.langs:
            row = conn.execute("SELECT val FROM meta WHERE key='scripts'").fetchone()
            print(f"Detected Vault Scripts: {row[0] if row else 'Unknown'}")
            return
        if args.note:
            cmd_note_inspect(conn, args.note, args.lines, args.find, args.headings, args.emojis)
            return
        if args.emoji:
            if args.emoji.lower() == "list":
                cmd_emoji_list(conn, args.scope, args.folder, args.types, top_n=35)
            else:
                cmd_micro_search(
                    conn, args.emoji, mode="emoji", scope=args.scope, folder=args.folder,
                    types=args.types, whole_word=False, case_sensitive=True,
                    max_per_file=args.max_lines, max_files=args.max_files,
                    count_only=args.count_only, as_json=args.json,
                )
            return
        if args.exact:
            cmd_micro_search(
                conn, args.exact, mode="exact", scope=args.scope, folder=args.folder,
                types=args.types, whole_word=args.whole_word, case_sensitive=args.case_sensitive,
                max_per_file=args.max_lines, max_files=args.max_files,
                count_only=args.count_only, as_json=args.json,
            )
            return
        if args.regex:
            cmd_micro_search(
                conn, args.regex, mode="regex", scope=args.scope, folder=args.folder,
                types=args.types, whole_word=False, case_sensitive=args.case_sensitive,
                max_per_file=args.max_lines, max_files=args.max_files,
                count_only=args.count_only, as_json=args.json,
            )
            return

        # Conceptual FTS5 path
        prim = expand_terms([args.primary] if args.primary else []) + expand_terms([" ".join(args.query)] if args.query else [])
        sec = expand_terms([args.secondary] if args.secondary else [])
        if not prim and not sec:
            ap.print_help()
            return

        row = conn.execute("SELECT val FROM meta WHERE key='scripts'").fetchone()
        langs = row[0] if row else "Latin"
        combined = " ".join(prim + sec)
        vault_has_indic = any(k in langs for k in ("Bengali", "Devanagari", "Tamil", "Telugu", "Gujarati", "Gurmukhi", "Odia", "Kannada", "Malayalam", "Arabic"))
        if vault_has_indic and not args.single_lang and not has_indic_script(combined) and not has_emoji_or_symbol(combined):
            print("❌ REJECTED (English-Only Concept Query Blocked by Multilingual Gate)!")
            print("Tip: For conceptual search pass EN + বাংলা + हिन्दी terms via --primary; OR for exact word/phrase/line/emoji lookup use --exact \"...\" or --emoji \"...\".")
            sys.exit(2)

        print(f"Vault Scripts: {langs}")
        print(f"Search -> Primary: {prim} | Secondary: {sec}\n")
        core, mistakes = score_notes(conn, prim, sec, include_archive=args.include_archive)
        print("[Core Concept & Trick Guides]")
        for i, (rel, sc, hd) in enumerate(core, 1):
            tier = "🔥 P1" if i <= 2 else ("⚡ P2" if i <= 5 else "📌 P3")
            print(f"{i}. [{tier}] {rel}  |  Headings: {hd}")
        print("\n[Mistake Logs & Solved Practice]")
        for i, (rel, sc, hd) in enumerate(mistakes, 1):
            tier = "🔥 P1" if i <= 2 else ("⚡ P2" if i <= 4 else "📌 P3")
            print(f"{i}. [{tier}] {rel}  |  Headings: {hd}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
