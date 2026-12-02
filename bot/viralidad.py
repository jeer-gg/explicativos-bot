"""Puntuación de viralidad de cada video (0 a 100), sin gastar llamadas a Claude.

Mide seis cosas del video terminado y las combina:
  tema      potencial viral del tema (los puntos del director y el jurado)
  gancho    primera frase corta y directa, y la imagen cambia rápido al empezar
  ritmo     cortes por cada 10 s comparados con los Reels virales de referencia
  duracion  cerca de la duración de los Reels que funcionan
  formula   si usa una fórmula probada por otros creadores (y cuánta evidencia tiene)
  calidad   nota del revisor y errores graves que quedaron

Con el tiempo se calibra sola: cuando hay videos publicados con vistas reales, compara la nota
que les puso con cuántas veces lo normal rindieron, ajusta el peso de cada parte y dice cuánto
acierta. También estima las vistas mirando videos de la página que sacaron una nota parecida.
"""
from __future__ import annotations

import json
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path

from . import config

ARCHIVO = "viralidad.json"
PESOS_BASE = {"tema": 30, "gancho": 20, "ritmo": 20, "duracion": 10, "formula": 10, "calidad": 10}
NOMBRES = {"tema": "Tema", "gancho": "Gancho", "ritmo": "Ritmo", "duracion": "Duración",
           "formula": "Fórmula probada", "calidad": "Calidad"}
MINIMO_CALIBRAR = 8


def _ajustes(cfg: dict) -> dict:
    return cfg.get("viralidad") or {}


def _leer() -> dict:
    ruta = config.DATOS / ARCHIVO
    try:
        return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except Exception:  # noqa: BLE001
        return {}


def _limitar(x: float, a: float = 0.0, b: float = 10.0) -> float:
    return max(a, min(b, x))


def _referencia_ritmo() -> dict:
    try:
        from .ritmo_viral import ARCHIVO as RITMO
        ruta = config.DATOS / RITMO
        return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except Exception:  # noqa: BLE001
        return {}


# ---------- las seis partes (cada una de 0 a 10) ----------

def parte_tema(tema: dict, cfg: dict) -> float:
    if isinstance(tema.get("puntaje_viral"), (int, float)):
        return _limitar(float(tema["puntaje_viral"]))
    puntos = tema.get("puntos") or {}
    try:
        from .director import CRITERIOS_VIRALES
        pesos = cfg.get("pesos_virales") or {}
        maximo = 5.0 * sum(float(pesos.get(c, 1)) for c in CRITERIOS_VIRALES) or 1.0
        total = sum(_limitar(float(puntos.get(c, 0) or 0), 0, 5) * float(pesos.get(c, 1))
                    for c in CRITERIOS_VIRALES)
        return _limitar(total / maximo * 10) if puntos else 5.0
    except Exception:  # noqa: BLE001
        return 5.0


def parte_gancho(frase: str, cortes: list[float] | None) -> tuple[float, str]:
    palabras = len(re.findall(r"\w+", frase or ""))
    nota = 10.0
    motivo = []
    if palabras == 0:
        return 2.0, "sin gancho"
    if palabras > 18:
        nota -= min(5, (palabras - 18) * 0.5)
        motivo.append(f"gancho largo ({palabras} palabras)")
    elif palabras < 4:
        nota -= 2
        motivo.append("gancho muy corto")
    directo = bool(re.search(r"[¿?]|\b(tú|tu|te|you|your)\b|\d", frase.lower()))
    if not directo:
        nota -= 1.5
        motivo.append("no habla al espectador ni hace pregunta")
    if cortes is not None:
        primero = cortes[0] if cortes else 99
        if primero > 2.5:
            nota -= min(3, (primero - 2.5) * 1.2)
            motivo.append(f"la imagen no cambia hasta el segundo {primero:.1f}")
    return _limitar(nota), ", ".join(motivo)


def parte_ritmo(cortes: list[float] | None, duracion: float, ref: dict) -> tuple[float, str]:
    if cortes is None or not duracion:
        return 6.0, "no se pudo medir"
    por10 = 10 * len(cortes) / duracion
    objetivo = float(ref.get("cortes_por_10s") or 3.5)
    diferencia = abs(por10 - objetivo) / max(objetivo, 0.5)
    nota = 10 - diferencia * 8
    marcas = [0.0] + list(cortes) + [duracion]
    plano_max = max(b - a for a, b in zip(marcas, marcas[1:]))
    motivo = f"{por10:.1f} cortes cada 10 s (los virales: {objetivo:.1f})"
    if plano_max > 5:
        nota -= min(3, (plano_max - 5) * 0.6)
        motivo += f", un plano de {plano_max:.1f} s"
    return _limitar(nota), motivo


def parte_duracion(duracion: float, ref: dict) -> float:
    if not duracion:
        return 5.0
    ideal = float(ref.get("duracion_mediana") or 45)
    ideal = _limitar(ideal, 20, 90)
    return _limitar(10 - abs(duracion - ideal) / ideal * 12)


def parte_formula(estructura: str, cfg: dict) -> float:
    try:
        from . import formulas
        lista, evidencia = formulas.estructuras(cfg)
    except Exception:  # noqa: BLE001
        lista, evidencia = [], []
    nombre = str(estructura or "").split(":")[0].strip().lower()
    for e, ev in zip(lista, evidencia):
        if nombre and e.split(":")[0].strip().lower() == nombre:
            maximo = max(evidencia) or 1
            return _limitar(6 + 4 * ev / maximo)
    return 6.0 if "fórmula probada" in str(estructura) else 4.0


def parte_calidad(nota_media, graves: int) -> float:
    base = float(nota_media) if isinstance(nota_media, (int, float)) else 7.0
    return _limitar(base - 2.5 * graves)


