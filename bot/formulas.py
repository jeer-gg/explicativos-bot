"""Fórmulas ganadoras: formatos de video que otros creadores repiten y les dan vistas una y otra vez.

Un tema que funcionó una vez puede ser suerte. Una FÓRMULA (la misma manera de abrir, de ordenar la
historia y de cerrar) que varios creadores repiten y les rinde cada vez es lo que de verdad se puede
copiar. Una vez por semana y por página:
  1. Toma los videos que ya funcionaron (referencias.py: outliers de canales del nicho y búsquedas con
     cientos de miles de vistas), también los de la página gemela en el otro idioma si la hay.
  2. Lee cómo están contados: los subtítulos automáticos de YouTube de los mejores (sin bajar video).
  3. Claude agrupa los que comparten la misma fórmula y la describe (gancho, pasos, cierre).
  4. El código comprueba la evidencia: solo pasa una fórmula repetida en varios videos, por más de un
     creador (o muchas veces por uno), con vistas altas. Las de un solo éxito se descartan.
El director usa SOLO estas fórmulas como formato del video (si no hay ninguna aún, las del config), y
el aprendizaje sigue midiendo cuál rinde más en la página.
"""
from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timedelta, timezone

from . import config

ARCHIVO = "formulas.json"
_INTENTADO: set = set()


def _ajustes(cfg: dict) -> dict:
    return cfg.get("formulas") or {}


def _leer() -> dict:
    ruta = config.DATOS / ARCHIVO
    try:
        return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except Exception:  # noqa: BLE001
        return {}


def _ganadores(cfg: dict) -> list[dict]:
    """Videos que ya funcionaron, de esta página y de su gemela (otro idioma), sin repetir."""
    from . import referencias, gemelo
    a = _ajustes(cfg)
    minimas = int(a.get("vistas_minimas", 100000))
    videos = list((referencias.investigar(cfg) or {}).get("videos") or [])
    g = gemelo.ajustes(cfg)
    if g and a.get("incluir_gemela", True) and config.canal_listo(g["pagina"]):
        try:
            with gemelo.en_pagina(g["pagina"]) as cfg_g:
                videos += list((referencias.investigar(cfg_g) or {}).get("videos") or [])
        except Exception as e:  # noqa: BLE001
            print("Fórmulas: no pude leer las referencias de la página gemela:", str(e)[:150])
    vistos, salida = set(), []
    for v in videos:
        clave = (v.get("url") or v.get("titulo", "")).lower()
        if clave in vistos or not v.get("url") or int(v.get("vistas") or 0) < minimas:
            continue
        vistos.add(clave)
        salida.append(v)
    salida.sort(key=lambda v: ((v.get("veces") or 0) * 1e9 + int(v.get("vistas") or 0)), reverse=True)
    return salida[: int(a.get("maximo_videos", 30))]


def _texto_subtitulos(datos: dict) -> str:
    partes = []
    for ev in datos.get("events") or []:
        for s in ev.get("segs") or []:
            partes.append(s.get("utf8", ""))
    return " ".join("".join(partes).split())


def subtitulos(url: str, idioma: str, palabras: int = 140) -> tuple[str, float]:
    """(primeras palabras de lo que se dice en el video, duración). Sin descargar el video."""
    from yt_dlp import YoutubeDL
    from .referencias import _Silencio
    with YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True, "logger": _Silencio(),
                    "socket_timeout": 20}) as y:
        info = y.extract_info(url, download=False) or {}
        pistas = {**(info.get("automatic_captions") or {}), **(info.get("subtitles") or {})}
        orden = [k for k in pistas if k.split("-")[0] == idioma and "orig" in k] + \
                [k for k in pistas if k.split("-")[0] == idioma] + [k for k in pistas if k.endswith("-orig")]
        for clave in orden:
            fmt = next((f for f in pistas[clave] if f.get("ext") == "json3"), None)
            if not fmt:
                continue
            texto = _texto_subtitulos(json.loads(y.urlopen(fmt["url"]).read().decode("utf-8")))
            if texto:
                return " ".join(texto.split()[:palabras]), float(info.get("duration") or 0)
        return "", float(info.get("duration") or 0)


def _vistas(n: float) -> str:
    return f"{n / 1e6:.1f} M" if n >= 1e6 else f"{n / 1e3:.0f} mil"


