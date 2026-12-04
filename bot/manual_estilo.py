"""Manual de estilo aprendido: lo que tienen en común TODOS los virales que le mandaste al bot.

Cada viral estudiado (virales.py) deja notas sueltas: cómo engancha, qué planos usa, cómo muestra la
información, luz, rótulos, ritmo, su transcripción y sus medidas. Con varios videos distintos, aquí se
juntan en un MANUAL de reglas generales, ordenadas por cuántos virales las cumplen, separadas para quien
escribe el guion y para quien anima. Si ya hay datos de tus páginas (formula_propia.py), se cruzan:
se queda lo que también funciona con tu público.

Gasto de Claude: una llamada solo de texto (sin imágenes) cada vez que se juntan 3 virales nuevos.
El manual se le pasa al guionista y al animador en cada video, así cada viral nuevo lo mejora.
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone

from . import config

ARCHIVO = "manual_estilo.json"
NUEVOS_PARA_ACTUALIZAR = 3
MINIMO = 3


def _leer() -> dict:
    try:
        return json.loads((config.DATOS / ARCHIVO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _estudiados() -> list[dict]:
    from .virales import lista
    return [d for d in lista() if d.get("analisis") or d.get("estructura")]


def actualizar(claude, cfg: dict, forzar: bool = False) -> dict:
    """Rehace el manual si hay 3 virales estudiados nuevos desde la última vez. Nunca falla."""
    previo = _leer()
    vids = _estudiados()
    if claude is None or len(vids) < MINIMO:
        return previo
    if not forzar and len(vids) - int(previo.get("virales", 0)) < NUEVOS_PARA_ACTUALIZAR and previo.get("guion"):
        return previo

    def med(k):
        v = [d["estructura"].get(k) for d in vids if isinstance((d.get("estructura") or {}).get(k), (int, float))]
        return round(statistics.median(v), 2) if v else None

    fichas = []
    for d in vids[-25:]:
        a = d.get("analisis") or {}
        e = d.get("estructura") or {}
        fichas.append({
            "titulo": str(d.get("titulo", ""))[:90], "vistas": d.get("vistas"),
            "inicio_narracion": str(d.get("transcripcion", ""))[:260],
            "gancho_visual": a.get("gancho_visual"), "planos": a.get("planos"), "como_muestra": a.get("como_muestra"),
            "lugares": a.get("lugares"), "personaje": a.get("personaje"), "luz": a.get("luz"),
            "texto_en_pantalla": a.get("texto_en_pantalla"), "transiciones": a.get("transiciones"),
            "ritmo": a.get("ritmo"), "lo_que_copiar": a.get("lo_que_copiar"),
            "medido": {k: e.get(k) for k in ("duracion", "fin_gancho", "cambio_cada", "max_sin_cambio", "cortes_por_10s")},
        })
    propia = ""
    try:
        from .formula_propia import calcular
        f = calcular()
        if f.get("hallazgos"):
            propia = ("\nDatos de las páginas del dueño (tiempo visto en Facebook): "
                      + json.dumps(f["hallazgos"], ensure_ascii=False))
    except Exception:  # noqa: BLE001
        pass
    usuario = (
        f"Página: {cfg['canal'].get('nombre', '')} ({cfg['canal'].get('idioma', '')}). Estos son los Reels virales que el "
        f"dueño eligió como modelo, ya estudiados uno por uno ({len(vids)} en total; te paso los últimos {len(fichas)}):\n"
        + json.dumps(fichas, ensure_ascii=False, indent=0)
        + f"\nMedianas medidas: gancho hablado {med('fin_gancho')} s, cambio en pantalla cada {med('cambio_cada')} s, "
          f"máximo sin cambio {med('max_sin_cambio')} s, {med('cortes_por_10s')} cortes cada 10 s, duración {med('duracion')} s."
        + propia
        + "\n\nYa existe este manual base, estudiado a mano de otros virales del dueño (no lo repitas; "
          "complétalo, corrígelo o contradícelo solo si estos virales lo justifican):\n" + _base("guion") + _base("animacion")
        + "\n\nEscribe el MANUAL DE ESTILO de este estudio: las reglas que comparten la mayoría de estos virales y que "
          "explican por qué funcionan, para que un estudio de Reels animados haga videos así y MEJORES. Reglas "
          "concretas y aplicables a cualquier tema (no sobre un video en particular), ordenadas de más a menos "
          "importante, cada una con en cuántos de los virales se ve. Si los datos del dueño contradicen algo, "
          "manda lo que funciona con su público. Incluye también qué EVITAR (lo que ninguno hace)."
        + '\nJSON: {"guion": [{"regla": "...", "virales": 5}], "escenas": [...], "edicion": [...], "evitar": [...]}'
          "  (guion: gancho, estructura, frases, final; escenas: qué se ve, planos, cámara, luz, objetos; "
          "edicion: ritmo, cortes, rótulos, subtítulos, transiciones). Máximo 8 reglas por grupo.")
    try:
        r = claude.json("Eres el director creativo de un estudio de Reels virales. Sacas patrones de muchos ejemplos "
                        "con criterio: lo que se repite y explica el éxito, no detalles sueltos.", usuario, max_tokens=3000)
    except Exception as e:  # noqa: BLE001
        print("Manual de estilo: no se pudo actualizar:", str(e)[:200])
        return previo

    def limpiar(lst):
        salida = []
        for x in (lst or [])[:8]:
            if isinstance(x, dict) and str(x.get("regla", "")).strip():
                salida.append({"regla": str(x["regla"]).strip()[:260], "virales": x.get("virales")})
            elif isinstance(x, str) and x.strip():
                salida.append({"regla": x.strip()[:260], "virales": None})
        return salida

    manual = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "virales": len(vids),
              **{k: limpiar(r.get(k)) for k in ("guion", "escenas", "edicion", "evitar")}}
    if not any(manual[k] for k in ("guion", "escenas", "edicion")):
        return previo
    try:
        (config.DATOS / ARCHIVO).write_text(json.dumps(manual, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    print(f"Manual de estilo actualizado con {len(vids)} virales")
    return manual


def _base(area: str) -> str:
    """Manual base estudiado a mano (bot/prompts/manual_base.md): siempre va, y el aprendido se suma."""
    try:
        from .config import prompt
        texto = prompt("manual_base.md")
    except Exception:  # noqa: BLE001
        return ""
    partes = {}
    actual = None
    for linea in texto.splitlines():
        if linea.startswith("## "):
            actual = linea[3:].strip().upper()
            partes[actual] = []
        elif actual:
            partes[actual].append(linea)
    grupos = ["GUION", "EVITAR"] if area == "guion" else ["ESCENAS (QUÉ SE VE)", "EDICIÓN", "EVITAR"]
    cuerpo = "\n".join("\n".join(partes.get(g, [])).strip() for g in grupos if partes.get(g))
    return ("\nMANUAL BASE de los virales que eligió el dueño (estudiados cuadro por cuadro):\n" + cuerpo + "\n") if cuerpo else ""


def bloque(area: str) -> str:
    """Texto para Claude. area: 'guion' o 'animacion' (escenas + edición). El manual base siempre va;
    el aprendido de los virales de Telegram se suma cuando existe."""
    base = _base(area)
    m = _leer()
    grupos = ["guion"] if area == "guion" else ["escenas", "edicion"]
    lineas = []
    for g in grupos:
        for x in m.get(g) or []:
            n = f" ({x['virales']} de {m.get('virales')} virales)" if x.get("virales") else ""
            lineas.append(f"- {x['regla']}{n}")
    for x in (m.get("evitar") or [])[:4]:
        lineas.append(f"- EVITAR: {x['regla']}")
    if not lineas:
        return base
    return base + (f"\nMANUAL DE ESTILO APRENDIDO de {m.get('virales')} virales que eligió el dueño (síguelo y supéralo):\n"
                   + "\n".join(lineas) + "\n")
