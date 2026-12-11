"""
capture_screenshots.py — VAYELLE Phase 2
Starts a local HTTP server, captures Edge headless screenshots for each GLB candidate.
Saves PNGs into scratch/asset_candidates/{sneaker,heel}/ directories.
"""
import functools
import http.server
import threading
import subprocess
import os
import time
import sys

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SERVE_DIR = r"D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates"
PORT = 8771

handler_class = functools.partial(
    http.server.SimpleHTTPRequestHandler,
    directory=SERVE_DIR
)

def screenshot(url_path, out_png, budget=9000, extra_args=None):
    """Capture a screenshot of http://127.0.0.1:{PORT}/{url_path} to out_png."""
    full_url = f"http://127.0.0.1:{PORT}/{url_path}"
    out_path = os.path.join(SERVE_DIR, out_png)
    cmd = [
        EDGE,
        "--headless",
        "--disable-gpu-sandbox",
        "--enable-webgl",
        "--use-gl=angle",
        "--use-angle=swiftshader",
        "--enable-unsafe-swiftshader",
        "--no-sandbox",
        f"--virtual-time-budget={budget}",
        "--window-size=1280,800",
        f"--screenshot={out_path}",
        full_url
    ]
    if extra_args:
        cmd.extend(extra_args)
    print(f"\n[SHOT] {url_path} → {out_png}")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    size = os.path.getsize(out_path) if os.path.exists(out_path) else 0
    if size < 5000:
        print(f"  ⚠ WARNING: output is only {size} bytes (may be blank)")
    else:
        print(f"  ✅ Saved {size:,} bytes → {out_png}")
    return size

# Models to capture: (page_url_query_param, out_filename)
MODELS = [
    # Default view (no customization)
    ("verify_components.html?model=sneaker/natali_pp_model.glb&auto=0", "sneaker/natali_default2.png"),
    ("verify_components.html?model=sneaker/ctar0403_shoe.glb&auto=0",   "sneaker/ctar0403_default.png"),
    ("verify_components.html?model=heel/clover_heel.glb&auto=0",         "heel/clover_default.png"),
    ("verify_components.html?model=heel/polypizza_platform_heel.glb&auto=0", "heel/polypizza_default.png"),
]

def main():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler_class)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    print(f"[SERVER] Running on http://127.0.0.1:{PORT}/")
    time.sleep(1)

    results = {}
    for page, png in MODELS:
        try:
            sz = screenshot(page, png)
            results[png] = sz
        except Exception as e:
            print(f"  ❌ Error: {e}")
            results[png] = -1

    httpd.shutdown()
    print("\n[DONE] Screenshot results:")
    for k, v in results.items():
        status = "✅" if v > 5000 else "⚠ BLANK/SMALL"
        print(f"  {status} {k}: {v:,} bytes")

if __name__ == "__main__":
    main()
