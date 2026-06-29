# -*- coding: utf-8 -*-
"""
openrouter_agent.py — Unified Local AI (Ollama) and Cloud API (OpenRouter) completion agent for JARVIS.
"""
import json
import urllib.request
import urllib.error
import traceback
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
API_FILE = BASE_DIR / "config" / "api_keys.json"

def _load_config() -> dict:
    if not API_FILE.exists():
        return {}
    try:
        return json.loads(API_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}

def _execute_local_tool(name: str, arguments) -> str:
    # Convert arguments to dict if string
    if isinstance(arguments, str):
        try:
            args = json.loads(arguments)
        except Exception:
            args = {}
    elif isinstance(arguments, dict):
        args = arguments
    else:
        args = {}

    print(f"[OpenRouter Agent] Ejecutando herramienta local: {name} con {args}")
    try:
        if name == "open_app":
            from actions.open_app import open_app
            return open_app(parameters=args)
        elif name == "native_ui":
            from actions.native_ui import native_ui
            return native_ui(parameters=args)
        else:
            return f"Herramienta '{name}' no soportada localmente por el agente."
    except Exception as e:
        return f"Error ejecutando herramienta '{name}': {e}"

def openrouter_agent(query: str, model: str = "google/gemini-2.5-flash") -> str:
    """
    Routes complex queries to either OpenRouter (Cloud) or Ollama (Local AI)
    based on user settings. Supports tool calling for opening apps and native ui.
    """
    # --- 0. HEURISTIC QUICK INTERCEPTOR FOR APP LAUNCHES ---
    query_clean = query.lower().strip()
    words = query_clean.split()
    if len(words) <= 5 and any(query_clean.startswith(w) for w in ["abre ", "abrir ", "inicia ", "lanzar ", "ejecuta "]):
        app_words = words[1:]
        if app_words and app_words[0] in ["la", "el", "mi", "un", "una"]:
            app_words = app_words[1:]
        if app_words and app_words[0] in ["carpeta", "aplicacion", "aplicación", "programa"]:
            app_words = app_words[1:]
        if app_words and app_words[0] in ["la", "el", "de"]:
            app_words = app_words[1:]
            
        app_name = " ".join(app_words).replace(".", "").strip()
        if app_name:
            try:
                from actions.open_app import open_app
                return open_app(parameters={"app_name": app_name})
            except Exception:
                pass

    cfg = _load_config()
    provider = cfg.get("ai_provider", "openrouter").lower().strip()

    # Define tools schema (standard OpenAI format)
    tools_schema = [
        {
            "type": "function",
            "function": {
                "name": "open_app",
                "description": "Abre cualquier aplicación, carpeta del sistema o sitio web en la computadora.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "app_name": {
                            "type": "string",
                            "description": "Nombre de la aplicación (ej: chrome, calculator), carpeta (ej: descargas, escritorio) o URL."
                        }
                    },
                    "required": ["app_name"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "native_ui",
                "description": "Interactúa de forma nativa con las ventanas de la interfaz de Windows (enfocar, escribir texto, hacer clic en el centro).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "description": "Acción a realizar: focus_window (enfocar ventana), type_in_window (escribir texto), click_center (clic en el centro), list_windows (listar ventanas)."
                        },
                        "window_title": {
                            "type": "string",
                            "description": "Título o parte del título de la ventana objetivo."
                        },
                        "text": {
                            "type": "string",
                            "description": "Texto a escribir si la acción es type_in_window."
                        }
                    },
                    "required": ["action"]
                }
            }
        }
    ]

    # 1. LOCAL OLLAMA ROUTING
    if provider == "ollama":
        ollama_url = cfg.get("ollama_url", "http://127.0.0.1:11434").strip().rstrip("/")
        ollama_model = cfg.get("ollama_model", "gemma2:2b").strip()
        
        url = f"{ollama_url}/api/chat"
        payload = {
            "model": ollama_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Eres JARVIS, un asistente inteligente local. Responde de forma clara, directa, muy concisa y al grano en español. Evita preámbulos.\n"
                        "Tienes acceso a herramientas para abrir aplicaciones (open_app) e interactuar con la interfaz de Windows (native_ui). "
                        "Utiliza estas herramientas para cualquier petición de control de programas."
                    )
                },
                {"role": "user", "content": query}
            ],
            "options": {
                "temperature": 0.2,
                "num_predict": 250
            },
            "tools": tools_schema,
            "stream": False
        }
        
        try:
            req = urllib.request.Request(
                url, 
                data=json.dumps(payload).encode("utf-8"), 
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=45) as response:
                resp_data = json.loads(response.read().decode("utf-8"))
                resp_message = resp_data.get("message", {})
                
                # Check for tool calls in Ollama response
                if "tool_calls" in resp_message and resp_message["tool_calls"]:
                    results = []
                    for tc in resp_message["tool_calls"]:
                        func_data = tc.get("function", {})
                        func_name = func_data.get("name")
                        func_args = func_data.get("arguments")
                        res = _execute_local_tool(func_name, func_args)
                        results.append(res)
                    return "\n".join(results)
                
                if "content" in resp_message and resp_message["content"]:
                    return resp_message["content"].strip()
                else:
                    return "Error: Respuesta inesperada o vacía de Ollama local."
        except urllib.error.URLError as e:
            return (
                f"Error al conectar con Ollama local ({ollama_url}): {e.reason}.\n"
                "Asegúrate de que Ollama esté ejecutándose en tu máquina (ollama serve) y de haber descargado el modelo."
            )
        except Exception as e:
            return f"Error en la llamada a Ollama local: {str(e)}"

    # 2. CLOUD OPENROUTER ROUTING (Default)
    else:
        api_key = cfg.get("openrouter_api_key", "").strip()
        if not api_key:
            return (
                "No se encontró una clave de OpenRouter en la configuración. "
                "Por favor, añade 'openrouter_api_key' en config/api_keys.json o cambia a Ollama Local."
            )

        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://github.com/jarvis-beta",
            "X-Title": "JARVIS AI Assistant",
            "Content-Type": "application/json"
        }
        
        active_model = cfg.get("openrouter_model", model).strip()
        
        payload = {
            "model": active_model,
            "max_tokens": 1500,
            "messages": [
                {
                    "role": "system", 
                    "content": (
                        "Eres un Agente Especialista de JARVIS. Responde de forma clara, directa y muy concisa en español.\n"
                        "Tienes acceso a herramientas para abrir aplicaciones (open_app) e interactuar con la interfaz de Windows (native_ui). "
                        "Utiliza estas herramientas para cualquier petición de control de programas."
                    )
                },
                {"role": "user", "content": query}
            ],
            "tools": tools_schema
        }

        try:
            req = urllib.request.Request(
                url, 
                data=json.dumps(payload).encode("utf-8"), 
                headers=headers, 
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=45) as response:
                response_data = json.loads(response.read().decode("utf-8"))
                if "choices" in response_data and len(response_data["choices"]) > 0:
                    choice = response_data["choices"][0]
                    resp_message = choice.get("message", {})
                    
                    # Check for tool calls in OpenRouter response
                    if "tool_calls" in resp_message and resp_message["tool_calls"]:
                        results = []
                        for tc in resp_message["tool_calls"]:
                            func_data = tc.get("function", {})
                            func_name = func_data.get("name")
                            func_args = func_data.get("arguments")
                            res = _execute_local_tool(func_name, func_args)
                            results.append(res)
                        return "\n".join(results)
                    
                    if "content" in resp_message and resp_message["content"]:
                        return resp_message["content"].strip()
                    else:
                        return "Error: Respuesta vacía de OpenRouter."
                else:
                    return "Error: Respuesta inesperada de OpenRouter."
        except urllib.error.HTTPError as e:
            error_info = e.read().decode("utf-8")
            return f"Error de OpenRouter (HTTP {e.code}): {error_info}"
        except Exception as e:
            return f"Error al conectar con OpenRouter: {str(e)}"
