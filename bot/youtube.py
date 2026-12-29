"""Publicación de Shorts en YouTube con la API oficial.

- Conectar un canal (una sola vez, desde el teléfono): python -m bot.youtube
- El permiso es el oficial de Google; el bot nunca ve la contraseña y se puede quitar en
  https://myaccount.google.com/connections
"""
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import config

API = "https://www.googleapis.com/youtube/v3"
SUBIR = "https://www.googleapis.com/upload/youtube/v3/videos"
ANALITICA = "https://youtubeanalytics.googleapis.com/v2/reports"
TOKEN = "https://oauth2.googleapis.com/token"
CODIGO = "https://oauth2.googleapis.com/device/code"
PERMISO = "https://www.googleapis.com/auth/youtube"

ULTIMA = {"programado": False}
_acceso: dict = {}  # canal -> (token, vence)


class ErrorDeYouTube(RuntimeError):
    pass


def _motivo(r) -> str:
    """Solo el motivo que da Google: nunca la petición, que lleva claves."""
    try:
        e = r.json().get("error")
        if isinstance(e, dict):
            razon = (e.get("errors") or [{}])[0].get("reason", "")
            return f"{razon} {e.get('message', '')}".strip()[:300]
        return str(e)[:100]
    except (ValueError, AttributeError):
        return f"HTTP {r.status_code}"


def _token(canal: str | None = None) -> str:
    canal = canal or config.CANAL
    guardado = _acceso.get(canal)
    if guardado and guardado[1] > time.time() + 60:
        return guardado[0]
    cliente, secreto, permiso = config.credenciales_youtube(canal)
    if not all((cliente, secreto, permiso)):
        raise ErrorDeYouTube(f"Faltan claves de YouTube: YT_CLIENT_ID, YT_CLIENT_SECRET o "
                             f"YT_REFRESH_TOKEN_{canal.upper()}")
    r = requests.post(TOKEN, data={"client_id": cliente, "client_secret": secreto,
                                   "refresh_token": permiso, "grant_type": "refresh_token"}, timeout=60)
    if not r.ok:
        raise ErrorDeYouTube(f"Google no aceptó la autorización ({_motivo(r)}). Si dice invalid_grant, "
                             "lanza la tarea conectar_youtube y guarda la clave nueva.")
    d = r.json()
    _acceso[canal] = (d["access_token"], time.time() + int(d.get("expires_in", 3000)))
    return d["access_token"]


def _cab(canal: str | None = None) -> dict:
    return {"Authorization": f"Bearer {_token(canal)}"}


def _enviar(url: str, datos: bytes) -> dict:
    """Sube el archivo; si se corta, pregunta a YouTube cuánto recibió y sigue desde ahí
    (así nunca se crean dos copias del mismo video)."""
    total, desde = len(datos), 0
    for intento in range(6):
        try:
            r = requests.put(url, data=datos[desde:], timeout=900, headers={
                **_cab(), "Content-Type": "video/mp4", "Content-Range": f"bytes {desde}-{total - 1}/{total}"})
            if r.status_code in (200, 201):
                return r.json()
            if r.status_code != 308 and r.status_code < 500:
                raise ErrorDeYouTube(f"YouTube rechazó el video: {_motivo(r)}")
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(10 * (intento + 1))
        try:
            r = requests.put(url, timeout=60, headers={**_cab(), "Content-Range": f"bytes */{total}"})
        except (requests.ConnectionError, requests.Timeout):
            continue
        if r.status_code in (200, 201):
            return r.json()
        if r.status_code == 308:
            rango = r.headers.get("Range", "")
            desde = int(rango.rsplit("-", 1)[1]) + 1 if "-" in rango else 0
    raise ErrorDeYouTube("La subida se cortó varias veces. Antes de reintentar, mira en YouTube Studio si quedó.")


