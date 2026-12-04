"""Capa gráfica y sonido encima del video de Blender, como en los virales de referencia.

Rótulos (imágenes PNG con transparencia hechas con Pillow y puestas con ffmpeg en su segundo exacto):
  - cifra : cápsula oscura con el número grande en dorado y la unidad pequeña («918 muertos», «200 km/h»)
  - lugar : etiqueta pequeña con punto de color («JONESTOWN · GUYANA»)
  - sello : sello rojo inclinado con borde («MASACRE»)
  - reloj : cuenta atrás que baja de un tiempo a otro mientras dura («3:00» → «1:27»), en una cápsula
  - pregunta : tarjeta final con opciones A/B («¿Qué harías tú?»)
Sonido: un «whoosh» en cada cambio de toma y un golpe en cada cifra o sello; música si hay pistas.
Todo es gratis (sin Claude): el plan de rótulos lo decide Claude en el plano de la escena.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import RAIZ

W, H = 1080, 1920
FUENTES = RAIZ / "lienzo" / "fuentes"


def _fuente(tam: int, peso: str = "Black"):
    for nombre in (f"InterDisplay-{peso}.otf", "InterDisplay-Bold.otf"):
        ruta = FUENTES / nombre
        if ruta.exists():
            return ImageFont.truetype(str(ruta), tam)
    for ruta in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default()


def _lienzo():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def _capsula(d: ImageDraw.ImageDraw, caja, radio, relleno, borde=None):
    d.rounded_rectangle(caja, radius=radio, fill=relleno, outline=borde, width=3 if borde else 0)


def cifra(texto: str, unidad: str = "", y: float = 0.62) -> Image.Image:
    img = _lienzo()
    d = ImageDraw.Draw(img)
    fg, fu = _fuente(120), _fuente(52, "Bold")
    wg = d.textlength(texto, font=fg)
    wu = d.textlength(unidad, font=fu) if unidad else 0
    ancho = wg + (wu + 24 if unidad else 0) + 90
    x0, y0 = (W - ancho) / 2, H * y
    _capsula(d, (x0, y0, x0 + ancho, y0 + 170), 34, (16, 16, 22, 225), (255, 194, 58, 160))
    d.text((x0 + 45, y0 + 18), texto, font=fg, fill=(255, 194, 58, 255))
    if unidad:
        d.text((x0 + 45 + wg + 24, y0 + 88), unidad, font=fu, fill=(240, 240, 240, 255))
    return img


def lugar(texto: str, y: float = 0.30) -> Image.Image:
    img = _lienzo()
    d = ImageDraw.Draw(img)
    f = _fuente(44, "Bold")
    t = texto.upper()
    ancho = d.textlength(t, font=f) + 110
    x0, y0 = (W - ancho) / 2, H * y
    _capsula(d, (x0, y0, x0 + ancho, y0 + 80), 16, (20, 18, 14, 215), (255, 194, 58, 200))
    d.ellipse((x0 + 26, y0 + 30, x0 + 46, y0 + 50), fill=(255, 194, 58, 255))
    d.text((x0 + 66, y0 + 15), t, font=f, fill=(255, 226, 160, 255))
    return img


def sello(texto: str, y: float = 0.55, color=(214, 40, 40)) -> Image.Image:
    base = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    f = _fuente(130)
    t = texto.upper()
    ancho = d.textlength(t, font=f) + 80
    x0 = (W - ancho) / 2
    d.rounded_rectangle((x0, 110, x0 + ancho, 290), radius=18, outline=color + (235,), width=12)
    d.text((x0 + 40, 122), t, font=f, fill=color + (235,))
    girado = base.rotate(-10, resample=Image.BICUBIC, expand=False)
    img = _lienzo()
    img.alpha_composite(girado, (0, int(H * y) - 200))
    return img


def pregunta(texto: str, opciones: list[str], y: float = 0.52) -> Image.Image:
    img = _lienzo()
    d = ImageDraw.Draw(img)
    ft, fo = _fuente(70), _fuente(46, "Bold")
    tw = d.textlength(texto, font=ft)
    d.text(((W - tw) / 2, H * y - 140), texto, font=ft, fill=(255, 255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0, 255))
    for k, op in enumerate(opciones[:2]):
        y0 = H * y + k * 150
        _capsula(d, (90, y0, W - 90, y0 + 120), 28, (18, 18, 24, 225), (90, 230, 140, 200) if k == 0 else (90, 170, 255, 200))
        d.ellipse((120, y0 + 25, 190, y0 + 95), fill=(90, 230, 140, 255) if k == 0 else (90, 170, 255, 255))
        d.text((141, y0 + 30), "AB"[k], font=_fuente(48), fill=(20, 20, 20, 255))
        d.text((215, y0 + 32), op[:34], font=fo, fill=(255, 255, 255, 255))
    return img


def _reloj_cuadros(desde: float, hasta: float, segundos: float, carpeta: Path, y: float = 0.78) -> Path:
    """Cuenta atrás: una imagen por segundo del video, del tiempo 'desde' al 'hasta' (en segundos del reloj)."""
    carpeta.mkdir(parents=True, exist_ok=True)
    pasos = max(1, int(math.ceil(segundos)))
    for k in range(pasos + 1):
        v = desde + (hasta - desde) * min(1.0, k / max(1e-6, segundos))
        texto = f"{int(v // 60)}:{int(v % 60):02d}"
        img = _lienzo()
        d = ImageDraw.Draw(img)
        f = _fuente(110)
        ancho = d.textlength("0:00", font=f) + 90
        x0, y0 = (W - ancho) / 2, H * y
        _capsula(d, (x0, y0, x0 + ancho, y0 + 160), 36, (16, 16, 22, 230), (255, 194, 58, 170))
        d.text((x0 + 45, y0 + 14), texto, font=f, fill=(255, 194, 58, 255))
        img.save(carpeta / f"r_{k:04d}.png")
    return carpeta


def _whoosh_golpe(carpeta: Path) -> tuple[Path, Path]:
    whoosh, golpe = carpeta / "whoosh.wav", carpeta / "golpe.wav"
    if not whoosh.exists():
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.4:c=pink:a=0.9",
                        "-af", "bandpass=f=1400:width_type=o:w=2,afade=t=in:d=0.18,afade=t=out:st=0.2:d=0.2,volume=0.45",
                        str(whoosh)], check=True)
    if not golpe.exists():
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=70:d=0.35",
                        "-f", "lavfi", "-i", "anoisesrc=d=0.06:c=white:a=0.6", "-filter_complex",
                        "[0]afade=t=out:st=0.02:d=0.3,volume=1.6[a];[1]lowpass=f=2500[b];[a][b]amix=inputs=2:normalize=0,volume=0.8",
                        str(golpe)], check=True)
    return whoosh, golpe


def aplicar(video: Path, voz: Path, rotulos: list[dict], cortes: list[float], destino: Path, trabajo: Path,
            subtitulos: Path | None = None) -> Path:
    """Pone rótulos, subtítulos, voz y efectos de sonido sobre el video mudo de Blender."""
    trabajo.mkdir(parents=True, exist_ok=True)
    entradas = ["-i", str(video), "-i", str(voz)]
    filtros, ultimo, n = [], "[0:v]", 1
    golpes = []
    for k, r in enumerate(rotulos or []):
        try:
            ini, fin = float(r["desde"]), float(r["hasta"])
        except (KeyError, TypeError, ValueError):
            continue
        if fin <= ini:
            continue
        tipo = str(r.get("tipo", "cifra"))
        try:
            if tipo == "reloj":
                carpeta = _reloj_cuadros(float(r.get("de", 180)), float(r.get("a", 0)), fin - ini, trabajo / f"reloj{k}")
                n += 1
                entradas += ["-framerate", "1", "-i", str(carpeta / "r_%04d.png")]
                filtros.append(f"[{n}:v]setpts=PTS-STARTPTS+{ini}/TB,format=rgba[r{k}]")
            else:
                img = {"cifra": lambda: cifra(str(r.get("texto", "")), str(r.get("unidad", ""))),
                       "lugar": lambda: lugar(str(r.get("texto", ""))),
                       "sello": lambda: sello(str(r.get("texto", ""))),
                       "pregunta": lambda: pregunta(str(r.get("texto", "")), [str(x) for x in r.get("opciones", [])]),
                       }.get(tipo, lambda: cifra(str(r.get("texto", ""))))()
                ruta = trabajo / f"rotulo{k}.png"
                img.save(ruta)
                n += 1
                entradas += ["-loop", "1", "-t", f"{fin + 0.5:.2f}", "-i", str(ruta)]
                filtros.append(f"[{n}:v]format=rgba,fade=t=in:st={ini:.2f}:d=0.18:alpha=1,"
                               f"fade=t=out:st={max(ini, fin - 0.2):.2f}:d=0.2:alpha=1[r{k}]")
                if tipo in ("cifra", "sello"):
                    golpes.append(ini)
            filtros.append(f"{ultimo}[r{k}]overlay=0:0:enable='between(t,{ini:.2f},{fin:.2f})'[v{k}]")
            ultimo = f"[v{k}]"
        except Exception as e:  # noqa: BLE001
            print("Rótulo omitido:", r, e)
    if subtitulos and subtitulos.exists():
        ass = str(subtitulos).replace("\\", "/").replace(":", "\\:")
        filtros.append(f"{ultimo}ass={ass}[vs]")
        ultimo = "[vs]"
    # sonido: voz + whoosh en cada corte + golpe en cifras y sellos
    whoosh, golpe = _whoosh_golpe(trabajo)
    etiquetas = ["[1:a]"]
    for t in [c for c in cortes if c > 0.2][:40]:
        n += 1
        entradas += ["-i", str(whoosh)]
        ms = max(0, int((t - 0.12) * 1000))
        filtros.append(f"[{n}:a]adelay={ms}|{ms}[s{n}]")
        etiquetas.append(f"[s{n}]")
    for t in golpes[:20]:
        n += 1
        entradas += ["-i", str(golpe)]
        ms = max(0, int((t + 0.05) * 1000))
        filtros.append(f"[{n}:a]adelay={ms}|{ms}[s{n}]")
        etiquetas.append(f"[s{n}]")
    filtros.append("".join(etiquetas) + f"amix=inputs={len(etiquetas)}:normalize=0:duration=first[a]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", ";".join(filtros),
                    "-map", ultimo if ultimo != "[0:v]" else "0:v", "-map", "[a]", "-c:v", "libx264", "-crf", "19",
                    "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    str(destino)], check=True)
    return destino
