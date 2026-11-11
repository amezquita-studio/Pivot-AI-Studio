import sys
import json
import os
import io
import socket

# v1.1.0: respaldo de DNS (DNS sobre HTTPS) para los servidores de Google
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from modules import netfix as _netfix
    _netfix.install()
except Exception:
    _netfix = None

def _find_free_port(preferred=8080):
    """Try preferred port first, fall back to any free port."""
    for port in [preferred, 0]:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("localhost", port))
                return s.getsockname()[1]
        except OSError:
            continue
    return 0

def authenticate(client_id, client_secret):
    client_config = {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uris": ["http://localhost"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token"
        }
    }
    
    scopes = [
        "https://www.googleapis.com/auth/yt-analytics.readonly",
        "https://www.googleapis.com/auth/youtube.readonly"
    ]
    
    real_stdout = sys.stdout
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        flow = InstalledAppFlow.from_client_config(client_config, scopes=scopes)
        
        # Redirect stdout temporarily to suppress Google's "Please visit..." messages
        sys.stdout = io.StringIO()
        
        port = _find_free_port(8080)
        creds = flow.run_local_server(
            port=port,
            success_message="Autenticacion exitosa. Ya puedes cerrar esta ventana y volver a Premiere Pro.",
            access_type='offline',
            prompt='consent'
        )
        
        # Restore stdout
        sys.stdout = real_stdout
        
        # Save tokens
        script_dir = os.path.dirname(os.path.abspath(__file__))
        tokens_path = os.path.join(script_dir, "yt_tokens.json")
        with open(tokens_path, "w") as f:
            f.write(creds.to_json())
            
        print(json.dumps({"success": True, "message": "Tokens guardados correctamente."}))
    except Exception as e:
        # Make sure stdout is restored even on error
        sys.stdout = real_stdout
        print(json.dumps({"error": _netfix.friendly_network_error(e) if _netfix else str(e)}))


if __name__ == "__main__":
    # Las credenciales OAuth ya no van en el código: google_oauth_client.json (junto a este script)
    # o variables de entorno PIVOT_YT_CLIENT_ID / PIVOT_YT_CLIENT_SECRET
    client_id = os.getenv("PIVOT_YT_CLIENT_ID", "")
    client_secret = os.getenv("PIVOT_YT_CLIENT_SECRET", "")
    cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "google_oauth_client.json")
    if (not client_id or not client_secret) and os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            _c = json.load(f)
        client_id = client_id or _c.get("client_id", "")
        client_secret = client_secret or _c.get("client_secret", "")
    if not client_id or not client_secret:
        print(json.dumps({"error": "Faltan las credenciales OAuth de Google (google_oauth_client.json)."}))
        sys.exit(1)
    authenticate(client_id, client_secret)