def validar(propuestas: list, videos: list, cfg: dict) -> list[dict]:
    """Solo pasan las fórmulas con evidencia real: varios videos, más de un creador (o muchos de
    uno) y vistas altas. Calcula la evidencia con los datos, no con lo que diga Claude."""
    a = _ajustes(cfg)
    min_videos = int(a.get("min_videos", 3))
    min_creadores = int(a.get("min_creadores", 2))
    minimas = int(a.get("vistas_minimas", 100000))
    buenas = []
    for f in propuestas or []:
        if not isinstance(f, dict) or not f.get("nombre") or not f.get("estructura"):
            continue
        indices = sorted({int(i) for i in f.get("ejemplos") or [] if str(i).isdigit() and 1 <= int(i) <= len(videos)})
        ejemplos = [videos[i - 1] for i in indices]
        creadores = {(v.get("canal") or v.get("referencia") or "?").lower() for v in ejemplos}
        if len(ejemplos) < min_videos:
            continue
        # un solo creador vale solo si la repitió muchas veces con éxito (es su fórmula de siempre)
        if len(creadores) < min_creadores and len(ejemplos) < min_videos + 2:
            continue
        mediana = statistics.median(int(v.get("vistas") or 0) for v in ejemplos)
        if mediana < minimas:
            continue
        nombre = " ".join(str(f["nombre"]).replace(":", " ").split()).upper()[:60]
        buenas.append({
            "nombre": nombre,
            "gancho": str(f.get("gancho", "")).strip(),
            "estructura": str(f.get("estructura", "")).strip(),
            "cierre": str(f.get("cierre", "")).strip(),
            "duracion": str(f.get("duracion", "")).strip(),
            "visual": str(f.get("visual", "")).strip(),
            "por_que": str(f.get("por_que", "")).strip(),
            "videos": len(ejemplos),
            "creadores": len(creadores),
            "vistas_mediana": int(mediana),
            "ejemplos": [{"titulo": v.get("titulo", ""), "vistas": int(v.get("vistas") or 0),
                          "canal": v.get("canal") or v.get("referencia", "")} for v in ejemplos[:4]],
            # más vistas, más creadores y más repeticiones = más confianza
            "evidencia": round(math.log10(max(10, mediana)) * (1 + 0.5 * (len(creadores) - 1))
                               * (1 + 0.1 * (len(ejemplos) - min_videos)), 2),
        })
    vistos, unicas = set(), []
    for b in sorted(buenas, key=lambda x: -x["evidencia"]):
        if b["nombre"] not in vistos:
            vistos.add(b["nombre"])
            unicas.append(b)
    return unicas[: int(a.get("maximo_formulas", 6))]


SISTEMA = """Eres un analista de contenido viral de Reels y Shorts. Tu trabajo NO es encontrar temas:
es encontrar FÓRMULAS, es decir, la manera de contar un video que varios creadores repiten y que les
da vistas una y otra vez (cómo abre en los primeros 3 segundos, en qué orden avanza, cómo mantiene
la tensión y cómo cierra). Dos videos de temas distintos pueden tener la misma fórmula."""


def investigar(cfg: dict, claude=None, forzar: bool = False) -> dict:
    """Busca las fórmulas una vez por semana (por página). Nunca falla: devuelve lo último que haya."""
    a = _ajustes(cfg)
    previo = _leer()
    if not a.get("activo", True) or claude is None:
        return previo
    if not forzar and previo.get("fecha"):
        try:
            if datetime.now(timezone.utc) - datetime.fromisoformat(previo["fecha"]) < \
                    timedelta(days=float(a.get("cada_dias", 7))):
                return previo
        except ValueError:
            pass
    ruta = config.DATOS / ARCHIVO
    if str(ruta) in _INTENTADO:
        return previo
    _INTENTADO.add(str(ruta))
    try:
        videos = _ganadores(cfg)
    except Exception as e:  # noqa: BLE001
        print("Fórmulas: sin videos de referencia:", str(e)[:150])
        return previo
    if len(videos) < int(a.get("min_videos", 3)) * 2:
        print(f"Fórmulas: solo {len(videos)} videos ganadores; uso", "las de la última vez" if previo else "el config")
        return previo
    idioma = config.codigo_idioma(cfg)
    lineas, leidos = [], 0
    for i, v in enumerate(videos, 1):
        texto, dur = "", 0.0
        if leidos < int(a.get("con_subtitulos", 14)):
            try:
                texto, dur = subtitulos(v["url"], idioma)
                leidos += 1 if texto else 0
            except Exception as e:  # noqa: BLE001
                print("Fórmulas: sin subtítulos de", v.get("titulo", "")[:50], "-", (str(e).splitlines() or ["?"])[0][:100])
        extra = f", {v['veces']}× lo normal de su canal" if v.get("veces") else ""
        lineas.append(f"{i}. «{v.get('titulo', '')}» — {_vistas(int(v.get('vistas') or 0))} vistas{extra}; "
                      f"creador: {v.get('canal') or v.get('referencia', '?')}"
                      + (f"; dura {dur:.0f} s" if dur else "")
                      + (f"\n   Lo que dice: «{texto}»" if texto else ""))
    nicho = cfg["canal"].get("nicho") or cfg["canal"].get("nombre", "")
    usuario = f"""Nicho de la página: {nicho}. Público: {cfg['canal'].get('publico', '')}.

Estos son videos cortos que YA FUNCIONARON a otros creadores (datos reales de esta semana):
{chr(10).join(lineas)}

Encuentra las fórmulas que se REPITEN: cada una debe estar en al menos {int(a.get('min_videos', 3))} de
estos videos, idealmente de creadores distintos. Si una manera de contar aparece en un solo video, no
es fórmula: ignórala. No inventes ejemplos; usa solo los números de la lista. Describe cada fórmula de
forma que un guionista pueda aplicarla a un tema NUEVO del nicho (no copies títulos ni guiones), y que
encaje con videos animados de 40 a 70 segundos sin temas de salud ni de dinero.

Devuelve:
{{"formulas": [{{
  "nombre": "nombre corto y claro de la fórmula (2 a 5 palabras)",
  "gancho": "cómo abren los primeros 3 segundos, como plantilla (ej.: «Pregunta imposible + respuesta que contradice lo obvio»)",
  "estructura": "los pasos en orden, separados por «→», con lo que pasa en cada uno",
  "cierre": "cómo terminan (giro, vuelta al inicio, pregunta, remate)",
  "duracion": "duración típica",
  "visual": "qué se ve: tipo de planos, textos en pantalla, ritmo",
  "por_que": "por qué engancha, en una frase",
  "ejemplos": [números de los videos que la usan]
}}]}}"""
    try:
        datos = claude.json(SISTEMA, usuario, max_tokens=4000)
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ == "LimiteDeSuscripcion":
            raise
        print("Fórmulas: Claude no pudo analizarlas:", str(e)[:200])
        return previo
    validas = retener(validar(datos.get("formulas"), videos, cfg), previo.get("formulas") or [], cfg)
    if not validas:
        print("Fórmulas: ninguna tenía evidencia suficiente esta semana;", "sigo con las anteriores" if previo else "uso el config")
        return previo
    resultado = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "formulas": validas,
                 "videos_analizados": len(videos), "con_subtitulos": leidos}
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print("Fórmulas: no pude guardarlas:", e)
    print("Fórmulas ganadoras:", "; ".join(f"{f['nombre']} ({f['videos']} videos, {f['creadores']} creadores, "
                                           f"mediana {_vistas(f['vistas_mediana'])})" for f in validas))
    return resultado


