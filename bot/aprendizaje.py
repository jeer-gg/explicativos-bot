"""Aprendizaje: el bot estudia cómo le fue a cada video y ajusta lo que hace.

Dos mecanismos:
1. Pesos: los tipos de gancho y formatos que más vistas y retención consiguen salen más seguido
   (sin dejar de probar los demás de vez en cuando, para descubrir cosas nuevas).
2. Lecciones: cada semana Claude analiza todos los resultados y escribe lecciones concretas
   ("los ganchos de advertencia retienen el doble") que se le dan al director, al guionista y
   al que elige el gancho en cada video.
"""
import json
import statistics
from datetime import datetime, timedelta, timezone

from .config import DATOS
from .memoria import _guardar, _leer, memoria
from .equipo import profesional

LECCIONES = DATOS / "aprendizajes.json"


def vistas(m: dict) -> float:
    met = m.get("metricas") or {}
    return float(met.get("fb_reels_total_plays") or met.get("blue_reels_play_count") or 0)


def retencion(m: dict):
    met = m.get("metricas") or {}
    media = met.get("post_video_avg_time_watched")
    if media and m.get("duracion"):
        return min(1.5, (media / 1000) / m["duracion"])
    return None


def puntaje(m: dict, mediana: float) -> float:
    """Combina vistas (relativas a lo normal de la página) y retención."""
    v = vistas(m) / mediana if mediana else 0
    r = retencion(m)
    return v * (0.6 + (r if r is not None else 0.4))


def con_datos(minimo_horas: int = 20) -> list:
    ahora = datetime.now(timezone.utc)
    from . import plataforma
    red = plataforma.nombre()  # las vistas de Facebook y YouTube no se comparan entre sí
    salida = []
    for m in memoria():
        if m.get("plataforma", "facebook") != red:
            continue
        if not vistas(m) or not m.get("publicado_en") or m.get("cancelado"):
            continue
        if ahora - datetime.fromisoformat(m["publicado_en"]) >= timedelta(hours=minimo_horas):
            salida.append(m)
    return salida


BANDIDO = {"activo": True}
EXPLORAR = {"nuevas": 0.5}  # cuánto se prueban las opciones sin datos frente a una normal (config)  # producir.py lo apaga si config dice produccion.bandido.activo: false


def _items_gemela() -> list:
    """Videos con datos de la página gemela (la versión en el otro idioma del mismo video). Cuentan
    para aprender qué fórmula y qué gancho rinden: es el mismo video, otro público."""
    try:
        from . import config, gemelo
        g = gemelo.ajustes(config.cargar_config())
        if not g:
            return []
        with gemelo.en_pagina(g["pagina"]):
            return con_datos()
    except Exception as e:  # noqa: BLE001
        print("Aprendizaje: no pude leer la página gemela:", str(e)[:120])
        return []


def observaciones(campo: str) -> list[tuple[str, float]]:
    """(opción, rendimiento) de cada video con datos, de esta página y de su gemela. El rendimiento
    se mide contra lo normal de SU página (1.0 = un video promedio de esa página), así se pueden
    juntar páginas de distinto tamaño."""
    salida = []
    for items in (con_datos(), _items_gemela()):
        if len(items) < 3:
            continue
        mediana = statistics.median(vistas(m) for m in items) or 1
        general = statistics.mean(puntaje(m, mediana) for m in items) or 1
        for m in items:
            clave = str(m.get(campo, "")).split(":")[0].strip()
            if clave:
                salida.append((clave, puntaje(m, mediana) / general))
    return salida


def rendimiento_por(campo: str) -> dict:
    """{opción: {"videos": n, "veces": rendimiento medio}} con los datos de las dos páginas."""
    grupos: dict = {}
    for clave, r in observaciones(campo):
        grupos.setdefault(clave, []).append(r)
    return {k: {"videos": len(v), "veces": round(statistics.mean(v), 2)} for k, v in grupos.items()}


def _pesos_bandido(opciones: list[str], campo: str, obs: list):
    """Thompson Sampling con MABWiser: cada opción es un "brazo"; un video cuenta como acierto si
    rindió más que el promedio de su página. Las opciones con pocos datos siguen saliendo (el
    algoritmo explora), y las que aciertan seguido salen cada vez más."""
    from mabwiser.mab import MAB, LearningPolicy
    claves = [o.split(":")[0].strip() for o in opciones]
    brazos = list(dict.fromkeys(claves))
    decisiones = [c for c, _ in obs if c in brazos]
    premios = [1 if r >= 1.0 else 0 for c, r in obs if c in brazos]
    if len(decisiones) < 3:
        return None
    mab = MAB(arms=brazos, learning_policy=LearningPolicy.ThompsonSampling())
    mab.fit(decisions=decisiones, rewards=premios)
    esperado = mab.predict_expectations()
    if isinstance(esperado, list):
        esperado = esperado[0]
    # Del muestreo sale una probabilidad de acierto por opción; se pasa a pesos de 0.2 a 3. Las
    # opciones que aún no tienen videos se siguen probando, pero menos que las que ya ganan.
    con_videos = set(decisiones)
    return [max(0.2, min(3.0, 2 * float(esperado.get(c, 0.5)))) * (1.0 if c in con_videos else EXPLORAR["nuevas"])
            for c in claves]


