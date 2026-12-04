"""Ritmo medido de los Reels virales del nicho (yt-dlp + PySceneDetect).

Una vez por semana y por página, baja en baja resolución unos cuantos de los videos de referencia
que ya funcionaron (los que encuentra referencias.py), detecta cada cambio de plano con PySceneDetect
y calcula el ritmo real: cada cuánto cortan, cuándo llega el primer cambio y cuántos planos son muy
cortos. Con eso:
  - ajusta en memoria la duración de las tomas del montaje (produccion.montaje), dentro de límites;
  - le pasa a Claude las cifras para que el guion y el video sigan ese ritmo.
Si algo falla (sin internet, sin yt-dlp), se usa la última medición o el montaje del config.
"""
from __future__ import annotations

import json
import statistics
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

ARCHIVO = "ritmo_viral.json"
_INTENTADO: set = set()


def _ajustes(cfg: dict) -> dict:
    return (cfg.get("produccion") or {}).get("ritmo_viral") or {}


def _duracion(video: Path) -> float:
    salida = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                             str(video)], capture_output=True, text=True).stdout.strip()
    return float(salida or 0)


def analizar(video: Path) -> dict | None:
    """Planos de un video ya descargado. None si no se pudo medir."""
    from .autocontrol import _cortes
    dur = _duracion(video)
    cortes = _cortes(video)
    if cortes is None or dur < 5:
        return None
    limites = [0.0] + [c for c in cortes if 0.05 < c < dur - 0.05] + [dur]
    planos = [b - a for a, b in zip(limites, limites[1:]) if b - a > 0.04]
    if not planos:
        return None
    salida = {"duracion": round(dur, 2), "planos": [round(x, 2) for x in planos],
              "primer_corte": round(limites[1] if len(limites) > 2 else dur, 2)}
    # Estructura (lista fija de medidas, siempre las mismas, para poder promediar entre videos)
    try:
        from .medidas_video import medir as medir_video
        m = medir_video(video, cortes=[c for c in cortes if 0.05 < c < dur - 0.05])
        if m:
            salida["estructura"] = {k: m[k] for k in ("movimiento", "cambio_cada", "max_sin_cambio", "brillo",
                                                       "contraste", "oscuro", "energia_audio", "cortes_por_tramo")}
            salida["estructura"]["fin_gancho"] = _fin_gancho(video)
    except Exception as e:  # noqa: BLE001
        print("Ritmo viral: sin estructura:", str(e)[:120])
    return salida


def _fin_gancho(video: Path) -> float | None:
    """Segundo en que termina la primera frase (primera pausa de la voz después del segundo 1)."""
    import re
    salida = subprocess.run(["ffmpeg", "-hide_banner", "-t", "12", "-i", str(video), "-af",
                             "silencedetect=n=-32dB:d=0.3", "-f", "null", "-"], capture_output=True, text=True).stderr
    for s in re.findall(r"silence_start: ([0-9.]+)", salida):
        if float(s) > 1.0:
            return round(float(s), 2)
    return None


def _bajar(url: str, carpeta: Path) -> Path | None:
    import yt_dlp
    from .referencias import _Silencio
    opciones = {"quiet": True, "no_warnings": True, "logger": _Silencio(), "noplaylist": True,
                "format": "worst[height>=360][vcodec!=none]/worst[vcodec!=none]/worst",
                "outtmpl": str(carpeta / "%(id)s.%(ext)s"),
                "match_filter": yt_dlp.utils.match_filter_func("duration <= 180")}
    with yt_dlp.YoutubeDL(opciones) as y:
        info = y.extract_info(url, download=True)
        if not info:
            return None
        ruta = Path(y.prepare_filename(info))
    return ruta if ruta.exists() else None


