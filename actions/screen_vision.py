# -*- coding: utf-8 -*-
import os
import json
import base64
import urllib.request
import urllib.error
from pathlib import Path
from mss import mss
from PIL import Image
import io

API_FILE = Path("config/api_keys.json")

def _load_config() -> dict:
    """Loads configuration from config/api_keys.json."""
    if not API_FILE.exists():
        return {}
    try:
        return json.loads(API_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}

def _capture_screen_base64(query_text: str = "", save_path: Path = None) -> tuple[str, int]:
    """
    Captura la pantalla especificada en el query o la pantalla principal por defecto,
    la redimensiona/comprime, la guarda en disco y la devuelve en base64 junto con el índice del monitor.
    """
    with mss() as sct:
        num_monitors = len(sct.monitors)
        monitor_index = 1  # Por defecto, el monitor principal (monitor 1)
        
        # Analizar el query en busca de palabras clave sobre qué monitor capturar
        query_lower = query_text.lower()
        if any(w in query_lower for w in ["todas las pantallas", "múltiples pantallas", "multiples pantallas", "ambas pantallas", "todas mis pantallas", "pantalla completa", "pantallas"]):
            monitor_index = 0  # Monitor 0 captura la pantalla virtual completa (todos los monitores)
        elif "pantalla 2" in query_lower or "segundo monitor" in query_lower or "segunda pantalla" in query_lower or "pantalla de arriba" in query_lower:
            if num_monitors > 2:
                monitor_index = 2
        elif "pantalla 3" in query_lower or "tercer monitor" in query_lower or "tercera pantalla" in query_lower or "pantalla izquierda" in query_lower or "pantalla de la izquierda" in query_lower:
            if num_monitors > 3:
                monitor_index = 3
        elif "pantalla 4" in query_lower or "cuarto monitor" in query_lower or "cuarta pantalla" in query_lower or "pantalla derecha" in query_lower or "pantalla de la derecha" in query_lower:
            if num_monitors > 4:
                monitor_index = 4
        elif "pantalla 1" in query_lower or "primer monitor" in query_lower or "pantalla principal" in query_lower or "monitor principal" in query_lower:
            monitor_index = 1
            
        monitor = sct.monitors[monitor_index]
        screenshot = sct.grab(monitor)
        
        # Convertir a imagen de Pillow
        img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
        
        # Redimensionar si es muy grande para ahorrar tokens/ancho de banda
        # Para múltiples pantallas usamos un límite de 1920x1080 para legibilidad
        max_size = (1920, 1080) if monitor_index == 0 else (1280, 720)
        img.thumbnail(max_size, Image.Resampling.BILINEAR)
        
        # Guardar en archivo local para que el usuario pueda verlo si lo solicita
        if save_path:
            save_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(save_path, format="PNG")
        
        # Guardar en buffer en memoria como JPEG
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=65)
        
        # Codificar a base64
        img_b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return img_b64, monitor_index

