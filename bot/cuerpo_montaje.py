"""Montaje de los videos del cuerpo: limpia y amplía los cuadros, pone textos, efectos de sonido y voz."""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config

W, H, SR = 1080, 1920, 48000
FUENTE = str(config.RAIZ / "lienzo" / "fuentes" / "InterDisplay-Black.otf")


def _texto(t: str):
    """Letra y sombra (0..1) de un texto, en una o dos líneas centradas en la zona segura de Reels."""
    img = Image.new("L", (W, H), 0); d = ImageDraw.Draw(img); s = 104
    fuente = lambda: ImageFont.truetype(FUENTE, s)
    lineas = [t]
    if d.textlength(t, font=fuente()) > 900 and " " in t:
        ps = t.split(); k = min(range(1, len(ps)), key=lambda i: abs(len(" ".join(ps[:i])) - len(" ".join(ps[i:]))))
        lineas = [" ".join(ps[:k]), " ".join(ps[k:])]
    while s > 50 and max(d.textlength(x, font=fuente()) for x in lineas) > 900:
        s -= 2
    for i, x in enumerate(lineas):
        d.text((W / 2, 1390 + (i - (len(lineas) - 1) / 2) * s * 1.12), x, font=fuente(), fill=255, anchor="mm")
    m = np.asarray(img, np.float32) / 255
    return m[..., None], np.clip(cv2.GaussianBlur(m, (0, 0), 16) * 1.6, 0, .8)[..., None] * .85


def _leer(ruta: Path, respaldo):
    im = cv2.imread(str(ruta))
    return respaldo if im is None else im.astype(np.float32) / 255


