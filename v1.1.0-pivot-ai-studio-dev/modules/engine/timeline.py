# modules/engine/timeline.py: leer y reconstruir la secuencia de Premiere vía FCP XML
# Exportar/importar XML es la vía "por lotes": cientos de cortes en segundos y funciona
# igual con muchos clips, clips recortados o desplazados.
import json
import math
import os
import xml.etree.ElementTree as ET

from modules.bridge import jsx_eval
from modules.action_silencios_xml import (  # utilidades XML ya probadas
    _rate_fps, _norm_media_path, _int_text, _sequence_end_frame, _apply_keep_frames,
    _resolve_transitions,
)


async def export_active_sequence(xml_path):
    res = await jsx_eval(f"exportActiveSequenceToXML({json.dumps(xml_path.replace(os.sep, '/'))});", timeout=120.0)
    if isinstance(res, dict) and res.get("error"):
        raise RuntimeError(f"Premiere no pudo exportar la secuencia: {res['error']}")
    if not os.path.exists(xml_path):
        raise RuntimeError("Premiere no generó el XML de la secuencia.")
    tree = ET.parse(xml_path)
    return tree


async def import_sequence(xml_path):
    res = await jsx_eval(f"importXMLSequence({json.dumps(xml_path.replace(os.sep, '/'))});", timeout=120.0)
    if isinstance(res, dict) and res.get("error"):
        raise RuntimeError(f"Premiere no pudo importar la secuencia: {res['error']}")
    return res


def sequence_fps(root):
    return _rate_fps(root.find(".//sequence"), 30.0)


def audio_track_clips(root, seq_fps):
    """{número de pista (1 = A1): [clip]} con clip = {path, ts, te, cin, cfps} en frames."""
    _resolve_transitions(root)
    file_paths = {}
    for f in root.iter("file"):
        fid, pu = f.get("id"), f.find("pathurl")
        if fid and pu is not None and pu.text:
            file_paths[fid] = _norm_media_path(pu.text)
    tracks = {}
    audio = root.find(".//sequence/media/audio")
    if audio is None:
        return tracks
    for idx, track in enumerate(audio.findall("track"), start=1):
        en = track.find("enabled")
        if en is not None and (en.text or "").strip().upper() == "FALSE":
            continue
        for ci in track.findall("clipitem"):
            en = ci.find("enabled")
            if en is not None and (en.text or "").strip().upper() == "FALSE":
                continue
            fe = ci.find("file")
            path = file_paths.get(fe.get("id"), "") if fe is not None else ""
            ts, te, cin = _int_text(ci.find("start")), _int_text(ci.find("end")), _int_text(ci.find("in"))
            if not path or ts is None or te is None or ts < 0 or te <= ts:
                continue
            tracks.setdefault(idx, []).append({"path": path, "ts": ts, "te": te, "cin": max(0, cin or 0),
                                               "cfps": _rate_fps(ci, seq_fps)})
    return tracks


def source_to_timeline(clip, ranges_src, seq_fps):
    """Rangos en segundos del archivo -> frames de la línea de tiempo dentro de ese clip.
    Redondeo conservador: nunca se recorta un frame de voz por redondeo."""
    ts, te, cin, cfps = clip["ts"], clip["te"], clip["cin"], clip["cfps"]
    ratio = (seq_fps / cfps) if cfps > 0 else 1.0
    out = []
    for a, b in ranges_src:
        ta = ts + (a * cfps - cin) * ratio
        tb = ts + (b * cfps - cin) * ratio
        if tb <= ts or ta >= te:
            continue
        ra = max(ts, int(math.ceil(ta - 1e-6)))
        rb = min(te, int(math.floor(tb + 1e-6)))
        if rb > ra:
            out.append((ra, rb))
    return out


def rebuild_with_keep(root, keep_frames, new_name=None):
    """Deja solo keep_frames (frames de timeline), uno tras otro. Devuelve la duración nueva."""
    if new_name:
        n = root.find(".//sequence/name")
        if n is not None:
            n.text = new_name
    return _apply_keep_frames(root, [(int(a), int(b)) for a, b in keep_frames])


def resolve_transitions(root):
    return _resolve_transitions(root)


def has_speed_changes(root):
    """True si algún clip tiene cambio de velocidad (timeremap): sus cortes no serían exactos."""
    for ci in root.iter("clipitem"):
        for eff in ci.iter("effectid"):
            if (eff.text or "").strip().lower() == "timeremap":
                return True
    return False


def sequence_end(root):
    return _sequence_end_frame(root)
