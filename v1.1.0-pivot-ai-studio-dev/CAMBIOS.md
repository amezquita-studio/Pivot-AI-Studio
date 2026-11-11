# Pivot AI Studio: registro de cambios

## v1.1.0-dev, fase 0 y 1 (3 nov 2026)
Copia de trabajo creada desde v1.0.0 (el original no se tocó). Respaldo: v1.0.0-pivot-ai-studio/_backups/.

### Fase 0: orden
- 86 scripts de parches de la raíz movidos a _archivo/parches_raiz/ (no se borró nada).
- 11 archivos de parches del panel movidos a _archivo/parches_panel/.
- Herramientas DaVinci / MCP movidas a experimental/davinci_mcp/ (no las usa el panel).
- Añadidos .gitignore, .env.example y google_oauth_client.example.json.
- Manifest DEV: id com.pivotai.premieremcp.dev, menú "Pivot AI Studio DEV", versión 1.1.0. Etiqueta del panel: v1.1.0-dev.

### Fase 1: seguridad
- main.js: eliminado cors() abierto. El bridge rechaza peticiones con cabecera Origin (páginas web) y con Host distinto de 127.0.0.1/localhost.
- main.js: /execute exige X-Pivot-Token. El token vive en ~/.pivot/bridge_token y se pasa a Python por variable de entorno.
- main.js: puerto configurable con premiere-mcp-bridge/bridge.config.json (DEV usa 3201, el original sigue en 3200).
- main.js: límite de cuerpo JSON subido a 50 MB (secuencias con muchos cortes).
- config.py / bridge.py: usan puerto y token; mensaje claro si el token falla.
- config.py: salida UTF-8 línea a línea (el progreso aparece en vivo).
- yt_auth.py: credenciales OAuth fuera del código, en google_oauth_client.json.
- auto_diarization.py: token de HuggingFace fuera del código, en .env (HF_TOKEN).
- Verificado: sintaxis JS y Python; prueba del bridge (sin token 401, web 403, rebinding 403, correcto 200).

## v1.1.0-dev, fase 2: errores (3 nov 2026)

### Funciones que estaban rotas
- Multicámara y Testimonio: applyMulticamCuts añadida a hostscript.jsx (solo existía en el .js que Premiere no carga), con validación de pistas y limpieza de puntos de entrada/salida aunque haya error. El botón llamaba a sendMessage() (no existe): ahora handleSend().
- Multicámara/Testimonio: la transcripción viaja en un archivo temporal (antes en base64 por la línea de comandos, fallaba con textos grandes y unquote corrompía caracteres). Tiempos: "HH:MM:SS.mmm" ya no se confunde con fotogramas; fps real de la secuencia (bridge.py).
- Generar audio (Recursos IA): usaba un modelo que no genera voz; ahora gemini-2.5-flash-preview-tts.
- Veo: duración 8 s y solo 16:9 o 9:16 (los valores anteriores no son válidos).
- Imágenes: ID corregido gemini-3-pro-image-preview y imagen-4.0-generate-001 como respaldo. intent_router: gpt-3.5-turbo a gpt-4o-mini.
- Reels: un reel que empieza en el segundo 0 ya no se descarta.
- Eliminar Silencios (versión normal): los silencios más cortos que 2x el margen ya no duplican el audio.
- experimental: quitado beginUndoGroup (API de After Effects) e insertClip con "12.5s".

### Comunicación con Premiere (seguridad y robustez)
- Nuevo protocolo [JSX_CALL]: Python envía {"fn", "args"} en JSON (modules/utils.emit_jsx) y el panel solo ejecuta funciones de una lista permitida, escapando cada argumento. Antes se ejecutaba como código todo lo que viniera después de "[JSX]", y las comillas, barras o saltos de línea en un tema rompían el comando. Migrados: reels, segmentos, hooks, mejores, diarize, youtube, estrategia_ia, creator.
- Multicam/testimonial: argumentos con json.dumps doble.
- importResourceFile: ruta escapada correctamente.

### Panel
- Texto de la IA, de Premiere y de APIs externas escapado antes de mostrarse (con Node activo, inyectar HTML equivalía a ejecutar código). Tarjetas de recursos con URLs validadas.
- Una sola tarea a la vez (antes dos clics lanzaban dos procesos que se pisaban). Error claro si Python no arranca. Límite de 30 min por tarea. Los procesos se cierran al recargar el panel.
- Dictado: se quitó voice_input.js (el botón grababa con dos sistemas a la vez). Salida UTF-8 (tildes), errores ya no se envían como mensaje, archivo temporal único.
- DNS de respaldo: el certificado TLS ahora siempre se verifica. Tiempo límite de 20 s en peticiones de licencia.
- Ruta PATH correcta en Mac. Caracteres rotos corregidos. Texto de ayuda "Google Pivot AI" a "Google AI Studio". alert() de Freepik sustituido por mensaje en el chat.

### Python
- modules/utils.py: emit_jsx, parse_time, extract_json, read_text_file, wait_gemini_file, load_transcript_arg.
- Espera de Gemini con límite de 10 min en 8 módulos (antes podía quedarse colgado para siempre).
- search_proxy: tiempo límite de 25 s por petición.
- ai_editor: las frases con "crea/genera/haz" ya no borran el flujo de Reel o Recursos en curso; "cancelar" limpia cualquier flujo; estados de más de 30 min se descartan.

### Instalador
- Ya no borra config.json, license.json, yt_tokens.json ni .env al reinstalar.
- Quita el junction de CEP sin seguirlo (Remove-Item -Recurse sobre un junction en PowerShell 5 puede borrar la carpeta de destino).
- No empaqueta _archivo, _backups, experimental, estados ni temporales. install.ps1 con BOM.
- OJO: antes de construir el instalador de venta, devolver el manifest al id de producción (com.pivotai.premieremcp).

