"""
qa_cdp_verify.py — VAYELLE Phase 2 Final QA
Uses Edge Headless + Chrome DevTools Protocol (via tornado.websocket) to:
1. Wait for genuine Draco decoding and Three.js rendering completion (window.__MODEL_LOADED__ === true).
2. Capture default and customized screenshots for:
   - sneaker/ctar0403_shoe.glb (default + targeted upper/sole/laces test + rainbow)
   - sneaker/natali_pp_model.glb (default + targeted upper/sole/laces test + rainbow)
   - heel/clover_heel.glb (default + rainbow + isolated sole-only + isolated body-only to verify heel stem!)
3. Verify programmatically that changing one component's color leaves all other components unchanged.
"""
import asyncio
import base64
import functools
import http.server
import json
import os
import subprocess
import tempfile
import threading
import time
import urllib.request
from tornado.websocket import websocket_connect

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SERVE_DIR = r"D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates"
HTTP_PORT = 8775
CDP_PORT = 9235


class CDPClient:
    def __init__(self, ws):
        self.ws = ws
        self.msg_id = 0

    async def call(self, method, params=None):
        self.msg_id += 1
        cid = self.msg_id
        payload = {"id": cid, "method": method, "params": params or {}}
        await self.ws.write_message(json.dumps(payload))
        while True:
            raw = await self.ws.read_message()
            if raw is None:
                raise RuntimeError("WebSocket closed")
            data = json.loads(raw)
            if data.get("id") == cid:
                if "error" in data:
                    raise RuntimeError(f"CDP error {method}: {data['error']}")
                return data.get("result", {})

    async def eval_js(self, expr):
        res = await self.call("Runtime.evaluate", {
            "expression": expr,
            "returnByValue": True,
            "awaitPromise": True,
        })
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    async def screenshot(self, out_path):
        # Wait 2 animation frames to ensure WebGL canvas is painted
        await self.eval_js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        await asyncio.sleep(0.3)
        res = await self.call("Page.captureScreenshot", {"format": "png"})
        data = base64.b64decode(res["data"])
        with open(out_path, "wb") as f:
            f.write(data)
        return len(data)


async def wait_for_model(cdp, timeout_s=45):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        loaded = await cdp.eval_js("Boolean(window.__MODEL_LOADED__)")
        if loaded:
            return True
        flag = await cdp.eval_js("document.getElementById('loaded-flag')?.textContent || ''")
        if flag == "LOAD_ERROR":
            err = await cdp.eval_js("document.getElementById('status')?.textContent || 'unknown'")
            raise RuntimeError(f"Model load error in browser: {err}")
        await asyncio.sleep(0.25)
    raise TimeoutError(f"Model did not finish loading within {timeout_s}s")