def retener(nuevas: list, anteriores: list, cfg: dict) -> list:
    """Una fórmula que ya está rindiendo en la página no se pierde aunque esta semana no salga en la
    investigación: se queda mientras siga por encima de lo normal."""
    from .aprendizaje import rendimiento_por
    a = _ajustes(cfg)
    propio = rendimiento_por("estructura")
    nombres = {f["nombre"] for f in nuevas}
    for f in anteriores:
        r = propio.get(f.get("nombre", ""))
        if f.get("nombre") in nombres or not r:
            continue
        if r["videos"] >= int(a.get("retener_con_videos", 2)) and r["veces"] >= float(a.get("retener_si_rinde", 1.0)):
            nuevas.append({**f, "retenida": True})
            nombres.add(f["nombre"])
            print(f"Fórmulas: mantengo «{f['nombre']}»: en la página rinde {r['veces']}× lo normal ({r['videos']} videos)")
    return nuevas


def informe(cfg: dict) -> str:
    """Ranking de las fórmulas según cómo le fue a la página (para el resumen semanal)."""
    from .aprendizaje import rendimiento_por
    lista = _leer().get("formulas") or []
    if not lista:
        return ""
    propio = rendimiento_por("estructura")
    filas = []
    for f in lista:
        r = propio.get(f["nombre"])
        filas.append((r["veces"] if r else -1, f["nombre"], r))
    filas.sort(reverse=True)
    lineas = []
    for veces, nombre, r in filas:
        if r:
            estado = "la uso MÁS" if veces >= 1.2 else ("la uso menos" if veces < 0.8 else "normal")
            lineas.append(f"- {nombre}: {veces}× lo normal en {r['videos']} videos ({estado})")
        else:
            lineas.append(f"- {nombre}: aún sin datos (la sigo probando)")
    return "Fórmulas ganadoras en tu página:\n" + "\n".join(lineas)


def como_estructura(f: dict) -> str:
    """La fórmula en el mismo formato que las estructuras del config ("NOMBRE: descripción"), así el
    director, el guionista y el aprendizaje la usan sin cambios."""
    ejemplos = "; ".join(f"«{e['titulo']}» ({_vistas(e['vistas'])})" for e in f.get("ejemplos", [])[:3])
    return (f"{f['nombre']}: fórmula probada en {f['videos']} videos de {f['creadores']} creadores (mediana "
            f"{_vistas(f['vistas_mediana'])} vistas). GANCHO: {f['gancho']}. PASOS: {f['estructura']}. "
            f"CIERRE: {f['cierre']}. VISUAL: {f['visual']}. POR QUÉ FUNCIONA: {f['por_que']}. "
            f"Ejemplos reales (no copiarlos, solo la fórmula): {ejemplos}")


def estructuras(cfg: dict) -> tuple[list[str], list[float]]:
    """(estructuras, peso de evidencia de cada una). Vacías si no hay fórmulas o están apagadas."""
    a = _ajustes(cfg)
    if not a.get("activo", True):
        return [], []
    lista = _leer().get("formulas") or []
    return [como_estructura(f) for f in lista], [float(f.get("evidencia", 1)) for f in lista]
