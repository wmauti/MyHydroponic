"""
sim/app.py — MockApp
Sostituto di arduino.app_utils.App per SIM_MODE.

App.run(func) deve:
  1. Avviare func (main_loop) in un thread daemon separato
  2. Bloccare il thread principale con il server Flask/SocketIO

Questo rispecchia il comportamento di App Lab, dove App.run() avvia la
logica applicativa e gestisce il server HTTP in parallelo.
"""
import threading


class MockApp:
    @staticmethod
    def run(main_func):
        """
        Avvia main_func in background, poi blocca sul server Flask.
        Chiamato come ultima istruzione di main.py:  App.run(app_main)
        """
        # Thread FSM (daemon: si chiude quando il processo principale termina)
        t = threading.Thread(target=main_func, daemon=True, name="fsm-loop")
        t.start()
        print("[SIM][APP] FSM loop avviato in background.")

        # Avvia il server Flask (bloccante — tiene in vita il processo)
        from sim import webui as _webui_mod  # import lazy per evitare circolarità
        inst = _webui_mod._webui_instance
        if inst is not None:
            inst._run_server()
        else:
            # Nessuna WebUI disponibile (Flask non installato?): aspetta FSM
            print("[SIM][APP] Nessuna istanza WebUI — attendo FSM thread...")
            t.join()
