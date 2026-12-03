"""Web UI server: waterfall, detections, click-to-listen audio.

Open http://<thor-ip>:8073 from any browser on the network (phone included).
"""
import asyncio
import json
import pathlib
import numpy as np
from aiohttp import web, WSMsgType

from .backend import describe
from .demod import MODES

WEB = pathlib.Path(__file__).parent / "web"
ROW_BINS = 1024  # bins sent to the browser per waterfall row


def make_app(engine):
    app = web.Application()
    clients = set()

    async def index(_):
        return web.FileResponse(WEB / "index.html")

    async def ws(request):
        sock = web.WebSocketResponse(max_msg_size=0)
        await sock.prepare(request)
        clients.add(sock)
        await sock.send_str(json.dumps({"t": "info", "backend": describe(),
                                        "fs": engine.fs, "center": engine.src.center_freq,
                                        "bands": [[n, lo, hi] for n, lo, hi in engine.bands],
                                        "modes": ["AUTO"] + list(MODES)}))
        try:
            async for msg in sock:
                if msg.type != WSMsgType.TEXT:
                    continue
                m = json.loads(msg.data)
                if m.get("t") == "tune":
                    engine.tune(float(m["freq"]))
                    engine.set_demod(None)
                elif m.get("t") == "listen":
                    engine.set_demod(float(m["freq"]), m.get("mode", "AUTO"))
                elif m.get("t") == "stop":
                    engine.set_demod(None)
        finally:
            clients.discard(sock)
        return sock

    async def api_report(_):
        loop = asyncio.get_running_loop()
        rep = await loop.run_in_executor(None, engine.analyst.report)  # LLM call may take a while
        return web.json_response(rep)

    async def api_emitters(_):
        return web.json_response(engine.analyst.snapshot())

    async def pump(app_):
        last_meta = 0
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(1 / 20)
            row = engine.latest_row
            if row is None or not clients:
                engine.take_audio()
                continue
            n = len(row)
            r = row.reshape(ROW_BINS, n // ROW_BINS).max(axis=1) if n > ROW_BINS else row
            q = np.clip((r - engine.floor + 10) * 4, 0, 255).astype(np.uint8)  # ~64 dB range
            audio = engine.take_audio()
            now = loop.time()
            meta = None
            if now - last_meta > 0.5:
                last_meta = now
                meta = json.dumps({"t": "meta", "center": engine.src.center_freq,
                                   "floor": engine.floor, "dets": engine.detections,
                                   "demod": engine.demod_cfg, "stats": engine.stats})
            for c in list(clients):
                try:
                    await c.send_bytes(b"W" + q.tobytes())
                    if audio is not None:
                        await c.send_bytes(b"A" + audio.tobytes())
                    if meta:
                        await c.send_str(meta)
                except Exception:
                    clients.discard(c)

    async def on_start(app_):
        app_["pump"] = asyncio.create_task(pump(app_))

    app.on_startup.append(on_start)
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws)
    app.router.add_get("/api/report", api_report)
    app.router.add_get("/api/emitters", api_emitters)
    return app


def serve(engine, host="0.0.0.0", port=8073):
    engine.start()
    web.run_app(make_app(engine), host=host, port=port, print=lambda *_: print(
        f"[albatross] {describe()}  ->  http://{host}:{port}"))
