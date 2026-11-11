# ai_editor.py — Router principal de Pivot AI
# Cada función vive en su propio archivo dentro de modules/
# Este archivo solo lee los argumentos y despacha al módulo correcto.

import os
import sys
import asyncio
import time

# Inicializar config (UTF-8, API keys, clientes)
from modules.config import BASE_DIR
from modules.bridge import jsx_eval, get_active_sequence_info


class _FailureTracker:
    """v1.1.0: detecta si la tarea imprimió un error (❌) para terminar con código 1.
    Así el panel (y las estadísticas) saben que falló aunque el módulo no lo indique."""

    def __init__(self, stream):
        self._stream = stream
        self.failed = False

    def write(self, text):
        if "❌" in text:
            self.failed = True
        return self._stream.write(text)

    def __getattr__(self, name):
        return getattr(self._stream, name)


sys.stdout = _FailureTracker(sys.stdout)

async def main():
    prompt = sys.argv[1] if len(sys.argv) > 1 else "¿Qué quieres que haga?"
    selected_model = sys.argv[2] if len(sys.argv) > 2 else "openai"
    os.environ["PIVOT_MODEL"] = selected_model  # v1.1.0: lo lee modules/llm.py (multi IA)
    
    # ═══════════════════════════════════════════════════════════
    # VERIFICAR SI HAY UN FLUJO ACTIVO (state files)
    # Si existe algún state file, NO hacer intent mapping para
    # evitar que el input del usuario active otra función.
    # ═══════════════════════════════════════════════════════════
    reel_state_file = os.path.join(BASE_DIR, "reel_creator_state.json")
    recursos_state_file = os.path.join(BASE_DIR, "recursos_state.json")
    state_file = os.path.join(BASE_DIR, "silence_state.json")
    content_state_file = os.path.join(BASE_DIR, "content_state.json")
    method_state_file = os.path.join(BASE_DIR, "method_state.json")

    # ═══════════════════════════════════════════════════════════
    # INTERRUPCIÓN DE FLUJO INTELIGENTE: Si el usuario da una nueva
    # instrucción completa mientras estaba pendiente otro paso.
    # ═══════════════════════════════════════════════════════════
    if not prompt.startswith("/"):
        words = prompt.lower().strip().split()
        is_new_command = False
        
        # Si está en method_state y la respuesta no es A/T
        if os.path.exists(method_state_file):
            if prompt.strip().upper() not in ["A", "AUDIO", "T", "TEXTO", "TEXT", "CANCELAR", "CANCEL", "SALIR"] and len(words) >= 3:
                is_new_command = True
                
        # Si parece un comando nuevo por los verbos (ej: crea, extrae, divide, elimina)
        # v1.1.0: NO aplica durante los flujos de reel/recursos, donde el usuario describe
        # justo lo que quiere generar ("genera una imagen de...") y antes se perdía el paso.
        creative_flow = os.path.exists(reel_state_file) or os.path.exists(recursos_state_file)
        if not creative_flow and len(words) >= 3 and any(w in words for w in ["crea", "extrae", "divide", "elimina", "haz", "analiza", "genera"]):
            is_new_command = True

        # v1.1.0: "cancelar" siempre limpia cualquier flujo pendiente
        if prompt.strip().upper() in ["CANCELAR", "CANCEL", "SALIR"]:
            is_new_command = True

        # v1.1.0: un estado de más de 30 minutos se considera abandonado (p. ej. tras un cierre inesperado)
        for _f in [reel_state_file, recursos_state_file, state_file, content_state_file, method_state_file]:
            try:
                if os.path.exists(_f) and (time.time() - os.path.getmtime(_f)) > 30 * 60:
                    os.remove(_f)
            except OSError:
                pass
            
        if is_new_command:
            for f in [reel_state_file, recursos_state_file, state_file, content_state_file, method_state_file]:
                if os.path.exists(f):
                    try: os.remove(f)
                    except: pass

    has_active_flow = any(os.path.exists(f) for f in [
        reel_state_file, recursos_state_file,
        state_file, content_state_file, method_state_file
    ])

    # ═══════════════════════════════════════════════════════════
    # MAPEO DE INTENCIONES DE CHAT A ACCIONES NATIVAS
    # Solo se ejecuta si NO hay un flujo activo en curso.
    # ═══════════════════════════════════════════════════════════
    prompt_clean = prompt.lower().strip()
    import unicodedata
    prompt_normalized = "".join(
        c for c in unicodedata.normalize("NFD", prompt_clean)
        if unicodedata.category(c) != "Mn"
    )
    
    if prompt.startswith("/"):
        vars_file = os.path.join(BASE_DIR, "intent_vars.json")
        if os.path.exists(vars_file):
            try: os.remove(vars_file)
            except: pass

    chat_attachments = []
    if not prompt.startswith("/") and not has_active_flow:
        from modules.intent_router import parse_intent
        from modules.attachments import extract as _extract_attachments, describe as _describe_attachments
        import json

        # v1.1.0: archivos adjuntos (imagen, video, archivo) y herramientas nuevas desde el chat o la voz
        chat_attachments, clean_text = _extract_attachments(prompt)
        intent_data = await parse_intent(prompt, selected_model, _describe_attachments(chat_attachments) if chat_attachments else "")
        action = intent_data.get("action", "chat")
        from modules.chat_actions import handle as _handle_chat_action
        if await _handle_chat_action(intent_data, chat_attachments, clean_text, selected_model):
            sys.exit(0)
        if action == "silencios":
            prompt = "/action silencios"
        elif action == "chat" and chat_attachments:
            from modules.chat import handle_chat
            await handle_chat(clean_text, {}, selected_model, attachments=chat_attachments)
            sys.exit(0)
        elif action in ("resumen", "mejores"):
            # Guardar variables extraidas (ej. count) para que los modulos las lean
            vars_file = os.path.join(BASE_DIR, "intent_vars.json")
            with open(vars_file, "w") as f:
                json.dump(intent_data, f)
            prompt = f"/action {action}"
        else:
            prompt = intent_data.get("prompt", prompt)
    
    # ═══════════════════════════════════════════════════════════
    # INTERCEPCIÓN TEMPRANA: No necesitan secuencia activa
    # ═══════════════════════════════════════════════════════════
    
    # --- Descargas ---
    if prompt.startswith("/download "):
        from modules.action_download import handle_download
        url = prompt.split(" ", 1)[1].strip()
        await handle_download(url)
        sys.exit(0)
    

    # --- Generar Media desde Interfaz ---
    if prompt.startswith("/action generate_media_ui"):
        parts = prompt.split(" ", 2)
        if len(parts) >= 3:
            args_payload = parts[2]
            try:
                json_end_idx = args_payload.index("}") + 1
                json_str = args_payload[:json_end_idx]
                user_prompt = args_payload[json_end_idx:].strip()
                from modules.action_generate_media_ui import generate_media_ui
                await generate_media_ui(json_str, user_prompt)
            except Exception as e:
                print(f"❌ Error parseando generate_media_ui: {e}")
        sys.exit(0)
        
    # v1.1.0: la estrategia de YouTube no necesita una secuencia abierta
    if prompt.startswith("/action youtube"):
        from modules.action_youtube import handle_youtube_strategy
        await handle_youtube_strategy(prompt, {}, selected_model)
        sys.exit(0)

    if prompt.startswith("/action ideas_nicho"):
        from modules.action_youtube import handle_youtube_ideas
        await handle_youtube_ideas(prompt, selected_model)
        sys.exit(0)

    
    # --- Laboratorio IA v2 / Recursos IA (v1.1.0): imagen, video y voz con modelos vigentes ---
    if prompt.startswith("/action laboratorio"):
        from modules.laboratorio import run as run_lab
        await run_lab(prompt, selected_model)
        sys.exit(0)

    # --- Zooms automáticos v1.1.0: capas de ajuste con zoom en las frases interesantes ---
    if prompt.startswith("/action zooms_v2"):
        from modules.zooms import run as run_zooms
        await run_zooms(prompt, selected_model)
        sys.exit(0)

    # --- Multicámara IA v1.1.0 (une Multicámara Auto. y Testimonio Auto.) ---
    if prompt.startswith("/action multicam_v2"):
        from modules.multicam_v2 import run as run_multicam
        await run_multicam(prompt, selected_model)
        sys.exit(0)

    # --- Clips IA v1.1.0 (Reels, Hooks y Segmentos en un solo botón) ---
    if prompt.startswith("/action clips_ia"):
        from modules.clips_ia import run as run_clips
        await run_clips(prompt, selected_model)
        sys.exit(0)

    # --- Estructura IA v2 (v1.1.0): toda la secuencia, la IA arma el video por fragmentos ---
    if prompt.startswith("/action estructura_v2"):
        from modules.estructura_v2 import run as run_structure
        await run_structure(prompt, selected_model)
        sys.exit(0)

    # --- Estrategia IA v1.1.0 (une Estrategia IA y Estrategia de YouTube; menú de modos) ---
    if prompt.startswith("/action estrategia_v2"):
        from modules.estrategia import run as run_strategy
        await run_strategy(prompt, selected_model)
        sys.exit(0)

    # --- Kit de Publicación v1.1.0 (antes Contenido Redes): exporta la secuencia él mismo ---
    if prompt.startswith("/action kit_publicacion") or prompt.startswith("/action kit_regen"):
        from modules.kit_publicacion import run as run_kit
        await run_kit(prompt, selected_model)
        sys.exit(0)

    # --- Crear Reel con IA v2 (formulario del panel; no necesita secuencia) ---
    if prompt.startswith("/action crear_reel_v2"):
        from modules.reel_ia import run as run_reel
        await run_reel(prompt, selected_model)
        sys.exit(0)

    # --- Crear Reel con IA (flujo de 2 pasos, no necesita secuencia) ---
    if prompt.startswith("/action crear_reel_ia"):
        from modules.action_crear_reel import start_reel_flow
        start_reel_flow()
        sys.exit(0)
    
    # --- Estado: Crear Reel (paso 2 - usuario ya proporcionó el tema) ---
    if os.path.exists(reel_state_file) and not prompt.startswith("/action"):
        from modules.action_crear_reel import handle_reel_creation
        await handle_reel_creation(prompt)
        sys.exit(0)

    # --- Recursos IA (flujo interactivo de 3 pasos, no necesita secuencia activa) ---
    if prompt.startswith("/action recursos"):
        from modules.action_recursos import start_recursos_flow
        await start_recursos_flow(recursos_state_file)
        sys.exit(0)
        
    if os.path.exists(recursos_state_file) and not prompt.startswith("/action"):
        from modules.action_recursos import handle_recursos_state
        await handle_recursos_state(prompt, recursos_state_file)
        sys.exit(0)
    
    # ═══════════════════════════════════════════════════════════
    # CHAT GENERAL CON IA (no requiere secuencia activa)
    # Si no es un comando /action y no hay flujo activo, ir directo al chat
    # ═══════════════════════════════════════════════════════════
    if not prompt.startswith("/action") and not has_active_flow:
        from modules.chat import handle_chat
        await handle_chat(prompt, {}, selected_model)
        sys.exit(0)

    # ═══════════════════════════════════════════════════════════
    # OBTENER INFO DE LA SECUENCIA ACTIVA
    # ═══════════════════════════════════════════════════════════
    def log(msg):
        print(msg)
        sys.stdout.flush()

    info = await get_active_sequence_info()
    if not isinstance(info, dict):
        print(f"🎬 Analizando tu secuencia en Premiere...\n❌ Premiere respondió algo inesperado: {str(info)[:200]}")
        sys.stdout.flush()
        sys.exit(1)
    if isinstance(info, dict) and "error" in info:
        print(f"🎬 Analizando tu secuencia en Premiere...\n❌ Error de Premiere: {info['error']}")
        sys.stdout.flush()
        sys.exit(1)
        
    action_type = prompt.split()[1] if prompt.startswith("/action ") and len(prompt.split()) > 1 else ""
    is_action_without_ruta = action_type in ["silencios", "silencios_legacy", "multicam", "silencios_xml", "silencios_xml_v1", "estructura"]
    ruta = info.get("path")
    is_nested_sequence = info.get("isNestedSequence", False)
    if not is_action_without_ruta and not is_nested_sequence and (not ruta or not os.path.exists(ruta)):
        print(f"🎬 Analizando tu secuencia en Premiere...\n❌ Error: No se encontró el archivo de medios en {ruta}")
        sys.stdout.flush()
        sys.exit(1)
    if is_action_without_ruta or is_nested_sequence:
        intro_msg = f"🎬 Analizando tu secuencia en Premiere...\n✅ Secuencia activa lista: {info.get('seqName', 'Sin nombre')}"
    else:
        intro_msg = f"🎬 Analizando tu secuencia en Premiere...\n✅ Video encontrado: {info.get('name', 'Video')}"

        
    action_from_prompt = prompt.split(" ")[1] if prompt.startswith("/action ") else None
    needs_menu = False
    if action_from_prompt in ["reels", "hooks", "segmentos", "contenido", "mejores", "resumen"]:
        needs_menu = True
    elif os.path.exists(method_state_file) and not prompt.startswith("/action"):
        needs_menu = True
        
    if not needs_menu:
        print(intro_msg)
        sys.stdout.flush()
    
    # ═══════════════════════════════════════════════════════════
    # FLUJOS DE DOS PASOS — Estado local
    # ═══════════════════════════════════════════════════════════
    # (state_file, content_state_file, method_state_file ya declarados arriba)
    
    # ── MÉTODO A/T (siempre va primero, es el flujo más reciente) ──
    if os.path.exists(method_state_file) and not prompt.startswith("/action"):
        import json
        try:
            with open(method_state_file, "r") as f:
                state = json.load(f)
        except:
            state = {}
            
        action_name = state.get("waiting_for_method")
        ans = prompt.strip().upper()
        
        if ans not in ["A", "AUDIO", "T", "TEXTO", "TEXT"]:
            if "CANCEL" in ans or "SALIR" in ans:
                try: os.remove(method_state_file)
                except: pass
                vars_file = os.path.join(BASE_DIR, "intent_vars.json")
                if os.path.exists(vars_file):
                    try: os.remove(vars_file)
                    except: pass
                print(f"{intro_msg}\n\n🤖 Respuesta de Pivot AI:\n❌ Operación cancelada. Volviendo al menú principal.")
            else:
                action_labels = {"reels": "Extraer Reels", "hooks": "Extraer Hooks", "segmentos": "Segmentos", "contenido": "Contenido Redes", "mejores": "Mejores X Segundos", "resumen": "Resumen del Video"}
                label = action_labels.get(action_name, action_name)
                msg = f"""{intro_msg}

🤖 Respuesta de Pivot AI:
🎯 {label} — Elige el método de análisis:

📝 Escribe **'T'** → Análisis por TEXTO
   ✅ Rápido (unos segundos)
   ⚠️ Menos preciso en los cortes. Puede requerir pequeños ajustes manuales (~2 min de edición).
   📂 Se abrirá una ventana para que selecciones el archivo de transcripción (.txt/.srt).

🎙️ Escribe **'A'** → Análisis por AUDIO
   ✅ Más preciso. Detecta silencios, titubeos y hace cortes exactos.
   ⚠️ Más lento (puede tardar 1-3 minutos dependiendo de la duración del video).
   🔊 Usará el audio directamente de la secuencia activa.

❌ Escribe **'cancelar'** para abortar."""
                print(msg)
            sys.exit(0)
            
        use_text = (ans in ["T", "TEXTO", "TEXT"])
        try: os.remove(method_state_file)
        except: pass
        
        # Limpiar estados residuales de otros flujos para evitar conflictos
        for stale in [state_file, content_state_file]:
            if os.path.exists(stale):
                try: os.remove(stale)
                except: pass
        
        if action_name == "segmentos":
            from modules.action_segmentos import handle_segmentos
            await handle_segmentos(ruta, info, use_text)
        elif action_name == "reels":
            from modules.action_reels import handle_reels
            await handle_reels(ruta, info, use_text)
        elif action_name == "hooks":
            from modules.action_hooks import handle_hooks
            await handle_hooks(ruta, info, use_text)
        elif action_name == "contenido":
            from modules.action_contenido import start_content_flow
            await start_content_flow(ruta, info, use_text)
        elif action_name == "mejores":
            from modules.action_mejores import handle_mejores
            await handle_mejores(ruta, info, use_text)
        elif action_name == "resumen":
            from modules.action_resumen import handle_resumen
            await handle_resumen(ruta, info, use_text)
            
        sys.exit(0)
    
    # ── Silencios (limpieza de estado residual) ──
    if os.path.exists(state_file) and not prompt.startswith("/action"):
        # El flujo de silencios ahora es directo desde la UI (sin estado de 2 pasos).
        # Si hay un state file residual, limpiarlo.
        try: os.remove(state_file)
        except: pass
    
    # ── Contenido (paso 2) ──
    if os.path.exists(content_state_file) and not prompt.startswith("/action"):
        from modules.action_contenido import handle_content_response
        await handle_content_response(prompt)
        sys.exit(0)
    
    # ═══════════════════════════════════════════════════════════
    # ACCIONES RÁPIDAS (requieren secuencia activa)
    # ═══════════════════════════════════════════════════════════
    if prompt.startswith("/action "):
        action = prompt.split(" ")[1]
        
        if action in ["reels", "hooks", "segmentos", "contenido", "mejores", "resumen"]:
            import json
            
            # Verificar si el intent router ya proporcionó el método (texto/audio)
            vars_file = os.path.join(BASE_DIR, "intent_vars.json")
            intent_method = None
            intent_networks = None
            if os.path.exists(vars_file):
                try:
                    with open(vars_file, "r") as f:
                        iv = json.load(f)
                    intent_method = iv.get("method")
                    intent_networks = iv.get("networks")
                except:
                    pass
            
            # Si ya se especificó el método desde el chat, ejecutar directamente
            if action in ["reels", "hooks", "segmentos", "contenido", "mejores", "resumen"] and intent_method:
                use_text = (intent_method in ["text", "texto"])
                
                # Para contenido, procesar redes opcionalmente
                if action == "contenido" and intent_networks:
                    network_preselect_file = os.path.join(BASE_DIR, "content_network_preselect.json")
                    with open(network_preselect_file, "w") as f:
                        json.dump({"networks": intent_networks}, f)
                
                # No limpiar vars_file aquí; los módulos individuales (action_segmentos, action_reels) 
                # son responsables de leer vars_file (para extraer 'count', etc.) y luego eliminarlo.
                    
                if action == "segmentos":
                    from modules.action_segmentos import handle_segmentos
                    await handle_segmentos(ruta, info, use_text)
                elif action == "reels":
                    from modules.action_reels import handle_reels
                    await handle_reels(ruta, info, use_text)
                elif action == "hooks":
                    from modules.action_hooks import handle_hooks
                    await handle_hooks(ruta, info, use_text)
                elif action == "contenido":
                    from modules.action_contenido import start_content_flow
                    await start_content_flow(ruta, info, use_text)
                elif action == "mejores":
                    from modules.action_mejores import handle_mejores
                    await handle_mejores(ruta, info, use_text)
                elif action == "resumen":
                    from modules.action_resumen import handle_resumen
                    await handle_resumen(ruta, info, use_text)
                
                sys.exit(0)
            
            with open(method_state_file, "w") as f:
                json.dump({"waiting_for_method": action}, f)
            action_labels = {"reels": "Extraer Reels", "hooks": "Extraer Hooks", "segmentos": "Segmentos", "contenido": "Contenido Redes", "mejores": "Mejores X Segundos", "resumen": "Resumen del Video"}
            label = action_labels.get(action, action)
            msg = f"""{intro_msg}

🤖 Respuesta de Pivot AI:
🎯 {label} — Elige el método de análisis:

📝 Escribe **'T'** → Análisis por TEXTO
   ✅ Rápido (unos segundos)
   ⚠️ Menos preciso en los cortes. Puede requerir pequeños ajustes manuales (~2 min de edición).
   📂 Se abrirá una ventana para que selecciones el archivo de transcripción (.txt/.srt).

🎙️ Escribe **'A'** → Análisis por AUDIO
   ✅ Más preciso. Detecta silencios, titubeos y hace cortes exactos.
   ⚠️ Más lento (puede tardar 1-3 minutos dependiendo de la duración del video).
   🔊 Usará el audio directamente de la secuencia activa.

❌ Escribe **'cancelar'** para abortar."""
            print(msg)
            sys.exit(0)
            
        if action == "diarize":
            from modules.action_diarize import handle_diarize
            await handle_diarize(ruta, info)
            sys.exit(0)
            
        elif action == "silencios":
            # v1.1.0: "quita los silencios" escrito en el chat usa el motor nuevo con umbral automático
            from modules.engine.silence import run as run_silence_v2
            await run_silence_v2(prompt, info.get("seqName", "Secuencia"))
            sys.exit(0)

        elif action == "silencios_legacy":
            from modules.action_silencios import handle_silence_action
            await handle_silence_action(prompt, ruta)
            sys.exit(0)
            
        elif action == "silencios_xml":
            # v1.1.0: motor nuevo (umbral automático, varios clips/pistas, precisión por palabras)
            from modules.engine.silence import run as run_silence_v2
            await run_silence_v2(prompt, info.get("seqName", "Secuencia"))
            sys.exit(0)

        elif action == "silencios_xml_v1":
            # versión anterior, por si hace falta comparar
            from modules.action_silencios_xml import handle_silence_xml_action
            await handle_silence_xml_action(prompt, ruta, info.get("seqName", "Secuencia"))
            sys.exit(0)

        elif action == "multicam":
            from modules.action_multicam import handle_multicam
            await handle_multicam(prompt, info)
            sys.exit(0)
            
        elif action == "youtube":
            from modules.action_youtube import handle_youtube_strategy
            await handle_youtube_strategy(prompt, info, selected_model)
            sys.exit(0)
            
        elif action == "estrategia_ia":
            from modules.action_estrategia_ia import handle_estrategia_ia
            await handle_estrategia_ia(ruta, info, selected_model)
            sys.exit(0)

        elif action == "estructura":
            from modules.action_estructura import handle_estructura
            await handle_estructura(info)
            sys.exit(0)

        elif action == "badtakes":
            print("♻️ Analizando tomas falsas (Bad Takes).")
            print("Revisaré el Transcript nativo en busca de oraciones repetidas o titubeos. Aplicaré Ripple Delete para colapsar y dejar únicamente el último intento correcto de cada frase.")
            sys.exit(0)
    
    # ═══════════════════════════════════════════════════════════
    # CHAT GENERAL CON IA
    # ═══════════════════════════════════════════════════════════
    from modules.chat import handle_chat
    await handle_chat(prompt, info, selected_model)

def _log_unexpected_error():
    """Guarda el detalle técnico en ~/.pivot/last_error.log (no en el chat)."""
    import traceback
    try:
        log_dir = os.path.join(os.path.expanduser("~"), ".pivot")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "last_error.log"), "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + " ".join(sys.argv[1:2])[:300] + "\n\n")
            traceback.print_exc(file=f)
    except Exception:
        pass


if __name__ == "__main__":
    exit_code = 0
    try:
        asyncio.run(main())
    except SystemExit as e:
        exit_code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except KeyboardInterrupt:
        exit_code = 1
    except Exception as e:
        _log_unexpected_error()
        print(f"❌ Error inesperado: {e}\n(Detalle técnico guardado en ~/.pivot/last_error.log)")
        exit_code = 1
    try:
        from modules import llm as _llm
        asyncio.run(_llm.cleanup_uploads())
    except Exception:
        pass
    if exit_code == 0 and getattr(sys.stdout, "failed", False):
        exit_code = 1
    sys.stdout.flush()
    sys.exit(exit_code)

