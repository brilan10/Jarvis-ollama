"""youtube_video.py — Clean YouTube video launching action."""
import webbrowser
import urllib.parse
import urllib.request
import re

def youtube_video(parameters: dict, response=None, player=None) -> str:
    """Search for and play a YouTube video in the default browser."""
    query = parameters.get("query", "").strip()
    if not query:
        return "Please specify what you would like to play on YouTube, sir."
        
    encoded_query = urllib.parse.quote(query)
    fallback_url = f"https://www.youtube.com/results?search_query={encoded_query}"
    
    video_id = None
    try:
        # Intenta obtener el primer resultado de búsqueda
        search_url = f"https://www.youtube.com/results?search_query={encoded_query}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        req = urllib.request.Request(search_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode('utf-8')
            
            # Buscar en el JSON de ytInitialData de YouTube
            video_ids = re.findall(r'"videoId":"([^"]+)"', html)
            if video_ids:
                video_id = video_ids[0]
            else:
                # Buscar patrón directo /watch?v=
                watch_matches = re.findall(r'/watch\?v=([a-zA-Z0-9_-]{11})', html)
                if watch_matches:
                    video_id = watch_matches[0]
    except Exception as e:
        # Log/print error de búsqueda pero continua con fallback
        print(f"[YouTube] Error buscando video directamente: {e}")
        
    try:
        if video_id:
            # Reproduce el video directamente con autoplay
            play_url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1"
            webbrowser.open(play_url)
            msg = f"Reproduciendo directamente el video de YouTube para '{query}'."
        else:
            # Fallback a la lista de búsqueda si no se halló el ID del video
            webbrowser.open(fallback_url)
            msg = f"Buscando '{query}' en YouTube (no se pudo reproducir automáticamente)."
            
        if player:
            player.write_log(f"📺 {msg}")
        return msg
    except Exception as e:
        return f"Failed to play YouTube video: {e}"
