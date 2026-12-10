#!/home/saman/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3
"""Lightweight, deterministic OMR bubble reader & grader using Pillow + pypdfium2.

Features:
- Handles JPG/PNG/WEBP/BMP and single-page PDF OMR sheets.
- Auto-detects 0/90/180/270 orientation and corrects slight scan tilt via left/right
  border timing marks (when present) or boxed question-column geometry.
- Hybrid color-dropout (Red channel) + luminance core intensity scoring with
  row-relative crease/bleed-through suppression so faint smudges don't trigger false marks.
- Distinguishes MARKED, BLANK, MULTI, and AMBIGUOUS with exact crop coords for VLM spot-check.
- Scores against answer key (JSON, CSV/text, or inline string) with decimal or fractional
  negative marking (e.g., 0.25 or 1/3) and draws an annotated upright verification overlay.
"""
import argparse
import csv
import fractions
import json
import math
import os
import re
import statistics
import sys
from pathlib import Path

HERMES_PY = "/home/saman/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3"
if sys.executable != HERMES_PY and os.path.exists(HERMES_PY):
    os.execv(HERMES_PY, [HERMES_PY, os.path.abspath(__file__)] + sys.argv[1:])

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

OPTIONS = ("A", "B", "C", "D")


def load_sheet(path: str, page: int = 0, pdf_dpi: int = 200) -> Image.Image:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        import pypdfium2
        doc = pypdfium2.PdfDocument(path)
        try:
            scale = pdf_dpi / 72.0
            im = doc[page].render(scale=scale).to_pil().convert("RGB")
        finally:
            doc.close()
    else:
        im = Image.open(path).convert("RGB")
    # Cap giant phone photos while preserving crisp resolution for speed & low RAM
    max_w = 1400
    if im.width > max_w or im.height > 2000:
        scale = min(max_w / im.width, 2000 / im.height)
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.Resampling.LANCZOS)
    return im


