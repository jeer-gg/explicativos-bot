"""La plataforma donde publica la página actual. Todas ofrecen lo mismo: publicar_reel, borrar,
metricas y ULTIMA. Se elige con publicacion.plataforma en canales/<página>.yaml."""
from . import config


def nombre() -> str:
    return config.plataforma_de(config.CANAL)


def actual():
    from . import meta, youtube
    n = nombre()
    if n not in ("facebook", "youtube"):
        raise RuntimeError(f"Plataforma desconocida: {n}")
    return youtube if n == "youtube" else meta
