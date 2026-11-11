# modules/stock.py: Buscador de recursos (v1.1.0)
#
# Un solo formato de resultado para todas las galerías, así el panel las muestra igual:
#   {id, provider, type, title, thumb, preview, width, height, duration, premium,
#    author, license, page_url, ext, download}
# type: video | photo | illustration | vector | psd | icon | audio
# download: {"url": "..."}  (archivo directo)  o  {"api": "freepik", "kind": ..., "id": ...}
#
# Capacidades según la documentación oficial de cada API (nov 2026):
#   Pexels    videos, fotos                               (llave)
#   Pixabay   videos, fotos, ilustraciones, vectores      (llave; sin audio por API)
#   Freepik   fotos, vectores, PSD, iconos, videos        (llave; Premium según plan, 100 descargas/día)
#   Openverse fotos y audio con licencia Creative Commons (sin llave, límite por IP)
#   Freesound efectos de sonido (llave; se descarga la vista previa MP3 de alta calidad)
import json
import os
import re
import urllib.parse

import requests

PROVIDERS = {
    "pexels": {"label": "Pexels", "key": "pexelsAPI", "types": ["video", "photo"]},
    "pixabay": {"label": "Pixabay", "key": "pixabayAPI", "types": ["video", "photo", "illustration", "vector"]},
    "freepik": {"label": "Freepik", "key": "freepikAPI", "types": ["photo", "vector", "psd", "icon", "video"]},
    "openverse": {"label": "Openverse", "key": None, "types": ["photo", "audio"]},
    "freesound": {"label": "Freesound", "key": "freesoundAPI", "types": ["audio"]},
}

PER_PAGE = 24
UA = "PivotAIStudio/1.1 (Premiere Pro plugin)"
FREEPIK_HOSTS = ["https://api.freepik.com", "https://api.magnific.com"]


class StockError(Exception):
    pass


def _session():
    s = requests.Session()
    s.headers["User-Agent"] = UA
    orig = s.request
    s.request = lambda method, url, **kw: orig(method, url, timeout=kw.pop("timeout", 25), **kw)
    return s


def _check(res, provider):
    if res.status_code in (401, 403):
        raise StockError(f"{PROVIDERS[provider]['label']} rechazó la llave (código {res.status_code}). Revísala en Ajustes API.")
    if res.status_code == 429:
        raise StockError(f"Llegaste al límite de búsquedas de {PROVIDERS[provider]['label']}. Espera un momento e inténtalo de nuevo.")
    if res.status_code >= 400:
        raise StockError(f"{PROVIDERS[provider]['label']} respondió con un error ({res.status_code}).")
    try:
        return res.json()
    except ValueError:
        raise StockError(f"{PROVIDERS[provider]['label']} devolvió una respuesta inesperada.")


