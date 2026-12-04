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


def normal(url: str) -> str:
    """El mismo video aunque el enlace traiga otro código de rastreo (?igsh=..., ?mibextid=...)."""
    u = (url or "").strip()
    if "youtube.com/watch" in u:
        m = re.search(r"[?&]v=([\w-]+)", u)
        return f"https://www.youtube.com/watch?v={m.group(1)}" if m else u
    return u.split("?")[0].split("#")[0].rstrip("/").lower()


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
    clave = hashlib.sha1(normal(enlace).encode()).hexdigest()[:10]
    ya = [c for c in config.canales() if any(normal(x.get("url", "")) == normal(enlace) for x in lista(c))]
    if ya:
        telegram.mensaje("Ese video ya lo tengo guardado (no hace falta mandarlo otra vez): el bot lo estudia "
                         "completo, con sus escenas y su edición, en las próximas producciones.")
        return True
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
        if any(normal(x.get("url", "")) == normal(d["url"]) for x in items):
            continue
        items.append(dict(d))
        _guardar(_ruta_pagina(canal), items)
    nombres = " y ".join(paginas[c] for c in elegidas)
    return (f"Guardado para {nombres}: {_resumen(d)}. Será de los primeros temas ganadores "
            "(tu versión del mismo tema, con guion y animación propios).")


# ---------- en la producción ----------

def _bajar_video(url: str, carpeta: Path) -> Path | None:
    """Baja el video en calidad baja (basta para ver escenas y edición). None si no se puede."""
    import yt_dlp
    opciones = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 30,
                "format": "best[height<=720][vcodec!=none][acodec!=none]/best[vcodec!=none]/best",
                "outtmpl": str(carpeta / "viral.%(ext)s"), "max_filesize": 120 * 1024 * 1024}
    with yt_dlp.YoutubeDL(opciones) as ydl:
        ydl.download([url])
    return next(iter(sorted(carpeta.glob("viral.*"))), None)


def _transcribir_archivo(archivo: Path, cfg: dict) -> str:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return ""
    modelo = WhisperModel(cfg["produccion"].get("whisper_modelo", "base"), device="cpu", compute_type="int8")
    segmentos, _ = modelo.transcribe(str(archivo), vad_filter=True)
    return " ".join(s.text.strip() for s in segmentos)[:1500]