# ---------- calibración con las vistas reales ----------

def _pesos(cfg: dict) -> dict:
    guardado = _leer().get("pesos")
    pesos = dict(PESOS_BASE)
    pesos.update((_ajustes(cfg).get("pesos") or {}))
    if guardado and _ajustes(cfg).get("calibrar", True):
        pesos.update({k: v for k, v in guardado.items() if k in pesos})
    return pesos


def _spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 4 or len(set(a)) < 2 or len(set(b)) < 2:
        return None

    def rangos(x):
        orden = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        for pos, i in enumerate(orden):
            r[i] = pos
        return r
    try:
        return statistics.correlation(rangos(a), rangos(b))
    except Exception:  # noqa: BLE001
        return None


def _publicados_con_vistas() -> list[dict]:
    from .aprendizaje import vistas
    from .memoria import memoria
    items = [m for m in memoria() if m.get("viralidad") and vistas(m) > 0]
    if not items:
        return []
    mediana = statistics.median(vistas(m) for m in items) or 1
    for m in items:
        m["_veces"] = vistas(m) / mediana
    return items


def calibrar(cfg: dict) -> dict:
    """Compara notas con resultados reales y ajusta los pesos. Devuelve el estado guardado."""
    datos = _leer()
    items = _publicados_con_vistas()
    if len(items) < MINIMO_CALIBRAR:
        return datos
    reales = [m["_veces"] for m in items]
    total = [float(m["viralidad"]["total"]) for m in items]
    pares = aciertos = 0
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if total[i] == total[j] or reales[i] == reales[j]:
                continue
            pares += 1
            aciertos += (total[i] > total[j]) == (reales[i] > reales[j])
    pesos = {}
    for k, base in PESOS_BASE.items():
        valores = [float((m["viralidad"].get("partes") or {}).get(k, 5)) for m in items]
        r = _spearman(valores, reales)
        # Lo que de verdad predice las vistas pesa más; lo que no, menos (nunca menos de la mitad)
        pesos[k] = float(base) if r is None else round(base * max(0.5, 1 + r), 1)
    datos.update({
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "videos": len(items),
        "acierto": round(100 * aciertos / pares) if pares else None,
        "correlacion": (lambda r: round(r, 2) if r is not None else None)(_spearman(total, reales)),
        "pesos": pesos,
    })
    try:
        ruta = config.DATOS / ARCHIVO
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print("No se pudo guardar la calibración de viralidad:", e)
    return datos


def _estimar(total: float) -> tuple[float, float] | None:
    """Rango de 'veces lo normal' de los videos de la página con nota parecida."""
    items = _publicados_con_vistas()
    if len(items) < MINIMO_CALIBRAR:
        return None
    cercanos = sorted(items, key=lambda m: abs(float(m["viralidad"]["total"]) - total))[:5]
    veces = sorted(m["_veces"] for m in cercanos)
    return veces[0], veces[-1]


# ---------- puntuación ----------

def puntuar(cfg: dict, tema: dict, guion: dict, estilo: dict, video: Path | None, duracion: float,
            nota_media=None, graves: int = 0) -> dict:
    cortes = None
    if video and Path(video).exists():
        try:
            from .autocontrol import _cortes
            cortes = _cortes(Path(video))
        except Exception:  # noqa: BLE001
            cortes = None
    ref = _referencia_ritmo()
    frase = (guion.get("escenas") or [{}])[0].get("voz", "")
    gancho, m_gancho = parte_gancho(frase, cortes)
    ritmo, m_ritmo = parte_ritmo(cortes, duracion, ref)
    partes = {
        "tema": round(parte_tema(tema, cfg), 1),
        "gancho": round(gancho, 1),
        "ritmo": round(ritmo, 1),
        "duracion": round(parte_duracion(duracion, ref), 1),
        "formula": round(parte_formula(estilo.get("estructura", ""), cfg), 1),
        "calidad": round(parte_calidad(nota_media, graves), 1),
    }
    pesos = _pesos(cfg)
    suma = sum(pesos.values()) or 1
    total = round(sum(partes[k] * pesos[k] for k in partes) / suma * 10)
    medidas = [k for k in partes if not (k == "ritmo" and cortes is None)]
    flojas = sorted(medidas, key=partes.get)[:2]
    motivos = {"gancho": m_gancho, "ritmo": m_ritmo}
    return {"total": total, "partes": partes, "flojas": [k for k in flojas if partes[k] < 6.5],
            "motivos": {k: v for k, v in motivos.items() if v}}


def nivel(total: float) -> str:
    if total >= 80:
        return "muy alto"
    if total >= 65:
        return "alto"
    if total >= 50:
        return "medio"
    return "bajo"


def texto(p: dict) -> str:
    """Bloque para Telegram."""
    barras = "\n".join(f"{NOMBRES[k]}: {v:.1f}/10" for k, v in p["partes"].items())
    lineas = [f"Potencial viral: {p['total']}/100 ({nivel(p['total'])})", barras]
    for k in p.get("flojas", []):
        detalle = p.get("motivos", {}).get(k)
        lineas.append(f"Punto flojo: {NOMBRES[k].lower()}" + (f" — {detalle}" if detalle else ""))
    est = _estimar(p["total"])
    if est:
        a, b = est
        lineas.append(f"Estimado: entre {a:.1f} y {b:.1f} veces las vistas normales de la página")
    datos = _leer()
    if datos.get("acierto") is not None:
        lineas.append(f"Precisión del puntaje: acierta {datos['acierto']}% de las comparaciones "
                      f"({datos['videos']} videos medidos)")
    else:
        lineas.append(f"(Se calibra solo con las vistas reales a partir de {MINIMO_CALIBRAR} videos publicados)")
    return "\n".join(lineas)
