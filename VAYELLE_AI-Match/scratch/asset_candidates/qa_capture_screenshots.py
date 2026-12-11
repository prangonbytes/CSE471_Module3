"""
qa_capture_screenshots.py — VAYELLE Phase 2 QA
Captures default and rainbow-colored screenshots for each candidate.
Uses 15-20 second virtual-time-budget for Draco models.
"""
import functools, http.server, threading, subprocess, os, time, sys

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SERVE_DIR = r"D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates"
PORT = 8773

handler_class = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SERVE_DIR)

def screenshot(url_path, out_rel, budget_ms=12000):
    out_path = os.path.join(SERVE_DIR, out_rel.replace('/', os.sep))
    full_url = f"http://127.0.0.1:{PORT}/{url_path}"
    cmd = [
        EDGE,
        "--headless", "--disable-gpu-sandbox",
        "--enable-webgl", "--use-gl=angle",
        "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--no-sandbox",
        f"--virtual-time-budget={budget_ms}",
        "--window-size=1280,800",
        f"--screenshot={out_path}",
        full_url
    ]
    print(f"\n  → Capturing: {url_path}")
    print(f"     Budget: {budget_ms}ms | Out: {out_rel}")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if os.path.exists(out_path):
        sz = os.path.getsize(out_path)
        ok = "✅" if sz > 10000 else ("⚠ SMALL" if sz > 1000 else "❌ BLANK")
        print(f"     {ok} {sz:,} bytes")
        return sz
    else:
        print(f"     ❌ File not created")
        return 0

CAPTURES = [
    # (url_path, output_rel, budget_ms, label)
    # natali_pp — 248 KB Draco — 15s should be enough
    ("verify_components.html?model=sneaker/natali_pp_model.glb&rainbow=0",
     "sneaker/qa_natali_default.png", 15000, "Natali-PP default"),
    ("verify_components.html?model=sneaker/natali_pp_model.glb&rainbow=1",
     "sneaker/qa_natali_rainbow.png", 15000, "Natali-PP rainbow"),

    # ctar0403 — 13.5 MB Draco — needs 25s+
    ("verify_components.html?model=sneaker/ctar0403_shoe.glb&rainbow=0",
     "sneaker/qa_ctar0403_default.png", 25000, "CTAR0403 default"),
    ("verify_components.html?model=sneaker/ctar0403_shoe.glb&rainbow=1",
     "sneaker/qa_ctar0403_rainbow.png", 25000, "CTAR0403 rainbow"),

    # clover heel — 256 KB Draco — 15s
    ("verify_components.html?model=heel/clover_heel.glb&rainbow=0",
     "heel/qa_clover_default.png", 15000, "Clover heel default"),
    ("verify_components.html?model=heel/clover_heel.glb&rainbow=1",
     "heel/qa_clover_rainbow.png", 15000, "Clover heel rainbow"),

    # polypizza — 300 KB no Draco — 10s
    ("verify_components.html?model=heel/polypizza_platform_heel.glb&rainbow=0",
     "heel/qa_polypizza_default.png", 10000, "PolyPizza default"),
    ("verify_components.html?model=heel/polypizza_platform_heel.glb&rainbow=1",
     "heel/qa_polypizza_rainbow.png", 10000, "PolyPizza rainbow"),
]

def main():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler_class)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    print(f"[SERVER] http://127.0.0.1:{PORT}/")
    time.sleep(1)

    results = {}
    for url_path, out_rel, budget, label in CAPTURES:
        print(f"\n[{label}]")
        try:
            sz = screenshot(url_path, out_rel, budget)
            results[out_rel] = sz
        except Exception as e:
            print(f"     ❌ EXCEPTION: {e}")
            results[out_rel] = -1

    httpd.shutdown()

    print(f"\n{'='*60}")
    print("SCREENSHOT SUMMARY")
    print(f"{'='*60}")
    all_ok = True
    for out_rel, sz in results.items():
        if sz > 10000:
            status = "✅ OK"
        elif sz > 1000:
            status = "⚠ SMALL"
            all_ok = False
        elif sz == 0:
            status = "❌ MISSING"
            all_ok = False
        else:
            status = "❌ BLANK"
            all_ok = False
        print(f"  {status}: {out_rel} ({sz:,} bytes)")
    print(f"\nAll screenshots OK: {all_ok}")

if __name__ == "__main__":
    main()