def screen_vision(parameters: dict, player=None) -> str:
    """
    Toma una captura de pantalla y la analiza de forma multimodal.
    Respeta la elección de IA del usuario: Google Gemini, OpenRouter o Ollama Local.
    """
    cfg = _load_config()
    provider = cfg.get("ai_provider", "gemini").lower().strip()
    gemini_key = cfg.get("gemini_api_key", "").strip()
    openrouter_key = cfg.get("openrouter_api_key", "").strip()
    
    query = parameters.get("query") or parameters.get("text") or parameters.get("question") or "¿Qué ves en mi pantalla?"
    action = parameters.get("action", "describe").lower().strip()
    
    # Ruta local de guardado de pantalla
    img_path = Path("config/last_captured_screen.png")
    
    try:
        b64_image, monitor_index = _capture_screen_base64(query_text=query, save_path=img_path)
    except Exception as e:
        return f"Error al capturar la pantalla: {e}"
        
    if player:
        monitor_desc = "todas las pantallas unificadas" if monitor_index == 0 else f"la pantalla {monitor_index}"
        player.write_log(f"👁️ Capturando {monitor_desc} en segundo plano para análisis ({provider.upper()})...")
        
    # Verificar si el usuario solicita mostrar o ver lo que JARVIS está viendo
    # Restringido a solicitudes explícitas de abrir el archivo de imagen para evitar falsos positivos
    show_words = ["abrir imagen", "abre la imagen", "abrir la captura", "abre la captura", "abre la foto", "abrir foto", "mostrar captura", "muestra la captura"]
    should_show = (action == "show") or any(w in query.lower() for w in show_words)
    
    if should_show:
        try:
            if img_path.exists():
                os.startfile(img_path)
                if player:
                    player.write_log("👁️ ¡Abriendo la captura de pantalla en tu visor de Windows, señor!")
                
                # Cerrar automáticamente el visor después de 4 segundos
                def close_viewer():
                    import time
                    import pygetwindow as gw
                    time.sleep(4.0)
                    filename = img_path.name
                    for w in gw.getWindowsWithTitle(filename) + gw.getWindowsWithTitle("Fotos") + gw.getWindowsWithTitle("Photos"):
                        try:
                            w.close()
                        except Exception:
                            pass
                import threading
                threading.Thread(target=close_viewer, daemon=True).start()
        except Exception as se:
            if player:
                player.write_log(f"⚠️ No se pudo abrir la imagen automáticamente: {se}")

    errors = []

    # --- CASO 1: Ollama (IA Local) ---
    if provider == "ollama":
        ollama_url = cfg.get("ollama_url", "http://127.0.0.1:11434").strip().rstrip("/")
        ollama_model = cfg.get("ollama_model", "phi3").strip() # Recomendado usar un modelo con visión
        
        if player:
            player.write_log(f"[Visión Local] Consultando Ollama ({ollama_model}) en {ollama_url}...")
            
        url = f"{ollama_url}/api/chat"
        payload = {
            "model": ollama_model,
            "messages": [
                {
                    "role": "user",
                    "content": f"Esta es una captura de mi pantalla. {query}",
                    "images": [b64_image]
                }
            ],
            "options": {
                "temperature": 0.1,
                "num_predict": 200
            },
            "stream": False
        }
        
        try:
            req = urllib.request.Request(
                url, 
                data=json.dumps(payload).encode("utf-8"), 
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=50) as response:
                resp_data = json.loads(response.read().decode("utf-8"))
                if "message" in resp_data and "content" in resp_data["message"]:
                    return resp_data["message"]["content"].strip()
                else:
                    return (
                        "Error: Respuesta inesperada de Ollama local. Asegúrate de configurar "
                        "un modelo con soporte de visión multimodal (ej. llama3.2-vision o llava)."
                    )
        except urllib.error.URLError as e:
            err_msg = f"Error al conectar con Ollama local ({ollama_url}): {e.reason}"
            errors.append(err_msg)
            if player:
                player.write_log(f"[Visión Local] {err_msg}")
        except Exception as e:
            err_msg = f"Error en la llamada a Ollama local: {str(e)}"
            errors.append(err_msg)
            if player:
                player.write_log(f"[Visión Local] {err_msg}")

    # --- CASO 2: Google Gemini SDK Nativo ---
    elif provider == "gemini" and gemini_key:
        try:
            if player:
                player.write_log("[Visión Nube] Intentando análisis nativo con Google Gemini API...")
            from google import genai
            from google.genai import types
            
            client = genai.Client(api_key=gemini_key)
            raw_bytes = base64.b64decode(b64_image)
            
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    types.Content(parts=[
                        types.Part(text=f"Esta es una captura de mi pantalla. {query}"),
                        types.Part(
                            inline_data=types.Blob(data=raw_bytes, mime_type="image/jpeg")
                        )
                    ])
                ]
            )
            res_text = response.text
            if res_text and res_text.strip():
                return res_text.strip()
            else:
                errors.append("Gemini nativo devolvió una respuesta vacía.")
        except Exception as e:
            err_msg = f"Fallo en Gemini nativo: {str(e)}"
            errors.append(err_msg)
            if player:
                player.write_log(f"[Visión] {err_msg}")

    # --- CASO 3: OpenRouter (Cloud fallback) ---
    elif provider == "openrouter" and openrouter_key:
        try:
            if player:
                player.write_log("[Visión Nube] Intentando análisis vía OpenRouter...")
                
            url = "https://openrouter.ai/api/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {openrouter_key}",
                "HTTP-Referer": "https://github.com/jarvis-beta",
                "X-Title": "JARVIS AI Assistant",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": "google/gemini-2.5-flash",
                "max_tokens": 1500,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": f"Esta es una captura de mi pantalla. {query}"
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{b64_image}"
                                }
                            }
                        ]
                    }
                ]
            }
            
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=45) as response:
                response_data = json.loads(response.read().decode("utf-8"))
                if "choices" in response_data and len(response_data["choices"]) > 0:
                    return response_data["choices"][0]["message"]["content"]
                else:
                    errors.append("Respuesta inesperada de OpenRouter.")
        except Exception as e:
            errors.append(f"Fallo en OpenRouter: {str(e)}")

    # --- FALLBACK DE SEGURIDAD ---
    # Si el proveedor preferido falló o no estaba configurado, intentar con cualquiera disponible
    if not errors:
        # Si llegó aquí es porque no tiene configurada la clave del proveedor elegido
        errors.append(f"El proveedor '{provider}' no está completamente configurado o faltan credenciales.")

    if provider != "gemini" and gemini_key:
        try:
            if player:
                player.write_log("[Visión Fallback] Intentando recuperar con Gemini Nube...")
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=gemini_key)
            raw_bytes = base64.b64decode(b64_image)
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    types.Content(parts=[
                        types.Part(text=f"Esta es una captura de mi pantalla. {query}"),
                        types.Part(inline_data=types.Blob(data=raw_bytes, mime_type="image/jpeg"))
                    ])
                ]
            )
            if response.text and response.text.strip():
                return response.text.strip()
        except Exception:
            pass

    if provider != "openrouter" and openrouter_key:
        try:
            if player:
                player.write_log("[Visión Fallback] Intentando recuperar con OpenRouter...")
            url = "https://openrouter.ai/api/v1/chat/completions"
            headers = {"Authorization": f"Bearer {openrouter_key}", "HTTP-Referer": "https://github.com/jarvis-beta", "X-Title": "JARVIS AI Assistant", "Content-Type": "application/json"}
            payload = {"model": "google/gemini-2.5-flash", "max_tokens": 1500, "messages": [{"role": "user", "content": [{"type": "text", "text": f"Esta es una captura de mi pantalla. {query}"}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}}]}]}
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=45) as response:
                response_data = json.loads(response.read().decode("utf-8"))
                if "choices" in response_data and len(response_data["choices"]) > 0:
                    return response_data["choices"][0]["message"]["content"]
        except Exception:
            pass

    # Si todo falló, reportar
    err_report = "\n- ".join(errors)
    return (
        f"Fallo de visión multiservicio. No se pudo procesar la pantalla con el proveedor '{provider}':\n- {err_report}\n\n"
        "Verifica tu configuración de IA (Gemini Key, OpenRouter Key u Ollama Local ejecutándose)."
    )
