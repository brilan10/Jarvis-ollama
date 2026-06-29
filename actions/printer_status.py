import os
import json
import socket
import webbrowser
import urllib.request
import time
import subprocess
import sys
from pathlib import Path

PORT = 7126

def is_port_open(port):
    """Checks if the local server port is active."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(('127.0.0.1', port)) == 0

def get_active_printer_host():
    """Reads OrcaSlicer configuration to get the active printer IP/host."""
    appdata = os.getenv("APPDATA")
    if not appdata:
        return None
        
    orca_dir = Path(appdata) / "OrcaSlicer"
    conf_path = orca_dir / "OrcaSlicer.conf"
    machine_dir = orca_dir / "user" / "default" / "machine"
    
    active_machine = None
    
    if conf_path.exists():
        try:
            with open(conf_path, "r", encoding="utf-8") as f:
                # Strip out hash comments to make it valid JSON
                json_lines = [line for line in f if not line.strip().startswith("#")]
                data = json.loads("".join(json_lines))
                active_machine = data.get("presets", {}).get("machine")
        except Exception:
            pass
            
    if active_machine and machine_dir.exists():
        machine_file = machine_dir / f"{active_machine}.json"
        if machine_file.exists():
            try:
                with open(machine_file, "r", encoding="utf-8") as f:
                    m_data = json.load(f)
                    print_host = m_data.get("print_host")
                    if print_host:
                        return print_host.replace("http://", "").replace("https://", "").strip("/")
            except Exception:
                pass
                
    # Fallback to scan machine folder for any host if the active one failed
    if machine_dir.exists():
        for file in machine_dir.glob("*.json"):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    m_data = json.load(f)
                    print_host = m_data.get("print_host")
                    if print_host:
                        return print_host.replace("http://", "").replace("https://", "").strip("/")
            except Exception:
                pass
                
    return None

def ensure_server_running():
    """Starts the orca_monitor daemon if the port is not open."""
    if not is_port_open(PORT):
        base_dir = Path(__file__).resolve().parent.parent
        monitor_script = base_dir / "orca_monitor.py"
        
        if monitor_script.exists():
            # Choose pythonw executable to spawn it silently
            venv_pythonw = base_dir / ".venv" / "Scripts" / "pythonw.exe"
            python_exe = str(venv_pythonw) if venv_pythonw.exists() else "pythonw"
            
            try:
                subprocess.Popen(
                    [python_exe, str(monitor_script)],
                    creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
                )
                time.sleep(1.5) # Allow startup bind time
            except Exception as e:
                print(f"[ERROR] Starting orca_monitor background daemon: {e}")

def format_duration(seconds):
    """Formats seconds into readable hours/minutes."""
    if not seconds:
        return "0 minutos"
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    
    parts = []
    if h > 0:
        parts.append(f"{h} {'hora' if h == 1 else 'horas'}")
    if m > 0:
        parts.append(f"{m} {'minuto' if m == 1 else 'minutos'}")
        
    return " y ".join(parts) if parts else "menos de un minuto"

def query_moonraker(host):
    """Queries Moonraker JSON-RPC HTTP API endpoint for active objects telemetry."""
    # We query print_stats, virtual_sdcard, extruder, heater_bed
    url = f"http://{host}/printer/objects/query?print_stats&virtual_sdcard&extruder&heater_bed"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "JARVIS-AI"})
        with urllib.request.urlopen(req, timeout=2.5) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print(f"[ERROR] Querying Moonraker API at {host}: {e}")
        return None

def printer_status(parameters, player=None):
    """
    Action handler for JARVIS voice/text interface tool 'printer_status'.
    """
    action = parameters.get("action", "get_status")
    
    if action == "open_dashboard":
        ensure_server_running()
        try:
            webbrowser.open(f"http://localhost:{PORT}")
            return "He abierto el panel de control de la impresora en tu navegador predeterminado, señor."
        except Exception as e:
            return f"No he podido abrir el navegador, pero el servidor está corriendo en http://localhost:{PORT}. Error: {e}"
            
    elif action == "get_status":
        host = get_active_printer_host()
        if not host:
            return "No he podido encontrar ninguna dirección IP de impresora configurada en OrcaSlicer, señor. Por favor, verifica tus perfiles."
            
        data = query_moonraker(host)
        if not data or "result" not in data or "status" not in data["result"]:
            return f"No he podido establecer comunicación con la impresora en la dirección {host}. Por favor, asegúrate de que esté encendida y conectada a la red local, señor."
            
        status = data["result"]["status"]
        
        # Parse print stats
        stats = status.get("print_stats", {})
        state = stats.get("state", "standby").lower()
        filename = stats.get("filename", "")
        duration = stats.get("print_duration", 0)
        
        # Parse temperatures
        extruder = status.get("extruder", {})
        ext_temp = extruder.get("temperature", 0.0)
        ext_target = extruder.get("target", 0.0)
        
        bed = status.get("heater_bed", {})
        bed_temp = bed.get("temperature", 0.0)
        bed_target = bed.get("target", 0.0)
        
        # Parse progress
        sdcard = status.get("virtual_sdcard", {})
        progress = sdcard.get("progress", 0.0) # Float 0.0 to 1.0
        
        # Build vocal reports based on state
        state_translations = {
            "standby": "en espera (standby)",
            "printing": "imprimiendo",
            "paused": "pausada",
            "complete": "completada",
            "error": "con error"
        }
        
        state_spanish = state_translations.get(state, state)
        
        report = f"La impresora está actualmente {state_spanish}."
        
        if state == "printing" or state == "paused":
            percent = int(progress * 100)
            elapsed_str = format_duration(duration)
            
            # Estimate time left
            if progress > 0.005:
                total_est = duration / progress
                left = max(0.0, total_est - duration)
                left_str = format_duration(left)
            else:
                left_str = "calculando tiempo restante"
                
            report += f" Está procesando el archivo: {filename}. El avance actual es del {percent}%."
            report += f" Se ha impreso durante {elapsed_str}, y falta aproximadamente {left_str} para finalizar."
            
        elif state == "complete":
            report += " La última pieza se ha terminado con éxito, señor."
            
        # Add temperature info if heating or printing
        if ext_target > 0 or bed_target > 0 or state in ["printing", "paused"]:
            report += f" En cuanto a las temperaturas: el extrusor se encuentra a {ext_temp:.1f} grados centígrados (objetivo {ext_target:.0f} grados), y la cama caliente está a {bed_temp:.1f} grados centígrados (objetivo {bed_target:.0f} grados), señor."
            
        return report

    return "Acción de impresora no válida, señor."
