#!/home/saman/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3
import argparse, base64, io, json, mimetypes, os, sys, time, urllib.error, urllib.request, uuid

BASE = "https://api.sarvam.ai"
HERMES_PY = "/home/saman/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3"

def _urlopen_with_retry(req, timeout=90, retries=2):
    retry_codes = {429, 500, 502, 503, 504}
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code in retry_codes and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        except urllib.error.URLError:
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise

def load_env():
    env_path = os.path.expanduser("~/.hermes/.env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip().removeprefix("export ").strip()
                v = v.strip().strip('"').strip("'")
                os.environ.setdefault(k, v)
    key = os.environ.get("SARVAM_API_KEY", "").strip()
    if not key:
        for k, v in os.environ.items():
            if k.startswith("HERMES_CUSTOM_API_SARVAM_AI_") and k.endswith("_API_KEY") and v.strip():
                key = v.strip()
                break
    if not key:
        sys.exit("Error: SARVAM_API_KEY not found in ~/.hermes/.env or environment.")
    return key

def multipart_post(url, api_key, file_path, fields):
    boundary = "----HermesSarvam" + uuid.uuid4().hex
    parts = []
    for name, val in fields.items():
        if val is not None:
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n".encode("utf-8")
            )
    fname = os.path.basename(file_path)
    ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
    with open(file_path, "rb") as fp:
        data = fp.read()
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{fname}\"\r\nContent-Type: {ctype}\r\n\r\n".encode("utf-8")
        + data
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "api-subscription-key": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))

def api_get(url, api_key):
    req = urllib.request.Request(url, headers={"api-subscription-key": api_key})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))

def cmd_doc(args, api_key):
    if args.action == "capabilities":
        print(json.dumps(api_get(f"{BASE}/doc-ai/v1/capabilities", api_key), indent=2))
        return
    if args.action == "status":
        print(json.dumps(api_get(f"{BASE}/doc-ai/v1/job/{args.job_id}/status", api_key), indent=2))
        return
    if args.action == "results":
        print(json.dumps(api_get(f"{BASE}/doc-ai/v1/job/{args.job_id}/results", api_key), indent=2))
        return
    if args.action == "download-url":
        print(json.dumps(api_get(f"{BASE}/doc-ai/v1/job/{args.job_id}/download-url", api_key), indent=2))
        return

    ext = os.path.splitext(args.file)[1].lower()
    if ext == ".gif":
        sys.exit("Error: GIF is rejected by Sarvam Doc-AI. Use PDF, PNG, JPG, TIFF, DOCX, or flat ZIP.")
    if not os.path.exists(args.file):
        sys.exit(f"Error: File not found: {args.file}")

    endpoint_map = {
        "parse": "/doc-ai/v1/job/parse",
        "extract": "/doc-ai/v1/job/extract",
        "split": "/doc-ai/v1/job/split",
        "classify": "/doc-ai/v1/job/classify",
    }
    fields = {"request": json.dumps({"language": args.language}), "language": args.language}
    if args.action == "parse":
        fields["output_format"] = "md" if args.output_format == "markdown" else args.output_format
    if args.schema_json:
        fields["schema"] = args.schema_json

    created = multipart_post(f"{BASE}{endpoint_map[args.action]}", api_key, args.file, fields)
    job_id = created.get("job_id") or created.get("id")
    print(json.dumps({"submitted": created, "job_id": job_id}, indent=2))

    if args.no_wait or not job_id:
        return

    terminal = {"completed", "partially_completed", "failed", "rejected"}
    deadline = time.time() + args.timeout
    status_data = {}
    while time.time() < deadline:
        status_data = api_get(f"{BASE}/doc-ai/v1/job/{job_id}/status", api_key)
        state = str(status_data.get("status") or status_data.get("state") or "").lower()
        if state in terminal:
            break
        time.sleep(args.interval)

    print("=== FINAL STATUS ===")
    print(json.dumps(status_data, indent=2))
    if str(status_data.get("status") or status_data.get("state") or "").lower() in {"completed", "partially_completed"}:
        try:
            print("=== RESULTS ===")
            print(json.dumps(api_get(f"{BASE}/doc-ai/v1/job/{job_id}/results", api_key), indent=2))
        except Exception as e:
            print(f"Results fetch note: {e}")

