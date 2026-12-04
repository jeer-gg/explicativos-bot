"""Bot de Telegram para aprobar videos y recibir avisos."""
import json
import os
import re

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


_SECRETOS = ("GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY",
             "OPENAI_API_KEY", "GH_TOKEN", "GITHUB_TOKEN")
_PARECE_CLAVE = re.compile(r"(AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-.]{20,}|sk-[0-9A-Za-z_\-]{20,}"
                           r"|EAA[0-9A-Za-z]{30,}|ya29\.[0-9A-Za-z_\-.]{20,})")


def tapar(texto: str) -> str:
    """Nunca manda claves ni tokens por Telegram, aunque vengan dentro de un error."""
    texto = str(texto)
    for nombre in list(_SECRETOS) + [k for k in os.environ if k.startswith("FB_") or "TOKEN" in k or "KEY" in k]:
        for trozo in re.split(r"[\s,;]+", os.environ.get(nombre) or ""):
            if len(trozo) >= 12:
                texto = texto.replace(trozo, "[oculto]")
    return _PARECE_CLAVE.sub("[oculto]", texto)


def mensaje(texto: str, botones: list | None = None):
    datos = {"chat_id": _chat(), "text": tapar(_pagina() + texto)[:4000]}
    if botones:
        datos["reply_markup"] = json.dumps({"inline_keyboard": botones})
    r = requests.post(_url("sendMessage"), data=datos, timeout=60)
    r.raise_for_status()


def video(ruta, texto: str, botones: list | None = None):
    datos = {"chat_id": _chat(), "caption": tapar(_pagina() + texto)[:1000], "supports_streaming": "true"}
    if botones:
        datos["reply_markup"] = json.dumps({"inline_keyboard": botones})
    with open(ruta, "rb") as f:
        r = requests.post(_url("sendVideo"), data=datos, files={"video": f}, timeout=600)
    if not r.ok:  # por ejemplo, si pesa más de 50 MB
        mensaje(f"No pude enviar el video por Telegram ({r.status_code}). {texto}", botones)


def foto(ruta, texto: str = ""):
    with open(ruta, "rb") as f:
        r = requests.post(_url("sendPhoto"), data={"chat_id": _chat(), "caption": tapar(_pagina() + texto)[:1000]},
                          files={"photo": f}, timeout=120)
    if not r.ok:
        mensaje(texto)


def audio(ruta, texto: str):
    with open(ruta, "rb") as f:
        r = requests.post(_url("sendAudio"), data={"chat_id": _chat(), "caption": tapar(_pagina() + texto)[:1000]},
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
