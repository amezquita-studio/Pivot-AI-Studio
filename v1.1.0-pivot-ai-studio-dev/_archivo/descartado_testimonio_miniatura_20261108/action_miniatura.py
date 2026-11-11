import os
import sys
import json
import re
import time
import asyncio
from modules.config import gemini_client

def get_system_font():
    font_paths = [
        "C:\\Windows\\Fonts\\impact.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf",
        "C:\\Windows\\Fonts\\tahoma.ttf"
    ]
    for fp in font_paths:
        if os.path.exists(fp):
            return fp
    return None

async def handle_miniatura(prompt):
    paths = re.findall(r'"([^"]*)"', prompt)
    if not paths:
        paths = [p for p in prompt.split() if ":" in p or "/" in p]
        
    img_path = None
    txt_path = None
    
    for p in paths:
        p_lower = p.lower()
        if p_lower.endswith(".jpg") or p_lower.endswith(".jpeg") or p_lower.endswith(".png"):
            img_path = p
        elif p_lower.endswith(".txt") or p_lower.endswith(".md"):
            txt_path = p
            
    if not img_path or not txt_path:
        import tkinter as tk
        from tkinter import filedialog
        
        print("Abriendo explorador de archivos... Por favor, selecciona el fotograma (.jpg/.png) y la transcripción (.txt).")
        
        try:
            root = tk.Tk()
            root.withdraw()
            root.attributes('-topmost', True)
            selected_files = filedialog.askopenfilenames(
                title="Selecciona la Transcripción (.txt) y el Fotograma (.jpg/.png)",
                filetypes=[("Archivos para Miniatura", "*.txt *.jpg *.jpeg *.png")]
            )
            root.destroy()
            
            for p in selected_files:
                p_lower = p.lower()
                if p_lower.endswith(".jpg") or p_lower.endswith(".jpeg") or p_lower.endswith(".png"):
                    img_path = p
                elif p_lower.endswith(".txt") or p_lower.endswith(".md"):
                    txt_path = p
        except Exception as e:
            print(f"❌ Error al abrir el explorador de archivos: {e}")
            return
            
    if not img_path or not txt_path:
        print("\n❌ Cancelado. No se seleccionaron ambos archivos necesarios para la miniatura.")
        return

    if not gemini_client:
        print("❌ Error: No se ha configurado la API Key de Gemini. Por favor, añádela en Ajustes.")
        return

    print("⏳ 1/4 Analizando temática con Gemini 2.5 Pro...")
    
    try:
        with open(txt_path, 'r', encoding='utf-8') as f:
            transcription = f.read()
    except Exception as e:
        print(f"❌ Error al leer la transcripción: {e}")
        return
        
    try:
        from google.genai import types
        uploaded_file = await gemini_client.aio.files.upload(file=img_path)
        
        system_instructions = """
        Eres un experto estratega de YouTube y diseñador de miniaturas.
        Analiza la imagen adjunta (fotograma) y la transcripción.
        Devuelve tu respuesta en JSON estricto:
        {
            "titulo_linea_1": "PRIMERA PARTE DEL TITULO (max 2 palabras)",
            "titulo_linea_2": "SEGUNDA PARTE DEL TITULO (max 3 palabras)",
            "prompt_fondo": "Un prompt detallado en inglés para generar SOLO el escenario de fondo (SIN PERSONAS). El fondo debe ser cinemático, dinámico, con efectos de luces y directamente relacionado con la temática de la transcripción."
        }
        """
        
        response = await gemini_client.aio.models.generate_content(
            model='gemini-2.5-pro',
            contents=[uploaded_file, f"Transcripción:\n{transcription[:15000]}", system_instructions],
            config=types.GenerateContentConfig(response_mime_type="application/json")
        )
        
        data = json.loads(response.text)
        titulo_1 = data.get("titulo_linea_1", "NUEVO VIDEO").upper()
        titulo_2 = data.get("titulo_linea_2", "IMPRESIONANTE").upper()
        prompt_fondo = data.get("prompt_fondo", "cinematic youtube background, high contrast, vibrant")
        
        print(f"✅ **Concepto creado:**\n**Título:** {titulo_1} {titulo_2}\n")
        print("⏳ 2/4 Generando el fondo épico con IA...")
        
        bg_bytes = None
        full_bg_prompt = prompt_fondo + ", NO people, empty background, highly detailed, 16:9 youtube format"
        for model_name in ['gemini-2.5-flash-image', 'gemini-3-pro-image-preview', 'imagen-4.0-generate-001', 'imagen-3.0-generate-002']:
            try:
                if 'imagen' in model_name:
                    img_response = await gemini_client.aio.models.generate_images(
                        model=model_name,
                        prompt=full_bg_prompt,
                        config=types.GenerateImagesConfig(
                            number_of_images=1,
                            output_mime_type="image/jpeg",
                            aspect_ratio="16:9"
                        )
                    )
                    if img_response.generated_images:
                        bg_bytes = img_response.generated_images[0].image.image_bytes
                        break
                else:
                    img_response = await gemini_client.aio.models.generate_content(
                        model=model_name,
                        contents=f"Generate a background image: {full_bg_prompt}. 16:9 aspect ratio.",
                        config=types.GenerateContentConfig(
                            response_modalities=['IMAGE', 'TEXT']
                        )
                    )
                    if img_response.candidates and img_response.candidates[0].content and img_response.candidates[0].content.parts:
                        for part in img_response.candidates[0].content.parts:
                            if part.inline_data and part.inline_data.data:
                                bg_bytes = part.inline_data.data
                                break
                    if bg_bytes:
                        break
            except Exception:
                continue
        
        if not bg_bytes:
            print("❌ Error: No se pudo generar la imagen de fondo con IA.")
            return
            
        print("⏳ 3/4 Silueteando fotograma original con IA Local (rembg)...")
        
        from PIL import Image, ImageDraw, ImageFont, ImageFilter
        from rembg import remove
        import io
        
        # 1. Cargar el fondo IA
        bg_img = Image.open(io.BytesIO(bg_bytes)).convert("RGBA")
        bg_width, bg_height = bg_img.size
        
        # 2. Cargar fotograma y hacer Recorte Perfecto con rembg
        fg_img = Image.open(img_path)
        person_cutout = remove(fg_img).convert("RGBA")
        
        # 3. Recortar espacios vacíos del recorte (bounding box real)
        bbox = person_cutout.getbbox()
        if bbox:
            person_cutout = person_cutout.crop(bbox)
        
        # 4. Escalar persona (ocupa el ~80% de la altura, ubicada abajo en el centro)
        target_h = int(bg_height * 0.85)
        ratio = target_h / float(person_cutout.height)
        target_w = int(person_cutout.width * ratio)
        person_cutout = person_cutout.resize((target_w, target_h), Image.Resampling.LANCZOS)
        
        # 5. Crear el Backlight (Glow/Aura) detrás de la persona
        glow = Image.new("RGBA", bg_img.size, (0,0,0,0))
        glow_draw = ImageDraw.Draw(glow)
        glow_x = int(bg_width / 2)
        glow_y = int(bg_height * 0.7)
        glow_radius = int(bg_height * 0.5)
        # Dibujar un círculo cyan/azul suave para el brillo
        glow_draw.ellipse(
            (glow_x - glow_radius, glow_y - glow_radius, glow_x + glow_radius, glow_y + glow_radius),
            fill=(0, 200, 255, 120)
        )
        glow = glow.filter(ImageFilter.GaussianBlur(100))
        bg_img = Image.alpha_composite(bg_img, glow)
        
        # 6. Pegar la persona recortada
        paste_x = int((bg_width - target_w) / 2)
        paste_y = bg_height - target_h
        bg_img.paste(person_cutout, (paste_x, paste_y), person_cutout)
        
        print("⏳ 4/4 Integrando tipografía gigante...")
        # 7. Escribir Texto
        draw_bg = ImageDraw.Draw(bg_img)
        font_path = get_system_font()
        
        if font_path:
            def draw_text_centered(text, y_pos, font_size, outline_color="black", text_color="white"):
                font = ImageFont.truetype(font_path, font_size)
                # bounding box del texto
                bbox = font.getbbox(text)
                text_w = bbox[2] - bbox[0]
                text_x = int((bg_width - text_w) / 2)
                
                stroke_width = int(font_size * 0.04)
                # Sombra y contorno
                for x_offset in range(-stroke_width, stroke_width+1, 2):
                    for y_offset in range(-stroke_width, stroke_width+1, 2):
                        draw_bg.text((text_x + x_offset, y_pos + y_offset), text, font=font, fill=outline_color)
                # Drop shadow
                draw_bg.text((text_x + stroke_width*2, y_pos + stroke_width*3), text, font=font, fill=outline_color)
                # Interior
                draw_bg.text((text_x, y_pos), text, font=font, fill=text_color)
                return bbox[3] - bbox[1]

            h1 = draw_text_centered(titulo_1, int(bg_height * 0.05), int(bg_height * 0.22))
            draw_text_centered(titulo_2, int(bg_height * 0.05) + int(h1 * 0.9), int(bg_height * 0.18), text_color="#E0FFFF")
        else:
            font = ImageFont.load_default()
            draw_bg.text((int(bg_width * 0.3), int(bg_height * 0.1)), titulo_1 + " " + titulo_2, font=font, fill="white")
        
        # 8. Guardar Archivo
        timestamp = int(time.time())
        DOWNLOADS_DIR = os.path.expanduser("~/Documents/Descargas_AI_Studio")
        os.makedirs(DOWNLOADS_DIR, exist_ok=True)
        output_file = os.path.join(DOWNLOADS_DIR, f"miniatura_{timestamp}.jpg")
        
        final_img = bg_img.convert("RGB")
        final_img.save(output_file, quality=98)
        
        print("✅ ¡Miniatura Compuesta con Éxito!")
        payload = {
            "path": output_file.replace("\\", "/"),
            "type": "image"
        }
        print(f"\n[MEDIA_GENERATED] {json.dumps(payload)}")
            
    except Exception as e:
        print(f"❌ Error durante la generación híbrida: {e}")

