"""Lee cómo le fue a cada Reel y lo guarda en la memoria para el director."""
from datetime import datetime, timedelta, timezone

from . import plataforma
from .memoria import guardar_memoria, memoria


def actualizar(dias: int = 7):
    items = memoria()
    ahora = datetime.now(timezone.utc)
    cambios = 0
    for it in items:
        if not it.get("video_fb") or not it.get("publicado_en"):
            continue
        if it.get("cancelado") or it.get("plataforma", "facebook") != plataforma.nombre():
            continue
        edad = ahora - datetime.fromisoformat(it["publicado_en"])
        if timedelta(hours=20) <= edad <= timedelta(days=dias):
            try:
                datos = plataforma.actual().metricas(it["video_fb"])
            except Exception as e:  # noqa: BLE001
                print("No se pudieron leer métricas:", e)
                continue
            if datos:
                it["metricas"] = datos
                cambios += 1
    if cambios:
        guardar_memoria(items)
        _puntuar_laminas(items)
    print(f"Métricas actualizadas: {cambios}")


def _puntuar_laminas(items):
    """Las láminas del estilo ilustrado que salieron en videos que retienen más suben en la biblioteca."""
    import statistics
    tiempos = {it.get("id"): float((it.get("metricas") or {}).get("post_video_avg_time_watched") or 0)
               for it in items if it.get("id")}
    validos = [v for v in tiempos.values() if v > 0]
    if len(validos) < 4:
        return
    mediana = statistics.median(validos)
    try:
        from .biblioteca_ilustrada import puntuar
        for vid, v in tiempos.items():
            if v > 0:
                puntuar(vid, v / mediana)
    except Exception as e:  # noqa: BLE001
        print("Biblioteca ilustrada: sin puntuar:", e)
