"""Publica un video pendiente y lo registra en la memoria."""
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import plataforma
from .memoria import estado, guardar_estado, guardar_memoria, memoria


def etiqueta(id_video: str) -> str:
    return f"pend-{id_video}"


def subir_pendiente(id_video: str, archivos: list[Path], titulo: str):
    """Guarda los videos renderizados como 'release' del repo hasta que se aprueben."""
    subprocess.run(["gh", "release", "create", etiqueta(id_video), *map(str, archivos),
                    "--title", f"Pendiente: {titulo}", "--notes", "Video pendiente de aprobación.",
                    "--prerelease"], check=True)


def descargar_pendiente(id_video: str, variante: str, carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    subprocess.run(["gh", "release", "download", etiqueta(id_video), "-p", f"{variante}.mp4",
                    "-D", str(carpeta), "--clobber"], check=True)
    return carpeta / f"{variante}.mp4"


def borrar_pendiente(id_video: str):
    subprocess.run(["gh", "release", "delete", etiqueta(id_video), "--cleanup-tag", "-y"], check=False)


def publicar(id_video: str, variante: str, ruta: Path, cuando: datetime | None = None) -> str:
    """Publica ya, o programa para `cuando` (datetime con zona horaria)."""
    est = estado()
    info = est["pendientes"][id_video]
    descripcion = info["descripcion"].strip() + "\n\n" + " ".join(info.get("hashtags", []))
    red = plataforma.actual()
    video_fb = red.publicar_reel(ruta, descripcion, titulo=info["titulo"],
                                 programar=int(cuando.timestamp()) if cuando else None)
    if not red.ULTIMA.get("programado"):
        cuando = None

    items = memoria()
    items.append({
        "id": id_video,
        "fecha": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "publicado_en": (cuando or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds"),
        "programado": bool(cuando),
        "titulo": info["titulo"],
        "tema": info["tema"],
        "tendencia": info.get("tendencia", ""),
        "serie": info.get("serie"),
        "subtema": info["subtema"],
        "nicho_origen": info.get("nicho_origen", ""),
        "estructura": info["estructura"],
        "paleta": info["paleta"],
        "variante": variante,
        "tipo_gancho": info["tipo_gancho"] if variante == "A" else info.get("tipo_gancho_b", ""),
        "gancho": info["ganchos"].get(variante, ""),
        "nota_revisor": info.get("nota_media"),
        "viralidad": info.get("viralidad"),
        "medidas": info.get("medidas"),
        "duracion": info.get("duracion"),
        "video_fb": video_fb,  # id del video en su plataforma (el nombre viene de cuando solo había Facebook)
        "plataforma": plataforma.nombre(),
        "metricas": {},
    })
    guardar_memoria(items)
    est["pendientes"].pop(id_video, None)
    guardar_estado(est)
    borrar_pendiente(id_video)
    return video_fb
