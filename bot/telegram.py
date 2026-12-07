"""Bot de Telegram para aprobar videos y recibir avisos."""
import json
import math
import subprocess
import tempfile
from pathlib import Path

import requests

from . import config
from .config import secreto

API = "https://api.telegram.org/bot{token}/{metodo}"


def _url(metodo: str) -> str:
    return API.format(token=secreto("TELEGRAM_BOT_TOKEN"), metodo=metodo)


def _chat() -> str:
    return secreto("TELEGRAM_CHAT_ID")


def _pagina() -> str:
    """Con más de una página trabajando, cada aviso dice de cuál es."""
    try:
        activas = [c for c in config.canales() if config.canal_listo(c)]
    except Exception:  # noqa: BLE001
        return ""
    if len(activas) < 2:
        return ""
    nombre = config.cargar_config(config.CANAL)["canal"].get("etiqueta") or config.CANAL.capitalize()
    return f"[{nombre}] "


def mensaje(texto: str, botones: list | None = None):
    datos = {"chat_id": _chat(), "text": (_pagina() + texto)[:4000]}
    if botones:
        datos["reply_markup"] = json.dumps({"inline_keyboard": botones})
    r = requests.post(_url("sendMessage"), data=datos, timeout=60)
    r.raise_for_status()


MAX_VIDEO = 45_000_000


def _duracion(ruta):
    datos = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                    "format=duration:stream=codec_type", "-of", "json", str(ruta)], timeout=30)
    info = json.loads(datos)
    dur = float(info["format"]["duration"])
    tipos = {s["codec_type"] for s in info["streams"]}
    if not math.isfinite(dur) or dur <= 0 or "video" not in tipos:
        raise ValueError("video inválido")
    return dur, tipos


def _comprimir(ruta, destino, limite, altura):
    dur, tipos = _duracion(ruta)
    kbps = int(limite * 8 * 0.90 / dur / 1000) - 96
    if kbps < 80:
        return False
    filtro = f"scale=w='min(iw,{altura})':h='min(ih,{altura * 16 // 9})':force_original_aspect_ratio=decrease:force_divisible_by=2"
    base = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(ruta),
            "-map", "0:v:0", "-vf", filtro, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast",
            "-b:v", f"{min(kbps, 3500)}k", "-passlogfile", str(destino) + ".pass"]
    subprocess.run(base + ["-pass", "1", "-an", "-f", "null", "-"], check=True, timeout=900, capture_output=True)
    subprocess.run(base + ["-pass", "2", "-map", "0:a:0?", "-c:a", "aac", "-b:a", "96k",
                           "-movflags", "+faststart", str(destino)], check=True, timeout=900, capture_output=True)
    nueva, nuevos = _duracion(destino)
    return (destino.stat().st_size <= limite and abs(nueva - dur) <= 0.5
            and ("audio" not in tipos or "audio" in nuevos))


def video(ruta, texto: str, botones: list | None = None, avisar_fallo=True) -> bool:
    """Entrega el original o una copia temporal; nunca modifica el original."""
    datos = {"chat_id": _chat(), "caption": (_pagina() + texto)[:1000], "supports_streaming": "true"}
    if botones:
        datos["reply_markup"] = json.dumps({"inline_keyboard": botones})
    ruta = Path(ruta)
    motivo = "archivo demasiado grande"

    def enviar(archivo):
        with archivo.open("rb") as f:
            return requests.post(_url("sendVideo"), data=datos, files={"video": ("video.mp4", f, "video/mp4")}, timeout=600)

    try:
        if ruta.stat().st_size <= MAX_VIDEO:
            r = enviar(ruta)
            if r.ok and r.json().get("ok"):
                return True
            motivo = f"HTTP {r.status_code}"
            if r.status_code != 413:
                raise ValueError("envío rechazado")
        with tempfile.TemporaryDirectory(prefix="telegram-preview-") as tmp:
            for limite, altura in [(MAX_VIDEO, 720), (30_000_000, 540), (15_000_000, 360)]:
                destino = Path(tmp) / "preview.mp4"
                if not _comprimir(ruta, destino, limite, altura):
                    continue
                r = enviar(destino)
                if r.ok and r.json().get("ok"):
                    return True
                motivo = f"HTTP {r.status_code}"
                if r.status_code != 413:
                    break
    except Exception as e:
        # No imprimir excepciones de requests: podrían contener el token del bot.
        motivo = f"{motivo}; {type(e).__name__}"
    if avisar_fallo:
        try:
            mensaje(f"No pude enviar la vista previa ({motivo}). {texto}", botones)
        except Exception:
            print("Telegram: tampoco se pudo enviar el aviso de vista previa")
    return False


def audio(ruta, texto: str):
    with open(ruta, "rb") as f:
        r = requests.post(_url("sendAudio"), data={"chat_id": _chat(), "caption": (_pagina() + texto)[:1000]},
                          files={"audio": f}, timeout=300)
    if not r.ok:
        mensaje(f"No pude enviar el audio ({r.status_code}). {texto}")


def actualizaciones(offset: int, espera: int = 0) -> list:
    """espera > 0: Telegram mantiene la conexión abierta hasta que toques un botón (máx. espera s)."""
    r = requests.get(_url("getUpdates"), params={"offset": offset, "timeout": espera,
                                                 "allowed_updates": json.dumps(["callback_query", "message"])},
                     timeout=espera + 30)
    r.raise_for_status()
    return r.json().get("result", [])


def responder_boton(id_callback: str, texto: str):
    requests.post(_url("answerCallbackQuery"), data={"callback_query_id": id_callback, "text": texto},
                  timeout=30)


def aviso_seguro(texto: str):
    """Avisa sin romper nada si Telegram no está configurado."""
    try:
        mensaje(texto)
    except Exception as e:  # noqa: BLE001
        print("No se pudo avisar por Telegram:", e)