### Pendiente (siguientes fases)
- Licencia: hoy falla abierta (cualquier error da acceso) y solo se valida en la interfaz.
- Google Tag Manager y Microsoft Clarity cargan en el panel con acceso a Node y graban la sesión.
- Reels/Hooks/Segmentos/Mejores suponen un solo clip en V1 (usar el mapa XML de silencios_xml).
- Crear Reel con IA: música (Pixabay no tiene API de música), video Veo real, keyframes Ken Burns en tiempo de clip, volumen en dB.
- Borrar archivos subidos a Gemini; getPythonPath más robusto (py launcher); manejadores de error en los demás procesos.

## v1.1.0-dev, fase 2b: instalación DEV, licencia y estadísticas (3 nov 2026)

### Instalación del panel DEV
- INSTALAR_PIVOT_DEV.bat (doble clic): enlaza premiere-mcp-bridge en %APPDATA%\Adobe\CEP\extensions\com.pivotai.premieremcp.dev, activa PlayerDebugMode (CSXS 9 a 16) y lista las extensiones enlazadas. No toca el Pivot normal ni borra archivos.
- QUITAR_PIVOT_DEV.bat: quita solo el enlace DEV.
- (mklink no funciona en PowerShell: es un comando de cmd. Los .bat lo resuelven.)

### Licencia: falla cerrada con gracia sin conexión
- Sin licencia válida se bloquea todo el plugin (LICENSE_LOCK_ALL = true en main.js; en false vuelve al modelo gratis + premium).
- El panel arranca bloqueado hasta verificar (antes quedaba abierto mientras tanto).
- Sin internet o con Freemius caído: 7 días de uso desde la última verificación correcta (LICENSE_GRACE_DAYS). Fechas futuras no cuentan.
- Si la consulta devuelve error HTTP, se reintenta reactivando el mismo equipo antes de decidir.
- Solo una respuesta explícita (cancelada o expirada) borra la licencia guardada.
- Los comandos escritos a mano (/action ...) también se bloquean, no solo los botones.
- Revisión automática cada 6 horas. Aviso en la ventana de licencia con los días de gracia restantes.
- Licencias guardadas antes de v1.1.0: la gracia empieza el primer día que se abre esta versión.

### Estadísticas
- Retirados Google Tag Manager, Microsoft Clarity y el script remoto de Freemius Checkout (código remoto con acceso a Node; Clarity grababa la pantalla del panel).
- Nuevo trackEvent() en main.js con GA4 Measurement Protocol desde Node: eventos panel_open, tool_used {tool}, tool_result {tool, ok, seconds}. Solo nombres de herramientas, versión y sistema.
- Casilla "Compartir estadísticas anónimas de uso" en Ajustes (activada por defecto).
- Para que funcione falta pegar el secreto de Measurement Protocol en PIVOT_ANALYTICS.ga4ApiSecret.

### Verificado
- Panel cargado en Chromium con Node simulado: sin errores al arrancar, 11 de 11 botones bloqueados sin licencia, no se lanza Python sin licencia, el flujo [JSX_CALL] y el escape HTML funcionan.
- 10 escenarios de licencia simulados (válida, cancelada, expirada, sin red 2 y 9 días, error HTTP con y sin reactivación, fecha manipulada).

## Limpieza de copias antiguas (4 nov 2026)
- Borradas (a pedido del usuario): 01-backup-pivot-ai-studio, pivot-IA VFX base, v1.0.0-pivot-ai-VFX, v1.0.0-pivot-ai-studio-davinci, v1.0.0-pivot-ai-studio-editor, v1.0.2-pivot-ai-studio, completo-pivot-ai-studio.zip, v1.0.0-pivot-ai-studio.zip, v1.0.2-pivot-ai-studio.zip, test_spawn*.js (vacíos). Unos 8,8 GB.
- Antes se rescató todo su código (1.613 archivos, sin llaves ni binarios) en v1.0.0-pivot-ai-studio/_backups/historial_versiones_antiguas.zip (3,8 MB).
- createZXP.js y generate-certs.js (firma de extensiones) movidos a tools/.
- No se tocaron: v1.0.0-pivot-ai-studio, v1.1.0-pivot-ai-studio-dev ni las carpetas davinci-code-studio.
- INSTALAR_PIVOT_DEV.bat ahora también repara el Pivot normal: quita enlaces rotos y enlaza com.pivotai.premieremcp a v1.0.0-pivot-ai-studio si hace falta.

## Fase 3, paso 1: motor común + Eliminar Silencios v2 (4 nov 2026)
Nuevo paquete modules/engine/ (base de Estructura, Reels, Hooks y Editar con IA):
- intervals.py: operaciones con rangos (unir, restar, intersectar).
- media.py: FFmpeg (incluido o del sistema, sin ventanas negras), caché en ~/.pivot/cache, carpetas temporales únicas, extracción de audio para transcribir.
- audio.py: detección de silencios con caché y umbral automático (ruido de fondo vs. voz de cada archivo).
- transcript.py: transcripción palabra por palabra (API de OpenAI, faster-whisper o Whisper local) con caché; lista de muletillas.
- timeline.py: exportar/importar la secuencia por FCP XML, clips por pista de audio, conversión archivo -> línea de tiempo, reconstrucción.
- silence.py: Eliminar Silencios v2.

Eliminar Silencios v2 (el botón usa ahora este motor; la versión anterior queda como /action silencios_xml_v1):
- Umbral automático por archivo (casilla activada por defecto en el panel de ajustes).
- Funciona con varios clips y varios archivos en la secuencia (antes solo el archivo del primer clip de V1).
- Varias pistas de micrófono (--pistas 1,2 o todas): solo corta cuando todas callan. Por defecto A1.
- Precisión por palabras (casilla): nunca corta dentro de una palabra.
- Quitar muletillas (casilla): eh, mmm, um... (Whisper a veces ya las omite al transcribir).
- No deja fragmentos diminutos entre cortes.
- Caché: repetir con otros ajustes sobre el mismo video es casi instantáneo.
- La secuencia original no se toca; se crea "Sin silencios - <nombre>".
Verificado con audio sintético (umbral, silencios, márgenes, palabras, muletillas, multipista) y con un XML real exportado por Premiere (reconstrucción correcta de pistas).

## Multi IA y nuevo editor de silencios (4 nov 2026)