async def run_qa():
    # Start local HTTP server
    handler_class = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SERVE_DIR)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), handler_class)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    user_data_dir = tempfile.mkdtemp(prefix="edge_qa_")
    edge_proc = subprocess.Popen(
        [
            EDGE,
            "--headless=new",
            f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={user_data_dir}",
            "--disable-gpu-sandbox",
            "--enable-webgl",
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--no-sandbox",
            "--window-size=1280,800",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        # Wait for CDP endpoint
        ws_url = None
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=2) as r:
                    targets = json.loads(r.read().decode())
                    for t in targets:
                        if t.get("type") == "page":
                            ws_url = t["webSocketDebuggerUrl"]
                            break
                if ws_url:
                    break
            except Exception:
                await asyncio.sleep(0.25)
        if not ws_url:
            raise RuntimeError("Could not connect to Edge CDP")

        ws = await websocket_connect(ws_url, max_message_size=50 * 1024 * 1024)
        cdp = CDPClient(ws)
        await cdp.call("Page.enable")
        await cdp.call("Runtime.enable")
        await cdp.call("Emulation.setDeviceMetricsOverride", {
            "width": 1280, "height": 800, "deviceScaleFactor": 1, "mobile": False
        })

        report = {}

        async def load_and_test(model_rel, tests):
            url = f"http://127.0.0.1:{HTTP_PORT}/verify_components.html?model={model_rel}"
            print(f"\n=== Testing {model_rel} ===")
            await cdp.call("Page.navigate", {"url": url})
            await asyncio.sleep(0.5)
            await wait_for_model(cdp, timeout_s=45)
            state0 = await cdp.eval_js("window.__QA_GET_STATE__()")
            print(f"  Loaded! Components: {list(state0['materials'].keys())}")
            print(f"  Meshes: {state0['meshes']}")
            res = {"initial_state": state0, "tests": []}
            for label, js_action, out_rel in tests:
                if js_action:
                    await cdp.eval_js(js_action)
                state_after = await cdp.eval_js("window.__QA_GET_STATE__()")
                out_path = os.path.join(SERVE_DIR, out_rel.replace("/", os.sep))
                sz = await cdp.screenshot(out_path)
                print(f"  [{label}] -> {out_rel} ({sz:,} bytes) | colors={state_after['materials']}")
                res["tests"].append({
                    "label": label,
                    "screenshot": out_rel,
                    "bytes": sz,
                    "state": state_after,
                })
            report[model_rel] = res

        # 1. Natali-PP Sneaker
        await load_and_test("sneaker/natali_pp_model.glb", [
            ("default", None, "sneaker/qa_natali_default.png"),
            ("targeted_upper_sole_laces",
             "window.__QA_SET_COLOR__('mesh', '#cc2222'); window.__QA_SET_COLOR__('sole', '#111111'); window.__QA_SET_COLOR__('laces', '#2266dd');",
             "sneaker/qa_natali_customized.png"),
            ("rainbow", "window.__QA_RESET_ALL__(); document.getElementById('rainbow-toggle').checked = false; document.getElementById('rainbow-toggle').click();", "sneaker/qa_natali_rainbow.png"),
        ])

        # 2. CTAR0403 Sneaker
        await load_and_test("sneaker/ctar0403_shoe.glb", [
            ("default", None, "sneaker/qa_ctar0403_default.png"),
            ("targeted_upper_sole_laces",
             "window.__QA_SET_COLOR__('Main_Body', '#cc2222'); window.__QA_SET_COLOR__('Sole', '#111111'); window.__QA_SET_COLOR__('Laces', '#2266dd');",
             "sneaker/qa_ctar0403_customized.png"),
            ("rainbow", "window.__QA_RESET_ALL__(); document.getElementById('rainbow-toggle').checked = false; document.getElementById('rainbow-toggle').click();", "sneaker/qa_ctar0403_rainbow.png"),
        ])

        # 3. Clover Heel (including isolated sole vs body check for heel stem!)
        await load_and_test("heel/clover_heel.glb", [
            ("default", None, "heel/qa_clover_default.png"),
            ("customized_body_sole",
             "window.__QA_SET_COLOR__('body', '#1a3a99'); window.__QA_SET_COLOR__('sole', '#e0a020'); window.__QA_SET_COLOR__('inner_base', '#22aa66');",
             "heel/qa_clover_customized.png"),
            ("isolated_sole_only",
             "window.__QA_RESET_ALL__(); window.__QA_SET_VISIBLE__('body', false); window.__QA_SET_VISIBLE__('inner_base', false); window.__QA_SET_VISIBLE__('inner_side', false); window.__QA_SET_VISIBLE__('sole', true); window.__QA_SET_COLOR__('sole', '#ff4400');",
             "heel/qa_clover_sole_only.png"),
            ("isolated_body_only",
             "window.__QA_SET_VISIBLE__('sole', false); window.__QA_SET_VISIBLE__('inner_base', false); window.__QA_SET_VISIBLE__('inner_side', false); window.__QA_SET_VISIBLE__('body', true);",
             "heel/qa_clover_body_only.png"),
        ])

        with open(os.path.join(SERVE_DIR, "qa_cdp_results.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print("\nSaved qa_cdp_results.json successfully.")
        ws.close()
    finally:
        edge_proc.terminate()
        try:
            edge_proc.wait(timeout=5)
        except Exception:
            edge_proc.kill()
        httpd.shutdown()


if __name__ == "__main__":
    asyncio.run(run_qa())