def _lamina_viral(video: Path, destino: Path, cortes: list[float], duracion: float, n: int = 12) -> Path | None:
    """12 cuadros del viral en una imagen (uno por plano si hay pocos planos; si no, repartidos)."""
    import subprocess
    from PIL import Image, ImageDraw
    limites = [0.0] + [c for c in cortes if 0.1 < c < duracion - 0.1] + [duracion]
    planos = [(a + b) / 2 for a, b in zip(limites, limites[1:]) if b - a > 0.3]
    momentos = planos if 6 <= len(planos) <= n else [duracion * (k + 0.5) / n for k in range(n)]
    momentos = momentos[:n]
    ancho, alto, cols = 180, 320, 6
    hoja = Image.new("RGB", (ancho * cols, alto * ((len(momentos) + cols - 1) // cols)), "white")
    dib = ImageDraw.Draw(hoja)
    with tempfile.TemporaryDirectory() as tmp:
        for k, seg in enumerate(momentos):
            foto = Path(tmp) / f"{k}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{seg:.2f}", "-i", str(video), "-frames:v", "1",
                            "-vf", f"scale={ancho}:{alto}:force_original_aspect_ratio=decrease,pad={ancho}:{alto}:(ow-iw)/2:(oh-ih)/2",
                            "-y", str(foto)], check=False)
            if not foto.exists():
                continue
            x, y = (k % cols) * ancho, (k // cols) * alto
            hoja.paste(Image.open(foto).convert("RGB"), (x, y))
            dib.rectangle([x, y, x + 52, y + 20], fill="black")
            dib.text((x + 4, y + 4), f"{seg:.1f}s", fill="yellow")
    destino.parent.mkdir(parents=True, exist_ok=True)
    hoja.save(destino, "JPEG", quality=80)
    return destino


# Lista fija de lo que se apunta de cada viral (siempre los mismos campos, para poder comparar)
CAMPOS_ANALISIS = ("gancho_visual", "planos", "como_muestra", "lugares", "personaje", "luz", "texto_en_pantalla",
                   "transiciones", "ritmo", "lo_que_copiar", "receta")

# Lo que tiene el motor del bot, para que la receta diga cómo lograr ese look con él
MOTOR = ("escena({cielo: atardecer|amanecer|dia|noche|tormenta|espacio|interior, niebla, lucesLejanas, estrellas}); "
         "await ambiente(mundo, atardecer|noche|dia|ciudad|estudio|interior, {fuerza}) = luz y reflejos realistas (HDRI); "
         "await modelo('paquete/nombre', {alto|largo, color}) de la biblioteca Kenney (autos, ciudad, espacio, trenes, "
         "barcos, naturaleza, personajes); await tierraReal() = Tierra con mapa real, rutas y marcas; planeta(); terreno(); "
         "agua(); particulas(polvo|lluvia|nieve|chispas|humo); linea3d(); bombilla(); faros(); personaje2d(); "
         "camara(lente 30|38|55); viaje()/orbitar()/seguir()/temblor(); pintar3d(g, mundo, cam, {foco, desenfoque, brillo}); "
         "cifra() rótulo de dato; subtítulos arriba automáticos")


def _mirar_viral(claude, d: dict, lamina: Path) -> dict:
    """Una mirada corta de Claude a la lámina del viral, con campos fijos. {} si no se puede."""
    from .claude import imagen
    e = d.get("estructura") or {}
    contenido = [
        {"type": "text", "text": (
            f"Reel viral elegido por el dueño ({d.get('plataforma', '')}, {d.get('vistas') or '?'} vistas): "
            f"«{d.get('titulo', '')}». Narración: «{(d.get('transcripcion') or '')[:700]}».\n"
            f"Medido: gancho hablado hasta el segundo {e.get('fin_gancho')}, algo cambia en pantalla cada "
            f"{e.get('cambio_cada')} s, cortes cada 10 s por tramo {e.get('cortes_por_tramo')}.\n"
            "Te muestro cuadros del video con su segundo. Analiza CÓMO está hecho (escenas y edición), no el tema.")},
        imagen(lamina),
        {"type": "text", "text": (
            "JSON con frases cortas y concretas: {"
            '"gancho_visual": "qué se ve en el primer segundo", '
            '"planos": "tipos de plano y cámara (general, medio, cerca, movimiento)", '
            '"como_muestra": "cómo vuelve visible la información (objetos literales, mapas, personaje...)", '
            '"lugares": "cuántos lugares y cómo se mantienen", "personaje": "protagonista y cómo aparece", '
            '"luz": "iluminación y paleta", "texto_en_pantalla": "subtítulos, rótulos: dónde y cómo", '
            '"transiciones": "cómo pasa de un plano a otro", "ritmo": "cómo se siente el ritmo", '
            '"lo_que_copiar": "las 2 o 3 técnicas que más copiaría un estudio de Reels animados", '
            '"receta": "cómo lograr ESE look con nuestro motor, en pasos concretos: qué ambiente y cielo, '
            'qué luz y fuerza, qué lente y movimiento de cámara, qué modelos, niebla, brillo y desenfoque, '
            'cómo hacer los rótulos"}\n'
            "Nuestro motor tiene: " + MOTOR)},
    ]
    try:
        r = claude.json("Eres director de un estudio de Reels animados y analizas virales con precisión.",
                        contenido, max_tokens=1600)
    except Exception as ex:  # noqa: BLE001
        print("No pude mirar el viral:", str(ex)[:160])
        return {}
    return {k: str(r.get(k, ""))[:(600 if k == "receta" else 240)] for k in CAMPOS_ANALISIS if r.get(k)}


def analizar(d: dict, cfg: dict, claude=None) -> dict:
    """Baja el viral y lo estudia: transcripción, medidas de edición, lámina y (si hay Claude) análisis."""
    from . import medidas_video
    from .autocontrol import _cortes
    from .ritmo_viral import _fin_gancho
    clave = hashlib.sha1(d["url"].encode()).hexdigest()[:10]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            video = _bajar_video(d["url"], Path(tmp))
        except Exception as e:  # noqa: BLE001
            print("No pude bajar el viral:", str(e).splitlines()[0][:160] if str(e) else e)
            video = None
        if not video:
            return d
        try:
            d["transcripcion"] = _transcribir_archivo(video, cfg) or d.get("transcripcion", "")
        except Exception as e:  # noqa: BLE001
            print("No pude transcribir el viral:", str(e)[:160])
        cortes = _cortes(video) or []
        m = medidas_video.medir(video, cortes=cortes)
        if m:
            m["fin_gancho"] = _fin_gancho(video)
            m["planos"] = len(cortes) + 1
            d["estructura"] = m
            try:
                lam = _lamina_viral(video, config.DATOS / "virales" / f"{clave}.jpg", cortes, m["duracion"])
                d["lamina"] = (str(lam.relative_to(config.RAIZ)) if lam.is_relative_to(config.RAIZ) else str(lam)) if lam else ""
                if lam and claude is not None and (cfg.get("virales") or {}).get("mirar_con_claude", True):
                    d["analisis"] = _mirar_viral(claude, d, lam)
            except Exception as e:  # noqa: BLE001
                print("No pude hacer la lámina del viral:", str(e)[:160])
    return d


def preparar(cfg: dict, maximo: int = 3, claude=None):
    """Estudia los virales de esta página que aún no se estudiaron (pocos por vez): los ve completos,
    no solo el audio, para aprender de sus escenas y su edición."""
    items = lista()
    cambios = 0
    for d in items:
        if cambios >= maximo:
            break
        if d.get("estudiado"):
            continue
        analizar(d, cfg, claude)
        d["transcrito"] = bool(d.get("transcripcion"))
        d["estudiado"] = True
        cambios += 1
        _guardar(_ruta_pagina(config.CANAL), items)  # se guarda uno a uno: si se corta, no se pierde


def bloque_estilo(maximo: int = 4) -> str:
    """Lo aprendido de los virales que eligió el dueño, para quien anima el video (vacío si no hay)."""
    estudiados = [d for d in lista() if d.get("estructura")]
    if not estudiados:
        return ""
    import statistics
    def med(k):
        v = [d["estructura"].get(k) for d in estudiados if isinstance(d["estructura"].get(k), (int, float))]
        return round(statistics.median(v), 2) if v else None
    lineas = [f"ESTILO DE LOS VIRALES QUE ELIGIÓ EL DUEÑO ({len(estudiados)} videos estudiados; pesan más que "
              "cualquier otra referencia):",
              f"- Medido: gancho hablado de {med('fin_gancho')} s; algo cambia en pantalla cada {med('cambio_cada')} s; "
              f"nunca más de {med('max_sin_cambio')} s sin cambio; {med('cortes_por_10s')} cortes cada 10 s; "
              f"brillo {med('brillo')} de 255 y contraste {med('contraste')} de 128."]
    for d in [x for x in estudiados if x.get("analisis")][-maximo:]:
        a = d["analisis"]
        lineas.append(f"- «{d.get('titulo', '')[:60]}»: " + "; ".join(
            f"{k.replace('_', ' ')}: {a[k]}" for k in ("gancho_visual", "como_muestra", "planos", "luz",
                                                       "transiciones", "lo_que_copiar") if a.get(k)))
        if a.get("receta"):
            lineas.append(f"  RECETA para lograr ese look aquí: {a['receta']}")
    return "\n".join(lineas) + "\n"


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