def publicar_reel(ruta: Path, descripcion: str, titulo: str = "", programar: int | None = None) -> str:
    """Sube el Short. Con `programar` (hora UNIX) YouTube lo hace público a esa hora."""
    cfg = config.cargar_config()
    pub = cfg["publicacion"]
    limpiar = lambda s: s.replace("<", "").replace(">", "").strip()  # noqa: E731  (YouTube no los acepta)
    estado = {"privacyStatus": "private" if programar else "public",
              "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": bool(pub.get("contenido_sintetico", False))}
    if programar:
        estado["publishAt"] = datetime.fromtimestamp(programar, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    idioma = config.codigo_idioma(cfg)
    cuerpo = {"snippet": {"title": (limpiar(titulo) or limpiar(descripcion))[:100],
                          "description": limpiar(descripcion)[:4500],
                          "tags": [h.lstrip("#") for h in pub.get("hashtags", [])][:15],
                          "categoryId": str(pub.get("categoria_youtube", "27")),  # 27 = Educación
                          "defaultLanguage": idioma, "defaultAudioLanguage": idioma},
              "status": estado}
    datos = Path(ruta).read_bytes()
    r = requests.post(SUBIR, params={"uploadType": "resumable", "part": "snippet,status"}, json=cuerpo,
                      headers={**_cab(), "X-Upload-Content-Type": "video/mp4",
                               "X-Upload-Content-Length": str(len(datos))}, timeout=60)
    if not r.ok:
        raise ErrorDeYouTube(f"YouTube no aceptó empezar la subida: {_motivo(r)}")
    video = _enviar(r.headers["Location"], datos)
    ULTIMA["programado"] = bool(programar)
    if not programar and (video.get("status") or {}).get("privacyStatus") == "private":
        _avisar_privado(video["id"])
    return video["id"]


def _avisar_privado(video_id: str):
    from . import telegram
    telegram.aviso_seguro(f"YouTube dejó en privado el video {video_id}. Suele pasar mientras Google no revisa "
                          "la app. Puedes ponerlo público a mano en YouTube Studio.")


def borrar(video_id: str) -> None:
    r = requests.delete(f"{API}/videos", params={"id": video_id}, headers=_cab(), timeout=60)
    if not r.ok and r.status_code != 404:
        raise ErrorDeYouTube(f"No se pudo borrar: {_motivo(r)}")


def metricas(video_id: str) -> dict:
    """Resultados del Short, con los mismos nombres que usa el aprendizaje del bot (vistas y tiempo
    medio en milisegundos). Si Google no da la retención, quedan las vistas, me gusta y comentarios."""
    r = requests.get(f"{API}/videos", params={"part": "statistics,status", "id": video_id}, headers=_cab(), timeout=60)
    if not r.ok:
        raise ErrorDeYouTube(_motivo(r))
    items = r.json().get("items") or []
    if not items:
        return {}
    if (items[0].get("status") or {}).get("privacyStatus") == "private":
        _avisar_privado(video_id)
        return {}
    s = items[0].get("statistics") or {}
    m = {"fb_reels_total_plays": int(s.get("viewCount", 0)), "me_gusta": int(s.get("likeCount", 0)),
         "comentarios": int(s.get("commentCount", 0))}
    fila = _analitica("averageViewDuration,averageViewPercentage,shares,subscribersGained", f"video=={video_id}")
    if fila:
        m.update(post_video_avg_time_watched=float(fila[0]) * 1000, porcentaje_visto=float(fila[1]),
                 compartidos=int(fila[2]), suscriptores_ganados=int(fila[3]))
    return m


def _analitica(campos: str, filtro: str = "", dias: int = 365) -> list | None:
    hoy = datetime.now(timezone.utc).date()
    params = {"ids": "channel==MINE", "metrics": campos, "startDate": str(hoy - timedelta(days=dias)), "endDate": str(hoy)}
    if filtro:
        params["filters"] = filtro
    try:
        r = requests.get(ANALITICA, params=params, headers=_cab(), timeout=60)
        filas = r.json().get("rows") if r.ok else None
    except (requests.RequestException, ValueError):
        return None
    return filas[0] if filas else None


def resumen_canal() -> dict:
    """Suscriptores y vistas del canal, para que el gerente mida la meta de monetización."""
    r = requests.get(f"{API}/channels", params={"part": "statistics,snippet", "mine": "true"}, headers=_cab(), timeout=60)
    if not r.ok:
        raise ErrorDeYouTube(_motivo(r))
    items = r.json().get("items") or []
    if not items:
        raise ErrorDeYouTube("Esa cuenta de Google no tiene canal de YouTube.")
    s = items[0].get("statistics") or {}
    d = {"canal": items[0]["snippet"]["title"], "suscriptores": int(s.get("subscriberCount", 0)),
         "vistas_totales": int(s.get("viewCount", 0))}
    fila = _analitica("views", dias=90)
    if fila:
        d["vistas_90_dias"] = int(fila[0])
    return d


def comprobar(canal: str) -> tuple[bool, str]:
    actual = config.CANAL
    try:
        config.usar_canal(canal)
        d = resumen_canal()
        return True, f"canal «{d['canal']}» ({d['suscriptores']} suscriptores)"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:250] if isinstance(e, ErrorDeYouTube) else type(e).__name__
    finally:
        config.usar_canal(actual)