def medir(cfg: dict, forzar: bool = False) -> dict:
    """Mide (una vez por semana por página) y devuelve el resumen guardado."""
    a = _ajustes(cfg)
    ruta = config.DATOS / ARCHIVO
    try:
        previo = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except Exception:  # noqa: BLE001
        previo = {}
    if not a.get("activo", True):
        return previo
    dias = float(a.get("cada_dias", 7))
    if not forzar and previo.get("fecha"):
        try:
            if datetime.now(timezone.utc) - datetime.fromisoformat(previo["fecha"]) < timedelta(days=dias):
                return previo
        except ValueError:
            pass
    if str(ruta) in _INTENTADO:
        return previo
    _INTENTADO.add(str(ruta))
    try:
        from . import referencias
        refs = referencias.investigar(cfg).get("videos") or []
    except Exception as e:  # noqa: BLE001
        print("Ritmo viral: sin referencias:", str(e)[:150])
        return previo
    urls = [v["url"] for v in refs if v.get("url")][: int(a.get("videos", 8))]
    if len(urls) < 3:
        print("Ritmo viral: muy pocas referencias para medir; uso", "la última medición" if previo else "el config")
        return previo
    medidos = []
    with tempfile.TemporaryDirectory() as tmp:
        for url in urls:
            try:
                video = _bajar(url, Path(tmp))
                datos = analizar(video) if video else None
                if datos:
                    medidos.append({"url": url, **datos})
                if video:
                    video.unlink(missing_ok=True)
            except Exception as e:  # noqa: BLE001
                print("Ritmo viral: no pude medir", url, (str(e).strip().splitlines() or ["?"])[0][:120])
    if len(medidos) < 3:
        print(f"Ritmo viral: solo pude medir {len(medidos)} video(s); uso", "la última medición" if previo else "el config")
        return previo
    todos = [p for m in medidos for p in m["planos"]]
    cuartiles = statistics.quantiles(todos, n=4) if len(todos) >= 4 else [min(todos), statistics.median(todos), max(todos)]
    resumen = {
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "videos": len(medidos),
        "plano_mediano": round(statistics.median(todos), 2),
        "plano_corto": round(cuartiles[0], 2),
        "plano_largo": round(cuartiles[-1], 2),
        "primer_corte": round(statistics.median(m["primer_corte"] for m in medidos), 2),
        "cortes_por_10s": round(statistics.median(10 * len(m["planos"]) / m["duracion"] for m in medidos), 1),
        "planos_menos_1s": round(100 * sum(1 for p in todos if p < 1.0) / len(todos)),
        "duracion_mediana": round(statistics.median(m["duracion"] for m in medidos), 1),
    }
    est = [m["estructura"] for m in medidos if m.get("estructura")]
    if len(est) >= 3:
        def med(clave, sub=None):
            vals = [(e.get(clave) or {}).get(sub) if sub else e.get(clave) for e in est]
            vals = [v for v in vals if isinstance(v, (int, float))]
            return round(statistics.median(vals), 2) if vals else None
        resumen["estructura"] = {
            "fin_gancho": med("fin_gancho"), "max_sin_cambio": med("max_sin_cambio"),
            "cambio_cada": med("cambio_cada"), "movimiento": med("movimiento"),
            "brillo": med("brillo"), "contraste": med("contraste"), "oscuro": med("oscuro"),
            "cortes_por_tramo": {t: med("cortes_por_tramo", t) for t in ("0-3", "3-10", "10-30", "30-fin")},
        }
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print("Ritmo viral: no pude guardar:", e)
    print(f"Ritmo viral medido en {len(medidos)} videos: un corte cada {resumen['plano_mediano']} s "
          f"(primer cambio a los {resumen['primer_corte']} s)")
    return resumen


def _limitar(x: float, minimo: float, maximo: float) -> float:
    return round(max(minimo, min(maximo, x)), 2)


def aplicar(cfg: dict, medida: dict | None = None) -> dict | None:
    """Ajusta en memoria las duraciones del montaje según el ritmo medido (con límites, para que
    nunca quede ilegible ni lento). Devuelve la medida usada o None."""
    a = _ajustes(cfg)
    if not a.get("activo", True) or not a.get("ajustar_montaje", True):
        return None
    m = medida if medida is not None else medir(cfg)
    if not m or not m.get("plano_mediano"):
        return None
    montaje = cfg.setdefault("produccion", {}).setdefault("montaje", {})
    piso, techo = float(a.get("toma_minima", 0.9)), float(a.get("toma_maxima", 4.5))
    plano = m["plano_mediano"]
    try:  # los virales que mandó el dueño pesan el doble que las referencias automáticas
        from .virales import lista
        propios = [d["estructura"]["duracion"] / max(1, d["estructura"].get("planos", 1))
                   for d in lista() if (d.get("estructura") or {}).get("duracion")]
        if len(propios) >= 2:
            plano = (2 * statistics.median(propios) + plano) / 3
            print(f"Ritmo: con {len(propios)} virales tuyos, plano ideal {plano:.2f} s")
    except Exception as e:  # noqa: BLE001
        print("Ritmo: sin virales propios:", e)
    objetivo = _limitar(plano, piso + 0.3, techo - 1.0)
    montaje["toma_objetivo"] = objetivo
    montaje["toma_min"] = _limitar(m.get("plano_corto", objetivo * 0.6), piso, objetivo)
    montaje["toma_max"] = _limitar(max(m.get("plano_largo", objetivo * 1.5) * 1.2, objetivo + 0.6), objetivo + 0.4, techo)
    montaje["ritmo_medido"] = m
    print(f"Montaje ajustado al ritmo viral: tomas de {montaje['toma_min']} a {montaje['toma_max']} s "
          f"(ideal {objetivo} s)")
    return m


def bloque(cfg: dict) -> str:
    """Las cifras para Claude (vacío si no hay medición)."""
    m = ((cfg.get("produccion") or {}).get("montaje") or {}).get("ritmo_medido")
    if not m:
        return ""
    texto = (f"RITMO MEDIDO en {m['videos']} Reels virales de este nicho (esta semana): un cambio de plano cada "
             f"{m['plano_mediano']} s de mediana ({m['cortes_por_10s']} cortes cada 10 s), el primer cambio a los "
             f"{m['primer_corte']} s, y {m['planos_menos_1s']} % de los planos duran menos de 1 s. Sigue ese "
             "ritmo: el gancho cambia de imagen tan pronto como ellos y los momentos fuertes van con planos "
             "cortísimos.")
    e = m.get("estructura") or {}
    if e:
        tramos = e.get("cortes_por_tramo") or {}
        partes = [f"{t} s: {v} cortes cada 10 s" for t, v in tramos.items() if v is not None]
        texto += ("\nPLANTILLA DE TIEMPOS de esos virales: "
                  + (f"la primera frase (gancho) termina a los {e['fin_gancho']} s; " if e.get("fin_gancho") else "")
                  + (f"algo cambia en pantalla cada {e['cambio_cada']} s y nunca pasan más de {e['max_sin_cambio']} s "
                     "sin cambio (cuenta el movimiento de cámara, no solo los cortes); " if e.get("max_sin_cambio") is not None else "")
                  + ("cortes por tramo → " + "; ".join(partes) + "." if partes else ""))
    return texto
