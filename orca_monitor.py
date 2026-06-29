import http.server
import socketserver
import os
import json
import webbrowser
import threading
import time
import subprocess
import sys
from pathlib import Path

# Server Settings
PORT = 7126
DASHBOARD_DIR = Path(__file__).resolve().parent / "dashboard"

def get_orca_printers():
    """
    Parses OrcaSlicer configurations to extract all printer IPs and identify the active one.
    """
    appdata = os.getenv("APPDATA")
    if not appdata:
        return {"active_printer": None, "printers": []}
        
    orca_dir = Path(appdata) / "OrcaSlicer"
    conf_path = orca_dir / "OrcaSlicer.conf"
    machine_dir = orca_dir / "user" / "default" / "machine"
    
    active_machine = None
    printers = []
    
    # 1. Try to read active machine name from OrcaSlicer.conf
    if conf_path.exists():
        try:
            with open(conf_path, "r", encoding="utf-8") as f:
                # Strip out hash comments (OrcaSlicer appends an MD5 checksum line at the end)
                json_lines = [line for line in f if not line.strip().startswith("#")]
                data = json.loads("".join(json_lines))
                active_machine = data.get("presets", {}).get("machine")
        except Exception as e:
            print(f"[ERROR] Leyendo OrcaSlicer.conf: {e}")
            
    # 2. Extract configuration from each machine's .json profile
    if machine_dir.exists():
        for file in machine_dir.glob("*.json"):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    m_data = json.load(f)
                    print_host = m_data.get("print_host")
                    if print_host:
                        # Clean host prefix/suffix
                        clean_host = print_host.replace("http://", "").replace("https://", "").strip("/")
                        printers.append({
                            "name": file.stem,
                            "print_host": clean_host
                        })
            except Exception as e:
                print(f"[ERROR] Leyendo perfil de máquina {file.name}: {e}")
                
    # 3. Match the active machine profile
    active_printer = None
    if active_machine:
        for p in printers:
            if p["name"] == active_machine:
                active_printer = p
                break
                
    # Fallback to first configured printer if active matches nothing
    if not active_printer and printers:
        active_printer = printers[0]
        
    return {
        "active_printer": active_printer,
        "printers": printers
    }

class DashboardHTTPHandler(http.server.SimpleHTTPRequestHandler):
    """
    HTTP request handler serving static dashboard files and a custom API endpoint.
    """
    def translate_path(self, path):
        # Clean paths to support queries and anchors
        clean_path = path.split('?')[0].split('#')[0]
        relative_path = clean_path.lstrip('/')
        if not relative_path:
            relative_path = "index.html"
        return str(DASHBOARD_DIR / relative_path)
        
    def do_GET(self):
        if self.path == "/api/printer":
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                data = get_orca_printers()
                self.wfile.write(json.dumps(data).encode("utf-8"))
            except Exception as e:
                self.send_error(500, f"Error interno: {e}")
        else:
            super().do_GET()

def is_orca_running():
    """
    Checks if OrcaSlicer is currently running on the system.
    """
    try:
        if sys.platform == "win32":
            # Search active processes using tasklist
            output = subprocess.check_output(
                'tasklist /FI "IMAGENAME eq OrcaSlicer.exe" /FI "IMAGENAME eq orca-slicer.exe"',
                shell=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            )
            return "orcaslicer.exe" in output.lower() or "orca-slicer.exe" in output.lower()
        else:
            output = subprocess.check_output("ps aux", shell=True, text=True)
            return "orcaslicer" in output.lower() or "orca-slicer" in output.lower()
    except Exception:
        return False

def run_server():
    """
    Runs the HTTP server.
    """
    handler = DashboardHTTPHandler
    # Allow port reuse to prevent address-in-use errors
    socketserver.TCPServer.allow_reuse_address = True
    try:
        with socketserver.TCPServer(("", PORT), handler) as httpd:
            print(f"[SERVIDOR] Corriendo en http://localhost:{PORT}")
            httpd.serve_forever()
    except Exception as e:
        print(f"[SERVIDOR ERR] No se pudo iniciar el servidor en el puerto {PORT}: {e}")

def monitor_loop():
    """
    Polls active processes to check when OrcaSlicer is opened and triggers the dashboard.
    """
    was_running = False
    print("[MONITOR] Buscando ejecución de OrcaSlicer...")
    
    # Optional first-run startup check
    if is_orca_running():
        print("[MONITOR] OrcaSlicer ya está abierto al iniciar. Abriendo panel...")
        try:
            webbrowser.open(f"http://localhost:{PORT}")
        except Exception:
            pass
        was_running = True
        
    while True:
        try:
            running = is_orca_running()
            if running and not was_running:
                print("[MONITOR] ¡Se abrió OrcaSlicer! Abriendo panel...")
                webbrowser.open(f"http://localhost:{PORT}")
                was_running = True
            elif not running and was_running:
                print("[MONITOR] OrcaSlicer se ha cerrado.")
                was_running = False
        except Exception as e:
            print(f"[MONITOR ERR] Error en el ciclo: {e}")
        time.sleep(3)

if __name__ == "__main__":
    # 1. Start HTTP Server in background thread
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    
    # Wait briefly for server to bind
    time.sleep(1)
    
    # 2. Start active process monitoring on main thread
    try:
        monitor_loop()
    except KeyboardInterrupt:
        print("\nSaliendo del monitor. ¡Adiós!")
        sys.exit(0)
