import os
import mimetypes

def file_processor(parameters: dict, player=None, speak=None) -> str:
    """
    Procesa un archivo subido por el usuario y realiza acciones básicas o avanzadas según el tipo.
    """
    file_path = parameters.get("file_path", "")
    action = parameters.get("action", "info")
    instruction = parameters.get("instruction", "")
    
    if not file_path or not os.path.exists(file_path):
        return f"Error: No se ha proporcionado un archivo válido o la ruta no existe: {file_path}"
        
    mime_type, _ = mimetypes.guess_type(file_path)
    file_ext = os.path.splitext(file_path)[1].lower()
    
    # 1. Información básica
    if action == "info":
        size = os.path.getsize(file_path) / 1024
        return f"Archivo: {os.path.basename(file_path)}\nTipo: {mime_type or 'desconocido'}\nTamaño: {size:.1f} KB"
        
    # 2. Documentos de texto / Código (Lectura y resumen básico)
    text_extensions = [".txt", ".md", ".py", ".js", ".html", ".css", ".json", ".csv", ".bat"]
    if file_ext in text_extensions or (mime_type and mime_type.startswith("text/")):
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            
            if action == "summarize" or action == "analyze":
                if len(content) > 3000:
                    snippet = content[:3000] + "\n...[Truncado]"
                else:
                    snippet = content
                
                # Aquí delegaríamos al modelo de IA, pero devolvemos el texto para que el main bot lo procese
                return f"CONTENIDO DE {os.path.basename(file_path)} para procesar con la instrucción '{instruction}':\n\n{snippet}"
                
            elif action == "read":
                if len(content) > 2000:
                    return f"Primeros 2000 caracteres:\n\n{content[:2000]}"
                return content
                
        except Exception as e:
            return f"Error al leer el archivo de texto: {e}"
            
    # 3. Documentos PDF (Lectura y Extracción)
    if file_ext == ".pdf":
        if action in ("summarize", "extract_text", "read"):
            try:
                import PyPDF2
                text = ""
                with open(file_path, "rb") as f:
                    reader = PyPDF2.PdfReader(f)
                    for i in range(min(5, len(reader.pages))): # Leemos las primeras 5 páginas para no saturar
                        text += reader.pages[i].extract_text() + "\n"
                
                if action == "summarize":
                     return f"CONTENIDO DE PDF {os.path.basename(file_path)} (Primeras págs) para resumir:\n\n{text[:3000]}"
                return f"Texto extraído (Primeras págs):\n\n{text[:2000]}"
            except ImportError:
                return "Error: Falta la librería PyPDF2. Instálala con 'pip install PyPDF2'."
            except Exception as e:
                return f"Error al procesar PDF: {e}"
                
    # 4. Documentos Word (DOCX)
    if file_ext == ".docx":
        if action in ("summarize", "extract_text", "read"):
            try:
                import docx
                doc = docx.Document(file_path)
                text = "\n".join([para.text for para in doc.paragraphs])
                
                if action == "summarize":
                    return f"CONTENIDO DOCX {os.path.basename(file_path)} para resumir:\n\n{text[:3000]}"
                return f"Texto extraído:\n\n{text[:2000]}"
            except ImportError:
                return "Error: Falta la librería python-docx. Instálala con 'pip install python-docx'."
            except Exception as e:
                 return f"Error al procesar DOCX: {e}"

    # 5. Imágenes (Delegar a modelo visual si es necesario)
    image_extensions = [".png", ".jpg", ".jpeg", ".webp", ".bmp"]
    if file_ext in image_extensions:
        if action in ("describe", "ocr", "analyze"):
             return f"[IMAGEN] Por favor, pasa la imagen {file_path} a tu módulo de visión para realizar: {instruction or action}."
             
    # Si llegamos aquí, la acción no está implementada o el tipo no está soportado completamente en este módulo básico
    return f"He recibido el archivo {os.path.basename(file_path)}. ¿Qué te gustaría que haga exactamente con él? (Ej: resumir, analizar)."

