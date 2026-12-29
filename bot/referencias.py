"""Temas que ya funcionaron: videos cortos de YouTube con muchas más vistas de lo normal (yt-dlp).

Dos fuentes, sin clave de API y sin descargar videos (solo títulos y vistas):
1. Canales de referencia (canal.referencias.canales): se leen sus Shorts recientes y se marcan los
   "outliers", los que tienen varias veces más vistas que la mediana del propio canal. Es la señal
   más fuerte de que un TEMA engancha, porque el canal, el estilo y la audiencia son los mismos.
2. Búsquedas del nicho (canal.referencias.busquedas): los Shorts con más vistas para esas búsquedas.

El resultado se guarda una vez al día en data/<página>/referencias.json y se le pasa al director y
al investigador del banco de temas como evidencia. Si YouTube no responde, el bot sigue como antes.
"""
import json
import re
import statistics
from datetime import datetime, timezone

from . import config

ARCHIVO = "referencias.json"
_INTENTADO: set = set()


def _ajustes(cfg: dict) -> dict:
    return (cfg.get("canal") or {}).get("referencias") or {}


def _url_canal(c: str) -> str:
    c = c.strip()
    if c.startswith("http"):
        return c.rstrip("/") + ("" if c.rstrip("/").endswith("/shorts") else "/shorts")
    if not c.startswith("@") and not c.startswith("UC"):
        c = "@" + c
    return f"https://www.youtube.com/{'channel/' + c if c.startswith('UC') else c}/shorts"


class _Silencio:
    """yt-dlp escribe sus errores en pantalla; aquí se guardan y se resume uno solo."""
    def __init__(self):
        self.errores = []

    def debug(self, m):
        pass

    def info(self, m):
        pass

    def warning(self, m):
        pass

    def error(self, m):
        self.errores.append(str(m))


def _extraer(url: str, cuantos: int) -> list[dict]:
    from yt_dlp import YoutubeDL
    registro = _Silencio()
    opciones = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": "in_playlist",
                "playlistend": cuantos, "socket_timeout": 20, "ignoreerrors": True, "logger": registro}
    with YoutubeDL(opciones) as ydl:
        info = ydl.extract_info(url, download=False) or {}
    salida = []
    for e in info.get("entries") or []:
        if not isinstance(e, dict) or not e.get("title"):
            continue
        vistas = e.get("view_count")
        if vistas is None:
            continue
        salida.append({"titulo": e["title"].strip(), "vistas": int(vistas),
                       "canal_id": e.get("channel_id") or "",
                       "canal_url": e.get("channel_url") or e.get("uploader_url") or "",
                       "canal": e.get("channel") or e.get("uploader") or info.get("channel") or info.get("title") or "",
                       "url": e.get("url") or (f"https://www.youtube.com/shorts/{e['id']}" if e.get("id") else "")})
    if not salida and registro.errores:
        raise RuntimeError(registro.errores[0].replace("ERROR: ", "")[:200])
    return salida


_ESPANOL = re.compile(r"[áéíóúñ¿¡]|\b(por qué|cómo|qué|el|la|los|las|de|que|en|tu|un|una|es|y|del|para|con)\b", re.I)
_INGLES = re.compile(r"\b(the|why|how|what|this|your|you|is|are|of|and|to|in|it|does|do|was|when|who)\b", re.I)


def es_del_idioma(titulo: str, idioma: str) -> bool:
    """¿El título está en el idioma de la página? (es / en)"""
    if idioma == "en":
        return bool(_INGLES.search(titulo)) and not re.search(r"[áéíóúñ¿¡]", titulo)
    return bool(_ESPANOL.search(titulo))


def _en_idioma(titulos: list[str], idioma: str) -> bool:
    if not titulos:
        return False
    return sum(1 for t in titulos if es_del_idioma(t, idioma)) / len(titulos) >= 0.5


