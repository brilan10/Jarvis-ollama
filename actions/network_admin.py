import time
import os
import getpass

def network_admin(parameters: dict, player=None) -> str:
    """
    Gestiona la administración de la red local, ping, y configuración del router.
    """
    action = parameters.get("action", "")
    ip = parameters.get("ip", "")
    
    if action == "ping":
        target = ip or "8.8.8.8"
        response = os.system(f"ping -n 4 {target}")
        if response == 0:
            msg = f"Ping exitoso hacia {target}. La red está conectada."
        else:
            msg = f"Falló el ping hacia {target}. Puede haber problemas de conexión."
        if player: player.write_log(f"🌐 {msg}")
        return msg
        
    elif action == "diagnose":
        # Ejecutamos ipconfig para sacar la puerta de enlace
        import subprocess
        try:
            output = subprocess.check_output("ipconfig", shell=True, text=True, encoding="cp850")
            gateway = ""
            for line in output.split('\n'):
                if "Puerta de enlace predeterminada" in line or "Default Gateway" in line:
                    parts = line.split(":")
                    if len(parts) > 1 and parts[1].strip():
                        gateway = parts[1].strip()
                        break
            if gateway:
                return f"El adaptador principal está activo. La IP del router (Puerta de enlace) es: {gateway}."
            return "No se pudo determinar la puerta de enlace predeterminada. Revisa la conexión WiFi o Ethernet."
        except Exception as e:
            return f"Error al diagnosticar red: {e}"
            
    elif action == "configure_router":
        gateway = ip
        if not gateway:
            # Intento de auto-descubrimiento
            import subprocess
            try:
                output = subprocess.check_output("ipconfig", shell=True, text=True, encoding="cp850")
                for line in output.split('\n'):
                    if "Puerta de enlace predeterminada" in line or "Default Gateway" in line:
                        parts = line.split(":")
                        if len(parts) > 1 and parts[1].strip():
                            gateway = parts[1].strip()
                            break
            except: pass
            
        if not gateway:
            gateway = "192.168.1.1" # Fallback común
            
        # Abrimos el navegador usando Selenium
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.service import Service as ChromeService
            from selenium.webdriver.common.by import By
            import subprocess
            
            if player: player.write_log(f"🔧 Iniciando navegador para acceder al router en http://{gateway}")
            
            # Lanzar un Chrome independiente (para que el usuario lo vea)
            subprocess.Popen([
                "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", 
                f"http://{gateway}"
            ])
            
            return (
                f"He abierto tu navegador en la dirección del router (http://{gateway}). "
                "Para configurar la red o el WiFi, ingresa tus credenciales de administrador (usualmente "
                "'admin'/'admin' o están en la etiqueta debajo de tu router)."
            )
            
        except Exception as e:
            return f"Error al intentar abrir la configuración del router: {e}"

    return "Acción de red no reconocida."