def find_track_x(px, w: int, h: int, side: str) -> tuple[int, int, int] | None:
    if side == "left":
        xs_range = range(max(1, int(w * 0.01)), max(2, int(w * 0.14)))
    else:
        xs_range = range(min(w - 2, int(w * 0.86)), min(w - 1, int(w * 0.99)))
    y0, y1 = int(h * 0.14), int(h * 0.92)
    step_y = max(1, (y1 - y0) // 250)
    scores = []
    for x in xs_range:
        c = 0
        for y in range(y0, y1, step_y):
            r, g, b = px[x, y]
            if (r + g + b) < 435:
                c += 1
        scores.append((c, x))
    if not scores:
        return None
    best_c, _ = max(scores)
    if best_c < 20:
        return None
    xs = [x for c, x in scores if c >= best_c * 0.55]
    x_min, x_max = min(xs), max(xs)
    if x_max - x_min >= 4:
        x_min += 1
        x_max -= 1
    return x_min, x_max, best_c


def extract_ticks(px, h: int, x0: int, x1: int) -> list[float]:
    span = max(1, x1 - x0 + 1)
    vals = []
    for y in range(h):
        tot = 0.0
        for x in range(x0, x1 + 1):
            r, g, b = px[x, y]
            tot += (r + g + b) / 3.0
        vals.append(tot / span)
    svals = sorted(vals)
    bg = svals[int(len(svals) * 0.78)]
    fg = svals[max(0, int(len(svals) * 0.02))]
    if bg - fg < 35:
        return []
    thr = fg + (bg - fg) * 0.55
    ticks = []
    in_t = False
    start = 0
    min_h = max(1, int(h * 0.0012))
    max_h = max(12, int(h * 0.02))
    for y, v in enumerate(vals):
        if v < thr and not in_t:
            in_t = True
            start = y
        elif v >= thr and in_t:
            in_t = False
            if min_h <= (y - start) <= max_h:
                ticks.append((start + y - 1) / 2.0)
    return ticks


def cluster_positions(xs: list[int], max_gap: int = 3) -> list[int]:
    if not xs:
        return []
    xs = sorted(xs)
    groups = [[xs[0]]]
    for x in xs[1:]:
        if x - groups[-1][-1] <= max_gap:
            groups[-1].append(x)
        else:
            groups.append([x])
    return [int(round(sum(g) / len(g))) for g in groups]


def detect_answer_boxes(px, w: int, h: int) -> dict | None:
    """Detect question-answer column boxes in the lower half of an upright OMR sheet."""
    if w > h:
        return None
    # Scan vertical frame lines across y in [0.54h, 0.85h]
    y_start, y_end = int(h * 0.54), int(h * 0.85)
    band_h = y_end - y_start
    step_y = max(1, band_h // 180)
    samples = len(range(y_start, y_end, step_y))

    # Measure background luminance in center whitespace
    bg_lums = []
    for y in range(y_start, y_end, max(1, step_y * 4)):
        for x in range(int(w * 0.12), int(w * 0.72), max(1, w // 40)):
            r, g, b = px[x, y]
            bg_lums.append((r + g + b) / 3.0)
    bg_lum = statistics.quantiles(bg_lums, n=10)[8] if bg_lums else 240.0
    line_thr = max(130.0, bg_lum - 26.0)

    v_candidates = []
    for x in range(int(w * 0.06), int(w * 0.82)):
        c = 0
        for y in range(y_start, y_end, step_y):
            r, g, b = px[x, y]
            lum = (r + g + b) / 3.0
            if lum < line_thr or (r - g > 13 and g < bg_lum - 20):
                c += 1
        if c >= samples * 0.82:
            v_candidates.append(x)
    vlines = cluster_positions(v_candidates, max_gap=max(2, int(w * 0.005)))

    # Collect all plausible (x0, x_div, x1) triplets and pick the largest mutually
    # non-overlapping equal-width group (prevents bubble-edge lines from splitting a box).
    all_cands = []
    for i, x0 in enumerate(vlines):
        for j in range(i + 1, len(vlines)):
            d1 = (vlines[j] - x0) / w
            if d1 < 0.014:
                continue
            if d1 > 0.055:
                break
            x_div = vlines[j]
            for k in range(j + 1, len(vlines)):
                d2 = (vlines[k] - x_div) / w
                if d2 < max(0.075, d1 * 2.5):
                    continue
                if d2 > 0.22:
                    break
                x1 = vlines[k]
                all_cands.append((x0, x_div, x1))

    if len(all_cands) < 2:
        return None

    # Score candidate sets by consistent (x1 - x_div) width & (x_div - x0) width
    best_group = []
    for anchor in all_cands:
        aw = anchor[2] - anchor[1]
        ad = anchor[1] - anchor[0]
        group = []
        last_x1 = -1
        for c in all_cands:
            if c[0] <= last_x1:
                continue
            cw = c[2] - c[1]
            cd = c[1] - c[0]
            if abs(cw - aw) <= max(4, aw * 0.09) and abs(cd - ad) <= max(4, ad * 0.22):
                group.append(c)
                last_x1 = c[2]
        if len(group) > len(best_group):
            best_group = group

    triplets = best_group
    if len(triplets) < 2:
        return None

    # Find horizontal top & bottom borders of those column boxes (continuous across >= 65% of box span)
    bx0 = triplets[0][0]
    bx1 = triplets[-1][2]
    h_candidates = []
    step_x = max(1, (bx1 - bx0) // 160)
    hsamples = len(range(bx0, bx1, step_x))
    for y in range(int(h * 0.45), int(h * 0.93)):
        c = 0
        for x in range(bx0, bx1, step_x):
            r, g, b = px[x, y]
            lum = (r + g + b) / 3.0
            if lum < line_thr or (r - g > 13 and g < bg_lum - 20):
                c += 1
        if c >= hsamples * 0.65:
            h_candidates.append(y)

    # Top border is near ~0.48..0.60h, bottom border is the lowest box border before signature (~0.80..0.90h)
    top_cands = [y for y in h_candidates if int(h * 0.46) <= y <= int(h * 0.62)]
    bot_cands = [y for y in h_candidates if int(h * 0.80) <= y <= int(h * 0.90)]
    y_top = max(cluster_positions(top_cands, max_gap=4)) if top_cands else int(h * 0.53)
    y_bot = min(cluster_positions(bot_cands, max_gap=4)) if bot_cands else int(h * 0.88)
    if y_bot - y_top < h * 0.20:
        return None

    return {
        "triplets": triplets,
        "y_top": y_top,
        "y_bot": y_bot,
        "bg_lum": bg_lum,
        "vlines": vlines,
    }


def score_orientation(im: Image.Image) -> dict:
    w, h = im.size
    if w > h:
        return {"valid": False, "score": -1e9}
    px = im.load()
    boxes = detect_answer_boxes(px, w, h)
    if not boxes:
        return {"valid": False, "score": -1e6}

    lt_info = find_track_x(px, w, h, "left")
    rt_info = find_track_x(px, w, h, "right")
    lt = extract_ticks(px, h, lt_info[0], lt_info[1]) if lt_info else []
    rt = extract_ticks(px, h, rt_info[0], rt_info[1]) if rt_info else []

    # Check upper half vs lower half distinction (MG OMR has Name grid in upper half, answer boxes in lower half left)
    trips = boxes["triplets"]
    left_aligned_bias = 1.0 - (trips[-1][2] / w)  # higher if boxes end around 0.72w instead of 0.91w
    # Upper header zone (top 14%) should be lighter/non-question and NOT have ticks in 0..0.12h
    ticks_in_box = [y for y in lt if boxes["y_top"] + 4 < y < boxes["y_bot"] - 4]
    score = len(trips) * 100.0 + len(ticks_in_box) * 5.0
    if 2 <= len(trips) <= 5 and trips[-1][2] < w * 0.80:
        score += 200.0
    if lt_info and rt_info:
        score += 50.0
    # Verify upper region y in [0.15h, 0.48h] has denser grid than bottom signature y > 0.90h
    upper_ink = sum(
        1
        for y in range(int(h * 0.18), int(h * 0.45), max(1, h // 90))
        for x in range(int(w * 0.10), int(w * 0.65), max(1, w // 60))
        if (px[x, y][0] + px[x, y][1] + px[x, y][2]) / 3.0 < boxes["bg_lum"] - 30
    )
    bottom_ink = sum(
        1
        for y in range(int(h * 0.90), int(h * 0.98), max(1, h // 90))
        for x in range(int(w * 0.10), int(w * 0.65), max(1, w // 60))
        if (px[x, y][0] + px[x, y][1] + px[x, y][2]) / 3.0 < boxes["bg_lum"] - 30
    )
    if upper_ink > bottom_ink * 1.3:
        score += 120.0
    else:
        score -= 120.0

    return {
        "valid": True,
        "score": score + left_aligned_bias * 20.0,
        "boxes": boxes,
        "lt_info": lt_info,
        "rt_info": rt_info,
        "lt": lt,
        "rt": rt,
    }


def choose_orientation(im: Image.Image, rotate_arg: str) -> tuple[Image.Image, int, dict]:
    if rotate_arg != "auto":
        deg = int(rotate_arg) % 360
        out = im.rotate(-deg, expand=True) if deg else im
        info = score_orientation(out)
        return out, deg, info

    best_deg = 0
    best_im = im
    best_info = {"valid": False, "score": -1e12}
    # PIL rotate(angle) is CCW, so CW rotation by deg = rotate(-deg)
    for deg in (0, 180, 90, 270):
        cand = im.rotate(-deg, expand=True) if deg else im
        info = score_orientation(cand)
        if info["score"] > best_info["score"]:
            best_deg = deg
            best_im = cand
            best_info = info
    return best_im, best_deg, best_info


def pair_row_ticks(lt: list[float], rt: list[float], y_top: int, y_bot: int, expected_rows: int) -> list[tuple[float, float]] | None:
    box_h = y_bot - y_top
    pad = max(3.0, box_h * 0.012)
    lt_in = [y for y in lt if (y_top + pad) < y < (y_bot - pad)]
    rt_in = [y for y in rt if (y_top + pad) < y < (y_bot - pad)]

    if len(lt_in) == expected_rows and len(rt_in) == expected_rows:
        return list(zip(lt_in, rt_in))
    # If ticks were detected on one side cleanly or expected_rows fits evenly, pair by nearest y
    if len(lt_in) == expected_rows and len(rt_in) >= expected_rows - 2:
        paired = []
        for ly in lt_in:
            if rt_in:
                ry = min(rt_in, key=lambda r: abs(r - ly))
                if abs(ry - ly) <= max(12.0, box_h * 0.05):
                    paired.append((ly, ry))
                    continue
            paired.append((ly, ly))
        return paired

    # Fallback: use median pitch from lt/rt or uniform division inside box
    margin_top = box_h * 0.036
    margin_bot = box_h * 0.030
    span = box_h - margin_top - margin_bot
    step = span / max(1, expected_rows - 1)
    return [(y_top + margin_top + i * step, y_top + margin_top + i * step) for i in range(expected_rows)]


def estimate_color_mode(px, w: int, h: int, boxes: dict) -> tuple[float, float, bool]:
    """Measure local paper white R/Lum and whether printed grid uses colored (pink/red) ink."""
    y0, y1 = boxes["y_top"], boxes["y_bot"]
    rs, lums, rg_diffs = [], [], []
    # Sample whitespace & divider lines inside the question area
    for y in range(y0 + 10, y1 - 10, max(1, (y1 - y0) // 60)):
        for x in range(boxes["triplets"][0][0], boxes["triplets"][-1][2], max(1, w // 80)):
            r, g, b = px[x, y]
            lum = (r + g + b) / 3.0
            rs.append(r)
            lums.append(lum)
            if 110 < lum < 225:
                rg_diffs.append(r - g)
    paper_r = statistics.quantiles(rs, n=10)[8] if rs else 242.0
    paper_lum = statistics.quantiles(lums, n=10)[8] if lums else 242.0
    has_red_dropout = (statistics.median(rg_diffs) > 9.0) if len(rg_diffs) >= 10 else False
    return paper_r, paper_lum, has_red_dropout


def measure_bubble(px, w: int, h: int, cx: float, cy: float, radius: int,
                   paper_r: float, paper_lum: float, has_red_dropout: bool) -> dict:
    r_vals, lum_vals = [], []
    ix0 = max(0, int(round(cx)) - radius)
    ix1 = min(w - 1, int(round(cx)) + radius)
    iy0 = max(0, int(round(cy)) - radius)
    iy1 = min(h - 1, int(round(cy)) + radius)
    r2_lim = radius * radius + 0.5
    for y in range(iy0, iy1 + 1):
        dy = y - cy
        for x in range(ix0, ix1 + 1):
            dx = x - cx
            if dx * dx + dy * dy <= r2_lim:
                R, G, B = px[x, y]
                r_vals.append(R)
                lum_vals.append((R + G + B) / 3.0)
    if not r_vals:
        return {"fill": 0.0, "r50": paper_r, "lum": paper_lum}
    r_vals.sort()
    lum_vals.sort()
    k = max(1, len(r_vals) // 2)
    r50 = sum(r_vals[:k]) / k
    lum_mean = sum(lum_vals) / len(lum_vals)
    # Also compute darker-60% luminance to handle small off-center marks
    k60 = max(1, int(len(lum_vals) * 0.6))
    lum60 = sum(lum_vals[:k60]) / k60

    red_norm = max(0.0, min(1.0, (paper_r - r50) / max(115.0, paper_r - 75.0)))
    lum_norm = max(0.0, min(1.0, (paper_lum - lum60) / max(105.0, paper_lum - 85.0)))
    fill = (0.70 * red_norm + 0.30 * lum_norm) if has_red_dropout else lum_norm
    return {"fill": fill, "r50": round(r50, 1), "lum": round(lum_mean, 1)}


def refine_bubble_center(px, w: int, h: int, cx: float, cy: float, radius: int,
                         paper_r: float, paper_lum: float, has_red_dropout: bool) -> tuple[float, float, dict]:
    """Allow +/- 1px micro-centering so slight paper stretch never clips an inked bubble."""
    best = None
    best_xy = (cx, cy)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            m = measure_bubble(px, w, h, cx + dx, cy + dy, radius, paper_r, paper_lum, has_red_dropout)
            if best is None or m["fill"] > best["fill"]:
                best = m
                best_xy = (cx + dx, cy + dy)
    return best_xy[0], best_xy[1], best


def parse_fraction_or_float(val: str) -> float:
    val = str(val).strip()
    if "/" in val:
        return float(fractions.Fraction(val))
    return float(val)


def load_answer_key(key_arg: str) -> tuple[dict[int, str], float | None, float | None]:
    """Load answer key from JSON, CSV/TXT file, or inline string."""
    pos_override, neg_override = None, None
    key_map: dict[int, str] = {}

    if os.path.exists(key_arg):
        p = Path(key_arg)
        text = p.read_text(encoding="utf-8").strip()
        if p.suffix.lower() == ".json" or text.startswith("{"):
            data = json.loads(text)
            raw_ans = data.get("answers", data) if isinstance(data, dict) else {}
            if isinstance(data, dict):
                if "pos" in data:
                    pos_override = float(data["pos"])
                if "neg" in data:
                    neg_override = parse_fraction_or_float(str(data["neg"]))
            for k, v in raw_ans.items():
                if str(k).isdigit() and str(v).strip().upper() in OPTIONS:
                    key_map[int(k)] = str(v).strip().upper()
            return key_map, pos_override, neg_override

        # CSV or plain text (e.g. "1,A" or "1: A" or "1. A")
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^(\d+)\s*[,:.\-\s=]+\s*([A-Da-d])\b", line)
            if m:
                key_map[int(m.group(1))] = m.group(2).upper()
        return key_map, pos_override, neg_override

    # Inline string: "1:A,2:C" or "ACDB..."
    cleaned = key_arg.strip()
    if re.fullmatch(r"[A-Da-d\s]+", cleaned):
        letters = re.sub(r"\s+", "", cleaned).upper()
        for i, ch in enumerate(letters, start=1):
            key_map[i] = ch
        return key_map, None, None

    for m in re.finditer(r"(\d+)\s*[:=,\-]\s*([A-Da-d])\b", cleaned):
        key_map[int(m.group(1))] = m.group(2).upper()
    return key_map, None, None


def grade_sheet(args) -> dict:
    raw_im = load_sheet(args.input, page=args.page, pdf_dpi=args.dpi)
    im, applied_deg, info = choose_orientation(raw_im, args.rotate)
    if not info.get("valid"):
        raise RuntimeError(
            "Could not auto-detect OMR answer column boxes. Try specifying --rotate 0|90|180|270 or check image clarity/framing."
        )

    w, h = im.size
    px = im.load()
    boxes = info["boxes"]
    triplets = boxes["triplets"]
    rows_per_col = args.rows_per_col

    lt = info.get("lt", [])
    rt = info.get("rt", [])
    row_ticks = pair_row_ticks(lt, rt, boxes["y_top"], boxes["y_bot"], rows_per_col)

    lx_mid = (info["lt_info"][0] + info["lt_info"][1]) / 2.0 if info.get("lt_info") else w * 0.06
    rx_mid = (info["rt_info"][0] + info["rt_info"][1]) / 2.0 if info.get("rt_info") else w * 0.94

    paper_r, paper_lum, has_red_dropout = estimate_color_mode(px, w, h, boxes)

    # First pass: collect raw fills for all questions & options so we can normalize row-baseline cleanly
    raw_rows = []
    for ci, (bx0, bdiv, bx1) in enumerate(triplets):
        zone_x0 = bdiv
        zone_w = bx1 - zone_x0
        opt_step = zone_w / 4.0
        radius = max(3, int(round(opt_step * 0.22)))
        for ri, (ly, ry) in enumerate(row_ticks):
            q = ci * rows_per_col + ri + 1
            row_opts = {}
            centers = {}
            for oi, opt in enumerate(OPTIONS):
                # Default quarter centers shifted very slightly left (0.12, 0.37, 0.62, 0.87)
                cx = zone_x0 + zone_w * (0.12 + oi * 0.25)
                t = max(0.0, min(1.0, (cx - lx_mid) / max(1.0, (rx_mid - lx_mid))))
                cy = ly + t * (ry - ly)
                rcx, rcy, m = refine_bubble_center(
                    px, w, h, cx, cy, radius, paper_r, paper_lum, has_red_dropout
                )
                row_opts[opt] = m
                centers[opt] = (rcx, rcy)
            raw_rows.append({
                "q": q,
                "col": ci,
                "row": ri,
                "zone_x0": zone_x0,
                "zone_x1": bx1,
                "cy": sum(c[1] for c in centers.values()) / 4.0,
                "radius": radius,
                "opts": row_opts,
                "centers": centers,
            })

    # Estimate global empty bubble noise floor (e.g. 2nd-lowest fill across rows)
    low2_fills = []
    for rr in raw_rows:
        vals = sorted(v["fill"] for v in rr["opts"].values())
        low2_fills.extend(vals[:2])
    empty_baseline = statistics.median(low2_fills) if low2_fills else 0.15

    # Classify each row using relative lift above row baseline + absolute fill
    answers = {}
    flagged = []
    marked_count = blank_count = multi_count = ambig_count = 0

    mark_thresh = args.mark_thresh
    suspect_thresh = args.suspect_thresh

    for rr in raw_rows:
        q = rr["q"]
        scores = {opt: round(rr["opts"][opt]["fill"], 3) for opt in OPTIONS}
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        top_opt, top_val = ranked[0]
        sec_opt, sec_val = ranked[1]
        row_floor = min(ranked[3][1], empty_baseline * 1.15)
        # Relative ink lift above empty paper/circle baseline (suppresses bleed-through without hiding 2/3-circle MULTI marks!)
        rel_scores = {opt: round(max(0.0, scores[opt] - max(empty_baseline * 0.85, row_floor * 0.95)), 3) for opt in OPTIONS}
        rel_ranked = sorted(rel_scores.items(), key=lambda kv: kv[1], reverse=True)
        top_rel = rel_ranked[0][1]
        sec_rel = rel_ranked[1][1]
        gap = round(top_rel - sec_rel, 3)

        # Classification thresholds
        # Solid mark: strong ink lift >= mark_thresh AND clear gap >= 0.14
        # Multi: >= 2 options show strong ink lift >= mark_thresh
        # Ambiguous: moderate ink in [suspect_thresh, mark_thresh) OR 2nd option also near suspect_thresh
        strong = [opt for opt, rv in rel_ranked if rv >= mark_thresh]
        moderate = [opt for opt, rv in rel_ranked if rv >= suspect_thresh]

        if len(strong) >= 2:
            status = "MULTI"
            marked = None
            multi_count += 1
        elif len(strong) == 1:
            if sec_rel >= suspect_thresh or gap < 0.13:
                status = "AMBIGUOUS"
                marked = top_opt
                ambig_count += 1
            else:
                status = "MARKED"
                marked = strong[0]
                marked_count += 1
        elif len(moderate) >= 1:
            status = "AMBIGUOUS"
            marked = top_opt if len(moderate) == 1 else None
            ambig_count += 1
        else:
            status = "BLANK"
            marked = None
            blank_count += 1

        pad_x = int(rr["radius"] * 3.5)
        pad_y = max(10, int(rr["radius"] * 3.0))
        crop_box = [
            max(0, int(rr["zone_x0"] - pad_x)),
            max(0, int(rr["cy"] - pad_y)),
            min(w, int(rr["zone_x1"] + 6)),
            min(h, int(rr["cy"] + pad_y)),
        ]

        entry = {
            "marked": marked,
            "status": status,
            "top_candidate": top_opt,
            "top_rel": top_rel,
            "margin": gap,
            "rel_scores": rel_scores,
            "raw_scores": scores,
            "crop_box": crop_box,
        }
        answers[str(q)] = entry
        if status in ("MULTI", "AMBIGUOUS"):
            flagged.append({"q": q, "status": status, "top_candidate": top_opt, "rel_scores": rel_scores, "crop_box": crop_box})

    # Grading if answer key supplied
    grading = None
    key_map = {}
    if args.key:
        key_map, pos_ov, neg_ov = load_answer_key(args.key)
        pos = args.pos if args.pos_explicit else (pos_ov if pos_ov is not None else args.pos)
        neg = parse_fraction_or_float(args.neg) if args.neg_explicit else (neg_ov if neg_ov is not None else parse_fraction_or_float(args.neg))

        correct_qs, wrong_qs, blank_qs, multi_qs, ambig_qs = [], [], [], [], []
        for rr in raw_rows:
            q = rr["q"]
            if q not in key_map:
                continue
            truth = key_map[q]
            ans = answers[str(q)]
            ans["correct_answer"] = truth
            st = ans["status"]
            if st == "BLANK":
                ans["result"] = "BLANK"
                blank_qs.append(q)
            elif st == "MULTI":
                ans["result"] = "WRONG_MULTI"
                wrong_qs.append(q)
                multi_qs.append(q)
            else:
                if st == "AMBIGUOUS":
                    ambig_qs.append(q)
                if ans["marked"] == truth:
                    ans["result"] = "CORRECT"
                    correct_qs.append(q)
                elif ans["marked"] is None:
                    ans["result"] = "BLANK"
                    blank_qs.append(q)
                else:
                    ans["result"] = "WRONG"
                    wrong_qs.append(q)

        graded_total = len(correct_qs) + len(wrong_qs) + len(blank_qs)
        attempted = len(correct_qs) + len(wrong_qs)
        pos_marks = round(len(correct_qs) * pos, 4)
        neg_marks = round(len(wrong_qs) * neg, 4)
        net_score = round(pos_marks - neg_marks, 4)
        acc = round((len(correct_qs) / attempted * 100.0) if attempted else 0.0, 2)
        grading = {
            "graded_questions": graded_total,
            "pos_mark": pos,
            "neg_mark": round(neg, 4),
            "attempted": attempted,
            "blank": len(blank_qs),
            "correct": len(correct_qs),
            "wrong": len(wrong_qs),
            "multi_invalid": len(multi_qs),
            "ambiguous_included": len(ambig_qs),
            "positive_marks": pos_marks,
            "negative_marks": neg_marks,
            "net_score": net_score,
            "accuracy_pct": acc,
            "wrong_questions": [
                {"q": q, "marked": answers[str(q)]["marked"], "correct": key_map[q], "status": answers[str(q)]["status"]}
                for q in wrong_qs
            ],
            "blank_questions": blank_qs,
        }

    # Optional visual overlay + upright image export
    if args.overlay:
        ov = im.copy()
        draw = ImageDraw.Draw(ov)
        font = ImageFont.load_default()
        for rr in raw_rows:
            q = rr["q"]
            ans = answers[str(q)]
            st = ans["status"]
            r_box = rr["radius"] + 2
            if st == "MARKED":
                opt = ans["marked"]
                cx, cy = rr["centers"][opt]
                color = (0, 180, 0)
                if grading and str(q) in answers and answers[str(q)].get("result") == "WRONG":
                    color = (220, 30, 30)
                draw.rectangle([cx - r_box, cy - r_box, cx + r_box, cy + r_box], outline=color, width=2)
                if grading and answers[str(q)].get("correct_answer") and answers[str(q)].get("result") == "WRONG":
                    tcx, tcy = rr["centers"][answers[str(q)]["correct_answer"]]
                    draw.ellipse([tcx - r_box, tcy - r_box, tcx + r_box, tcy + r_box], outline=(0, 110, 255), width=2)
            elif st == "AMBIGUOUS":
                for opt, rv in ans["rel_scores"].items():
                    if rv >= suspect_thresh:
                        cx, cy = rr["centers"][opt]
                        draw.rectangle([cx - r_box, cy - r_box, cx + r_box, cy + r_box], outline=(255, 140, 0), width=2)
            elif st == "MULTI":
                for opt, rv in ans["rel_scores"].items():
                    if rv >= suspect_thresh:
                        cx, cy = rr["centers"][opt]
                        draw.rectangle([cx - r_box, cy - r_box, cx + r_box, cy + r_box], outline=(230, 0, 0), width=2)
            else:
                # Tiny blue tick mark at divider edge for BLANK
                draw.rectangle([rr["zone_x0"] - 3, rr["cy"] - 1, rr["zone_x0"] - 1, rr["cy"] + 1], fill=(0, 120, 220))
        # Summary banner at very top margin
        banner = f"Q={len(raw_rows)} Marked={marked_count} Blank={blank_count} Ambig={ambig_count} Multi={multi_count} Rot={applied_deg}deg"
        if grading:
            banner += f" | Score={grading['net_score']}/{grading['graded_questions']*grading['pos_mark']:.0f} (+{grading['correct']} -{grading['wrong']})"
        draw.rectangle([0, 0, w, 18], fill=(20, 20, 20))
        draw.text((6, 3), banner, fill=(255, 255, 255), font=font)
        Path(args.overlay).parent.mkdir(parents=True, exist_ok=True)
        ov.save(args.overlay)

    if args.crop_flagged_dir and flagged:
        out_dir = Path(args.crop_flagged_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for item in flagged:
            crop = im.crop(tuple(item["crop_box"]))
            cw, ch = crop.size
            crop = crop.resize((cw * 3, ch * 3), Image.Resampling.BICUBIC)
            crop.save(out_dir / f"q{item['q']:03d}_{item['status'].lower()}.png")

    if args.header_crop:
        # Save a crisp zoomed crop of Class & Sec. / Exam Name / Section A-J metadata band
        hc = im.crop((int(w * 0.06), int(h * 0.09), int(w * 0.94), int(h * 0.34)))
        hc = hc.resize((hc.width * 2, hc.height * 2), Image.Resampling.BICUBIC)
        Path(args.header_crop).parent.mkdir(parents=True, exist_ok=True)
        hc.save(args.header_crop)

    result = {
        "input": args.input,
        "image_size_upright": [w, h],
        "applied_rotation_cw": applied_deg,
        "color_dropout_red": has_red_dropout,
        "empty_baseline": round(empty_baseline, 3),
        "columns_detected": len(triplets),
        "rows_per_column": rows_per_col,
        "total_questions": len(raw_rows),
        "counts": {
            "marked": marked_count,
            "blank": blank_count,
            "ambiguous": ambig_count,
            "multi": multi_count,
        },
        "flagged": flagged,
        "grading": grading,
        "answers": answers,
        "overlay": args.overlay,
    }
    return result


def main():
    p = argparse.ArgumentParser(description="Deterministic OMR Bubble Sheet Reader & Grader")
    p.add_argument("--input", required=True, help="Path to OMR image (jpg/png/webp) or PDF")
    p.add_argument("--page", type=int, default=0, help="0-based page index if input is PDF")
    p.add_argument("--dpi", type=int, default=200, help="Render DPI if input is PDF (default: 200)")
    p.add_argument("--rotate", default="auto", choices=["auto", "0", "90", "180", "270"],
                   help="Clockwise rotation to make sheet upright (default: auto)")
    p.add_argument("--rows-per-col", type=int, default=25, help="Questions per column block (default: 25)")
    p.add_argument("--mark-thresh", type=float, default=0.35, help="Relative ink threshold for definite mark (default: 0.35)")
    p.add_argument("--suspect-thresh", type=float, default=0.18, help="Relative ink threshold for ambiguous/smudge review (default: 0.18)")
    p.add_argument("--key", help="Answer key path (.json/.csv/.txt) or inline string (1:A,2:C or ACDB...)")
    p.add_argument("--pos", type=float, default=1.0, help="Marks per correct answer (default: 1.0)")
    p.add_argument("--neg", default="0.25", help="Negative mark per wrong answer, decimal or fraction e.g. 1/3 (default: 0.25)")
    p.add_argument("--overlay", help="Save annotated upright verification image path")
    p.add_argument("--header-crop", help="Save 2x zoomed upright OMR header/Section metadata crop path")
    p.add_argument("--crop-flagged-dir", help="Optional directory to save 3x upscaled crops for AMBIGUOUS/MULTI rows")
    p.add_argument("--out-json", help="Optional output JSON file path (also prints compact summary or full JSON)")
    p.add_argument("--compact", action="store_true", help="Print compact summary + compact answers map to stdout")
    args = p.parse_args()

    args.pos_explicit = "--pos" in sys.argv
    args.neg_explicit = "--neg" in sys.argv

    res = grade_sheet(args)
    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(res, indent=2), encoding="utf-8")

    if args.compact:
        compact = {
            "applied_rotation_cw": res["applied_rotation_cw"],
            "total_questions": res["total_questions"],
            "counts": res["counts"],
            "flagged": res["flagged"],
            "grading": res["grading"],
            "answers_compact": {
                k: (v["marked"] if v["status"] == "MARKED" else f"[{v['status']}]")
                for k, v in res["answers"].items()
            },
            "overlay": res["overlay"],
        }
        print(json.dumps(compact, indent=2))
    else:
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
