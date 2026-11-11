# modules/netfix.py: respaldo de DNS para Python (v1.1.0)
#
# En algunos equipos el DNS del sistema no resuelve ciertos dominios cuando Python se
# lanza desde Premiere (error "getaddrinfo failed" / Errno 11001), por ejemplo
# youtubeanalytics.googleapis.com. Si la resolución normal falla, se pregunta la IP por
# DNS sobre HTTPS a Cloudflare (1.1.1.1) o Google (8.8.8.8), conectando directamente por IP.
# La conexión final sigue siendo HTTPS con el nombre real del sitio, así que el
# certificado se valida igual que siempre.
import ipaddress
import json
import socket
import ssl
import threading
import urllib.request

_orig_getaddrinfo = socket.getaddrinfo
_cache = {}
_lock = threading.Lock()
_DOH_URLS = [
    "https://1.1.1.1/dns-query?name={}&type=A",
    "https://8.8.8.8/resolve?name={}&type=A",
    "https://1.0.0.1/dns-query?name={}&type=A",
]


def _is_ip(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def resolve_doh(host):
    """IPs (IPv4) de host vía DNS sobre HTTPS. Lista vacía si no se pudo."""
    with _lock:
        if host in _cache:
            return _cache[host]
    ctx = ssl.create_default_context()
    for url in _DOH_URLS:
        try:
            req = urllib.request.Request(url.format(host), headers={"accept": "application/dns-json"})
            with urllib.request.urlopen(req, timeout=6, context=ctx) as r:
                data = json.loads(r.read().decode("utf-8"))
            ips = [a["data"] for a in data.get("Answer", []) if a.get("type") == 1 and _is_ip(str(a.get("data", "")))]
            if ips:
                with _lock:
                    _cache[host] = ips
                return ips
        except Exception:
            continue
    return []


def _getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    try:
        return _orig_getaddrinfo(host, port, family, type, proto, flags)
    except socket.gaierror:
        if isinstance(host, bytes):
            host = host.decode("idna", errors="ignore")
        if not isinstance(host, str) or not host or _is_ip(host) or host.lower() in ("localhost",) or "." not in host:
            raise
        ips = resolve_doh(host)
        if not ips:
            raise
        out = []
        for ip in ips:
            try:
                out.extend(_orig_getaddrinfo(ip, port, socket.AF_INET, type, proto, flags | socket.AI_NUMERICHOST))
            except socket.gaierror:
                continue
        if not out:
            raise
        return out


def install():
    """Activa el respaldo de DNS en este proceso (se puede llamar varias veces)."""
    if socket.getaddrinfo is not _getaddrinfo:
        socket.getaddrinfo = _getaddrinfo


def friendly_network_error(exc):
    """Mensaje claro para errores de red comunes."""
    t = str(exc)
    if "getaddrinfo" in t or "NameResolution" in t or "Name or service not known" in t:
        return ("No se pudo encontrar el servidor de Google (DNS). Revisa tu conexión a internet; si usas VPN, "
                "antivirus o un filtro de red, permite *.googleapis.com.")
    if "timed out" in t.lower() or "Timeout" in t:
        return "Google tardó demasiado en responder. Inténtalo de nuevo en un momento."
    if "SSL" in t or "CERTIFICATE" in t.upper():
        return "No se pudo establecer una conexión segura con Google (certificado). Revisa la fecha y hora del equipo o tu antivirus."
    return t