def descubrir_canales(cfg: dict, previo: dict) -> tuple[list[dict], dict]:
    """Encuentra solos los mejores canales del nicho (se renueva cada `dias_descubrir` días).

    1. Con las búsquedas del nicho junta los canales que tienen Shorts con muchas vistas.
    2. Los que más se repiten y más vistas suman pasan a revisión: se leen sus Shorts recientes.
    3. Se quedan los que publican en el idioma de la página, tienen suficientes Shorts y una mediana de vistas
       alta (constancia, no un golpe de suerte). Devuelve (canales elegidos, Shorts leídos por canal).
    """
    a = _ajustes(cfg)
    idioma = config.codigo_idioma(cfg)
    if not a.get("descubrir", True):
        return [], {}
    dias = int(a.get("dias_descubrir", 7))
    fecha = previo.get("fecha_canales")
    if fecha and previo.get("canales_auto"):
        try:
            if (datetime.now(timezone.utc) - datetime.fromisoformat(fecha)).days < dias:
                return previo["canales_auto"], {}
        except ValueError:
            pass
    candidatos: dict = {}
    for q in a.get("busquedas") or []:
        try:
            lista = _extraer(f"ytsearch{int(a.get('por_busqueda_descubrir', 50))}:{q}", int(a.get("por_busqueda_descubrir", 50)))
        except Exception as e:  # noqa: BLE001
            print(f"yt-dlp no pudo buscar canales con «{q}»: {(str(e).strip().splitlines() or ['?'])[0][:160]}")
            continue
        for v in lista:
            clave = v.get("canal_id") or v.get("canal_url") or v.get("canal")
            if not clave:
                continue
            c = candidatos.setdefault(clave, {"nombre": v.get("canal", ""), "id": v.get("canal_id", ""),
                                              "url": v.get("canal_url", ""), "veces": 0, "vistas": 0})
            c["veces"] += 1
            c["vistas"] += v["vistas"]
    propios = {x.lower() for x in (a.get("excluir") or [])}
    orden = sorted((c for c in candidatos.values() if c["nombre"].lower() not in propios),
                   key=lambda c: (c["veces"], c["vistas"]), reverse=True)[: int(a.get("revisar", 10))]
    elegidos, leidos = [], {}
    for c in orden:
        ref = c["id"] or c["url"]
        if not ref:
            continue
        try:
            shorts = _extraer(_url_canal(ref), int(a.get("por_canal", 60)))
        except Exception as e:  # noqa: BLE001
            print(f"yt-dlp no pudo leer el canal {c['nombre']}: {(str(e).strip().splitlines() or ['?'])[0][:120]}")
            continue
        if len(shorts) < int(a.get("shorts_minimos", 15)) or not _en_idioma([x["titulo"] for x in shorts], idioma):
            continue
        mediana = statistics.median(x["vistas"] for x in shorts)
        if mediana < int(a.get("mediana_minima", 20000)):
            continue
        elegidos.append({"ref": ref, "nombre": c["nombre"], "mediana": int(mediana)})
        leidos[ref] = shorts
    elegidos.sort(key=lambda c: c["mediana"], reverse=True)
    elegidos = elegidos[: int(a.get("canales_auto", 6))]
    if elegidos:
        print("Canales de referencia encontrados solos:", ", ".join(f"{c['nombre']} (~{_vistas(c['mediana'])} por Short)" for c in elegidos))
    return elegidos, {k: v for k, v in leidos.items() if k in {c["ref"] for c in elegidos}}


def del_nicho(titulo: str, cfg: dict) -> bool:
    """Filtro opcional por título (canal.referencias.solo_con / nunca_con: principios de palabra). Sirve
    para páginas de un solo tema que siguen canales variados. Sin configurar, deja pasar todo."""
    a = _ajustes(cfg)
    sin_tildes = str(titulo).lower().translate(str.maketrans("áéíóúü", "aeiouu"))
    def hay(lista):
        # hasta 4 letras, la palabra completa (o su plural); más largas, basta el principio
        return any(re.search(r"(?<![a-z0-9ñ])" + re.escape(str(p).lower()) + (r"(?:e?s)?(?![a-z0-9ñ])" if len(p) < 5 else ""), sin_tildes)
                   for p in lista)
    si, no = a.get("solo_con") or [], a.get("nunca_con") or []
    return (not si or hay(si)) and not hay(no)


