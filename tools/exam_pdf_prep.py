#!/home/saman/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3
"""Lightweight scanned exam PDF preparation tool for study-ops.

Features (using pypdfium2 + Pillow only, low RAM):
- inspect: Check page count, embedded text status, landscape (90/270 rotated) pages,
  sparse/blank rough-work pages, render numbered 4x5 contact sheets, and export
  high-res cover candidates (p1, p21, p41, p61...) for reliable Series & negative-mark reading.
- prep: Extract a specific Series page range, fix page rotations (--auto-landscape +
  --rotate-map), skip blank rough pages if requested, emit cover_p1.png + cover.pdf +
  compact upright chunk PDFs (for sarvam_media.py doc parse) + optional left/right column PNGs.
- extract-log: Parse sarvam_media.py doc parse JSON logs into clean, column-separated
  question text (filtering QR/image boilerplate) without raw-JSON bloat.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERMES_PY = "/home/saman/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3"
if sys.executable != HERMES_PY and os.path.exists(HERMES_PY):
    os.execv(HERMES_PY, [HERMES_PY, os.path.abspath(__file__)] + sys.argv[1:])

import pypdfium2  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402


def parse_pages_spec(spec: str, total_pages: int) -> list[int]:
    """Parse 1-based page spec like '1-20' or '21-39,41' into sorted unique 1-based list."""
    pages = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start = max(1, int(a))
            end = min(total_pages, int(b))
            for p in range(start, end + 1):
                pages.add(p)
        else:
            p = int(part)
            if 1 <= p <= total_pages:
                pages.add(p)
    return sorted(pages)


def parse_rotate_map(spec: str | None) -> dict[int, int]:
    """Parse '27:270,48:180' into {page_1based: cw_deg}."""
    out: dict[int, int] = {}
    if not spec:
        return out
    for item in spec.split(","):
        item = item.strip()
        if not item or ":" not in item:
            continue
        p_str, deg_str = item.split(":", 1)
        out[int(p_str.strip())] = int(deg_str.strip()) % 360
    return out


def estimate_dark_ratio(im: Image.Image) -> float:
    gray = im.convert("L")
    hist = gray.histogram()
    total = im.width * im.height
    dark = sum(hist[:185])
    return dark / max(1, total)


def detect_center_split_x(im: Image.Image) -> int:
    """Find clean vertical split point near page center (avoids slicing text)."""
    w, h = im.size
    gray = im.convert("L")
    px = gray.load()
    best_x = w // 2
    best_score = -1e9
    y0, y1 = int(h * 0.12), int(h * 0.88)
    step_y = max(1, (y1 - y0) // 160)
    for x in range(int(w * 0.45), int(w * 0.55)):
        center_dark = sum(1 for y in range(y0, y1, step_y) if px[x, y] < 185)
        side_white = sum(
            1
            for y in range(y0, y1, step_y)
            if px[max(0, x - 4), y] > 210 and px[min(w - 1, x + 4), y] > 210
        )
        dist_penalty = abs(x - w * 0.5) * 0.25
        score = side_white * 2.0 + center_dark * 0.4 - dist_penalty
        if score > best_score:
            best_score = score
            best_x = x
    return best_x


def make_contact_sheets(doc: pypdfium2.PdfDocument, out_dir: Path, pages: list[int], cols: int = 4, rows: int = 5) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    per_sheet = cols * rows
    tile_w, tile_h = 300, 410
    font = ImageFont.load_default()
    sheets = []

    for s_idx in range(0, len(pages), per_sheet):
        batch = pages[s_idx:s_idx + per_sheet]
        canvas = Image.new("RGB", (cols * tile_w, rows * tile_h), (242, 242, 242))
        draw = ImageDraw.Draw(canvas)
        for i, pno in enumerate(batch):
            pg = doc[pno - 1]
            scale = min(tile_w / max(1, pg.get_width()), tile_h / max(1, pg.get_height())) * 0.94
            thumb = pg.render(scale=scale).to_pil().convert("RGB")
            r = i // cols
            c = i % cols
            ox = c * tile_w + (tile_w - thumb.width) // 2
            oy = r * tile_h + (tile_h - thumb.height) // 2
            canvas.paste(thumb, (ox, oy))
            draw.rectangle([c * tile_w, r * tile_h, (c + 1) * tile_w - 1, (r + 1) * tile_h - 1], outline=(180, 180, 180), width=1)
            badge = f"P{pno}" + (" [LAND]" if pg.get_width() > pg.get_height() else "")
            bw = 8 + len(badge) * 7
            draw.rectangle([c * tile_w + 4, r * tile_h + 4, c * tile_w + bw, r * tile_h + 22], fill=(200, 20, 20))
            draw.text((c * tile_w + 8, r * tile_h + 7), badge, fill=(255, 255, 255), font=font)
        sp = out_dir / f"sheet_{s_idx // per_sheet + 1:02d}.png"
        canvas.save(sp)
        sheets.append(str(sp))
    return sheets


def cmd_inspect(args) -> dict:
    doc = pypdfium2.PdfDocument(args.pdf)
    try:
        n = len(doc)
        import pypdf
        reader = pypdf.PdfReader(args.pdf)
        p0_text = (reader.pages[0].extract_text() or "").strip() if n > 0 else ""

        landscape_pages = []
        sparse_pages = []
        for i in range(n):
            pg = doc[i]
            w, h = pg.get_width(), pg.get_height()
            if w > h:
                landscape_pages.append(i + 1)
            im = pg.render(scale=0.3).to_pil()
            dr = estimate_dark_ratio(im)
            if dr < 0.013:
                sparse_pages.append({"page": i + 1, "dark_ratio": round(dr, 4)})

        sheets = []
        cover_candidates = []
        if args.out_dir:
            out_dir = Path(args.out_dir)
            pages = parse_pages_spec(args.pages, n) if args.pages else list(range(1, n + 1))
            sheets = make_contact_sheets(doc, out_dir, pages)
            covers_dir = out_dir / "covers"
            covers_dir.mkdir(parents=True, exist_ok=True)
            cand_pages = [1]
            if n >= 40 and n % 20 == 0:
                cand_pages = [i + 1 for i in range(0, n, 20)]
            elif n >= 40 and n % 24 == 0:
                cand_pages = [i + 1 for i in range(0, n, 24)]
            for pno in cand_pages:
                if 1 <= pno <= n:
                    cim = doc[pno - 1].render(scale=160.0 / 72.0).to_pil().convert("RGB")
                    cp = covers_dir / f"cover_p{pno:03d}.png"
                    cim.save(cp, optimize=True)
                    cover_candidates.append({"page": pno, "image": str(cp)})

        return {
            "pdf": args.pdf,
            "total_pages": n,
            "has_embedded_text_p1": len(p0_text) > 120,
            "p1_text_len": len(p0_text),
            "landscape_pages": landscape_pages,
            "sparse_or_blank_pages": sparse_pages,
            "contact_sheets": sheets,
            "cover_candidates": cover_candidates,
        }
    finally:
        doc.close()


def _lr_balance(im: Image.Image) -> tuple[int, int]:
    """Compare flush-left text margin hits vs right-column-tail hits across both columns."""
    gray = im.convert("L")
    px = gray.load()
    w, h = gray.size
    y0, y1 = int(h * 0.14), int(h * 0.86)
    l_hits, r_hits = 0, 0
    for y in range(y0, y1, 2):
        if any(px[x, y] < 160 for x in range(int(w * 0.10), int(w * 0.22), 2)):
            l_hits += 1
        if any(px[x, y] < 160 for x in range(int(w * 0.36), int(w * 0.47), 2)):
            r_hits += 1
        if any(px[x, y] < 160 for x in range(int(w * 0.52), int(w * 0.64), 2)):
            l_hits += 1
        if any(px[x, y] < 160 for x in range(int(w * 0.77), int(w * 0.88), 2)):
            r_hits += 1
    return l_hits, r_hits


def guess_landscape_cw(im: Image.Image, default_cw: int) -> int:
    """Pick 90 vs 270 CW rotation on landscape exam pages using left-aligned text margin balance."""
    if default_cw in (90, 270):
        l90, r90 = _lr_balance(im.rotate(-90, expand=True))
        l270, r270 = _lr_balance(im.rotate(-270, expand=True))
        diff90 = l90 - r90
        diff270 = l270 - r270
        if abs(diff90 - diff270) >= 8:
            return 90 if diff90 > diff270 else 270
    return default_cw


def cmd_prep(args) -> dict:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rot_map = parse_rotate_map(args.rotate_map)

    doc = pypdfium2.PdfDocument(args.pdf)
    try:
        n = len(doc)
        pages = parse_pages_spec(args.pages, n) if args.pages else list(range(1, n + 1))
        if not pages:
            raise ValueError("No valid pages selected.")

        cover_pno = args.cover_page if args.cover_page else pages[0]
        if not (1 <= cover_pno <= n):
            cover_pno = pages[0]

        pages_dir = out_dir / "pages"
        pages_dir.mkdir(exist_ok=True)
        cols_dir = out_dir / "cols"
        if args.split_cols:
            cols_dir.mkdir(exist_ok=True)

        scale = args.dpi / 72.0
        # Always export crisp cover_p1.png + single-page cover.pdf for reliable OCR/VLM reading
        cover_im = doc[cover_pno - 1].render(scale=max(scale, 180.0 / 72.0)).to_pil().convert("RGB")
        cover_cw = rot_map.get(cover_pno)
        if cover_cw is None and cover_im.width > cover_im.height and args.auto_landscape != "none":
            cover_cw = guess_landscape_cw(cover_im, int(args.auto_landscape))
        if cover_cw:
            cover_im = cover_im.rotate(-cover_cw, expand=True)
        cover_png = out_dir / "cover_p1.png"
        cover_pdf = out_dir / "cover.pdf"
        cover_im.save(cover_png, optimize=True)
        cover_im.save(cover_pdf, "PDF", resolution=max(float(args.dpi), 180.0))
        cover_im.close()

        prepared_images: list[tuple[int, str, int]] = []
        skipped_blank = []

        for idx, pno in enumerate(pages):
            pg = doc[pno - 1]
            im = pg.render(scale=scale).to_pil().convert("RGB")
            dr = estimate_dark_ratio(im)
            if args.skip_blank and pno != cover_pno and dr < 0.012:
                skipped_blank.append(pno)
                continue

            cw = rot_map.get(pno)
            if cw is None and im.width > im.height and args.auto_landscape != "none":
                cw = guess_landscape_cw(im, int(args.auto_landscape))
            if cw:
                im = im.rotate(-cw, expand=True)

            p_path = pages_dir / f"p{pno:03d}.png"
            im.save(p_path, optimize=True)
            prepared_images.append((pno, str(p_path), cw or 0))

            if args.split_cols and pno != cover_pno:
                sx = detect_center_split_x(im)
                pad = max(10, int(im.width * 0.025))
                im.crop((0, 0, min(im.width, sx + pad), im.height)).save(cols_dir / f"p{pno:03d}_L.png", optimize=True)
                im.crop((max(0, sx - pad), 0, im.width, im.height)).save(cols_dir / f"p{pno:03d}_R.png", optimize=True)

        chunks = []
        cs = max(1, args.chunk_size)
        for ci in range(0, len(prepared_images), cs):
            group = prepared_images[ci:ci + cs]
            imgs = []
            for _, p_path, _ in group:
                with Image.open(p_path) as gim:
                    imgs.append(gim.convert("RGB"))
            c_path = out_dir / f"chunk_{ci // cs + 1:02d}_p{group[0][0]:03d}-p{group[-1][0]:03d}.pdf"
            imgs[0].save(c_path, "PDF", resolution=float(args.dpi), save_all=True, append_images=imgs[1:])
            for gim in imgs:
                gim.close()
            chunks.append({
                "pdf": str(c_path),
                "pages": [g[0] for g in group],
                "size_kb": round(c_path.stat().st_size / 1024.0, 1),
            })

        return {
            "source_pdf": args.pdf,
            "cover_page_num": cover_pno,
            "cover_image": str(cover_png),
            "cover_pdf": str(cover_pdf),
            "selected_pages": pages,
            "prepared_count": len(prepared_images),
            "skipped_blank_pages": skipped_blank,
            "rotations_applied_cw": {str(p): r for p, _, r in prepared_images if r},
            "chunks": chunks,
            "pages_dir": str(pages_dir),
            "cols_dir": str(cols_dir) if args.split_cols else None,
        }
    finally:
        doc.close()


def _is_noise_block(text: str) -> bool:
    tl = text.strip().lower()
    if not tl:
        return True
    noise_markers = (
        "the image is",
        "the image shows",
        "image depicts",
        "qr code",
        "barcode",
    )
    return any(m in tl for m in noise_markers)


def cmd_extract_log(args) -> dict:
    raw = Path(args.log).read_text(encoding="utf-8", errors="replace")
    marker = "=== RESULTS ==="
    idx = raw.find(marker)
    payload_str = raw[idx + len(marker):].strip() if idx != -1 else raw.strip()
    start = payload_str.find("{")
    end = payload_str.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"Could not find JSON object inside log: {args.log}")
    data = json.loads(payload_str[start:end + 1])

    docs = data.get("documents", [])
    if not docs and "pages" in data:
        docs = [data]

    lines_out = []
    for d_idx, doc in enumerate(docs):
        for pg in doc.get("pages", []):
            pnum = pg.get("page_num", "?")
            blocks = [b for b in pg.get("blocks", []) if not _is_noise_block(b.get("text", ""))]
            # Sort left column (x_center < 0.50) vs right column (x_center >= 0.50) cleanly top-to-bottom
            left_blocks, right_blocks = [], []
            for b in blocks:
                bbox = b.get("bbox_norm") or [0.0, 0.0, 1.0, 0.0]
                x_center = (bbox[0] + bbox[2]) / 2.0
                y_top = bbox[1]
                # Keep full-width headers/cover text in left_blocks if wide (>0.55)
                if (bbox[2] - bbox[0]) > 0.55 or x_center < 0.50:
                    left_blocks.append((y_top, b.get("reading_order", 0), b.get("text", "").strip()))
                else:
                    right_blocks.append((y_top, b.get("reading_order", 0), b.get("text", "").strip()))

            left_blocks.sort(key=lambda t: (round(t[0], 3), t[1]))
            right_blocks.sort(key=lambda t: (round(t[0], 3), t[1]))

            lines_out.append(f"=== PAGE {pnum} [LEFT / PRIMARY] ===")
            for _, _, txt in left_blocks:
                lines_out.append(txt)
            if args.lang == "all" and right_blocks:
                lines_out.append(f"=== PAGE {pnum} [RIGHT / SECONDARY] ===")
                for _, _, txt in right_blocks:
                    lines_out.append(txt)
            lines_out.append("")

    rendered = "\n".join(lines_out)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(rendered, encoding="utf-8")
    return {
        "log": args.log,
        "out": args.out,
        "lines": len(lines_out),
        "chars": len(rendered),
        "preview": rendered[:500] if not args.out else None,
    }


def cmd_extract_key(args) -> dict:
    """Extract an official WBPSC Q|A|B|C|D answer-key PDF or text file into verified_key JSON."""
    text = ""
    if args.pdf:
        import pypdf
        reader = pypdf.PdfReader(args.pdf)
        text = "\n".join((pg.extract_text() or "") for pg in reader.pages).strip()
    elif args.text:
        text = Path(args.text).read_text(encoding="utf-8", errors="replace").strip()

    if not text:
        raise ValueError("No text found in answer key source; run sarvam_media.py doc parse first if scanned.")

    series_idx = {"A": 0, "B": 1, "C": 2, "D": 3}[args.series.upper()]
    # Normalize Markdown table pipes / tabs / commas while preserving row structure
    norm_text = re.sub(r"[|\t,;]+", " ", text)
    # Match multi-series 4-option rows: "1 A D C B" (from plain PDF text or Markdown table OCR)
    multi_matches = re.findall(r"(?<!\d)(\d{1,3})\s+([A-Da-d])\s+([A-Da-d])\s+([A-Da-d])\s+([A-Da-d])(?![A-Za-z0-9])", norm_text)
    answers: dict[str, str] = {}
    mode = "multi_series_4col"
    if len(multi_matches) >= 3:
        for q_str, a, b, c, d in multi_matches:
            q_num = int(q_str)
            if 1 <= q_num <= 250:
                opts = (a.upper(), b.upper(), c.upper(), d.upper())
                answers[str(q_num)] = opts[series_idx]
    else:
        mode = "single_series"
        for q_str, ans in re.findall(r"(?<!\d)(\d{1,3})\s*[:.,\-\s]+\s*([A-Da-d])\b", norm_text):
            q_num = int(q_str)
            if 1 <= q_num <= 250:
                answers[str(q_num)] = ans.upper()

    if not answers:
        raise ValueError("Could not parse question->answer pairs from key text.")

    q_nums = sorted(int(k) for k in answers)
    expected = list(range(1, max(q_nums) + 1))
    missing = [q for q in expected if q not in q_nums]

    payload = {
        "exam": args.exam or (text.splitlines()[0].strip()[:120] if text.splitlines() else "Official Answer Key"),
        "series": args.series.upper(),
        "pos": args.pos,
        "neg": args.neg,
        "answers": {str(q): answers[str(q)] for q in q_nums},
    }
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return {
        "mode": mode,
        "series": args.series.upper(),
        "count": len(answers),
        "max_q": max(q_nums),
        "missing": missing,
        "pos": args.pos,
        "neg": args.neg,
        "out": args.out,
        "sample": {str(q): answers[str(q)] for q in q_nums[:10]},
    }


def main():
    p = argparse.ArgumentParser(description="Scanned Exam PDF Inspector, Prep & Log Extractor")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect page count, rotation, blank pages, contact sheets & cover PNGs")
    p_ins.add_argument("--pdf", required=True, help="Path to source PDF")
    p_ins.add_argument("--out-dir", help="Directory to save 4x5 numbered contact sheets + cover candidates")
    p_ins.add_argument("--pages", help="Optional 1-based page range for contact sheets (default: all)")

    p_prep = sub.add_parser("prep", help="Extract series pages, fix rotations, emit cover + chunk PDFs + column PNGs")
    p_prep.add_argument("--pdf", required=True, help="Path to source PDF")
    p_prep.add_argument("--pages", required=True, help="1-based page range e.g. 1-20 or 21-40")
    p_prep.add_argument("--cover-page", type=int, help="1-based cover page number if --pages omits page 1 of series")
    p_prep.add_argument("--out-dir", required=True, help="Output directory")
    p_prep.add_argument("--rotate-map", help="Explicit CW rotations e.g. '27:270,48:180'")
    p_prep.add_argument("--auto-landscape", default="270", choices=["270", "90", "none"],
                        help="Default CW rotation for W>H landscape pages not in --rotate-map (default: 270)")
    p_prep.add_argument("--skip-blank", action="store_true", help="Skip near-blank rough work pages")
    p_prep.add_argument("--chunk-size", type=int, default=5, help="Pages per output chunk PDF (default: 5)")
    p_prep.add_argument("--dpi", type=int, default=160, help="Render DPI for prepared PDFs/PNGs (default: 160)")
    p_prep.add_argument("--split-cols", action="store_true", help="Also emit left/right column PNGs per question page")

    p_ext = sub.add_parser("extract-log", help="Parse sarvam_media doc parse log into clean column-sorted text")
    p_ext.add_argument("--log", required=True, help="Path to chunk_*.log created by sarvam_media.py doc parse")
    p_ext.add_argument("--out", help="Output clean text file path")
    p_ext.add_argument("--lang", default="all", choices=["all", "left"], help="Keep both columns ('all') or left column only ('left')")

    p_key = sub.add_parser("extract-key", help="Extract official WBPSC multi-series (Q A B C D) answer key into verified_key JSON")
    src_g = p_key.add_mutually_exclusive_group(required=True)
    src_g.add_argument("--pdf", help="Path to official answer key PDF (with embedded text)")
    src_g.add_argument("--text", help="Path to extracted text file (from OCR/log if scanned key)")
    p_key.add_argument("--series", required=True, choices=["A", "B", "C", "D", "a", "b", "c", "d"], help="Booklet Series letter")
    p_key.add_argument("--pos", type=float, default=1.0, help="Marks per correct answer (default: 1.0)")
    p_key.add_argument("--neg", default="0.25", help="Negative marking penalty e.g. 0.25 or 1/3 (default: 0.25)")
    p_key.add_argument("--exam", help="Optional exam label")
    p_key.add_argument("--out", help="Output verified_key.json path")

    args = p.parse_args()
    if args.cmd == "inspect":
        res = cmd_inspect(args)
    elif args.cmd == "prep":
        res = cmd_prep(args)
    elif args.cmd == "extract-log":
        res = cmd_extract_log(args)
    else:
        res = cmd_extract_key(args)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
