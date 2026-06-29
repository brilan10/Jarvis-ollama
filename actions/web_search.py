import requests
from bs4 import BeautifulSoup
import urllib.parse
import os

def web_search(parameters: dict, player=None) -> str:
    """
    Realiza una búsqueda web, raspa el contenido principal de los primeros resultados
    y devuelve la información estructurada. Excelente para 'troubleshooting' (ej. Ender 3).
    """
    query = parameters.get("query", "")
    if not query:
        return "Error: Debes proporcionar una consulta de búsqueda."
        
    try:
        # Usaremos DuckDuckGo HTML que es fácil de scrapear (o podríamos usar SerpApi si hay clave)
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        encoded_query = urllib.parse.quote(query)
        url = f"https://html.duckduckgo.com/html/?q={encoded_query}"
        
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')
        
        results = []
        for a in soup.find_all('a', class_='result__snippet', limit=4):
            # Obtener el texto del snippet
            snippet = a.text
            href = a.get('href')
            if href and snippet:
                # Duckduckgo redirects look like /l/?reu=http...
                if href.startswith('/l/?reu='):
                    href = urllib.parse.unquote(href.split('reu=')[1].split('&')[0])
                results.append(f"- {snippet}\n  Fuente: {href}")
                
        if not results:
             return f"No se encontraron resultados directos para '{query}'."
             
        # Formatear el resultado para que el LLM lo pueda usar
        output = f"RESULTADOS DE BÚSQUEDA WEB PARA: '{query}'\n\n" + "\n\n".join(results)
        output += "\n\n(Instrucción: Lee estos resultados y elabora una respuesta clara, paso a paso, para el usuario basada en esta información web)."
        
        if player:
            player.write_log(f"🌐 Búsqueda web completada: '{query}'")
            
        return output
        
    except Exception as e:
        return f"Error al realizar la búsqueda web: {str(e)}"
