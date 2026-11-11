# modules/action_download.py: descarga recursos del Buscador e importa en Premiere (v1.1.0)
#
# Acepta:
#   /download https://...            (enlace directo, formato anterior)
#   /download stock:<base64-json>    (resultado del Buscador: {download, provider, type, title, id, ext,
#                                     author, license, page_url})
# Los recursos de Freepik se piden a su API en el momento de descargar (enlace firmado).
# Los ZIP (vectores, PSD) se descomprimen y se importan los archivos que Premiere acepta.
import base64
import json
import os
import sys
import time
import urllib.parse
import zipfile

import httpx

from modules.bridge import jsx_eval
from modules.config import BASE_DIR

IMPORTABLE = {".mp4", ".mov", ".m4v", ".mxf", ".avi", ".webm", ".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff",
              ".psd", ".ai", ".eps", ".mp3", ".wav", ".aif", ".aiff", ".m4a", ".ogg", ".flac"}
MAX_BYTES = 4 * 1024 ** 3  # 4 GB


def _fail(msg):
    print(f"❌ {msg}")
    sys.stdout.flush()
    sys.exit(1)


async def _downloads_dir(provider):
    base = os.path.join(os.path.expanduser("~"), "Documents")
    try:
        p = await jsx_eval("(function(){ var p = app.project.path; return p ? p : ''; })()")
        if isinstance(p, str) and len(p) > 3 and os.path.isdir(os.path.dirname(p)):
            base = os.path.dirname(p)
    except Exception:
        pass
    d = os.path.join(base, "Descargas_AI_Studio", provider or "otros")
    os.makedirs(d, exist_ok=True)
    return d


def _unique_path(folder, filename):
    root, ext = os.path.splitext(filename)
    path, n = os.path.join(folder, filename), 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{root}_{n}{ext}")
        n += 1
    return path


def _parse_item(arg):
    if arg.startswith("stock:"):
        try:
            item = json.loads(base64.b64decode(arg[6:]).decode("utf-8"))
        except Exception:
            _fail("No pude leer el recurso seleccionado.")
        return item
    url = arg.strip()
    return {"download": {"url": url}, "provider": "web", "type": "", "title": "", "ext": ""}


def _resolve_url(item):
    from modules import stock
    d = item.get("download") or {}
    if d.get("api") == "freepik":
        keys = stock.load_keys(BASE_DIR)
        key = keys.get("freepikAPI", "")
        if not key:
            _fail("Falta tu llave de Freepik en Ajustes API.")
        try:
            return stock.freepik_download_url(key, d.get("kind"), d.get("id"))
        except stock.StockError as e:
            _fail(str(e))
    url = d.get("url") or ""
    if not url.lower().startswith(("https://", "http://")):
        _fail("El enlace del recurso no es válido.")
    return url, ""


def _filename_for(item, url, server_name):
    from modules.stock import safe_filename
    if server_name:
        return safe_filename(server_name)
    path_name = os.path.basename(urllib.parse.unquote(urllib.parse.urlparse(url).path))
    ext = os.path.splitext(path_name)[1].lower() or ("." + item["ext"] if item.get("ext") else ".bin")
    title = item.get("title") or os.path.splitext(path_name)[0] or "recurso"
    title = " ".join(str(title).replace(",", " ").split()[:6])
    rid = str(item.get("id") or int(time.time())).split("-")[-1]
    return safe_filename(f"{item.get('provider', 'web')}_{title}_{rid}{ext}")


async def _import(path):
    res = await jsx_eval(f"importResourceFile({json.dumps(path.replace(os.sep, '/'))});", timeout=120.0)
    if isinstance(res, dict) and res.get("error"):
        return False, res["error"]
    return True, ""


def _save_credit(folder, item, files):
    """Para licencias que piden atribución (Creative Commons BY), deja el crédito listo para copiar."""
    lic = item.get("license") or ""
    if not item.get("author") and not item.get("attribution"):
        return
    line = item.get("attribution") or f"\"{item.get('title') or 'Recurso'}\" de {item.get('author')} ({lic}) {item.get('page_url', '')}"
    try:
        with open(os.path.join(os.path.dirname(folder), "CREDITOS.txt"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d')}  {', '.join(os.path.basename(x) for x in files)}\n    {line}\n")
    except OSError:
        pass
    if "BY" in lic.upper():
        print(f"📝 Esta licencia pide dar crédito: {line}")
        print("   (Guardado en Descargas_AI_Studio/CREDITOS.txt)")


async def handle_download(arg):
    item = _parse_item(arg)
    provider = item.get("provider") or "web"
    label = (item.get("title") or "recurso")[:60]
    print(f"📥 Descargando de {provider.capitalize()}: {label}...")
    url, server_name = _resolve_url(item)
    folder = await _downloads_dir(provider)
    save_path = _unique_path(folder, _filename_for(item, url, server_name))

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, read=180.0), follow_redirects=True,
                                     headers={"User-Agent": "PivotAIStudio/1.1"}) as client:
            async with client.stream("GET", url) as r:
                if r.status_code >= 400:
                    _fail(f"La galería respondió con un error al descargar ({r.status_code}).")
                total = 0
                tmp = save_path + ".part"
                with open(tmp, "wb") as f:
                    async for chunk in r.aiter_bytes(1024 * 256):
                        total += len(chunk)
                        if total > MAX_BYTES:
                            raise RuntimeError("el archivo supera 4 GB")
                        f.write(chunk)
        os.replace(tmp, save_path)
    except SystemExit:
        raise
    except Exception as e:
        try:
            os.remove(save_path + ".part")
        except OSError:
            pass
        _fail(f"No se pudo descargar: {e}")
    print(f"✅ Descargado ({total // 1024:,} KB)".replace(",", "."))

    # ZIP (vectores/PSD de Freepik): descomprimir y quedarse con lo que Premiere importa
    files = [save_path]
    if zipfile.is_zipfile(save_path):
        out_dir = os.path.splitext(save_path)[0]
        os.makedirs(out_dir, exist_ok=True)
        files = []
        with zipfile.ZipFile(save_path) as z:
            for m in z.infolist():
                name = os.path.basename(m.filename)
                if m.is_dir() or not name or name.startswith(".") or "__MACOSX" in m.filename:
                    continue
                if os.path.splitext(name)[1].lower() not in IMPORTABLE:
                    continue
                target = _unique_path(out_dir, name)
                with z.open(m) as src, open(target, "wb") as dst:
                    dst.write(src.read())
                files.append(target)
        if not files:
            print(f"⚠️ El ZIP no trae archivos que Premiere pueda importar (por ejemplo SVG). Quedó en: {out_dir}")
            return
        print(f"🗜️ ZIP descomprimido: {len(files)} archivo(s) importables.")

    imported = 0
    for p in files[:20]:
        if os.path.splitext(p)[1].lower() not in IMPORTABLE:
            continue
        ok, err = await _import(p)
        if ok:
            imported += 1
        else:
            print(f"⚠️ No se pudo importar {os.path.basename(p)}: {err}")
    if imported:
        print(f"🎉 {imported} archivo(s) importado(s) en la carpeta \"Recursos IA\" de tu proyecto.")
    else:
        print(f"⚠️ Descargado en {files[0]}. Arrástralo a Premiere manualmente.")
    _save_credit(folder, item, files)
