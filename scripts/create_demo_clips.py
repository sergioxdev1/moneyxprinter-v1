"""Create original illustrative UI motion clips for the MoneyPrinter test."""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import VideoClip

ROOT = Path(__file__).resolve().parents[1]
STOCK = ROOT / "stock"
STOCK.mkdir(exist_ok=True)
from dotenv import load_dotenv
import os
load_dotenv(ROOT / ".env")
font_candidates = [os.getenv("VIDEO_FONT", ""), "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
FONT = next((Path(item) for item in font_candidates if item and Path(item).is_file()), ROOT / "fonts" / "bold_font.ttf")
W, H = 720, 1280


def font(size):
    return ImageFont.truetype(str(FONT), size)


def make_frame_factory(index):
    titles = [("TU IA AHORA", "HACE TAREAS"), ("UN OBJETIVO.", "VARIOS PASOS."),
              ("LA DECISIÓN", "SIGUE SIENDO TUYA"), ("MONEY X", "PRINTER")]
    tasks = [("Organizar el calendario", "Preparar un correo", "Buscar un viaje"),
             ("Entender tu objetivo", "Preparar un plan", "Avanzar en la tarea"),
             ("Revisar la propuesta", "Confirmar el envío", "Aprobar la compra"),
             ("Aplicación móvil", "Web", "WhatsApp")]
    yy, xx = np.mgrid[0:H, 0:W]
    glow = np.exp(-((xx - 600) ** 2 + (yy - 450) ** 2) / 220000)
    gradient = np.empty((H, W, 3), dtype=np.uint8)
    gradient[:, :, 0] = 12 + 22 * glow
    gradient[:, :, 1] = 19 + 10 * glow
    gradient[:, :, 2] = 38 + 52 * glow
    base = Image.fromarray(gradient)
    d = ImageDraw.Draw(base)
    d.rounded_rectangle((46, 70, 674, 112), radius=20, fill=(26, 40, 62))
    d.text((66, 80), "MONEY X PRINTER  /  DEMO", font=font(20), fill="#80f4dc")
    for row, text in enumerate(titles[index]):
        d.text((48, 180 + row * 78), text, font=font(54 if len(text) < 17 else 44), fill="white")
    d.text((50, 365), "AGENTES DE INTELIGENCIA ARTIFICIAL", font=font(22), fill="#a4b4d4")
    d.rounded_rectangle((45, 450, 675, 905), radius=36, fill=(23, 32, 57), outline="#384669", width=2)
    d.text((78, 485), "OBJETIVO → PLAN → ACCIÓN", font=font(27), fill="#80f4dc")
    for row, task in enumerate(tasks[index]):
        y = 566 + row * 94
        d.rounded_rectangle((74, y, 646, y + 73), radius=18, fill=(34, 46, 73))
        d.text((100, y + 23), task, font=font(26), fill="white")
    d.text((50, 1155), "VISUALIZACIÓN ILUSTRATIVA", font=font(21), fill="#9baac6")
    d.text((50, 1195), "Money X Printer · Demo ilustrativa", font=font(20), fill="#9baac6")

    def frame(t):
        image = base.copy()
        draw = ImageDraw.Draw(image)
        progress = min(1.0, t / 4.5)
        row = min(2, int(t / 1.8))
        y = 566 + row * 94
        draw.rounded_rectangle((74, y, 646, y + 73), radius=18, outline="#80f4dc", width=3)
        draw.rounded_rectangle((78, 855, 638, 867), radius=6, fill="#344366")
        if progress > 0:
            draw.rounded_rectangle((78, 855, 78 + max(12, int(560 * progress)), 867), radius=6, fill="#80f4dc")
        pulse = int(6 + 3 * math.sin(t * 3))
        draw.ellipse((630 - pulse, 490 - pulse, 630 + pulse, 490 + pulse), fill="#80f4dc")
        return np.asarray(image)

    return frame


for index in range(4):
    output = STOCK / f"illustration_{index+1:02d}.mp4"
    if output.exists() and "--force" not in sys.argv:
        continue
    clip = VideoClip(make_frame_factory(index), duration=6)
    clip.write_videofile(str(output), fps=15, codec="libx264", preset="ultrafast", threads=2,
                         audio=False, logger=None)
    clip.close()
    print("CREATED", output.name, flush=True)
