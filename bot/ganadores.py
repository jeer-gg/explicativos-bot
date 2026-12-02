"""Temas ganadores: el bot hace SU versión del MISMO tema de los videos que más funcionaron.

De los videos de referencia (los Shorts que rindieron muchas veces más de lo normal en su canal o
que pasaron el mínimo de vistas, también de los nichos hermanos) arma un ranking del que más
funcionó al que menos. En cada video, Claude elige uno de los primeros que aún no se hicieron y
cuenta exactamente ese tema (la misma pregunta), en el formato y el idioma de la página. Lo que no
se copia es el título, el guion ni las imágenes: todo eso es propio, con datos verificados.

Se configura en canal.temas_ganadores:
  activo: true
  opciones: 8          # cuántos de los primeros del ranking se le ofrecen a Claude en cada video
"""
from __future__ import annotations

import json
import re
import unicodedata

from . import config

ARCHIVO = "ganadores_usados.json"


def _ajustes(cfg: dict) -> dict:
    return (cfg.get("canal") or {}).get("temas_ganadores") or {}


def activo(cfg: dict) -> bool:
    return bool(_ajustes(cfg).get("activo", False))


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s).lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", s).split("#")[0].strip()


def _clave(v: dict) -> str:
    return v.get("url") or _norm(v.get("titulo", ""))


def usados() -> set[str]:
    ruta = config.DATOS / ARCHIVO
    try:
        return set(json.loads(ruta.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def marcar(video: dict):
    hechos = usados() | {_clave(video)}
    ruta = config.DATOS / ARCHIVO
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(sorted(hechos), ensure_ascii=False, indent=1), encoding="utf-8")


def fuerza(v: dict) -> float:
    """Cuánto funcionó: las vistas, y un extra si rindió muchas veces lo normal de su canal."""
    veces = float(v.get("veces") or 0)
    return float(v.get("vistas") or 0) * (1 + min(veces, 10) / 5)


def _peso_facebook(cfg: dict) -> tuple[float, dict]:
    """Cuánto se fía el bot de lo que ya midió en tus páginas de Facebook (0 a 1, crece con los
    videos medidos) y el rendimiento de cada nicho de origen ahí (veces lo normal)."""
    try:
        from . import aprendizaje
        por_nicho = aprendizaje.rendimiento_por("nicho_origen")
        medidos = sum(v["videos"] for v in por_nicho.values())
    except Exception:  # noqa: BLE001
        return 0.0, {}
    completo = float(_ajustes(cfg).get("videos_para_confiar", 30))
    return min(1.0, medidos / completo), {k: v["veces"] for k, v in por_nicho.items() if v["videos"] >= 2}


def ranking(cfg: dict) -> list[dict]:
    """Los videos ganadores aún no hechos, del que más funcionó al que menos.

    - Primero los que mandaste tú por Telegram (Facebook antes que Instagram, TikTok o YouTube).
    - Después los de la investigación, ajustados por cómo rinde su nicho en TUS páginas de Facebook:
      con pocos videos medidos casi no cambia nada; con unos 30 manda lo que ya funcionó en Facebook.
    """
    from .referencias import investigar
    hechos = usados()
    tuyos = []
    try:
        from . import virales
        tuyos = [v for v in virales.como_referencias() if _clave(v) not in hechos]
    except Exception as e:  # noqa: BLE001
        print("Virales enviados no disponibles:", e)
    from .virales import PESO_PLATAFORMA
    tuyos.sort(key=lambda v: (PESO_PLATAFORMA.get(v.get("plataforma"), 1.0), v.get("vistas") or 0), reverse=True)
    confianza, por_nicho = _peso_facebook(cfg)

    def ajustada(v):
        rinde = min(3.0, max(0.3, float(por_nicho.get(v.get("nicho"), 1.0))))
        return fuerza(v) * rinde ** confianza

    claves_tuyas = {_clave(v) for v in tuyos}
    videos = [v for v in ((investigar(cfg) or {}).get("videos") or [])
              if v.get("titulo") and _clave(v) not in hechos and _clave(v) not in claves_tuyas]
    return tuyos + sorted(videos, key=ajustada, reverse=True)


def opciones(cfg: dict) -> list[dict]:
    return ranking(cfg)[: int(_ajustes(cfg).get("opciones", 8))]


def bloque(cfg: dict, lista: list[dict]) -> str:
    if not lista:
        return ""
    canal = cfg["canal"]
    filas = []
    from .virales import NOMBRE_PLATAFORMA
    for i, v in enumerate(lista, 1):
        if v.get("manual"):
            vistas = (f"{v['vistas']:,}".replace(",", ".") + " vistas, ") if v.get("vistas") else ""
            fila = (f"{i}. «{v['titulo']}» ({vistas}viral de {NOMBRE_PLATAFORMA.get(v.get('plataforma'), 'web')} "
                    "elegido por el dueño: MÁXIMA prioridad)")
            if v.get("transcripcion"):
                fila += f"\n   Lo que dice ese video (para entender el tema y el gancho, NO para copiar): {v['transcripcion'][:500]}"
            filas.append(fila)
            continue
        veces = f", {v['veces']}× lo normal de su canal" if v.get("veces") else ""
        nicho = f" [nicho: {v['nicho']}]" if v.get("nicho") else ""
        filas.append(f"{i}. «{v['titulo']}» ({v['vistas']:,} vistas{veces}){nicho}".replace(",", "."))
    return (
        "TEMAS GANADORES (ordenados del que MÁS funcionó). Este video es TU versión del MISMO tema de uno de "
        "ellos: la misma pregunta o el mismo hecho, contado en el formato y el idioma de "
        f"«{canal.get('nombre', '')}». Cada uno de tus candidatos debe ser uno de estos temas (prefiere los primeros) "
        "y en \"inspirado_en\" va el título EXACTO del video de la lista. Salta solo los que estén en los temas "
        "prohibidos, los que tu página ya hizo o los que no se pueden verificar. El tema es el mismo; el título, "
        "el gancho, el guion, los datos (verificados) y la animación son tuyos: nunca traduzcas ni copies sus frases.\n"
        + "\n".join(filas) + "\n\n"
    )


def buscar(lista: list[dict], titulo: str) -> int | None:
    """Posición (0 = el que más funcionó) del video de la lista que nombra el candidato."""
    t = _norm(titulo)
    if not t:
        return None
    for i, v in enumerate(lista):
        n = _norm(v.get("titulo", ""))
        if n and (n == t or n in t or t in n):
            return i
    return None
