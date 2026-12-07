"""Medidas visuales y de audio de un video, sin Claude (solo ffmpeg y numpy).

Son las que un estudio de 11.000 YouTube Shorts educativos (2025) encontró más ligadas al enganche:
energía del audio, variación y movimiento de la imagen, cambios de escena y contraste (los videos de
poco enganche eran oscuros, de bajo contraste y con tomas quietas). Se usan para tres cosas:
  1. revisar cada video del bot antes de publicarlo (calidad_visual.py);
  2. medir la estructura de los Reels virales de referencia (ritmo_viral.py);
  3. cruzar esas medidas con el tiempo visto en tus páginas (formula_propia.py).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

FPS_MEDIDA = 4          # cuadros por segundo que se analizan (suficiente y rápido)
ANCHO, ALTO = 72, 128   # miniatura en grises
UMBRAL_CAMBIO = 2.2     # diferencia media (0-255) a partir de la cual "algo cambia" en pantalla
UMBRAL_CORTE = 28.0     # diferencia media que cuenta como corte de plano


def _cuadros(video: Path) -> np.ndarray:
    crudo = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video), "-vf",
         f"fps={FPS_MEDIDA},scale={ANCHO}:{ALTO},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True).stdout
    n = len(crudo) // (ANCHO * ALTO)
    return np.frombuffer(crudo[: n * ANCHO * ALTO], dtype=np.uint8).reshape(n, ALTO, ANCHO).astype(np.float32)


def _energia_audio(video: Path) -> float | None:
    """Cuánto varía el volumen (desviación del nivel en ventanas de 0,5 s, en dB). Voz plana = bajo."""
    try:
        crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "8000",
                                "-f", "s16le", "-"], capture_output=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    s = np.frombuffer(crudo, dtype=np.int16).astype(np.float32)
    v = 4000
    if len(s) < v * 4:
        return None
    rms = np.sqrt(np.mean(s[: len(s) // v * v].reshape(-1, v) ** 2, axis=1)) + 1e-3
    db = 20 * np.log10(rms / 32768)
    db = db[db > -55]  # sin los silencios
    return round(float(np.std(db)), 2) if len(db) > 4 else None


def _zona_central(f: np.ndarray) -> np.ndarray:
    """La franja donde va lo importante (sin la franja de subtítulos de arriba)."""
    return f[..., int(ALTO * 0.25): int(ALTO * 0.88), :]


def medir(video: Path, cortes: list[float] | None = None) -> dict | None:
    """Medidas de todo el video. cortes: segundos de cada cambio de plano si ya se conocen."""
    try:
        f = _cuadros(Path(video))
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError) as e:
        print("Medidas: no pude leer el video:", str(e)[:150])
        return None
    if len(f) < FPS_MEDIDA * 3:
        return None
    dur = len(f) / FPS_MEDIDA
    centro = _zona_central(f)
    dif = np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))
    if cortes is None:
        cortes = [round((i + 1) / FPS_MEDIDA, 2) for i, d in enumerate(dif) if d > UMBRAL_CORTE]
    cambia = dif > UMBRAL_CAMBIO
    # tramo más largo sin que cambie nada en pantalla
    largo = actual = 0
    for c in cambia:
        actual = 0 if c else actual + 1
        largo = max(largo, actual)
    tramos = {"0-3": (0, 3), "3-10": (3, 10), "10-30": (10, 30), "30-fin": (30, max(30.0, dur))}
    cortes_tramo = {}
    for k, (a, b) in tramos.items():
        if dur > a:
            fin = min(b, dur)
            cortes_tramo[k] = round(10 * sum(1 for c in cortes if a <= c < fin) / max(0.5, fin - a), 1)
    return {
        "duracion": round(dur, 1),
        "brillo": round(float(centro.mean()), 1),                     # 0-255
        "contraste": round(float(centro.std(axis=(1, 2)).mean()), 1),  # 0-128
        "oscuro": round(float((centro < 40).mean()) * 100, 1),         # % de la zona importante casi negra
        "movimiento": round(float(dif[dif <= UMBRAL_CORTE].mean()) if (dif <= UMBRAL_CORTE).any() else 0.0, 2),
        "cambio_cada": round(dur / max(1, int(cambia.sum())), 2),      # segundos entre cambios visibles
        "max_sin_cambio": round(largo / FPS_MEDIDA, 2),
        "cortes_por_10s": round(10 * len(cortes) / dur, 1),
        "cortes_por_tramo": cortes_tramo,                               # cortes cada 10 s en cada tramo
        "energia_audio": _energia_audio(Path(video)),
    }


def _es_pared(img: np.ndarray) -> bool:
    """Cuadro casi vacío: una superficie lisa (pared, columna, tabla) llena la pantalla. Pasa cuando la
    cámara queda dentro o pegada a un objeto, o algo se le pone delante. Medido en videos del bot: los
    cuadros buenos dejan menos del 60 % de la imagen sin detalle; los tapados, más del 65 % y casi todo
    de un mismo tono. Los cielos oscuros (noche, espacio) no cuentan."""
    from PIL import Image
    a = np.asarray(Image.fromarray(img.astype(np.uint8)).resize((90, 160)), dtype=np.float32)
    detalle = np.abs(np.diff(a, axis=1))[:-1, :] + np.abs(np.diff(a, axis=0))[:, :-1]
    liso = float((detalle < 3).mean())
    mediana = float(np.median(a))
    uniforme = float((np.abs(a - mediana) < 12).mean())
    return liso >= 0.65 and uniforme >= 0.40 and mediana >= 45


def por_tomas(cuadros: Path, tomas: list[dict], duracion: float, fps: int = 30) -> list[dict]:
    """Medidas de cada toma a partir de los cuadros ya grabados (f00000.jpg...), sin volver a dibujar."""
    from PIL import Image

    def gris(seg: float) -> np.ndarray | None:
        i = max(0, min(int(duracion * fps) - 1, int(seg * fps)))
        ruta = cuadros / f"f{i:05d}.jpg"
        if not ruta.exists():
            return None
        return np.asarray(Image.open(ruta).convert("L").resize((ANCHO, ALTO)), dtype=np.float32)

    salida = []
    for k, tm in enumerate(tomas):
        ini = float(tm.get("t", 0))
        fin = float(tomas[k + 1]["t"]) if k + 1 < len(tomas) else duracion
        largo = max(0.05, fin - ini)
        muestras = [ini + largo * x for x in (0.15, 0.5, 0.85)]
        imgs = [g for g in (gris(s) for s in muestras) if g is not None]
        if not imgs:
            continue
        pila = np.stack(imgs)
        centro = _zona_central(pila)
        mov = float(np.abs(np.diff(pila, axis=0)).mean()) if len(imgs) > 1 else 0.0
        medio = imgs[len(imgs) // 2]
        huella = np.asarray(Image.fromarray(medio.astype(np.uint8)).resize((18, 32)), dtype=np.float32)
        huella = (huella - huella.mean()) / (huella.std() + 1e-3)
        # Barrido fino (cada 0,25 s): momentos en blanco o tapados que las 3 muestras no ven
        seg_pared = seg_negro = 0.0
        paso = 0.25
        t = ini + 0.05
        while t < fin - 0.05:
            img = gris(t)
            if img is not None:
                if _es_pared(img):
                    seg_pared += paso
                elif float((img < 25).mean()) >= 0.92:
                    seg_negro += paso
            t += paso
        salida.append({"toma": k, "inicio": round(ini, 2), "duracion": round(largo, 2),
                       "huella": huella, "seg_pared": round(seg_pared, 2), "seg_negro": round(seg_negro, 2),
                       "medio": round(ini + largo / 2, 2),
                       "brillo": round(float(centro.mean()), 1),
                       "contraste": round(float(centro.std(axis=(1, 2)).mean()), 1),
                       "oscuro": round(float((centro < 40).mean()) * 100, 1),
                       "movimiento": round(mov, 2)})
    return salida