def _prepare_image_b64(image_path, crop=None, max_dim=2048, upscale=False):
    ctype = mimetypes.guess_type(image_path)[0] or "image/png"
    need_pil = bool(crop or upscale or max_dim)
    if need_pil:
        try:
            from PIL import Image
        except ImportError:
            if os.path.exists(HERMES_PY) and sys.executable != HERMES_PY:
                os.execv(HERMES_PY, [HERMES_PY] + sys.argv)
            Image = None
        if Image is not None:
            with Image.open(image_path) as img:
                w, h = img.size
                changed = False
                if crop:
                    vals = [float(x.strip()) for x in crop.split(",")]
                    if len(vals) != 4:
                        sys.exit("Error: --crop must have 4 comma-separated numbers: x1,y1,x2,y2")
                    if all(0.0 <= v <= 1.0 for v in vals) and any(0.0 < v < 1.0 for v in vals):
                        box = (int(vals[0] * w), int(vals[1] * h), int(vals[2] * w), int(vals[3] * h))
                    else:
                        box = tuple(int(v) for v in vals)
                    img = img.crop(box)
                    w, h = img.size
                    changed = True
                if upscale and max(w, h) < 1600:
                    img = img.resize((w * 2, h * 2), Image.Resampling.LANCZOS)
                    w, h = img.size
                    changed = True
                if max_dim and max(w, h) > max_dim:
                    scale = max_dim / float(max(w, h))
                    img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
                    changed = True
                if changed:
                    buf = io.BytesIO()
                    img.save(buf, format="PNG")
                    return "image/png", base64.b64encode(buf.getvalue()).decode("ascii")
    with open(image_path, "rb") as f:
        return ctype, base64.b64encode(f.read()).decode("ascii")

def _call_vision_model(api_key, model, prompt, ctype, b64):
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{ctype};base64,{b64}"}},
                ],
            }
        ],
    }
    req = urllib.request.Request(
        f"{BASE}/v2/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "api-subscription-key": api_key,
            "Content-Type": "application/json",
        },
    )
    res = json.loads(_urlopen_with_retry(req, timeout=90, retries=2))
    msg = res.get("choices", [{}])[0].get("message", {})
    content = (msg.get("content") or "").strip()
    return content or json.dumps(res, indent=2)

def cmd_vision(args, api_key):
    if not os.path.exists(args.image):
        sys.exit(f"Error: Image not found: {args.image}")
    ctype, b64 = _prepare_image_b64(
        args.image, crop=args.crop, max_dim=args.max_dim, upscale=args.upscale
    )
    primary = _call_vision_model(api_key, args.model, args.prompt, ctype, b64)
    if args.verify:
        verifier = "gemma4" if args.model != "gemma4" else "glm5.3-flash"
        secondary = _call_vision_model(api_key, verifier, args.prompt, ctype, b64)
        print(f"=== PRIMARY ({args.model}) ===\n{primary}\n\n=== CROSS-CHECK ({verifier}) ===\n{secondary}")
    else:
        print(primary)

def main():
    api_key = load_env()
    p = argparse.ArgumentParser(description="Sarvam Doc-AI & V2 Vision helper")
    sub = p.add_subparsers(dest="cmd", required=True)

    vd = sub.add_parser("vision-doc")
    vd.add_argument("--file", required=True)
    vd.add_argument("--action", default="parse", choices=["parse", "extract", "split", "classify"])
    vd.add_argument("--language", default="indic")
    vd.add_argument("--schema-json")
    vd.add_argument("--no-wait", action="store_true")

    d = sub.add_parser("doc")
    d.add_argument("action", choices=["parse", "extract", "split", "classify", "status", "results", "download-url", "capabilities"])
    d.add_argument("--file")
    d.add_argument("--job-id")
    d.add_argument("--language", default="indic")
    d.add_argument("--output-format", default="md")
    d.add_argument("--schema-json")
    d.add_argument("--no-wait", action="store_true")
    d.add_argument("--interval", type=float, default=3.0)
    d.add_argument("--timeout", type=float, default=180.0)

    v = sub.add_parser("vision")
    v.add_argument("--image", required=True)
    v.add_argument("--prompt", default="Analyze this image, chart, or screenshot in detail.")
    v.add_argument("--model", default="glm5.3-flash", choices=["glm5.3-flash", "gemma4", "deepseekv4.1-flash-1017"])
    v.add_argument("--crop", help="Optional x1,y1,x2,y2 pixel box or 0..1 ratios before sending.")
    v.add_argument("--max-dim", type=int, default=2048, help="Downscale largest side above N px (0 disables).")
    v.add_argument("--upscale", action="store_true", help="2x LANCZOS upscale small crops (<1600px) for dense text.")
    v.add_argument("--verify", action="store_true", help="Cross-check primary result against a second vision model.")

    args = p.parse_args()
    try:
        if args.cmd == "vision-doc":
            args.output_format = "md"
            args.interval = 3.0
            args.timeout = 180.0
            cmd_doc(args, api_key)
        elif args.cmd == "doc":
            cmd_doc(args, api_key)
        elif args.cmd == "vision":
            cmd_vision(args, api_key)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        sys.exit(f"HTTP {e.code} {e.reason}: {detail}")

if __name__ == "__main__":
    main()