def _first_url(obj, prefer=(".mp4",)):
    """Busca la primera URL http en una estructura anidada (las APIs cambian de forma)."""
    found = []

    def walk(o):
        if isinstance(o, str):
            if o.startswith("http"):
                found.append(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(obj)
    for ext in prefer:
        for u in found:
            if ext in u.lower().split("?")[0]:
                return u
    return found[0] if found else ""


def _ext_from(url, default):
    path = urllib.parse.urlparse(url or "").path
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return ext if 1 <= len(ext) <= 5 else default


def _dur_to_sec(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    parts = str(v).split(":")
    try:
        sec = 0.0
        for p in parts:
            sec = sec * 60 + float(p)
        return sec
    except ValueError:
        return None


# ---------------------------------------------------------------- Pexels
def _pexels(s, key, q, kind, page, orientation):
    h = {"Authorization": key}
    params = {"query": q, "page": page, "per_page": PER_PAGE}
    if orientation in ("landscape", "portrait", "square"):
        params["orientation"] = orientation
    out = []
    if kind == "video":
        res = s.get("https://api.pexels.com/videos/search", headers=h, params=params)
        if res.status_code == 404:
            res = s.get("https://api.pexels.com/v1/videos/search", headers=h, params=params)
        data = _check(res, "pexels")
        for v in data.get("videos", []):
            files = [f for f in v.get("video_files", []) if f.get("link")]
            mp4 = [f for f in files if (f.get("file_type") or "").endswith("mp4")] or files
            if not mp4:
                continue
            # descarga: la de mayor resolución hasta 4K; vista previa: la más liviana
            best = max(mp4, key=lambda f: (f.get("width") or 0) if (f.get("width") or 0) <= 3840 else -1)
            light = min(mp4, key=lambda f: f.get("width") or 99999)
            user = v.get("user") or {}
            out.append({"id": f"pexels-v{v.get('id')}", "provider": "pexels", "type": "video",
                        "title": "", "thumb": v.get("image", ""), "preview": light.get("link"),
                        "width": best.get("width"), "height": best.get("height"), "duration": v.get("duration"),
                        "premium": False, "author": user.get("name", ""), "license": "Licencia Pexels",
                        "page_url": v.get("url", ""), "ext": "mp4", "download": {"url": best.get("link")}})
        has_more = bool(data.get("next_page"))
    else:
        data = _check(s.get("https://api.pexels.com/v1/search", headers=h, params=params), "pexels")
        for p in data.get("photos", []):
            src = p.get("src") or {}
            out.append({"id": f"pexels-p{p.get('id')}", "provider": "pexels", "type": "photo",
                        "title": p.get("alt", ""), "thumb": src.get("medium") or src.get("small", ""), "preview": "",
                        "width": p.get("width"), "height": p.get("height"), "duration": None,
                        "premium": False, "author": p.get("photographer", ""), "license": "Licencia Pexels",
                        "page_url": p.get("url", ""), "ext": _ext_from(src.get("original"), "jpg"),
                        "download": {"url": src.get("original")}})
        has_more = bool(data.get("next_page"))
    return out, has_more


# ---------------------------------------------------------------- Pixabay
def _pixabay(s, key, q, kind, page, orientation):
    params = {"key": key, "q": q[:100], "page": page, "per_page": PER_PAGE, "safesearch": "true"}
    out = []
    if kind == "video":
        data = _check(s.get("https://pixabay.com/api/videos/", params=params), "pixabay")
        for v in data.get("hits", []):
            vids = v.get("videos") or {}
            best = next((vids[k] for k in ("large", "medium", "small") if (vids.get(k) or {}).get("url")), None)
            if not best:
                continue
            light = next((vids[k] for k in ("tiny", "small", "medium") if (vids.get(k) or {}).get("url")), best)
            thumb = best.get("thumbnail") or light.get("thumbnail") or (
                f"https://i.vimeocdn.com/video/{v.get('picture_id')}_295x166.jpg" if v.get("picture_id") else "")
            out.append({"id": f"pixabay-v{v.get('id')}", "provider": "pixabay", "type": "video",
                        "title": v.get("tags", ""), "thumb": thumb, "preview": light.get("url"),
                        "width": best.get("width"), "height": best.get("height"), "duration": v.get("duration"),
                        "premium": False, "author": v.get("user", ""), "license": "Licencia Pixabay",
                        "page_url": v.get("pageURL", ""), "ext": "mp4", "download": {"url": best.get("url")}})
    else:
        params["image_type"] = kind if kind in ("photo", "illustration", "vector") else "all"
        if orientation in ("landscape", "portrait"):
            params["orientation"] = "horizontal" if orientation == "landscape" else "vertical"
        data = _check(s.get("https://pixabay.com/api/", params=params), "pixabay")
        for p in data.get("hits", []):
            # Resolución completa (fullHDURL/imageURL) solo con acceso aprobado por Pixabay
            dl = p.get("imageURL") or p.get("fullHDURL") or p.get("largeImageURL")
            out.append({"id": f"pixabay-i{p.get('id')}", "provider": "pixabay", "type": kind,
                        "title": p.get("tags", ""), "thumb": p.get("webformatURL") or p.get("previewURL", ""), "preview": "",
                        "width": p.get("imageWidth"), "height": p.get("imageHeight"), "duration": None,
                        "premium": False, "author": p.get("user", ""), "license": "Licencia Pixabay",
                        "page_url": p.get("pageURL", ""), "ext": _ext_from(dl, "jpg"), "download": {"url": dl}})
    has_more = page * PER_PAGE < min(int(data.get("totalHits") or 0), 500)
    return out, has_more


# ---------------------------------------------------------------- Freepik
def _freepik_get(s, key, path, params=None):
    """Freepik movió su API a Magnific: se prueba el dominio de Freepik y luego el de Magnific."""
    last = None
    for host in FREEPIK_HOSTS:
        try:
            res = s.get(host + path, params=params,
                        headers={"x-freepik-api-key": key, "x-magnific-api-key": key,
                                 "Accept": "application/json", "Accept-Language": "es-ES"})
        except requests.RequestException as e:
            last = e
            continue
        if res.status_code in (404, 410) or res.status_code >= 500:
            last = res
            continue
        return res
    if isinstance(last, requests.Response):
        return last
    raise StockError(f"No se pudo conectar con Freepik ({last}).")


def _freepik(s, key, q, kind, page, orientation, license_filter):
    out = []
    if kind == "icon":
        params = {"term": q, "page": page, "per_page": PER_PAGE, "thumbnail_size": 256}
        if license_filter in ("free", "premium"):
            params["filters[free_svg]"] = license_filter
        data = _check(_freepik_get(s, key, "/v1/icons", params), "freepik")
        for it in data.get("data", []):
            thumb = _first_url(it.get("thumbnails") or it.get("thumbnail") or it, prefer=(".png", ".jpg"))
            out.append({"id": f"freepik-i{it.get('id')}", "provider": "freepik", "type": "icon",
                        "title": it.get("name") or it.get("title", ""), "thumb": thumb, "preview": "",
                        "width": 512, "height": 512, "duration": None,
                        "premium": bool(it.get("premium")) or (it.get("free_svg") is False),
                        "author": (it.get("author") or {}).get("name", "") if isinstance(it.get("author"), dict) else "",
                        "license": "Licencia Freepik", "page_url": it.get("url", ""), "ext": "png",
                        "download": {"api": "freepik", "kind": "icon", "id": it.get("id")}})
    elif kind == "video":
        params = {"term": q, "page": page}
        if orientation in ("landscape", "portrait", "square"):
            params[f"filters[orientation][{orientation}]"] = 1
        if license_filter in ("free", "premium"):
            params[f"filters[license][{license_filter}]"] = 1
        data = _check(_freepik_get(s, key, "/v1/videos", params), "freepik")
        for it in data.get("data", []):
            out.append({"id": f"freepik-v{it.get('id')}", "provider": "freepik", "type": "video",
                        "title": it.get("name") or it.get("title", ""),
                        "thumb": _first_url(it.get("thumbnails") or it.get("thumbnail"), prefer=(".jpg", ".png", ".webp")),
                        "preview": _first_url(it.get("previews") or it.get("preview"), prefer=(".mp4", ".webm")),
                        "width": None, "height": None, "duration": _dur_to_sec(it.get("duration")),
                        "premium": bool(it.get("premium")), "author": "", "license": "Licencia Freepik",
                        "page_url": it.get("url", ""), "ext": "mp4",
                        "download": {"api": "freepik", "kind": "video", "id": it.get("id")}})
    else:
        params = {"term": q, "page": page, "limit": PER_PAGE, "order": "relevance",
                  f"filters[content_type][{kind if kind in ('photo', 'vector', 'psd') else 'photo'}]": 1}
        if orientation in ("landscape", "portrait", "square"):
            params[f"filters[orientation][{orientation}]"] = 1
        if license_filter == "free":
            params["filters[license][freemium]"] = 1
        elif license_filter == "premium":
            params["filters[license][premium]"] = 1
        data = _check(_freepik_get(s, key, "/v1/resources", params), "freepik")
        for it in data.get("data", []):
            img = (it.get("image") or {}).get("source") or {}
            lic = it.get("licenses") or []
            premium = any((l or {}).get("type") == "premium" for l in lic) or bool(it.get("premium"))
            out.append({"id": f"freepik-r{it.get('id')}", "provider": "freepik", "type": kind,
                        "title": it.get("title", ""), "thumb": img.get("url", ""), "preview": "",
                        "width": None, "height": None, "duration": None, "premium": premium,
                        "author": (it.get("author") or {}).get("name", "") if isinstance(it.get("author"), dict) else "",
                        "license": "Licencia Freepik", "page_url": it.get("url", ""),
                        "ext": "jpg" if kind == "photo" else "zip",
                        "download": {"api": "freepik", "kind": "resource", "id": it.get("id")}})
    meta = data.get("meta") or {}
    pag = meta.get("pagination") or meta
    last_page = pag.get("last_page") or pag.get("total_pages")
    has_more = (page < int(last_page)) if last_page else len(out) >= 10
    return out, has_more


def freepik_download_url(key, kind, item_id):
    """Pide a Freepik el enlace firmado de descarga. Devuelve (url, filename)."""
    s = _session()
    if kind == "icon":
        path, params = f"/v1/icons/{int(item_id)}/download", {"format": "png", "png_size": 512}
    elif kind == "video":
        path, params = f"/v1/videos/{int(item_id)}/download", None
    else:
        path, params = f"/v1/resources/{int(item_id)}/download", None
    res = _freepik_get(s, key, path, params)
    if res.status_code == 403:
        raise StockError("Este recurso es Premium: tu plan de Freepik no permite descargarlo.")
    if res.status_code == 429:
        raise StockError("Llegaste al límite de descargas de Freepik por hoy.")
    data = _check(res, "freepik").get("data") or {}
    if isinstance(data, list):
        data = data[0] if data else {}
    url = data.get("signed_url") or data.get("url")
    if not url:
        raise StockError("Freepik no devolvió un enlace de descarga.")
    return url, data.get("filename") or ""


# ---------------------------------------------------------------- Openverse
def _openverse(s, q, kind, page):
    endpoint = "audio" if kind == "audio" else "images"
    params = {"q": q, "page": page, "page_size": 20, "license_type": "commercial,modification", "mature": "false"}
    data = _check(s.get(f"https://api.openverse.org/v1/{endpoint}/", params=params), "openverse")
    out = []
    for it in data.get("results", []):
        lic = f"CC {str(it.get('license', '')).upper()} {it.get('license_version') or ''}".strip()
        if str(it.get("license", "")).lower() in ("cc0", "pdm"):
            lic = "Dominio público" if it.get("license") == "pdm" else "CC0"
        dur = it.get("duration")
        out.append({"id": f"openverse-{it.get('id')}", "provider": "openverse",
                    "type": "audio" if kind == "audio" else "photo",
                    "title": it.get("title", ""), "thumb": it.get("thumbnail") or "",
                    "preview": it.get("url") if kind == "audio" else "",
                    "width": it.get("width"), "height": it.get("height"),
                    "duration": (dur / 1000.0) if isinstance(dur, (int, float)) else None,
                    "premium": False, "author": it.get("creator", ""), "license": lic,
                    "attribution": it.get("attribution", ""), "page_url": it.get("foreign_landing_url", ""),
                    "ext": it.get("filetype") or _ext_from(it.get("url"), "mp3" if kind == "audio" else "jpg"),
                    "download": {"url": it.get("url")}})
    has_more = page < int(data.get("page_count") or 1)
    return out, has_more


# ---------------------------------------------------------------- Freesound
def _freesound(s, key, q, page):
    params = {"query": q, "page": page, "page_size": 20, "token": key,
              "fields": "id,name,previews,license,username,duration,images,url"}
    data = _check(s.get("https://freesound.org/apiv2/search/", params=params), "freesound")
    out = []
    for it in data.get("results", []):
        pv = it.get("previews") or {}
        mp3 = pv.get("preview-hq-mp3") or pv.get("preview-lq-mp3")
        if not mp3:
            continue
        lic_url = it.get("license", "")
        lic = "CC0" if "zero" in lic_url else ("CC BY-NC" if "nc" in lic_url.lower() else "CC BY")
        out.append({"id": f"freesound-{it.get('id')}", "provider": "freesound", "type": "audio",
                    "title": it.get("name", ""), "thumb": (it.get("images") or {}).get("waveform_m", ""),
                    "preview": mp3, "width": None, "height": None, "duration": it.get("duration"),
                    "premium": False, "author": it.get("username", ""), "license": lic,
                    "page_url": it.get("url", ""), "ext": "mp3", "download": {"url": mp3}})
    return out, bool(data.get("next"))


# ---------------------------------------------------------------- Entrada
def search(provider, query, kind, page=1, orientation="", license_filter="", keys=None):
    keys = keys or {}
    if provider not in PROVIDERS:
        raise StockError("Galería desconocida.")
    info = PROVIDERS[provider]
    if kind not in info["types"]:
        kind = info["types"][0]
    key = keys.get(info["key"], "") if info["key"] else ""
    if info["key"] and not key:
        raise StockError(f"Falta tu llave de {info['label']}. Colócala en Ajustes API.")
    q = (query or "").strip()
    if not q:
        raise StockError("Escribe qué quieres buscar.")
    page = max(1, int(page or 1))
    s = _session()
    if provider == "pexels":
        res, more = _pexels(s, key, q, kind, page, orientation)
    elif provider == "pixabay":
        res, more = _pixabay(s, key, q, kind, page, orientation)
    elif provider == "freepik":
        res, more = _freepik(s, key, q, kind, page, orientation, license_filter)
    elif provider == "openverse":
        res, more = _openverse(s, q, kind, page)
    else:
        res, more = _freesound(s, key, q, page)
    res = [r for r in res if (r.get("download") or {}).get("url") or (r.get("download") or {}).get("api")]
    return {"results": res, "has_more": more, "provider": provider, "type": kind}


def load_keys(base_dir):
    try:
        with open(os.path.join(base_dir, "config.json"), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        return {k: v for k, v in cfg.items() if isinstance(v, str)}
    except Exception:
        return {}


def safe_filename(name, default="recurso"):
    name = re.sub(r"[^\w.\- ]", "_", name or "").strip(" .")
    return (name or default)[:120]