def investigar(cfg: dict, forzar: bool = False) -> dict:
    """Busca los videos que ya funcionaron (una vez al día por página)."""
    a = _ajustes(cfg)
    ruta = config.DATOS / ARCHIVO
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not a.get("activo", True):
        return {}
    try:
        previo = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except Exception:  # noqa: BLE001
        previo = {}
    if not forzar and previo.get("fecha") == hoy:
        return previo
    if str(ruta) in _INTENTADO:  # ya se intentó en esta ejecución y no llegó nada: no repetir la espera
        return previo
    _INTENTADO.add(str(ruta))
    try:
        import yt_dlp  # noqa: F401
    except Exception as e:  # noqa: BLE001
        print("yt-dlp no está instalado; sigo sin referencias de YouTube:", e)
        return previo
    videos, fallos = [], 0
    por_canal = int(a.get("por_canal", 60))
    minimo = float(a.get("multiplo_minimo", 3))
    auto, leidos = descubrir_canales(cfg, previo)
    nombres = {}
    for c in auto:
        nombres[c["ref"]] = c["nombre"]
    refs = list(dict.fromkeys(list(a.get("canales") or []) + [c["ref"] for c in auto]))
    for c in refs:
        try:
            lista = leidos.get(c) or _extraer(_url_canal(c), por_canal)
        except Exception as e:  # noqa: BLE001
            fallos += 1
            print(f"yt-dlp no pudo leer {c}: {(str(e).strip().splitlines() or ['?'])[0][:160]}")
            continue
        if len(lista) < 5:
            continue
        mediana = statistics.median(v["vistas"] for v in lista) or 1
        for v in lista:
            veces = v["vistas"] / mediana
            if veces >= minimo:
                videos.append({**v, "veces": round(veces, 1), "fuente": "canal", "referencia": nombres.get(c, c)})
    from . import hermanos
    principal = hermanos.nombre_principal(cfg)
    for v in videos:
        v["nicho"] = principal
    for q, nicho in [(q, principal) for q in (a.get("busquedas") or [])] + hermanos.busquedas(cfg):
        try:
            lista = _extraer(f"ytsearch{int(a.get('por_busqueda', 25))}:{q}", int(a.get("por_busqueda", 25)))
        except Exception as e:  # noqa: BLE001
            fallos += 1
            print(f"yt-dlp no pudo buscar «{q}»: {(str(e).strip().splitlines() or ['?'])[0][:160]}")
            continue
        minimas = int(a.get("vistas_minimas", 500000))
        videos += [{**v, "veces": None, "fuente": "busqueda", "referencia": q, "nicho": nicho} for v in lista
                   # los nichos hermanos valen en cualquier idioma: lo que se aprende es el TIPO de tema
                   if v["vistas"] >= minimas and (nicho != principal or es_del_idioma(v["titulo"], config.codigo_idioma(cfg)))]
    vistos, unicos = set(), []
    for v in videos:
        clave = v["titulo"].lower()[:80]
        if clave not in vistos and del_nicho(v["titulo"], cfg):
            vistos.add(clave)
            unicos.append(v)
    # Primero los outliers de canal (más fiables), luego los más vistos
    unicos.sort(key=lambda v: ((v["veces"] or 0) * 1e9 + v["vistas"]), reverse=True)
    if not unicos:
        # Nada nuevo (YouTube no respondió o nada pasó el filtro): no se guarda un día vacío, así
        # la próxima ejecución vuelve a intentarlo; mientras, se usan las referencias anteriores.
        print("Referencias de YouTube: no llegaron datos nuevos" + (f" ({fallos} fallo(s))" if fallos else "")
              + ("; uso las de la última vez" if previo.get("videos") else ""))
        return previo
    # Cada nicho hermano guarda sus mejores videos aunque tenga menos vistas que el principal
    maximo = int(a.get("maximo", 40))
    por_nicho = int(a.get("por_nicho_hermano", 6))
    elegidos = []
    for nicho in dict.fromkeys(v.get("nicho") for v in unicos):
        if nicho != principal:
            elegidos += [v for v in unicos if v.get("nicho") == nicho][:por_nicho]
    resto = [v for v in unicos if v not in elegidos]
    elegidos = resto[: max(0, maximo - len(elegidos))] + elegidos
    elegidos.sort(key=lambda v: ((v["veces"] or 0) * 1e9 + v["vistas"]), reverse=True)
    datos = {"fecha": hoy, "videos": elegidos,
             "canales_auto": auto or previo.get("canales_auto", []),
             "fecha_canales": (datetime.now(timezone.utc).isoformat(timespec="seconds") if (auto and leidos)
                               else previo.get("fecha_canales"))}
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print("No pude guardar las referencias:", e)
    print(f"Referencias de YouTube: {len(datos['videos'])} videos que ya funcionaron")
    return datos


def _vistas(n: int) -> str:
    return f"{n / 1e6:.1f} M" if n >= 1e6 else f"{n / 1e3:.0f} mil"


def bloque(cfg: dict, n: int = 20) -> str:
    """Texto para Claude con los videos que ya funcionaron, o "" si no hay."""
    datos = investigar(cfg)
    videos = (datos or {}).get("videos") or []
    if not videos:
        return ""
    lineas = []
    for v in videos[:n]:
        extra = f", {v['veces']}× lo normal de su canal" if v.get("veces") else ""
        nicho = f"[nicho: {v['nicho']}] " if v.get("nicho") else ""
        lineas.append(f"- {nicho}«{v['titulo']}» ({_vistas(v['vistas'])} vistas{extra}; {v.get('canal') or v.get('referencia', '')})")
    return ("TEMAS QUE YA FUNCIONARON EN ESTE NICHO (datos reales de YouTube Shorts de hoy; los que dicen "
            "«× lo normal» rindieron muchas veces más que el resto de su propio canal, la mejor señal de que "
            "el TEMA engancha):\n" + "\n".join(lineas) + "\n"
            "Cómo usarlos: prefiere temas de la misma familia o con la misma pregunta de fondo que estos, "
            "contados con un caso, un ángulo y datos propios. Nunca copies un título, un guion ni un video; "
            "aprende QUÉ tipo de tema engancha. Si un tema de esta lista choca con las prohibiciones del "
            "canal, ignóralo.\n\n")
