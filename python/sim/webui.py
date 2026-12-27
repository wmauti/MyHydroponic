"""
sim/webui.py — MockWebUI
Sostituto Flask + Flask-SocketIO di arduino.app_bricks.web_ui.WebUI.

Funzionalità riprodotte:
  - expose_api(method, path, handler) → route Flask con path params + query string
  - send_message(event, data)         → Socket.IO emit a tutti i client connessi
  - Serve i file statici dalla cartella assets/ del progetto

Richiede: pip install flask flask-socketio
"""
import inspect
import os
import re

import command_guard

try:
    from flask import Flask, jsonify, request as flask_request, send_from_directory
    from flask_socketio import SocketIO
    _HAVE_FLASK = True
except ImportError:
    _HAVE_FLASK = False
    print(
        "\n[SIM][WEBUI] ERRORE: Flask o flask-socketio non trovati.\n"
        "  Installa con:\n"
        "    pip install flask flask-socketio --break-system-packages\n"
        "  oppure usa requirements_sim.txt:\n"
        "    pip install -r requirements_sim.txt --break-system-packages\n"
    )

# assets/ è due livelli sopra python/sim/  →  <root>/assets/
_ASSETS_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "assets")
)

# Riferimento all'istanza singleton (letto da sim/app.py)
_webui_instance = None


class MockWebUI:
    """
    Sostituto di arduino.app_bricks.web_ui.WebUI.

    Uso in main.py (SIM_MODE):
        ui = MockWebUI()
        ui.expose_api("GET", "/api/foo/{bar}", handler)
        ui.send_message("event_name", {"key": "value"})
    """

    def __init__(self, cors_origins="*"):
        global _webui_instance
        _webui_instance = self

        self._sio = None
        self._app = None
        self._ep_count = 0  # contatore per nomi endpoint unici

        if not _HAVE_FLASK:
            return

        self._app = Flask(__name__, static_folder=None)
        self._app.config["SECRET_KEY"] = "sim_hydroponics"
        self._sio = SocketIO(
            self._app,
            async_mode="threading",
        )

        # Stessa regola del middleware vero: altrimenti in SIM non si prova mai.
        @self._app.before_request
        def _guard():
            if not command_guard.allowed(flask_request.method, flask_request.path,
                                         flask_request.headers):
                return jsonify(command_guard.REFUSED), 403

        # ── File statici: assets/index.html + tutto il resto ─────────────
        @self._app.route("/")
        def _index():
            return send_from_directory(_ASSETS_DIR, "index.html")

        # Catch-all per JS, CSS, font, immagini.
        # Flask abbina prima le route più specifiche (API), quindi questa
        # viene raggiunta solo per risorse statiche reali.
        @self._app.route("/<path:filename>")
        def _static(filename):
            return send_from_directory(_ASSETS_DIR, filename)

    # ─────────────────────────────────────────────────────────────────────
    # expose_api
    # ─────────────────────────────────────────────────────────────────────
    def expose_api(self, method: str, path: str, handler):
        """
        Registra un endpoint Flask equivalente a quello App Lab.

        Conversioni automatiche:
          {param}  →  <param>   (path params Flask)
          handler(pump, duration="")  →  path + query string mergiati
                """
        if not _HAVE_FLASK:
            return

        flask_path = re.sub(r"\{(\w+)\}", r"<\1>", path)
        self._ep_count += 1
        ep_name = re.sub(r"[^a-zA-Z0-9_]", "_", f"{method}_{path}") + f"_{self._ep_count}"

        sig = inspect.signature(handler)
        valid_params = set(sig.parameters.keys())

        def _view(**path_kwargs):
            # 1) path params
            kwargs = dict(path_kwargs)
            # 2) query string params (non sovrascrivono path params)
            for k, v in flask_request.args.items():
                if k not in kwargs:
                    kwargs[k] = v
            # 3) filtra solo i param dichiarati nella firma
            filtered = {k: v for k, v in kwargs.items() if k in valid_params}
            try:
                result = handler(**filtered)
            except Exception as exc:
                return jsonify({"error": str(exc)}), 500

            if isinstance(result, str):
                return result, 200, {"Content-Type": "text/plain; charset=utf-8"}
            if isinstance(result, (list, dict)):
                return jsonify(result)
            return jsonify(result)

        _view.__name__ = ep_name
        self._app.add_url_rule(flask_path, ep_name, _view, methods=[method])

    # ─────────────────────────────────────────────────────────────────────
    # send_message
    # ─────────────────────────────────────────────────────────────────────
    def send_message(self, event: str, data):
        """Invia un evento Socket.IO a tutti i client connessi."""
        if self._sio is None:
            return
        try:
            self._sio.emit(event, data)
        except Exception:
            pass  # client disconnesso o errore transiente: ignora

    # ─────────────────────────────────────────────────────────────────────
    # Avvio server (chiamato da MockApp.run)
    # ─────────────────────────────────────────────────────────────────────
    def _run_server(self, host: str = "0.0.0.0", port: int = int(os.getenv("SIM_PORT", 5001))):
        if self._sio is None:
            print("[SIM][WEBUI] Flask non disponibile, il server non parte.")
            return
        print(f"\n[SIM][WEBUI] Server avviato → http://localhost:{port}")
        print(f"[SIM][WEBUI] Assets serviti da: {_ASSETS_DIR}\n")
        self._sio.run(
            self._app,
            host=host,
            port=port,
            debug=False,
            use_reloader=False,
            log_output=False,
            allow_unsafe_werkzeug=True,
        )
