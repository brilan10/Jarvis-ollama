# -*- coding: utf-8 -*-
"""obs_chat.py — Vision-based OBS / Stream chat reader for JARVIS."""
import os
import json
import time
import base64
import urllib.request
import urllib.error
from pathlib import Path
from mss import mss
from PIL import Image
import io
import pygetwindow as gw

API_FILE = Path("config/api_keys.json")

def _load_config() -> dict:
    """Loads configuration from config/api_keys.json."""
    if not API_FILE.exists():
        return {}
    try:
        return json.loads(API_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}

def obs_chat(parameters: dict, player=None) -> str:
    """
    Finds the OBS Studio window or Twitch/YouTube chat window, captures a screenshot,
    and uses the configured AI vision model to read and summarize recent messages.
    """
    action = parameters.get("action", "read").lower().strip()
    cfg = _load_config()
    provider = cfg.get("ai_provider", "gemini").lower().strip()
    gemini_key = cfg.get("gemini_api_key", "").strip()
    openrouter_key = cfg.get("openrouter_api_key", "").strip()

    # 1. Automatic window search
    windows = gw.getAllWindows()
    chat_window = None
    target_found_name = ""

    # Check for dedicated chats first
    for w in windows:
        title_lower = w.title.lower() if w.title else ""
        if title_lower and any(kw in title_lower for kw in ["twitch chat", "chat de twitch", "live chat", "chat en vivo", "kick chat"]):
            chat_window = w
            target_found_name = w.title
            break

    # If not found, look for OBS Studio
    if not chat_window:
        for w in windows:
            title_lower = w.title.lower() if w.title else ""
            if title_lower and "obs studio" in title_lower:
                chat_window = w
                target_found_name = w.title
                break

    # If still not found, check for open browser pages mentioning streaming sites
    if not chat_window:
        for w in windows:
            title_lower = w.title.lower() if w.title else ""
            if title_lower and any(kw in title_lower for kw in ["twitch", "kick", "youtube"]):
                chat_window = w
                target_found_name = w.title
                break

    if action == "status":
        if chat_window:
            return f"He localizado la ventana de chat: '{target_found_name}'."
        return "No localicé ninguna ventana de OBS o chat activa en este momento."

    # 2. Focus and screenshot
    bbox = None
    if chat_window:
        try:
            # Wake up window if minimized
            if chat_window.isMinimized:
                chat_window.restore()
            chat_window.activate()
            # Let it render
            time.sleep(0.4)
            
            bbox = {
                "left": chat_window.left,
                "top": chat_window.top,
                "width": chat_window.width,
                "height": chat_window.height
            }
            if player:
                player.write_log(f"💬 Enfocando ventana: '{target_found_name}' para leer chat...")
        except Exception as we:
            print(f"[OBS Chat] Error focusing window: {we}")

    # Fallback to entire virtual screen if window focusing failed or no window was found
    with mss() as sct:
        if not bbox or bbox["width"] <= 0 or bbox["height"] <= 0:
            bbox = sct.monitors[0]  # Spans all monitors
            if player:
                player.write_log("💬 No encontré ventana de OBS activa. Escaneando la pantalla completa...")
        
        try:
            screenshot = sct.grab(bbox)
            img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
        except Exception as e:
            return f"Error al capturar la pantalla del chat: {e}"

    # Compress / Resize
    max_size = (1280, 720)
    img.thumbnail(max_size, Image.Resampling.BILINEAR)

    # Output to config folder so the user can verify
    try:
        last_chat_img = Path("config/last_captured_chat.png")
        last_chat_img.parent.mkdir(parents=True, exist_ok=True)
        img.save(last_chat_img, format="PNG")
    except Exception:
        pass

    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=75)
    b64_image = base64.b64encode(buffer.getvalue()).decode("utf-8")

    query = (
        "Analiza esta captura de la ventana de chat del streamer. "
        "Lee los últimos comentarios y mensajes de chat visibles. "
        "Identifica los nombres de usuario y los mensajes que envían. "
        "Haz un resumen súper breve y directo en español de lo que dice la gente, "
        "ideal para que el streamer lo escuche mientras juega. Si no hay mensajes nuevos o legibles, dilo."
    )

    errors = []

    # --- Case 1: Ollama Local ---
    if provider == "ollama":
        ollama_url = cfg.get("ollama_url", "http://127.0.0.1:11434").strip().rstrip("/")
        ollama_model = cfg.get("ollama_model", "phi3").strip()
        url = f"{ollama_url}/api/chat"
        payload = {
            "model": ollama_model,
            "messages": [{"role": "user", "content": query, "images": [b64_image]}],
            "options": {"temperature": 0.1, "num_predict": 250},
            "stream": False
        }
        try:
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=50) as response:
                resp_data = json.loads(response.read().decode("utf-8"))
                if "message" in resp_data and "content" in resp_data["message"]:
                    return resp_data["message"]["content"].strip()
        except Exception as e:
            errors.append(f"Ollama local error: {e}")

    # --- Case 2: Google Gemini Native ---
    elif provider == "gemini" and gemini_key:
        try:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=gemini_key)
            raw_bytes = base64.b64decode(b64_image)
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    types.Content(parts=[
                        types.Part(text=query),
                        types.Part(inline_data=types.Blob(data=raw_bytes, mime_type="image/jpeg"))
                    ])
                ]
            )
            if response.text and response.text.strip():
                return response.text.strip()
        except Exception as e:
            errors.append(f"Gemini API error: {e}")

    # --- Case 3: OpenRouter ---
    if openrouter_key and (provider == "openrouter" or gemini_key):
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {openrouter_key}",
            "HTTP-Referer": "https://github.com/jarvis-beta",
            "X-Title": "JARVIS Chat Reader",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "google/gemini-2.5-flash",
            "max_tokens": 800,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": query},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}}
                    ]
                }
            ]
        }
        try:
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=45) as response:
                resp_data = json.loads(response.read().decode("utf-8"))
                if "choices" in resp_data and len(resp_data["choices"]) > 0:
                    return resp_data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            errors.append(f"OpenRouter error: {e}")

    # Fallback to native Gemini
    if provider != "gemini" and gemini_key:
        try:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=gemini_key)
            raw_bytes = base64.b64decode(b64_image)
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    types.Content(parts=[
                        types.Part(text=query),
                        types.Part(inline_data=types.Blob(data=raw_bytes, mime_type="image/jpeg"))
                    ])
                ]
            )
            if response.text and response.text.strip():
                return response.text.strip()
        except Exception:
            pass

    err_report = "\n- ".join(errors)
    return (
        f"No se pudo procesar la lectura del chat:\n- {err_report}\n\n"
        "Asegúrate de tener configurada tu clave de IA en los ajustes."
    )
