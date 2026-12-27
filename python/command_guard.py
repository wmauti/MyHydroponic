"""
command_guard.py — Chi può comandare l'impianto dalla web UI.

I comandi (pompe, dosi, configurazione) non hanno password. Senza questo controllo
bastava una pagina qualsiasi aperta nel browser di casa per accendere le pompe: i
comandi sono in parte GET, quindi un'immagine con l'indirizzo giusto, e il brick
risponde a tutti i siti (CORS "*").

Regola: un comando passa solo con l'intestazione X-Idro (la mette app.js) e, se il
browser dichiara l'Origin, solo se è questa pagina. Un altro sito non può mandare
quell'intestazione senza un preflight OPTIONS, che qui viene rifiutato qualunque sia
la configurazione CORS del brick.

NON protegge da chi è già nella rete e vuole comandare l'impianto: per quello serve
una password o un proxy davanti (vedi README).

A mano:  curl -H 'X-Idro: 1' http://<board>:7000/api/command/start_irrigation
"""
import json
from urllib.parse import urlsplit

HEADER = "x-idro"

# GET che agiscono. Tutto ciò che non è GET sotto /api/ è già un comando.
_GET_ACTIONS = ("/api/command/", "/api/manual_dose/", "/api/config/update",
                "/api/pid/reset", "/api/liquids/tank")
# Sempre aperti: lo STOP non si rifiuta mai (nemmeno a una pagina rimasta aperta con il
# vecchio app.js) e gli altri due si aprono a mano dal telefono quando l'impianto è fermo.
_OPEN = ("/api/command/stop_all", "/api/error_reset", "/api/set_time/")

REFUSED = {"status": "error", "message": "Comando rifiutato: ricarica la pagina e riprova"}


def allowed(method, path, headers):
    """headers: .get() con nomi minuscoli o senza distinzione di maiuscole."""
    if path.startswith(_OPEN):
        return True
    if not (path.startswith("/api/") if method not in ("GET", "HEAD")
            else path.startswith(_GET_ACTIONS)):
        return True
    origin = headers.get("origin")
    return bool(headers.get(HEADER)) and (not origin or urlsplit(origin).netloc == headers.get("host"))


class CommandGuardMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not allowed(
                scope["method"], scope["path"],
                {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}):
            await send({"type": "http.response.start", "status": 403,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": json.dumps(REFUSED).encode()})
            return
        await self.app(scope, receive, send)


def install(ui):
    """Va chiamata per ultima: il middleware aggiunto dopo sta più fuori, davanti al CORS
    del brick. In SIM (Flask) la stessa regola la applica sim/webui.py."""
    app = getattr(ui, "app", None)
    if app is None or not hasattr(app, "add_middleware"):
        return False
    app.add_middleware(CommandGuardMiddleware)
    return True


def _demo():
    """Self-check: `python3 command_guard.py`."""
    ok = {HEADER: "1", "host": "idroino:7000"}
    cmd = "/api/command/start_irrigation"
    assert allowed("GET", cmd, ok) and not allowed("GET", cmd, {"host": "idroino:7000"})
    assert allowed("GET", cmd, {**ok, "origin": "http://idroino:7000"})
    assert not allowed("GET", cmd, {**ok, "origin": "http://altro.example"})
    assert not allowed("GET", cmd, {**ok, "origin": "null"})
    assert not allowed("OPTIONS", cmd, {"host": "idroino:7000", "origin": "http://altro.example"})
    assert not allowed("POST", "/api/pump_test/ph_down/60", {}) and allowed("POST", "/socket.io/", {})
    assert not allowed("GET", "/api/config/update", {}) and not allowed("GET", "/api/liquids/tank", {})
    for path in ("/api/command/stop_all", "/api/error_reset", "/api/set_time/2026/1/1/0/0",
                 "/api/system_status", "/api/liquids", "/api/pid/status", "/", "/app.js"):
        assert allowed("GET", path, {}), path
    print("command_guard self-check OK")


if __name__ == "__main__":
    _demo()