def pesos(opciones: list[str], campo: str, minimo_por_opcion: int = 2) -> list[float]:
    """Peso de cada opción según su rendimiento (en esta página y en su gemela). Las que tienen
    pocos datos quedan en 1 (neutras) y ninguna baja de 0.35, para seguir explorando. Con MABWiser
    instalado se usa Thompson Sampling; si falla, el cálculo de siempre."""
    obs = observaciones(campo)
    if len(obs) < 6:
        return [1.0] * len(opciones)
    if BANDIDO.get("activo"):
        try:
            r = _pesos_bandido(opciones, campo, obs)
            if r:
                return r
        except Exception as e:  # noqa: BLE001
            print("MABWiser no disponible o falló; uso los pesos de siempre:", e)
    resultado = []
    for o in opciones:
        clave = o.split(":")[0].strip()
        propios = [r for c, r in obs if c == clave]
        if len(propios) < minimo_por_opcion:
            resultado.append(1.0)
        else:
            resultado.append(max(0.35, min(3.0, statistics.mean(propios))))
    return resultado


def lecciones() -> list[str]:
    return _leer(LECCIONES, {}).get("lecciones", [])


def texto_lecciones() -> str:
    from . import gerente
    ls = lecciones()
    if not ls:
        return gerente.texto()
    return (gerente.texto() + "\nLECCIONES APRENDIDAS DE LOS VIDEOS DE ESTA PÁGINA (aplícalas, pesan más que las reglas generales):\n"
            + "\n".join(f"- {x}" for x in ls) + "\n")


def actualizar_lecciones(claude, cfg: dict, forzar: bool = False):
    """Una vez por semana (o cuando haya bastantes datos nuevos) saca lecciones de los resultados."""
    datos = _leer(LECCIONES, {})
    items = con_datos()
    if len(items) < 6:
        return
    ultima = datos.get("fecha")
    nuevos = len(items) - datos.get("videos_analizados", 0)
    if not forzar and ultima and nuevos < 7 and \
            datetime.now(timezone.utc) - datetime.fromisoformat(ultima) < timedelta(days=7):
        return
    mediana = statistics.median(vistas(m) for m in items) or 1
    filas = []
    for m in items[-60:]:
        r = retencion(m)
        filas.append({
            "titulo": m.get("titulo"), "tema": m.get("tema"), "subtema": m.get("subtema"),
            "formato": str(m.get("estructura", "")).split(":")[0], "nicho": m.get("nicho_origen", ""), "gancho_tipo": m.get("tipo_gancho"),
            "gancho": m.get("gancho"), "tendencia": m.get("tendencia") or "", "serie": bool(m.get("serie")),
            "duracion_s": m.get("duracion"), "hora": m.get("publicado_en"),
            "vistas": vistas(m), "veces_lo_normal": round(vistas(m) / mediana, 2),
            "porcentaje_visto": round(r * 100) if r is not None else None,
            "nota_revisor": m.get("nota_revisor"),
        })
    from .config import rol
    system = (profesional("analista") + f"Eres analista de datos de una página de Reels de {rol()}. Sacas conclusiones "
              "concretas y accionables de los resultados reales, sin inventar ni exagerar.")
    usuario = f"""Resultados de los videos publicados (vistas, cuántas veces lo normal, % visto):
{json.dumps(filas, ensure_ascii=False)}

Lecciones anteriores (corrígelas si los datos nuevos dicen otra cosa):
{json.dumps(datos.get("lecciones", []), ensure_ascii=False)}

Escribe de 5 a 8 lecciones concretas sobre qué funciona y qué no EN ESTA PÁGINA: temas,
formatos, tipos de gancho, primeras frases, tendencias o clásicos, series, duración, horas.
Cada lección con su evidencia en pocas palabras ("los ganchos de advertencia: 2,1 veces lo
normal en 5 videos"). Si hay pocos datos para algo, dilo como hipótesis a probar. Termina con
una lección de qué PROBAR distinto la próxima semana.

Devuelve JSON: {{"lecciones": ["..."], "resumen": "2 frases para el dueño de la página"}}"""
    try:
        res = claude.json(system, usuario, max_tokens=2500)
    except Exception as e:  # noqa: BLE001
        print("No se pudieron sacar lecciones:", e)
        return
    _guardar(LECCIONES, {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "videos_analizados": len(items),
                         "lecciones": [str(x) for x in res.get("lecciones", [])][:8]})
    try:
        from . import telegram
        from . import formulas
        ranking = formulas.informe(cfg)
        por_nicho = rendimiento_por("nicho_origen")
        if len(por_nicho) > 1:
            ranking = ("Rendimiento por nicho de origen del tema:\n" + "\n".join(
                f"- {k}: {v['veces']}× lo normal ({v['videos']} videos)"
                for k, v in sorted(por_nicho.items(), key=lambda x: -x[1]["veces"]))
                + (f"\n\n{ranking}" if ranking else ""))
        telegram.aviso_seguro("Lo que el bot aprendió esta semana:\n" + res.get("resumen", "") + "\n\n"
                              + "\n".join(f"- {x}" for x in res.get("lecciones", [])[:8])
                              + (f"\n\n{ranking}" if ranking else ""))
    except Exception:  # noqa: BLE001
        pass