def conectar(canal: str) -> bool:
    """El bot manda un código por Telegram; lo escribes en google.com/device y autorizas tu canal."""
    from .telegram import mensaje
    cliente, secreto = os.environ.get("YT_CLIENT_ID", "").strip(), os.environ.get("YT_CLIENT_SECRET", "").strip()
    if not cliente or not secreto:
        mensaje("Para conectar YouTube faltan los secretos YT_CLIENT_ID y YT_CLIENT_SECRET en GitHub.")
        return False
    r = requests.post(CODIGO, data={"client_id": cliente, "scope": PERMISO}, timeout=60)
    if not r.ok:
        mensaje(f"Google no aceptó la app: {_motivo(r)}. Debe ser del tipo «TVs and Limited Input devices».")
        return False
    d = r.json()
    mensaje(f"Conectar YouTube ({canal}):\n1. Abre {d['verification_url']}\n2. Escribe el código del próximo mensaje\n"
            f"3. Elige el canal correcto y toca Permitir\nTienes {int(d['expires_in']) // 60} minutos.")
    mensaje(d["user_code"])
    pausa, limite = int(d.get("interval", 5)), time.time() + int(d["expires_in"])
    while time.time() < limite:
        time.sleep(pausa)
        r = requests.post(TOKEN, data={"client_id": cliente, "client_secret": secreto, "device_code": d["device_code"],
                                       "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}, timeout=60)
        if r.ok:
            permiso = r.json().get("refresh_token")
            if not permiso:
                mensaje("Google no entregó la clave permanente. Vuelve a lanzar conectar_youtube.")
                return False
            mensaje("Listo. Guarda la clave del próximo mensaje como secreto en GitHub (Settings, Secrets and "
                    f"variables, Actions) con este nombre:\n\nYT_REFRESH_TOKEN_{canal.upper()}\n\n"
                    "Después borra ese mensaje de Telegram.")
            mensaje(permiso)
            return True
        error = _motivo(r)
        if error == "slow_down":
            pausa += 5
        elif error != "authorization_pending":
            mensaje(f"No se pudo autorizar: {error}")
            return False
    mensaje("Se acabó el tiempo. Vuelve a lanzar conectar_youtube.")
    return False


if __name__ == "__main__":
    pagina = os.environ.get("PAGINA", "").strip() or "whatif"
    if pagina not in config.canales():
        raise SystemExit("Página desconocida")
    raise SystemExit(0 if conectar(pagina) else 1)
