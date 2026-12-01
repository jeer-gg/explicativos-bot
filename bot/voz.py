"""Voz: Google Gemini (natural, gratis con clave de AI Studio) o Edge TTS de respaldo.

La voz se genera ANTES que las animaciones: su duración decide cuánto dura
cada escena, y las marcas de tiempo permiten animar justo cuando se dice algo.
"""
import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

PAUSA = 0.06  # aire mínimo entre escenas: la voz encadena una escena con la siguiente
MARGEN = 0.04  # margen antes de la primera palabra y después de la última


async def _tts(texto: str, voz: str, velocidad: str, destino: Path) -> list:
    try:
        com = edge_tts.Communicate(texto, voz, rate=velocidad, boundary="WordBoundary")
    except TypeError:  # versiones antiguas no tienen 'boundary'
        com = edge_tts.Communicate(texto, voz, rate=velocidad)
    palabras = []
    with open(destino, "wb") as f:
        async for trozo in com.stream():
            if trozo["type"] == "audio":
                f.write(trozo["data"])
            elif trozo["type"] == "WordBoundary":
                palabras.append({
                    "w": trozo["text"],
                    "t": round(trozo["offset"] / 1e7, 3),
                    "d": round(trozo["duration"] / 1e7, 3),
                })
    return palabras


def duracion(ruta: Path) -> float:
    salida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(ruta)],
        capture_output=True, text=True, check=True).stdout
    return float(salida.strip())


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def narrar_escena(texto: str, voz: str, velocidad: str, carpeta: Path, nombre: str) -> dict:
    """Genera el audio de una escena con su pausa final y sus palabras."""
    carpeta.mkdir(parents=True, exist_ok=True)
    crudo = carpeta / f"{nombre}.mp3"
    palabras = asyncio.run(_tts(texto, voz, velocidad, crudo))
    con_pausa = carpeta / f"{nombre}.wav"
    # Recorta el silencio que Edge TTS deja al principio y al final, y desplaza las marcas de tiempo.
    if palabras:
        inicio = max(0.0, palabras[0]["t"] - MARGEN)
        fin = palabras[-1]["t"] + palabras[-1]["d"] + MARGEN
        palabras = [{**p, "t": round(p["t"] - inicio, 3)} for p in palabras]
        recorte = ["-ss", f"{inicio:.3f}", "-to", f"{fin:.3f}"]
    else:
        recorte = []
    _ffmpeg("-i", str(crudo), *recorte, "-af", f"apad=pad_dur={PAUSA}", "-ar", "48000", "-ac", "2", str(con_pausa))
    return {"archivo": con_pausa, "duracion": duracion(con_pausa), "palabras": palabras}


def unir_audios(partes: list, destino: Path):
    lista = destino.with_suffix(".txt")
    lista.write_text("".join(f"file '{p.resolve()}'\n" for p in partes), encoding="utf-8")
    _ffmpeg("-f", "concat", "-safe", "0", "-i", str(lista), "-c:a", "pcm_s16le", str(destino))
    lista.unlink()


class VozPendiente(Exception):
    """La voz de Gemini no salió. Con `solo_gemini` el video NO se hace con otra voz: se guarda y se
    vuelve a intentar más tarde, para que todos los videos de la página tengan la misma voz."""


def narrar_guion(guion: dict, cfg: dict, carpeta_trabajo: Path, publico: Path) -> dict:
    """Narra el guion y le da a la voz el acabado de estudio (pedalboard)."""
    resultado = _narrar(guion, cfg, carpeta_trabajo, publico)
    from .acabado_voz import pulir
    from .realce_voz import realzar
    archivos = [publico / v["audio"] for v in resultado.values() if isinstance(v, dict) and v.get("audio")]
    for archivo in archivos:  # primero se reconstruyen los agudos (24 → 44,1 kHz), luego el acabado
        realzar(archivo, cfg)
    hechas = [pulir(archivo, cfg) for archivo in archivos]
    if any(hechas):
        print("Acabado de estudio aplicado a la voz")
    return resultado


def _narrar(guion: dict, cfg: dict, carpeta_trabajo: Path, publico: Path) -> dict:
    """Usa Gemini. Con `solo_gemini` (por defecto) nunca usa otra voz; si no, cae a Edge TTS."""
    import os
    solo = cfg["produccion"].get("solo_gemini", True)
    if cfg["produccion"].get("voz_motor", "edge") == "gemini":
        if not os.environ.get("GEMINI_API_KEY"):
            if solo:
                raise VozPendiente("falta el secreto GEMINI_API_KEY")
            AVISOS.append("Falta el secreto GEMINI_API_KEY: usé la voz de respaldo.")
        else:
            try:
                from .voz_gemini import narrar_guion_gemini
                return narrar_guion_gemini(guion, cfg, carpeta_trabajo, publico)
            except Exception as e:  # noqa: BLE001
                print("Gemini falló:", e)
                if solo:
                    raise VozPendiente(str(e)[:300]) from e
                AVISOS.append(f"La voz de Gemini falló ({str(e)[:300]}); usé la voz de respaldo.")
    return narrar_guion_edge(guion, cfg, carpeta_trabajo, publico)


AVISOS: list = []


def narrar_guion_edge(guion: dict, cfg: dict, carpeta_trabajo: Path, publico: Path) -> dict:
    """Narra todas las escenas y devuelve, por variante, audio y tiempos.

    Resultado: {"A": {"audio": "voz_A.wav", "escenas": [{inicio, duracion, palabras}]}, "B": ...}
    """
    p = cfg["produccion"]
    voz, velocidad = p["voz"], p["velocidad_voz"]
    escenas = guion["escenas"]
    narradas = [narrar_escena(e["voz"], voz, velocidad, carpeta_trabajo, f"esc{i}")
                for i, e in enumerate(escenas)]
    variantes = {"A": narradas}
    if p.get("ab_gancho") and guion.get("gancho_b", {}).get("voz"):
        gancho_b = narrar_escena(guion["gancho_b"]["voz"], voz, velocidad, carpeta_trabajo, "escB")
        variantes["B"] = [gancho_b] + narradas[1:]

    resultado = {}
    for nombre, lista in variantes.items():
        total = sum(n["duracion"] for n in lista)
        if total > 89:
            raise ValueError(f"La narración dura {total:.0f}s y Facebook acepta hasta 90s.")
        archivo = f"voz_{nombre}.wav"
        unir_audios([n["archivo"] for n in lista], publico / archivo)
        inicio, tiempos = 0.0, []
        for n in lista:
            tiempos.append({"inicio": round(inicio, 3), "duracion": round(n["duracion"], 3),
                            "palabras": n["palabras"]})
            inicio += n["duracion"]
        resultado[nombre] = {"audio": archivo, "escenas": tiempos, "total": round(total, 2)}
    (carpeta_trabajo / "tiempos.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1))
    return resultado
