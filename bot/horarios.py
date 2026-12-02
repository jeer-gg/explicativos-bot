"""Elige la próxima hora buena para publicar (en la zona horaria de la página).

Cada horario es el centro de una ventana: el minuto exacto cambia cada día (por ejemplo, 7:00 p. m.
puede salir a las 6:41, a las 7:13 o a las 7:22), para que la página no publique como un reloj.
La variación se configura en publicacion.variacion_minutos (por defecto 25 minutos antes o después).
"""
import hashlib
from datetime import datetime, timedelta, timezone

from .memoria import memoria


def _zona(cfg: dict):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(cfg["publicacion"].get("zona_horaria", "America/Santo_Domingo"))
    except Exception:  # noqa: BLE001  (República Dominicana: UTC-4 todo el año)
        return timezone(timedelta(hours=-4))


def ocupados() -> set[str]:
    """Horas (UTC, ISO) que ya tienen un video publicado o programado."""
    return {m["publicado_en"] for m in memoria() if m.get("publicado_en") and not m.get("cancelado")}


def _variacion(cfg: dict, fecha, hora: str) -> int:
    """Minutos que se mueve ese horario ese día: siempre los mismos para el mismo día (aunque el bot
    lo calcule varias veces), distintos de un día a otro y de una página a otra."""
    rango = int(cfg["publicacion"].get("variacion_minutos", 25))
    if rango <= 0:
        return 0
    semilla = f"{(cfg.get('canal') or {}).get('nombre', '')}|{fecha.isoformat()}|{hora}"
    n = int(hashlib.sha256(semilla.encode()).hexdigest()[:8], 16)
    return n % (2 * rango + 1) - rango


def proximo(cfg: dict, ahora: datetime | None = None) -> datetime:
    """El primer horario de la lista (con la variación del día) que esté al menos 20 minutos en el
    futuro y libre."""
    zona = _zona(cfg)
    ahora = (ahora or datetime.now(timezone.utc)).astimezone(zona)
    horas = sorted(cfg["publicacion"].get("horarios", ["09:00", "13:00", "20:00"]))
    rango = int(cfg["publicacion"].get("variacion_minutos", 25))
    tomadas = []
    for t in ocupados():
        try:
            tomadas.append(datetime.fromisoformat(t))
        except ValueError:
            pass
    for dias in range(0, 8):
        fecha = (ahora + timedelta(days=dias)).date()
        for h in horas:
            hh, mm = (int(x) for x in h.split(":"))
            base = datetime(fecha.year, fecha.month, fecha.day, hh, mm, tzinfo=zona)
            cuando = base + timedelta(minutes=_variacion(cfg, fecha, h))
            # el horario ya está tomado si hay un video publicado o programado dentro de su ventana
            ocupado = any(abs((t - base).total_seconds()) <= (rango + 5) * 60 for t in tomadas)
            if cuando >= ahora + timedelta(minutes=20) and not ocupado:
                return cuando
    return ahora + timedelta(minutes=30)


def texto(cuando: datetime) -> str:
    hora = cuando.strftime("%I:%M").lstrip("0")
    sufijo = "a. m." if cuando.hour < 12 else "p. m."
    dias = (cuando.date() - datetime.now(cuando.tzinfo).date()).days
    dia = "hoy" if dias == 0 else "mañana" if dias == 1 else cuando.strftime("%d/%m")
    return f"{dia} a las {hora} {sufijo}"