### Multi IA (Gemini, Claude, ChatGPT)
- Nuevo modules/llm.py: una sola puerta para pedir texto a la IA. El desplegable del panel decide el proveedor (variable PIVOT_MODEL); si falta su llave se usa otro disponible y se avisa en el chat.
- Claude y ChatGPT no escuchan audio: cuando el módulo usa audio, llm.py lo transcribe palabra por palabra (motor) y envía la transcripción con tiempos. Con Gemini todo sigue igual.
- Migrados: chat, router de intenciones, Extraer Reels, Hooks, Segmentos, Mejores momentos, Resumen, Estrategia IA, Diarización, Contenido Redes, Estructura, YouTube (estrategia e ideas) y el guion de Crear Reel. Antes la opción ChatGPT del chat nunca se usaba (el desplegable enviaba "chatgpt" y el código esperaba "openai").
- Siguen necesitando Gemini: generar imágenes, video (Veo), voz de Gemini y Miniatura.
- Modelos por defecto: Claude Sonnet 5.5 / Haiku 5.5, Gemini 2.5 Pro / Flash, GPT-4o / 4o-mini. Cambiables en config.json (claudeModel, claudeFastModel, geminiModel, geminiFastModel, openaiModel, openaiFastModel).

### Editor de silencios v2 (panel)
- Forma de onda REAL del audio de la secuencia (primer clip de A1), leída con FFmpeg al abrir el editor.
- En rojo, en vivo, lo que se va a eliminar con los ajustes actuales; en amarillo el margen de respiración.
- Reproducir el fragmento, con opción "Escuchar sin silencios" que salta los cortes.
- Barra para recorrer todo el audio (también con la rueda del ratón).
- Resumen: cuánto se elimina, en cuántos cortes y la duración final.
- Umbral: arrastrando la línea punteada o con el deslizador; en automático muestra ruido, voz y umbral calculado.
- Interruptores rediseñados: Umbral automático, Precisión por palabras, Quitar muletillas. Los ajustes se recuerdan.
- Se adapta a paneles estrechos.
- hostscript.jsx: nueva función getSilencePreviewSource().

## Revisión completa (5 nov 2026)
Tres revisiones independientes (motor y núcleo Python, módulos de acción, panel/hostscript/instaladores). Corregido:

