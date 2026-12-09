"""Ritmo REAL de la voz de cada página (palabras por segundo), medido en cada video.

El guion se escribía con palabras_por_segundo de la configuración (2,5–2,7), pero la voz de Gemini habla
más despacio: los videos salían de 60–87 s cuando la página pedía 35–58 s. Ahora, tras cada narración, se
anota el ritmo medido y el guionista calcula el largo con la mediana de los últimos videos.
"""
from __future__ import annotations

import json
import statistics

from .config import DATOS

ARCHIVO = DATOS / "ritmo_voz.json"


def _leer() -> list[float]:
    try:
        return [float(x) for x in json.loads(ARCHIVO.read_text(encoding="utf-8"))]
    except Exception:  # noqa: BLE001
        return []


def anotar(guion: dict, segundos: float):
    palabras = sum(len(str(e.get("voz", "")).split()) for e in guion.get("escenas", []))
    if palabras < 30 or not segundos or segundos < 10:
        return
    valores = (_leer() + [round(palabras / segundos, 3)])[-15:]
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVO.write_text(json.dumps(valores), encoding="utf-8")


def real(defecto: float) -> float:
    """Mediana de lo medido (con 3 videos o más); si no, el valor de la configuración."""
    v = _leer()
    if len(v) < 3:
        return defecto
    return round(min(defecto, statistics.median(v)), 2)
