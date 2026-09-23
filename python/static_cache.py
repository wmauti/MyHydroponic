"""
static_cache.py — Compressione e cache HTTP per la web UI.

Il brick web_ui serve gli asset con `Cache-Control: no-store` (classe
NonCachedStaticFiles del brick) e senza compressione: ogni apertura della
pagina riscaricava ~435 KB (app.js, style.css, Chart.js, socket.io, font).
In LAN non si nota, via Tailscale sull'hotspot del telefono sì.

Il brick espone la sua FastAPI come `ui.app`: qui ci si aggiunge un
middleware ASGI, senza toccare il brick.
  - gzip su tutto tranne /socket.io (engine.io gestisce il suo trasporto);
  - cache per gli asset statici:
      libs/ e font  → immutabili per un anno (i nomi delle librerie portano
                      la versione, es. chart-4.5.1.umd.min.js)
      img/          → un giorno
      il resto      → no-cache: il browser rivalida con l'ETag e riceve un
                      304 senza corpo finché il file non cambia (dopo un
                      deploy riscarica subito app.js/style.css).
  - le API restano come le fa il brick.

In SIM (MockWebUI su Flask, niente `app` FastAPI) install() non fa nulla, e
starlette non viene nemmeno importato (non è tra le dipendenze SIM).
"""
_API_PREFIXES = ("/api/", "/get_samples/")
_FONT_EXT = (".woff2", ".woff", ".ttf")


def cache_policy(path: str):
    """Cache-Control per un path statico, None per le API (non si toccano)."""
    if path.startswith(_API_PREFIXES):
        return None
    if path.startswith("/libs/") or path.endswith(_FONT_EXT):
        return "public, max-age=31536000, immutable"
    if path.startswith("/img/"):
        return "public, max-age=86400"
    return "no-cache"


class StaticCacheMiddleware:
    def __init__(self, app):
        from starlette.middleware.gzip import GZipMiddleware
        self.app = app
        # compresslevel 6: quasi lo stesso guadagno del 9 di default, meno CPU sulla board
        self.gzip = GZipMiddleware(app, minimum_size=1024, compresslevel=6)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or path.startswith("/socket.io"):
            return await self.app(scope, receive, send)
        policy = cache_policy(path)
        if policy is None:
            return await self.gzip(scope, receive, send)

        async def send_with_cache(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", [])
                           if k.lower() != b"cache-control"]
                headers.append((b"cache-control", policy.encode()))
                message = {**message, "headers": headers}
            await send(message)

        await self.gzip(scope, receive, send_with_cache)


def install(ui) -> bool:
    """Aggancia il middleware alla FastAPI del brick. Va chiamata prima che il
    server parta (Starlette rifiuta middleware aggiunti dopo l'avvio)."""
    app = getattr(ui, "app", None)
    if app is None or not hasattr(app, "add_middleware"):
        return False
    app.add_middleware(StaticCacheMiddleware)
    return True


def _demo():
    """Self-check: `python3 static_cache.py` (serve starlette + httpx, come nel
    container). Riproduce il montaggio del brick: StaticFiles con no-store."""
    import os
    import tempfile
    from starlette.applications import Starlette
    from starlette.routing import Mount, Route
    from starlette.responses import JSONResponse
    from starlette.staticfiles import StaticFiles
    from starlette.testclient import TestClient

    class NonCachedStaticFiles(StaticFiles):   # copia del brick (web_ui/cache.py)
        async def get_response(self, path, scope):
            r = await super().get_response(path, scope)
            r.headers["Cache-Control"] = "no-store"
            return r

    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "libs"))
    for rel in ("app.js", "libs/chart-4.5.1.umd.min.js"):
        with open(os.path.join(d, rel), "w") as f:
            f.write("console.log('x');\n" * 500)
    app = Starlette(routes=[
        Route("/api/x", lambda r: JSONResponse({"v": "y" * 2000})),
        Mount("/", NonCachedStaticFiles(directory=d, html=True)),
    ])
    app.add_middleware(StaticCacheMiddleware)
    c = TestClient(app)

    r = c.get("/app.js", headers={"Accept-Encoding": "gzip"})
    assert r.headers["cache-control"] == "no-cache", r.headers
    assert r.headers["content-encoding"] == "gzip"
    r304 = c.get("/app.js", headers={"If-None-Match": r.headers["etag"]})
    assert r304.status_code == 304, r304.status_code          # rivalidazione senza corpo
    r = c.get("/libs/chart-4.5.1.umd.min.js")
    assert "immutable" in r.headers["cache-control"]
    r = c.get("/api/x", headers={"Accept-Encoding": "gzip"})
    assert "cache-control" not in r.headers and r.headers["content-encoding"] == "gzip"
    print("static_cache self-check OK")


if __name__ == "__main__":
    _demo()
