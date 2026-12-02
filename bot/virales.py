"""Virales que manda el dueño por Telegram (enlaces de Facebook, Instagram, TikTok o YouTube).

Pegas el enlace de un video que viste con muchas vistas (puedes escribir el tema al lado) y el bot:
  1. Lee lo que puede del enlace (título, descripción, vistas) con yt-dlp.
  2. Te pregunta con botones para qué página es (o las dos).
  3. Lo guarda como tema ganador elegido por ti, con prioridad sobre los de YouTube; los de
     Facebook pesan más, porque es el algoritmo donde se publica.
  4. En la producción intenta bajar el audio y transcribirlo para saber exactamente de qué trata y
     cuál es el gancho. Si no se puede leer (Instagram muchas veces pide iniciar sesión), te pide el
     tema en una línea y lo guarda igual.
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import config, telegram

ARCHIVO = "virales_manuales.json"        # en la carpeta de datos de cada página
POR_ASIGNAR = "virales_por_asignar.json"  # en la carpeta principal, mientras eliges la página
URL = re.compile(r"https?://\S+")
PESO_PLATAFORMA = {"facebook": 3.0, "instagram": 2.0, "tiktok": 1.5, "youtube": 1.0, "otro": 1.0}
NOMBRE_PLATAFORMA = {"facebook": "Facebook", "instagram": "Instagram", "tiktok": "TikTok",
                     "youtube": "YouTube", "otro": "web"}


def plataforma(url: str) -> str:
    u = url.lower()
    if "facebook.com" in u or "fb.watch" in u or "fb.com" in u:
        return "facebook"
    if "instagram.com" in u or "instagr.am" in u:
        return "instagram"
    if "tiktok.com" in u:
        return "tiktok"
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    return "otro"


def _leer(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def _guardar(ruta: Path, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


def _ruta_pagina(canal: str) -> Path:
    return config.ruta_datos(canal) / ARCHIVO


def _por_asignar() -> dict:
    return _leer(config.DATOS_PRINCIPAL / POR_ASIGNAR, {})


def _guardar_por_asignar(d: dict):
    _guardar(config.DATOS_PRINCIPAL / POR_ASIGNAR, d)


def lista(canal: str | None = None) -> list[dict]:
    return _leer(_ruta_pagina(canal or config.CANAL), [])


def leer_enlace(url: str) -> dict:
    """Lo que se pueda leer sin descargar: título, descripción y vistas. {} si no se puede."""
    try:
        import yt_dlp
    except ImportError:
        return {}
    opciones = {"quiet": True, "no_warnings": True, "skip_download": True, "socket_timeout": 20,
                "noplaylist": True}
    try:
        with yt_dlp.YoutubeDL(opciones) as ydl:
            info = ydl.extract_info(url, download=False) or {}
    except Exception as e:  # noqa: BLE001
        print("No pude leer el enlace:", str(e).splitlines()[0][:160] if str(e) else e)
        return {}
    titulo = (info.get("title") or "").strip()
    descripcion = (info.get("description") or "").strip()
    # En Facebok e Instagram el "título" suele ser genérico ("Video by ..."): mejor la descripción
    if descripcion and (not titulo or re.match(r"(?i)^(video|reel|instagram|facebook)\b", titulo)):
        titulo = descripcion.split("\n")[0][:140]
    return {"titulo": titulo, "descripcion": descripcion[:600], "vistas": int(info.get("view_count") or 0),
            "creador": info.get("uploader") or info.get("channel") or "", "duracion": info.get("duration")}


def _paginas() -> list[tuple[str, str]]:
    """(canal, nombre) de las páginas que hacen sus propios videos (las gemelas los traducen)."""
    salida = []
    for c in config.canales():
        try:
            if not config.produce_propios(c):
                continue
            nombre = (config.cargar_config(c).get("canal") or {}).get("nombre", c)
        except Exception:  # noqa: BLE001
            continue
        salida.append((c, nombre))
    return salida


def _vistas(n: int) -> str:
    return f"{n / 1e6:.1f} M".replace(".", ",") if n >= 1e6 else f"{n:,}".replace(",", ".")


def recibir(texto: str) -> bool:
    """Un mensaje de texto del dueño. Devuelve True si era para esto (enlace o tema pedido)."""
    texto = (texto or "").strip()
    url = URL.search(texto)
    if not url:
        # ¿Es el tema de un enlace que no se pudo leer?
        pendientes = _por_asignar()
        esperando = [k for k, v in pendientes.items() if v.get("esperando_tema")]
        if not esperando or texto.startswith("/"):
            return False
        v = pendientes[esperando[-1]]
        v["nota"] = texto[:300]
        v["esperando_tema"] = False
        _guardar_por_asignar(pendientes)
        _preguntar_pagina(esperando[-1], v)
        return True
    enlace = url.group(0).rstrip(").,")
    nota = (texto[:url.start()] + " " + texto[url.end():]).strip()[:300]
    clave = hashlib.sha1(enlace.encode()).hexdigest()[:10]
    datos = {"url": enlace, "plataforma": plataforma(enlace), "nota": nota,
             "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), **leer_enlace(enlace)}
    pendientes = _por_asignar()
    pendientes[clave] = datos
    if not datos.get("titulo") and not nota:
        datos["esperando_tema"] = True
        _guardar_por_asignar(pendientes)
        telegram.mensaje(f"No pude leer ese video de {NOMBRE_PLATAFORMA[datos['plataforma']]} "
                         "(muchas veces pide iniciar sesión). Escríbeme de qué trata en una línea y lo guardo igual.")
        return True
    _guardar_por_asignar(pendientes)
    _preguntar_pagina(clave, datos)
    return True


def _resumen(d: dict) -> str:
    tema = d.get("nota") or d.get("titulo") or "(sin título)"
    vistas = f", {_vistas(d['vistas'])} vistas" if d.get("vistas") else ""
    return f"«{tema}» ({NOMBRE_PLATAFORMA.get(d.get('plataforma'), 'web')}{vistas})"


def _preguntar_pagina(clave: str, d: dict):
    paginas = _paginas()
    botones = [[{"text": nombre, "callback_data": f"viral:{clave}:{canal}"}] for canal, nombre in paginas]
    if len(paginas) > 1:
        botones.append([{"text": "Las dos", "callback_data": f"viral:{clave}:todas"}])
    botones.append([{"text": "Descartar", "callback_data": f"viral:{clave}:no"}])
    telegram.mensaje(f"Recibido: {_resumen(d)}\n¿Para qué página es?", botones)


def asignar(clave: str, destino: str) -> str:
    """Guarda el viral en la página elegida. Devuelve el texto de confirmación."""
    pendientes = _por_asignar()
    d = pendientes.pop(clave, None)
    if not d:
        return "Ese enlace ya se guardó o ya no está"
    _guardar_por_asignar(pendientes)
    if destino == "no":
        return "Descartado"
    paginas = dict(_paginas())
    elegidas = list(paginas) if destino == "todas" else [destino] if destino in paginas else []
    if not elegidas:
        return "Esa página ya no existe"
    d.pop("esperando_tema", None)
    for canal in elegidas:
        items = lista(canal)
        if any(x.get("url") == d["url"] for x in items):
            continue
        items.append(dict(d))
        _guardar(_ruta_pagina(canal), items)
    nombres = " y ".join(paginas[c] for c in elegidas)
    return (f"Guardado para {nombres}: {_resumen(d)}. Será de los primeros temas ganadores "
            "(tu versión del mismo tema, con guion y animación propios).")


# ---------- en la producción ----------

def _transcribir(url: str, cfg: dict) -> str:
    """Baja solo el audio y lo transcribe. "" si no se puede."""
    try:
        import yt_dlp
        from faster_whisper import WhisperModel
    except ImportError:
        return ""
    with tempfile.TemporaryDirectory() as tmp:
        opciones = {"quiet": True, "no_warnings": True, "format": "bestaudio/best", "noplaylist": True,
                    "outtmpl": str(Path(tmp) / "audio.%(ext)s"), "socket_timeout": 30,
                    "max_filesize": 80 * 1024 * 1024}
        try:
            with yt_dlp.YoutubeDL(opciones) as ydl:
                ydl.download([url])
            archivo = next(Path(tmp).glob("audio.*"))
            modelo = WhisperModel(cfg["produccion"].get("whisper_modelo", "base"), device="cpu", compute_type="int8")
            segmentos, _ = modelo.transcribe(str(archivo), vad_filter=True)
            return " ".join(s.text.strip() for s in segmentos)[:1500]
        except Exception as e:  # noqa: BLE001
            print("No pude transcribir el viral:", str(e).splitlines()[0][:160] if str(e) else e)
            return ""


def preparar(cfg: dict, maximo: int = 4):
    """Transcribe los virales de esta página que aún no se intentaron (pocos por vez)."""
    items = lista()
    cambios = 0
    for d in items:
        if cambios >= maximo:
            break
        if d.get("transcrito") is not None:
            continue
        d["transcripcion"] = _transcribir(d["url"], cfg)
        d["transcrito"] = bool(d["transcripcion"])
        cambios += 1
    if cambios:
        _guardar(_ruta_pagina(config.CANAL), items)


def como_referencias() -> list[dict]:
    """Los virales de esta página con el formato de los videos de referencia (marcados como tuyos)."""
    salida = []
    for d in lista():
        titulo = d.get("nota") or d.get("titulo") or (d.get("transcripcion") or "")[:120]
        if not titulo:
            continue
        salida.append({"titulo": titulo, "vistas": int(d.get("vistas") or 0), "url": d["url"],
                       "plataforma": d.get("plataforma", "otro"), "manual": True,
                       "titulo_original": d.get("titulo", ""), "transcripcion": d.get("transcripcion", "")})
    return salida