### Motor y núcleo
- Clips con transiciones: Premiere los exporta con inicio/fin -1 y la secuencia sin silencios salía con el video sin cortar y desincronizado. Ahora se calcula el punto de corte real y se quitan las transiciones de la copia (se avisa en el chat). Aviso si hay clips con cambio de velocidad.
- Errores claros: ai_editor.py tiene un manejador general; el detalle técnico va a ~/.pivot/last_error.log y el chat muestra solo el mensaje. Si una tarea imprime un error (❌) termina con código 1 (antes muchas fallaban "con éxito").
- Archivos subidos a Gemini se borran al terminar cada tarea. Temporales de transcripción y silencios se borran. La caché de análisis se limpia sola (30 días).
- Lectura de JSON de la IA robusta (texto o llaves antes del JSON, bloques ```json), usada en todos los módulos.
- Límite de respuesta de Claude/ChatGPT según lo que pide cada módulo (antes 8192 fijo); aviso si la respuesta se corta. Varios modelos de respaldo de Claude. Compatibilidad con modelos o-series/gpt-5 de OpenAI. geminiModel de config.json ahora se respeta.
- Transcripción: el audio solo va a la API de OpenAI si ChatGPT es la IA elegida o no hay motor local (configurable con transcribeMode en config.json). Una palabra vacía ya no descarta toda la transcripción.
- "Quita los silencios" escrito en el chat usa el motor nuevo. Estrategia de YouTube funciona sin secuencia abierta. Respuesta inesperada de Premiere ya no rompe el arranque.
- parse_time rechaza valores negativos, nan o inf.

### Módulos
- Mejores momentos y Resumen en modo texto fallaban con Claude/ChatGPT: corregido.
- Separar oradores exige Gemini (con Claude se inventaba los cambios de orador).
- Extraer Reels: ya no inventa reels si la IA no eligió ninguno; si eligió menos, avisa cuántos se repartieron automáticamente. Respeta la cantidad pedida (antes máximo 15). Cantidades del chat validadas (Reels y Segmentos).
- Descargas: el nombre de archivo de una URL ya no puede inyectar código en Premiere.
- Transcripciones .txt/.csv en UTF-16 o cp1252 se leen bien (6 módulos).
- Veo con límite de 10 minutos; bucle de Crear Reel con tope de seguridad. Estructura limita el texto según la IA.

### Panel y hostscript
- Puerto ocupado: comprueba que lo tenga un bridge de Pivot con el mismo token (antes asumía que sí).
- Multicámara: el audio original se coloca al final para que no lo pise el audio de las cámaras.
- Ayuda: los textos vuelven a mostrarse con formato y enlaces.
- Editor de silencios: decodifica a 16 kHz estéreo en streaming (memoria constante) y calcula igual que el motor (verificado: mismo umbral y mismos cortes). Al cambiar de video ya no reproduce el audio anterior. Errores visibles.
- Al cancelar o agotar el tiempo se cierran también FFmpeg/Whisper (taskkill /T en Windows); mensaje claro de tiempo agotado.
- Licencia: la clave no se borra por expiración (renovación tardía o reloj adelantado); la gracia por migración solo se da una vez; parámetros codificados en la URL. Bloqueo total también para búsqueda y dictado.
- Comparación del token sin excepciones; un segundo [JSX_CALL] ya no aparece en el chat; datos de YouTube Analytics escapados; estadísticas solo con nombres de herramientas válidos; updateDropdowns accesible.
- .bat: findstr literal (/L), limpia un enlace DEV roto antes de recrearlo; QUITAR detecta enlaces rotos.

### Pendiente conocido (siguientes fases)
- Reels/Hooks/Segmentos/Mejores/Resumen/Estrategia siguen suponiendo un solo clip en V1 (se resolverá al pasarlos al motor).
- Separar oradores usa el archivo completo sin recorte del clip.
- Varias pistas de micrófono grabadas como canales de un mismo archivo se analizan juntas.
- hostscript restaura in/out de los clips del proyecto como vacíos en lugar de su valor anterior.

## Buscador de recursos v2 (5 nov 2026)
- Nuevo modules/stock.py: un solo formato de resultados para todas las galerías.
- Galerías y tipos (según lo que permite cada API):
  - Pexels: videos y fotos (fotos en resolución original).
  - Pixabay: videos, fotos, ilustraciones y vectores (la resolución completa requiere cuenta aprobada por Pixabay; si no, 1280 px).
  - Freepik: fotos, vectores, PSD, iconos (PNG 512) y videos. La descarga se pide a su API en el momento (enlace firmado); los Premium dependen del plan (límite de 100 descargas/día en planes Premium). Prueba el dominio de Freepik y, si no responde, el nuevo de Magnific.
  - Openverse (nuevo, sin llave): fotos y audio con licencias Creative Commons de uso comercial.
  - Freesound (nuevo, llave en Ajustes): efectos de sonido (se descarga la vista previa MP3 de alta calidad; el original exige OAuth).
- Panel: barra de búsqueda nueva, galerías con indicador de llave, tipos según la galería, filtros de formato (horizontal/vertical/cuadrado) y licencia (Freepik), tarjetas con duración, resolución, autor y licencia, vista previa de video al pasar el ratón, reproductor para audio, botón para ver el recurso en su web, "Cargar más" solo si hay más páginas, aviso con acceso directo a Ajustes si falta una llave. Recuerda la última galería y tipo.
- Las llaves ya no viajan por la línea de comandos: Python las lee de config.json.
- Descargas: nombre de archivo legible y único (no sobrescribe), descarga por partes con límite de 4 GB, ZIP de vectores/PSD descomprimido e importado (solo formatos que Premiere acepta), importación en la carpeta "Recursos IA" del proyecto, archivos ordenados por galería en Descargas_AI_Studio.
- Licencias que piden atribución (CC BY): el crédito se muestra en el chat y se guarda en Descargas_AI_Studio/CREDITOS.txt.
- Ajustes: nueva llave de Freesound. Guardar ajustes ya no borra las opciones extra de config.json (claudeModel, transcribeMode, etc.).
- Se retiró "Añadir galería por URL" (no funcionaba con ninguna API real).

## Chat y panel de YouTube (5 nov 2026)
- Chat: los textos largos ya no se salen de la pantalla (saltos de línea automáticos en las burbujas).
- Chat: los comandos internos se muestran con un texto legible ("📥 Importar foto de Pexels: ...", "📊 Estrategia de YouTube para mi video") en vez del código; así tampoco aparece la llave de YouTube en el chat.
- YouTube, pastilla: avatar, nombre, suscriptores y tendencia de vistas (28 días vs. 28 anteriores).
- YouTube, panel nuevo con pestañas:
  - Cabecera con avatar (verde si Analytics está conectado), @usuario, botones Abrir canal, Actualizar y Cerrar; tarjetas de suscriptores, vistas totales y videos.
  - Resumen: últimos 28 días con comparación (vistas, horas, suscriptores netos, me gusta, comentarios, compartidos), duración media, % del video visto, gráfica de vistas por día y resumen del último año.
  - Contenido: últimas 8 publicaciones con miniatura, tipo (Video/Short/Directo), vistas, me gusta, comentarios y fecha (clic abre en YouTube); mezcla de tipos; videos que más suscriptores trajeron.
  - Audiencia: suscritos vs. no suscritos, edad, países con bandera y nombre en español, fuentes de tráfico traducidas, dispositivos.
  - Conectar Analytics sin ventanas emergentes (mensajes dentro del panel, límite de 5 minutos).
  - Datos en caché: el panel se muestra al instante y se actualiza solo si pasaron más de 30 minutos.
  - El panel no se sale de la ventana; se cierra con Esc o clic afuera.
- search_proxy (YouTube Analytics): serie diaria y comparación de 28 días, me gusta/comentarios/compartidos, % visto, últimas publicaciones con estadísticas, Shorts hasta 3 minutos (regla de YouTube desde oct 2024), números sin formato y @usuario del canal.

## Conexión con YouTube: error de DNS (6 nov 2026)
- Error reportado: "Failed to resolve 'youtubeanalytics.googleapis.com' ([Errno 11001] getaddrinfo failed)" al conectar el canal.
- Nuevo modules/netfix.py: si el DNS del sistema no encuentra un dominio, Python pregunta la IP por DNS sobre HTTPS (Cloudflare 1.1.1.1, Google 8.8.8.8) y se conecta igual; el certificado HTTPS se sigue validando con el nombre real.
- Activado en search_proxy.py (YouTube y buscador), yt_auth.py (inicio de sesión de Google) y en todos los módulos (modules/config.py).
- Mensajes de error de red claros (DNS, tiempo agotado, certificado) en lugar del texto técnico.

## Botón + : personalizar panel (6 nov 2026)
- El botón + (antes deshabilitado, "Próximamente") abre "Personaliza tu panel".
- Interruptores para mostrar u ocultar cada herramienta de IA (Crear Reel, Estrategia, Estructura, Laboratorio, Extraer Reels, Eliminar Silencios, Multicámara, Testimonio, Contenido Redes, Hooks, Segmentos, Miniatura) y cada elemento de la barra de escritura (buscador, YouTube, cargar imagen, cargar video, adjuntar, dictado).
- La lista se arma sola a partir de los botones del panel: una herramienta nueva aparece automáticamente.
- "Todas" por grupo, "Mostrar todo", contador de elementos visibles. Se cierra con Esc o clic afuera.
- Se recuerda en el equipo. Si se ocultan todas las herramientas, aparece un aviso con un enlace para mostrarlas.

## Eliminar Silencios: velocidad (v1.1.0)
- Causa principal de la lentitud: el interruptor "Precisión por palabras" no se podía apagar si "Quitar muletillas" estuvo activo alguna vez (el panel la volvía a encender en cada cambio). Con precisión, cada corrida transcribe todo el audio con Whisper, que en CPU tarda minutos.
- Arreglado: la precisión se apaga normalmente; al apagarla también se apaga muletillas. Al activar muletillas se activa la precisión (la necesita). La descripción del interruptor avisa que es más lento.
- Análisis de audio en una sola lectura (numpy): picos cada 10 ms y RMS cada 50 ms guardados en caché (~/.pivot/cache/levels_v1_*.npz). Antes eran dos lecturas completas (umbral automático + silencedetect) y otra más cada vez que cambiaba el umbral. Si numpy falla, usa el método anterior.
- Cronómetro en el chat: exportar secuencia, analizar cada archivo, transcribir e importar, para ver dónde se va el tiempo.
- Copia de seguridad de los archivos tocados en _archivo/backup_silencios_*.

## Eliminar Silencios: cortes más limpios (v1.1.0)
- Nuevo control "Limpieza de ruidos" (Apagada / Normal / Fuerte, por defecto Normal; argumento --limpieza 0|1|2). Respiraciones, clics, golpes y colas de sonido entre frases cuentan como silencio. Antes un clic de 10 ms partía un silencio en trozos más cortos que el mínimo y no se cortaba nada. Fuerte puede cortar voz muy baja.
- Sin margen de respiración en el inicio y el final de cada archivo: dejaba trocitos de 3 frames de silencio en el borde de cada clip.
- Umbral automático al menos 6 dB sobre el ruido, y nivel de voz compartido entre los clips de la secuencia (un clip casi sin voz ya no queda con un umbral pegado al ruido).
- La vista previa del panel usa la misma lógica (sv2SmartQuiet) que el motor (smart_silences).
- Respaldo en _archivo/backup_silencios2_*.

## Revertido: limpieza de ruidos (6 nov)
- El usuario vio que cortaba palabras a la mitad. Se restauró la versión anterior de Eliminar Silencios (la rápida que funcionaba: precisión desactivable, una sola lectura de audio, cronómetro).
- La versión descartada queda guardada en _archivo/descartado_limpieza_ruidos_20261106 por si se retoma con otro enfoque.

## Crear Reel con IA v2 (6 nov)
- Nuevo módulo modules/reel_ia.py (acción /action crear_reel_v2 @file:<json>). El botón "Crear Reel con IA" abre un formulario: guion/tema/especificaciones, video o imágenes, fuente (IA o bancos gratis), voz, estilo de voz, música (IA, libre o ninguna), estilo de música y estilo visual. Se recuerdan los ajustes.
- Flujo: guion por escenas con la IA elegida en el panel (8 a 12 escenas, pausas <short pause>/<long pause>) → voz por escena (Gemini TTS gemini-3.8-flash-tts con estilo; respaldos gemini-3.1-flash-tts-preview y gemini-2.5-flash-preview-tts; ElevenLabs si hay llave) → duración forzada a 40-60 s (reescritura del guion, pausas y velocidad ±12 %) → un visual por escena, cambia justo cuando cambia la idea → música → título → FCP XML 1080x1920 importado de una vez.
- Visuales: video IA con Gemini Omni (gemini-omni-1.1-flash; Veo se apagó el 22 oct 2026) con respaldo imagen IA animada y luego bancos; imágenes IA (gemini-3.1-flash-image, respaldo gemini-2.5-flash-image) con movimiento de cámara; o solo bancos gratis (Pexels, Pixabay, Freepik, Openverse) reutilizando modules/stock.py. Créditos en CREDITOS.txt.
- Música: Lyria (lyria-3.5, respaldo lyria-3-clip-preview), o libre (Freesound/Openverse). Se ajusta al largo, entra y sale suave y baja sola cuando habla la voz (sidechain).
- Secuencia: V1 escenas, V2 título animado con transparencia, A1 voz, A2 música. Archivos en Documentos/Descargas_AI_Studio/Reels IA/<titulo_fecha>/ (también guion.txt). Modelos configurables en config.json: reelTtsModel, reelImageModel, reelVideoModel, reelMusicModel.
- Botón "Zooms automáticos" (por ahora muestra "muy pronto") y aparece en el panel (+) para mostrarlo u ocultarlo.
- El flujo anterior por chat (action_crear_reel.py) sigue intacto. Respaldo en _archivo/backup_reel_*.

## Kit de Publicación (antes Contenido Redes) (6 nov)
- Nuevo módulo modules/kit_publicacion.py (/action kit_publicacion y /action kit_regen, con @file:<json>). El botón ahora se llama "Kit de Publicación" y abre un formulario: redes (YouTube, Shorts, Instagram, TikTok, Facebook, X, LinkedIn, Threads), analizar la secuencia o subir una transcripción (.srt/.vtt/.txt), pistas (A1 o todas), motor de transcripción (automático, Gemini, OpenAI Whisper API, local), idioma, tono, objetivo, palabras clave, público, llamada a la acción, marca y emojis.
- Analiza el audio de la SECUENCIA EDITADA (todos los clips en su lugar, no solo el primero), así los tiempos coinciden con el video final. Audio en caché.
- Tiempos reales: capítulos de YouTube validados (inician en 0:00, mínimo 3, cada uno de 10 s o más, ajustados al inicio de frase) e ideas de clips para Shorts/Reels/TikTok con inicio y fin reales.
- Reglas de cada red: límites de caracteres con contador (rojo si pasa), máximo de hashtags (Instagram 5), etiquetas de YouTube hasta 500 caracteres; lo que se pasa se recorta y se avisa.
- 3 variantes de títulos, hooks, portadas y posts para elegir; palabras clave SEO; comentario fijado; hora sugerida.
- Copiar por sección o "Copiar todo" por red; .txt guardado en Documentos/Descargas_AI_Studio/Kit de Publicacion/ con botón Abrir carpeta; "Regenerar" crea otra versión de una sola red sin repetir la transcripción (kits en ~/.pivot/kits, últimos 30).
- El flujo anterior (action_contenido.py) sigue intacto por si se escribe en el chat. Respaldo en _archivo/backup_kit_*.

## Kit de Publicación: capítulos de YouTube en videos cortos (6 nov)
- En videos cortos (reels) la IA proponía capítulos a menos de 10 s entre sí; el validador los descartaba y la descripción quedaba sin línea de tiempo.
- Ahora, si los capítulos no cumplen las reglas, Pivot elige inicios válidos en frases reales (0:00, mínimo 3, 10 s o más cada uno) y pide solo los títulos; si la IA falla, usa las primeras palabras de cada parte. Instrucción especial para videos de menos de 3 min.
- Solo si el video es demasiado corto para 3 capítulos de 10 s se muestra el aviso. Respaldo en _archivo/backup_kit_capitulos_*.

## Estrategia IA v2: un solo botón con menú (7 nov)
- Nuevo módulo modules/estrategia.py (/action estrategia_v2 @file:<json>). "Estrategia IA" abre un menú con 4 modos:
  - Director de edición: marcadores de B-roll, zoom, texto, sonido, gráfico, ritmo, CTA y música; eliges tipos, cantidad y estilo.
  - Retención con tu canal: cruza el video con tus videos largos más vistos y, si Analytics está conectado, con su curva de retención REAL (caídas, repuntes, % que queda a los 30 s, 25/50/75 %). Ya no inventa porcentajes.
  - Ideas para tu canal: más vistos, los que crecen más rápido y los que menos funcionaron; ideas en tarjetas (título, miniatura, gancho, formato, por qué, dificultad), largos o Shorts.
  - Revisión del gancho: nota de 1 a 10 de los primeros 30 s, qué funciona y qué falla, 3 ganchos alternativos con frases del propio video y un marcador en 0:00.
- Analiza la secuencia editada con tiempos reales (reutiliza la lectura y transcripción del Kit de Publicación, con caché compartida).
- Marcadores con nombre "(Pivot) ..." y color por tipo; opción Reemplazar/Conservar; tarjeta en el chat donde el minuto salta el cabezal de Premiere; botón para quitar solo los marcadores de Pivot; .txt en Documentos/Descargas_AI_Studio/Estrategia IA/.
- La API Key de YouTube ya no viaja en la línea de comandos (va en un archivo temporal que se borra al leerlo).
- Los botones del panel de YouTube (Estrategia e Ideas) abren este menú en el modo correspondiente. Los módulos anteriores (action_estrategia_ia.py y action_youtube.py) siguen intactos. Respaldo en _archivo/backup_estrategia_*.

## Estructura IA v2 (7 nov)
- Nuevo módulo modules/estructura_v2.py (/action estructura_v2 @file:<json>). El botón abre un formulario; ya no pide un archivo con una ventana de Windows.
- Analiza TODA la secuencia (uno o muchos clips, de varios archivos y pistas) con tiempos reales, la divide en fragmentos (frases) y la IA arma el video completo: elige, ordena y agrupa por secciones (inicio, desarrollo, cierre) dándole sentido. Crea una secuencia NUEVA "Estructura IA - ..." con marcadores de sección; la original no se toca.
- Opciones: tipo de estructura (automática, clásica, gancho primero, tutorial, historia, lista, reel corto), duración final (libre, 1, 3, 5 o 10 min), orden (la IA decide o respetar el original), criterio (conservar contenido o más dinámico), instrucciones libres, ritmo de pausas dentro de las frases, pistas, transcripción, o subir la transcripción exportada de Premiere.
- Limpieza automática: tomas repetidas (similitud de texto; si quedan dos casi idénticas se conserva la última), palabras/frases repetidas seguidas ("lo que, lo que") y muletillas (eh, mmm) recortadas por palabra cuando la transcripción es Whisper (local u OpenAI).
- Tarjeta en el chat: antes/después, fragmentos usados, tomas, repeticiones y muletillas quitadas, secciones con su minuto y texto, lo que se quitó y por qué, copiar guion; .txt en Documentos/Descargas_AI_Studio/Estructura IA/.
- Reutiliza _apply_keep_frames(reorder=True) ya probado. El módulo anterior (action_estructura.py) sigue intacto. Respaldo en _archivo/backup_estructura_*.

## Clips IA: Extraer Reels + Crear Hooks + Segmentos en un solo botón (7 nov)
- Nuevo módulo modules/clips_ia.py (/action clips_ia @file:<json>). Los tres botones del tablero se reemplazan por "✂️ Clips IA", que abre un menú con 3 modos.
- Analiza la SECUENCIA EDITADA completa (todos los clips y archivos) con tiempos reales; antes solo el primer clip. Cada corte empieza y termina en una frase completa (no corta palabras).
- Reels: cantidad (3/5/8/10), duración (15-30, 30-60, 60-90 s), tramo continuo o fragmentos unidos, vertical 1080x1920 con el video escalado para llenar la pantalla (antes quedaba pequeño en el centro) u original, quitar silencios (mismo motor que Eliminar Silencios, umbral automático), todos en una secuencia con marcadores (por defecto) o una secuencia por reel. Cada reel trae título, texto en pantalla, descripción con hashtags, puntuación y por qué funciona. Ya no se rellenan reels al azar si la IA da menos.
- Hooks: cantidad, duración (4-8, 8-15, 15-25 s), resultado: avance (hooks unidos), avance + video completo listo para publicar, o separados; formato y silencios opcionales.
- Segmentos: divide TODO el video sin quitar nada, cortando en la pausa entre dos frases; cantidad automática o fija y duración aproximada; una secuencia con separaciones y marcadores o una por segmento; título, resumen y palabras clave por segmento.
- Tarjeta en el chat con cada clip (rango, duración, puntuación, textos para copiar) y .txt en Documentos/Descargas_AI_Studio/Clips IA/.
- Los módulos anteriores (action_reels.py, action_hooks.py, action_segmentos.py) siguen intactos y accesibles por chat. Respaldo en _archivo/backup_clips_*.

## Laboratorio IA v2 (7 nov)
- Errores corregidos: el video usaba Veo (apagado por Google; ahora Gemini Omni), la imagen probaba modelos apagados (Imagen 4) e ignoraba formato y resolución (ahora imageConfig con aspectRatio e imageSize 1K/2K/4K, reintento sin tamaño si el modelo no lo acepta), el audio ignoraba la voz y el estilo elegidos (ahora voz femenina/masculina y 7 estilos con Gemini TTS nuevo), las ruedas no respondían al clic y a veces no enviaban valor, video 1:1 no soportado (pasa a 16:9 con aviso).
- Nuevo módulo modules/laboratorio.py (/action laboratorio @file:<json>), usado por el Laboratorio y por el modo Recursos normal. action_generate_media_ui.py queda intacto pero ya no se usa.
- Panel rediseñado: iconos propios en SVG (cámaras, lentes, foco con ángulo de visión real según la focal, iris que se cierra según la apertura, luz, estilo, movimiento), títulos en español, "Auto" en cada rueda, clic o desplazamiento para elegir, resumen de lo elegido, botón restablecer; todo se recuerda.
- Nuevas ruedas: Luz (hora dorada, noche, neón, estudio, ventana, nublado, contraluz, dramática), Estilo (cine, documental, fotorrealista, comercial, anime, render 3D, cine negro, retro) y Movimiento solo en video (fija, dolly in, órbita, dron, en mano, paneo, grúa, seguimiento).
- Director de fotografía IA (activable): convierte la idea en un prompt profesional en inglés con los ajustes; se muestra en el resultado.
- Variaciones: 1 a 4 imágenes en paralelo. Imagen de referencia: mismo personaje o estilo, o animarla en video (se guarda copia en Laboratorio IA/referencias).
- Resultado en galería: importar a Premiere, ver en carpeta, Animar una imagen, Repetir, Copiar prompt, Editar idea. Archivos en Documentos/Descargas_AI_Studio/Laboratorio IA/ con el prompt usado. Icono del botón: matraz SVG.
- Respaldo en _archivo/backup_laboratorio_*.

## Laboratorio IA: ruedas alineadas (7 nov)
- El icono elegido quedaba por encima del recuadro de selección: el cálculo del desplazamiento incluía el título de la rueda y la rueda medía 214 px en vez de 140 (el relleno se sumaba a la altura). Ahora cada rueda tiene su ventana propia con el recuadro centrado y box-sizing: border-box. Desfase medido: 0 px al hacer clic y al desplazar. Respaldo en _archivo/backup_labfix_*.

## Más IAs (7 nov)
- modules/llm.py: conector genérico para APIs compatibles con OpenAI. Nuevas IAs: DeepSeek, Grok (xAI), Mistral, Groq, OpenRouter (cientos de modelos con una llave), Kimi (Moonshot), Qwen (Alibaba), Ollama (local, gratis y privado, sin llave) y "Otra IA" (cualquier servicio compatible: Together, Fireworks, LM Studio...).
- Si el modelo configurado ya no existe, Pivot pide la lista de modelos al proveedor, elige uno según el tipo de tarea, avisa y lo recuerda (~/.pivot/models_cache.json). Mensajes claros para llave inválida (401), sin saldo (402) y límite de uso (429). Si falta la llave de la IA elegida, usa la siguiente disponible y avisa.
- Ajustes API: sección "Más IAs" con una fila por proveedor (llave, modelo opcional, URL cuando hace falta, enlace para obtener la llave) y botón "Probar conexión" que muestra cuántos modelos hay y los sugiere en el campo Modelo.
- El selector de IA del chat muestra las IAs configuradas y recuerda la última elegida.
- Se usan para chat, guiones y análisis en todas las herramientas; imagen, video y voz siguen con Gemini. Respaldo en _archivo/backup_mas_ias_*.

## Multicámara IA (2026-11-08)
- Un solo botón "🎥 Multicámara IA" reemplaza "Multicámara Auto." y "Testimonio Auto." (los módulos viejos siguen intactos).
- Modo Conversación: sabe quién habla por los micrófonos (uno por persona, gratis e instantáneo, tolera el sangrado entre micrófonos), por la IA (Gemini reconoce las voces con un solo micrófono) o por la transcripción CSV de Premiere.
- Reglas de editor: plano mínimo según el ritmo, ignora interjecciones cortas, plano general cuando hablan a la vez o en silencios largos, planos de reacción o plano general en monólogos largos (cortando en una pausa), corte anticipado.
- Modo Una persona: alterna las cámaras elegidas en las pausas entre frases, con plano general cada 3 cortes.
- El formulario lee las pistas de la secuencia y propone la cámara de cada persona y el plano general; recuerda tus ajustes.
- Crea una secuencia nueva "Multicámara IA - ..." por FCP XML en segundos (antes clonaba y cortaba clip por clip). Cada cámara queda en su pista, el audio y los títulos intactos, las cámaras sin usar se apagan.
- Tarjeta de resultado: cambios de cámara, plano promedio y porcentaje de pantalla de cada cámara.
- Archivos: modules/multicam_v2.py (nuevo), ai_editor.py, index.html, js/main.js, css/styles.css. Respaldo: _archivo/backup_multicam_20261108.

## Menú de ayuda y sensor de estado (2026-11-08)
- Menú de ayuda nuevo: tarjeta desplegable sólida (ya no se mezcla con el texto de fondo), cada opción con descripción, se cierra con Esc o al hacer clic fuera, navegable con flechas.
- Las respuestas ahora son tarjetas cortas con pasos y botones (Abrir Ajustes API, Ver tutorial, Copiar diagnóstico, Ver último error), en lugar de textos largos. Conectar una IA incluye las IAs nuevas. Soporte apunta solo a pivotaistudio.com/contacto (se quitaron las promesas de chat en vivo y Discord que llevaban al mismo enlace).
- Sensor de estado: ahora muestra un texto (Listo / Revisar / Error / Trabajando) y al hacer clic abre "Estado de Pivot" con 7 revisiones: servidor interno, Premiere (versión y secuencia abierta), Python y sus librerías, FFmpeg, IAs configuradas (incluye Más IAs), internet y licencia. Cada problema dice cómo arreglarlo y tiene botón cuando aplica.
- Morado pulsante mientras Pivot trabaja. Revisión automática cada 30 s y al volver al panel; la completa cada 10 min o con "Revisar de nuevo".
- "Copiar diagnóstico" junta el estado y el último error para enviarlo a soporte.
- Respaldo: _archivo/backup_ayuda_estado_20261108. Código viejo del menú queda inactivo.

## Zooms automáticos (2026-11-08)
- El botón "🔎 Zooms automáticos" ya funciona. Abre un formulario: cómo elegir (IA: frases interesantes; o énfasis de la voz, sin IA), cantidad, estilo (mixto, suave, rápido, corte), intensidad (auto, 108, 115, 125 %), centro (centro o rostro), efecto (Transformar o Aumentar), reemplazar o conservar los zooms anteriores, instrucciones, pistas de voz y transcripción.
- Pone capas de ajuste "Pivot Zoom" con el efecto y fotogramas clave de escala en una pista de video VACÍA arriba de todo (usa la superior si está vacía, si no crea una nueva). Nunca toca ni se superpone a los clips existentes.
- Los zooms no cruzan cortes del video de abajo, se separan al menos 2 s y se ajustan a las frases reales.
- Premiere no permite crear capas de ajuste por script: Pivot usa la que haya en el proyecto (cualquier "Capa de ajuste"). Si no hay, el formulario avisa cómo crearla una vez.
- "Quitar los zooms de Pivot" borra solo las capas "Pivot Zoom".
- Archivos: modules/zooms.py (nuevo), jsx/hostscript.jsx (pivotZooms, pivotZoomsCheck al final), ai_editor.py, index.html, js/main.js, css/styles.css. Respaldo: _archivo/backup_zooms_20261108.

## Preparación del lanzamiento (2026-11-08)
- Testimonio y Miniatura eliminados: sin botón, sin ruta en ai_editor.py y sin el modo "Una persona" en Multicámara IA. Los módulos quedaron en _archivo/descartado_testimonio_miniatura_20261108.
- Versión gratis + Premium (LICENSE_LOCK_ALL = false, lista PIVOT_FREE en main.js):
  - Gratis: Eliminar Silencios, Zooms automáticos, Galerías (buscador de recursos e importar) y mostrar/ocultar funciones. Sin licencia ya no aparece la ventana al abrir.
  - Premium: chat con IA, adjuntar imagen/video/archivo, dictado por voz, desplegable Chat/Recursos, YouTube, Crear Reel, Estrategia, Estructura, Laboratorio, Clips IA, Multicámara y Kit de Publicación (con candado 🔒 y ventana para activar).
  - Estado de Pivot muestra "Versión gratis" con botón Premium.
- Modelos de IA: Gemini 2.5 ya no se habilita para cuentas nuevas. Por defecto ahora gemini-3.8-flash (rápido) y gemini-4-argon (inteligente), con cambio automático al siguiente modelo disponible (Gemini y ChatGPT). Los módulos antiguos que pedían "gemini-2.5-..." usan el modelo vigente.
- Adjuntos: antes la IA solo recibía la ruta del archivo como texto. Ahora ve el archivo: Gemini (imagen, video, audio, PDF), Claude y ChatGPT (imagen y PDF; de video y audio, la transcripción), y texto/Word para todas.
- Chat y voz entienden y ejecutan: silencios y zooms se ejecutan directo; Clips IA, Estructura, Estrategia, Kit, Crear Reel (con el tema escrito), Multicámara y Recursos se abren preparados; "importa/agrega a la línea de tiempo" importa los adjuntos a la carpeta "Pivot - Archivos" y pone las imágenes en una pista vacía en el cursor.
- Dictado por voz: API de OpenAI > Gemini > Whisper local (antes solo Whisper local, lento y obligado a instalarse), detecta el idioma.
- Archivos: modules/llm.py, chat.py, intent_router.py, attachments.py (nuevo), chat_actions.py (nuevo), transcribe.py, ai_editor.py, hostscript.jsx (pivotImportFiles), index.html, main.js, styles.css. Respaldo: _archivo/backup_lanzamiento_20261108.

## Python correcto (2026-11-09)
- El administrador de Python de Windows instaló Python 3.15 como "python" por defecto, sin librerías; las de Pivot están en Python 3.14. Pivot usaba el 3.15 y fallaba todo lo que usa Python.
- Ahora el panel busca entre los Python instalados (administrador de Python, python.org, Archivos de programa) el que tiene las librerías de Pivot y lo usa (lo recuerda en customPythonPath). Si ninguno las tiene, pregunta al "python" del sistema.
- Estado de Pivot: si faltan librerías, botón "Instalar" que ejecuta pip install de las básicas (python-dotenv, numpy, google-genai, requests, httpx, openai, anthropic, pillow) en el Python del panel.
- Respaldo: _archivo/backup_python_20261109.

## Servidor interno: puerto ocupado (2026-11-09)
- Al recargar o reabrir el panel, el servidor de la copia anterior podía quedarse con el puerto 3201 sin poder hablar con Premiere; el panel nuevo quedaba sin servidor ("El puerto 3201 lo usa otro programa").
- Ahora: al cerrar o recargar el panel se libera el puerto; si está ocupado por una copia anterior del panel nuevo, se le pide que lo libere (/pivot-shutdown con token); si es una copia vieja, el panel usa el siguiente puerto libre (nunca el 3200 de Pivot normal) y Python lo recibe por PIVOT_BRIDGE_PORT.
- Estado de Pivot muestra el puerto en uso y "Arrancando..." mientras tanto.
- Respaldo: _archivo/backup_puerto_20261109.

## Galerías: tarjetas aplastadas con muchos resultados (2026-11-09)
- Con muchos resultados la cuadrícula del buscador reducía la altura de cada tarjeta y solo se veía el texto. Ahora cada tarjeta tiene su altura completa (imagen 16:10 fija, sin depender de aspect-ratio), la lista se desplaza y "Cargar más" agrega la siguiente página.
- Solo CSS (bloque al final de styles.css). Respaldo: _archivo/backup_galeria_20261109.
