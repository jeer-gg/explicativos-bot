"""Tu fórmula propia: qué tienen en común los videos de ESTA página que la gente ve hasta el final.

Sin Claude. Cruza las medidas de cada video publicado (brillo, contraste, movimiento, cortes,
tramo más largo sin cambios, energía del audio, ritmo del gancho; las guarda medidas_video.py al
producirlo) con lo que Facebook dice de ese Reel: tiempo promedio visto y reproducciones.
Con 10 o más videos medidos, calcula qué medidas van de la mano con más retención (correlación de
rangos de Spearman) y le pasa a Claude las 3 más claras como instrucciones concretas.
Se recalcula una vez al día y mejora sola a medida que se publican videos.
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timedelta, timezone

from . import config
from .memoria import memoria

ARCHIVO = "formula_propia.json"
MINIMO = 10

# medida -> (cómo se dice más / menos, unidad)
NOMBRES = {
    "brillo": ("imágenes más luminosas", "imágenes más oscuras", " de 255"),
    "contraste": ("más contraste entre el objeto y el fondo", "menos contraste", " de 128"),
    "oscuro": ("más zonas oscuras", "menos zonas oscuras (todo bien iluminado)", " %"),
    "movimiento": ("más movimiento dentro de cada toma", "tomas más calmadas", ""),
    "max_sin_cambio": ("tramos más largos sin cambios", "nunca más de unos segundos sin que cambie algo", " s"),
    "cortes_por_10s": ("más cortes de plano", "menos cortes de plano (más movimiento de cámara)", " cada 10 s"),
    "cortes_gancho": ("más cortes en los 3 primeros segundos", "un gancho con menos cortes", " cada 10 s"),
    "energia_audio": ("una voz con más subidas y bajadas", "una voz más pareja", " dB"),
    "duracion": ("videos más largos", "videos más cortos", " s"),
}


def _rangos(xs):
    orden = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(orden):
        j = i
        while j + 1 < len(orden) and xs[orden[j + 1]] == xs[orden[i]]:
            j += 1
        for k in range(i, j + 1):
            r[orden[k]] = (i + j) / 2
        i = j + 1
    return r


def _spearman(a, b):
    if len(a) < 4:
        return None
    ra, rb = _rangos(a), _rangos(b)
    ma, mb = statistics.mean(ra), statistics.mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return num / den if den else None


def _retencion(it: dict) -> float | None:
    m = it.get("metricas") or {}
    dur = float(it.get("duracion") or (it.get("medidas") or {}).get("duracion") or 0)
    visto = m.get("post_video_avg_time_watched")
    if not dur or not isinstance(visto, (int, float)) or visto <= 0:
        return None
    seg = visto / 1000 if visto > dur * 5 else visto  # Facebook lo da en milisegundos
    return min(1.5, seg / dur)


def _filas(items: list) -> list[dict]:
    filas = []
    for it in items:
        med = it.get("medidas") or {}
        ret = _retencion(it)
        if not med or ret is None:
            continue
        f = {k: med.get(k) for k in NOMBRES if isinstance(med.get(k), (int, float))}
        tramo = (med.get("cortes_por_tramo") or {}).get("0-3")
        if isinstance(tramo, (int, float)):
            f["cortes_gancho"] = tramo
        f["_ret"] = ret
        filas.append(f)
    return filas


def calcular(forzar: bool = False) -> dict:
    ruta = config.DATOS / ARCHIVO
    try:
        previo = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except (OSError, ValueError):
        previo = {}
    if not forzar and previo.get("fecha"):
        try:
            if datetime.now(timezone.utc) - datetime.fromisoformat(previo["fecha"]) < timedelta(hours=20):
                return previo
        except ValueError:
            pass
    filas = _filas(memoria())
    resultado = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "videos": len(filas),
                 "hallazgos": []}
    if len(filas) >= MINIMO:
        ret = [f["_ret"] for f in filas]
        corte = sorted(ret)
        alto = corte[int(len(corte) * 2 / 3)]
        bajo = corte[int(len(corte) / 3)]
        for k in NOMBRES:
            pares = [(f[k], f["_ret"]) for f in filas if k in f]
            if len(pares) < MINIMO:
                continue
            r = _spearman([p[0] for p in pares], [p[1] for p in pares])
            # con pocos videos solo cuentan las relaciones fuertes (evita casualidades)
            if r is None or abs(r) < max(0.3, 2 / len(pares) ** 0.5):
                continue
            mejores = [v for v, t in pares if t >= alto]
            peores = [v for v, t in pares if t <= bajo]
            if not mejores or not peores:
                continue
            resultado["hallazgos"].append({"medida": k, "correlacion": round(r, 2),
                                           "mejores": round(statistics.median(mejores), 2),
                                           "peores": round(statistics.median(peores), 2)})
        resultado["hallazgos"].sort(key=lambda h: -abs(h["correlacion"]))
        resultado["retencion_mediana"] = round(statistics.median(ret), 2)
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return resultado


def bloque(maximo: int = 3) -> str:
    """Instrucciones para Claude (vacío hasta que haya suficientes videos medidos)."""
    try:
        r = calcular()
    except Exception as e:  # noqa: BLE001
        print("Fórmula propia: no se pudo calcular:", e)
        return ""
    hallazgos = r.get("hallazgos") or []
    if not hallazgos:
        return ""
    lineas = []
    for h in hallazgos[:maximo]:
        mas, menos, u = NOMBRES[h["medida"]]
        frase = mas if h["correlacion"] > 0 else menos
        lineas.append(f"- {frase}: los videos más vistos hasta el final rondan {h['mejores']}{u}; "
                      f"los menos vistos, {h['peores']}{u}.")
    return (f"FÓRMULA DE ESTA PÁGINA (medida en {r['videos']} videos propios con el tiempo visto de Facebook): "
            "aquí la gente ve más hasta el final cuando hay\n" + "\n".join(lineas) + "\n")
