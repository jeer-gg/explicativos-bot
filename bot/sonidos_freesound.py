"""Efectos de sonido reales de Freesound (freesound.org, API v2) para los cortes y los golpes.

Los Reels virales ponen un "whoosh" grabado en cada cambio de plano y un golpe en los momentos
clave. Este módulo baja una sola vez un banco pequeño de sonidos con licencia CC0 (dominio público:
sin crédito ni permisos), los recorta, les quita el silencio del principio, los iguala de volumen y
los guarda en data/sfx-freesound, que se conserva entre ejecuciones con el resto de la memoria.

Necesita la clave gratis de https://freesound.org/apiv2/apply en el secreto FREESOUND_API_KEY.
Sin clave, o si algo falla, el bot usa los efectos sintetizados de siempre.
"""
from __future__ import annotations

import json
import os
import random
import subprocess
import tempfile
from pathlib import Path

from .config import DATOS_PRINCIPAL

CARPETA = DATOS_PRINCIPAL / "sfx-freesound"
INDICE = CARPETA / "indice.json"
API = "https://freesound.org/apiv2/search/text/"

# tipo: búsquedas, duración permitida (s), pico final (dBFS), corte de graves (Hz)
TIPOS = {
    "corte": {"busquedas": ["whoosh", "swoosh transition", "swish fast"], "duracion": (0.2, 1.4),
              "pico": -8.0, "graves": 180},
    "sello": {"busquedas": ["impact hit", "cinematic hit boom", "punch impact"], "duracion": (0.15, 1.8),
              "pico": -6.0, "graves": 45},
}
OPCIONES = {"activo": True, "por_tipo": 6, "volumen": 0.6}
_BANCO: dict | None = None


def _ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def _procesar(origen: Path, destino: Path, tipo: str) -> float:
    """Deja el sonido listo para mezclar y devuelve en qué segundo suena más fuerte."""
    import numpy as np
    import soundfile as sf
    t = TIPOS[tipo]
    maximo = t["duracion"][1]
    _ffmpeg("-i", str(origen), "-af",
            f"silenceremove=start_periods=1:start_threshold=-45dB,highpass=f={t['graves']},"
            f"atrim=0:{maximo},afade=t=out:st={max(0.0, maximo - 0.12)}:d=0.12,aformat=sample_rates=48000",
            "-ac", "2", str(destino))
    datos, sr = sf.read(str(destino), dtype="float32", always_2d=True)
    if not len(datos):
        raise ValueError("sonido vacío")
    pico = float(np.abs(datos).max()) or 1.0
    datos *= (10 ** (t["pico"] / 20)) / pico
    # cola suave para que no termine de golpe
    n = min(len(datos), int(0.05 * sr))
    datos[-n:] *= np.linspace(1, 0, n)[:, None]
    sf.write(str(destino), datos, sr, subtype="PCM_16")
    energia = np.convolve(np.abs(datos).mean(axis=1), np.ones(int(0.02 * sr)), mode="same")
    return round(float(np.argmax(energia)) / sr, 3)


def preparar(cfg: dict | None = None) -> bool:
    """Completa el banco si falta algo (solo la primera vez hace descargas). Nunca falla."""
    OPCIONES.update(((cfg or {}).get("produccion") or {}).get("sonidos_reales") or {})
    if not OPCIONES.get("activo", True):
        return False
    indice = _leer()
    por_tipo = int(OPCIONES.get("por_tipo", 6))
    faltan = {tipo for tipo in TIPOS if sum(1 for s in indice if s["tipo"] == tipo) < por_tipo}
    if not faltan:
        return True
    clave = os.environ.get("FREESOUND_API_KEY", "").strip()
    if not clave:
        if not indice:
            print("Sonidos reales: falta el secreto FREESOUND_API_KEY; uso los sintetizados")
        return bool(indice)
    try:
        import requests
        CARPETA.mkdir(parents=True, exist_ok=True)
        usados = {s["id"] for s in indice}
        for tipo in sorted(faltan):
            t = TIPOS[tipo]
            candidatos = []
            for q in t["busquedas"]:
                r = requests.get(API, timeout=30, params={
                    "query": q, "token": clave, "page_size": 20, "sort": "rating_desc",
                    "filter": f'license:"Creative Commons 0" duration:[{t["duracion"][0]} TO {t["duracion"][1]}]',
                    "fields": "id,name,previews,duration,license,num_ratings,avg_rating"})
                r.raise_for_status()
                candidatos += r.json().get("results", [])
            # los mejor valorados por la comunidad primero, sin repetir
            candidatos.sort(key=lambda c: (-((c.get("num_ratings") or 0) >= 3), -(c.get("avg_rating") or 0)))
            tengo = sum(1 for s in indice if s["tipo"] == tipo)
            for c in candidatos:
                if tengo >= por_tipo:
                    break
                if c["id"] in usados or "Creative Commons 0" not in str(c.get("license", "")) and \
                        "publicdomain/zero" not in str(c.get("license", "")):
                    continue
                url = (c.get("previews") or {}).get("preview-hq-mp3")
                if not url:
                    continue
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        bruto = Path(tmp) / "bruto.mp3"
                        bruto.write_bytes(requests.get(url, timeout=60).content)
                        destino = CARPETA / f"{tipo}-{c['id']}.wav"
                        pico = _procesar(bruto, destino, tipo)
                    indice.append({"tipo": tipo, "archivo": destino.name, "pico": pico, "id": c["id"],
                                   "nombre": c.get("name", ""), "licencia": "CC0"})
                    usados.add(c["id"])
                    tengo += 1
                except Exception as e:  # noqa: BLE001
                    print("Sonido descartado:", c.get("name"), str(e)[:120])
        INDICE.write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")
        global _BANCO
        _BANCO = None
        print("Sonidos reales listos:", {tipo: sum(1 for s in indice if s["tipo"] == tipo) for tipo in TIPOS})
        return bool(indice)
    except Exception as e:  # noqa: BLE001
        print("Sonidos reales no disponibles; uso los sintetizados:", str(e)[:200])
        return bool(indice)


def _leer() -> list:
    try:
        return [s for s in json.loads(INDICE.read_text(encoding="utf-8")) if (CARPETA / s["archivo"]).exists()]
    except Exception:  # noqa: BLE001
        return []


def banco() -> dict:
    """{tipo: [(ruta, segundo_del_pico), ...]} con lo que haya en disco (vacío si no hay nada)."""
    global _BANCO
    if _BANCO is None:
        _BANCO = {}
        if OPCIONES.get("activo", True):
            for s in _leer():
                _BANCO.setdefault(s["tipo"], []).append((CARPETA / s["archivo"], float(s.get("pico", 0))))
    return _BANCO


def elegir(tipo: str, cantidad: int, semilla: str) -> list:
    """Una lista de sonidos del tipo, variada y sin repetir el mismo dos veces seguidas."""
    opciones = banco().get(tipo) or []
    if not opciones:
        return []
    azar = random.Random(semilla)
    salida, anterior = [], None
    for _ in range(cantidad):
        posibles = [o for o in opciones if o is not anterior] or opciones
        anterior = azar.choice(posibles)
        salida.append(anterior)
    return salida