def _imagen(plan: dict, cuadros: Path, destino: Path) -> None:
    fps = plan["fps"]
    faltan = [f"t{k:03d}_{i:03d}" for k, t in enumerate(plan["tomas"]) for i in range(t["cuadros"])
              if not (cuadros / f"t{k:03d}_{i:03d}.png").exists()]
    if len(faltan) > .03 * plan["cuadros"]:
        raise RuntimeError(f"Faltan {len(faltan)} de {plan['cuadros']} cuadros; alguna máquina no terminó.")
    if faltan:
        print("Cuadros que faltan (se repite el anterior):", faltan[:10])
    yy, xx = np.mgrid[-1:1:H * 1j, -1:1:W * 1j]
    borde = (1 - .33 * np.clip((xx ** 2 * .7 + yy ** 2) / 1.7, 0, 1) ** 1.5)[..., None].astype(np.float32)
    g = np.random.default_rng(0)
    grano = [cv2.GaussianBlur(g.normal(0, 1, (H, W)).astype(np.float32), (0, 0), .8)[..., None] * .012 for _ in range(6)]
    textos = [dict(x, f0=round(x["t0"] * fps), f1=round(x["t1"] * fps)) for x in plan.get("textos", [])]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "19", "-preset", "veryfast",
                           "-pix_fmt", "yuv420p", str(destino)], stdin=subprocess.PIPE)
    n, actual, capa, ultimo = 0, None, None, np.zeros((960, 540, 3), np.float32)
    flujo = cv2.DISOpticalFlow_create(1)
    for k, t in enumerate(plan["tomas"]):
        im = []
        for i in range(t["cuadros"]):
            ultimo = _leer(cuadros / f"t{k:03d}_{i:03d}.png", ultimo); im.append(ultimo)
        gris = [(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY) * 255).astype(np.uint8) for x in im]
        h, w = gris[0].shape
        Y, X = np.mgrid[0:h, 0:w].astype(np.float32)
        for i in range(len(im)):
            acc, peso = im[i] * 1., np.ones((h, w, 1), np.float32)
            for j in (i - 1, i + 1):  # quita el parpadeo del ruido promediando vecinos alineados
                if 0 <= j < len(im):
                    fl = flujo.calc(gris[i], gris[j], None)
                    v = cv2.remap(im[j], X + fl[..., 0], Y + fl[..., 1], cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
                    e = cv2.GaussianBlur(np.abs(v - im[i]).max(2), (0, 0), 1.5)
                    q = (.7 * np.exp(-(e / .045) ** 2))[..., None]; acc += v * q; peso += q
            x = cv2.resize(acc / peso, (W, H), interpolation=cv2.INTER_LANCZOS4)
            x = np.clip(x + .55 * (x - cv2.GaussianBlur(x, (0, 0), 1.6)), 0, 1)
            b = np.clip(cv2.resize(x, (W // 4, H // 4), interpolation=cv2.INTER_AREA) - .62, 0, 1) * 1.5
            b = cv2.resize(cv2.GaussianBlur(b, (0, 0), 5) * .5 + cv2.GaussianBlur(b, (0, 0), 20) * .5, (W, H))
            x = (1 - (1 - x) * (1 - np.clip(b * .55, 0, 1))) * borde
            tx = next((z for z in textos if z["f0"] <= n < z["f1"]), None)
            if tx:
                if tx is not actual:
                    actual, capa = tx, _texto(tx["texto"])
                a = 1 - (1 - min(1, (n - tx["f0"] + 1) / 4)) ** 3
                x = x * (1 - capa[1] * a); x = x * (1 - capa[0] * a) + capa[0] * a
            ff.stdin.write((np.clip(x + grano[n % 6], 0, 1) * 255 + .5).astype(np.uint8).tobytes()); n += 1
    ff.stdin.close()
    if ff.wait() or n != plan["cuadros"]:
        raise RuntimeError("No se pudo codificar la imagen del video")


def _banda(x, a, b):
    """Filtro pasabanda suave por FFT (sin depender de scipy)."""
    f = np.fft.rfftfreq(len(x), 1 / SR); F = np.fft.rfft(x)
    return np.fft.irfft(F * (1 / (1 + (a / np.maximum(f, 1)) ** 4)) * (1 / (1 + (f / b) ** 4)), len(x))


def _sonido(plan: dict, destino: Path) -> None:
    """Ambiente grave, un soplido en los cambios de órgano y latidos en las tomas del corazón y la sangre."""
    dur = plan["cuadros"] / plan["fps"]; n = int(dur * SR); t = np.arange(n) / SR; g = np.random.default_rng(1)
    s = np.zeros((n, 2))

    def poner(x, en, v, pan=0.):
        i = int(en * SR)
        if i < 0: x, i = x[-i:], 0
        x = x[:max(0, n - i)]
        s[i:i + len(x), 0] += x * v * (1 - pan) ** .5; s[i:i + len(x), 1] += x * v * (1 + pan) ** .5

    def golpe(f, l):
        x = np.arange(int(l * SR)) / SR
        return np.sin(2 * np.pi * (f * x + 44 * (1 - np.exp(-x * 30)) / 30)) * np.exp(-x * 13) * np.minimum(1, x * 300)

    for f, a in ((55, .10), (82.5, .05), (110.3, .04), (164.8, .02)):
        for c, d in ((0, .997), (1, 1.003)):
            s[:, c] += a * (.75 + .25 * np.sin(t * .4 + f)) * np.sin(2 * np.pi * f * d * t + .6 * np.sin(t * .7 + f))
    antes = None
    for k, tm in enumerate(plan["tomas"]):
        ini, l = tm["inicio"] / plan["fps"], tm["cuadros"] / plan["fps"]
        if k:
            x = np.arange(int(.5 * SR)) / SR
            e = np.where(x < .34, (x / .34) ** 3, np.exp(-(x - .34) * 16))
            poner(_banda(g.standard_normal(len(x)), 500, 5200) * e, ini - .34, .5 if tm["escena"] != antes else .22, (-1) ** k * .35)
            if tm["escena"] != antes:
                poner(golpe(42, .6), ini, .4)
        if tm["escena"] in ("corazon", "sangre"):
            q = (-(tm.get("desfase", 0)) - .0) % (1 / 1.3)  # cae con el latido que se ve
            while q < l - .1:
                poner(golpe(52, .4), ini + q + .06, .7); poner(golpe(68, .3), ini + q + .30, .45); q += 1 / 1.3
        antes = tm["escena"]
    s *= np.minimum(1, np.minimum(t / .05, (dur - t) / .4))[:, None]
    s = np.tanh(s * .9); s *= .5 / max(1e-6, np.abs(s).max())
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((s * 32767).astype(np.int16).tobytes())


def montar(plan: dict, cuadros: Path, voz: Path, trabajo: Path, musica: Path | None = None, volumen: float = .16) -> Path:
    from .render import igualar_volumen
    mudo, fondo, final = trabajo / "mudo.mp4", trabajo / "fondo.wav", trabajo / "A.mp4"
    _imagen(plan, Path(cuadros), mudo)
    _sonido(plan, fondo)
    if musica and Path(musica).exists():  # la música de la página, debajo del ambiente
        con = trabajo / "fondo_musica.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(fondo), "-stream_loop", "-1", "-i", str(musica), "-filter_complex",
                        f"[1:a]volume={volumen},aresample=48000[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
                        "-map", "[a]", str(con)], check=True)
        fondo = con
    # el fondo baja solo cuando habla la voz
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mudo), "-i", str(voz), "-i", str(fondo), "-filter_complex",
                    "[1:a]aresample=48000,apad,asplit=2[v][k];[2:a]volume=0.8[f];"
                    "[f][k]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=300[b];"
                    "[v][b]amix=inputs=2:duration=shortest:normalize=0[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    "-shortest", "-movflags", "+faststart", str(final)], check=True)
    igualar_volumen(final)
    return final
