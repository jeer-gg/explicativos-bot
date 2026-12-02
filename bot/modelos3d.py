"""Biblioteca de modelos 3D para el modo cine: modelos CC0 de Kenney (dominio público, sin crédito).

Se baja una vez (el workflow la guarda en la caché de GitHub) a lienzo/modelos/<paquete>/<modelo>.glb
y se escribe lienzo/modelos/catalogo.json ({"paquete/modelo": "ruta"}), que es la lista que ve Claude.
Fuentes:
  1. Los "Starter Kits" de Kenney en GitHub (ciudad, carreras, plataformas): siempre disponibles.
  2. Los paquetes completos de kenney.nl (autos, ciudad, espacio, naturaleza, trenes, barcos...):
     se busca el enlace de descarga en la página de cada paquete. Si alguno falla, se sigue sin él.
Uso: python -m bot.modelos3d   (no hace nada si la biblioteca ya está completa)
"""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from .config import RAIZ

DESTINO = RAIZ / "lienzo" / "modelos"
CATALOGO = DESTINO / "catalogo.json"
VERSION = 1

KITS_GITHUB = {
    "ciudad-basica": "KenneyNL/Starter-Kit-City-Builder",
    "carreras": "KenneyNL/Starter-Kit-Racing",
    "plataformas": "KenneyNL/Starter-Kit-3D-Platformer",
}
# Paquetes 3D de kenney.nl (todos CC0) útiles para "qué pasaría si" y curiosidades
PAQUETES_KENNEY = [
    "car-kit", "city-kit-commercial", "city-kit-suburban", "city-kit-roads", "city-kit-industrial",
    "space-kit", "nature-kit", "survival-kit", "pirate-kit", "castle-kit", "train-kit", "watercraft-kit",
    "furniture-kit", "food-kit", "graveyard-kit", "holiday-kit", "mini-characters", "blocky-characters",
    "animal-pack-redux", "cube-pets", "modular-space-kit", "retro-urban-kit", "fantasy-town-kit",
    "tower-defense-kit", "mini-arena", "factory-kit", "hexagon-kit",
]
NAVEGADOR = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def _copiar_glb(origen_glb: Path, paquete: str) -> int:
    """Copia un .glb y su carpeta de texturas vecina (los modelos de Kenney usan Textures/colormap.png)."""
    dest = DESTINO / paquete
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(origen_glb, dest / origen_glb.name)
    tex = origen_glb.parent / "Textures"
    if tex.is_dir():
        shutil.copytree(tex, dest / "Textures", dirs_exist_ok=True)
    return 1


def desde_github(paquete: str, repo: str) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", f"https://github.com/{repo}", tmp + "/r"],
                           capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            print(f"Modelos: no pude bajar {repo}: {r.stderr.strip()[:150]}")
            return 0
        return sum(_copiar_glb(g, paquete) for g in Path(tmp, "r").rglob("*.glb"))


def _enlace_zip(slug: str) -> str | None:
    import requests
    html = requests.get(f"https://kenney.nl/assets/{slug}", headers=NAVEGADOR, timeout=40).text
    enlaces = re.findall(r'href="([^"]+?\.zip)"', html)
    enlaces = [e if e.startswith("http") else "https://kenney.nl" + e for e in enlaces]
    return next((e for e in enlaces if slug.split("-")[0] in e.lower()), enlaces[0] if enlaces else None)


def desde_kenney(slug: str) -> int:
    import requests
    url = _enlace_zip(slug)
    if not url:
        print(f"Modelos: kenney.nl no dio enlace para {slug}")
        return 0
    datos = requests.get(url, headers=NAVEGADOR, timeout=180).content
    n = 0
    with zipfile.ZipFile(io.BytesIO(datos)) as z, tempfile.TemporaryDirectory() as tmp:
        nombres = z.namelist()
        glbs = [x for x in nombres if x.lower().endswith(".glb")]
        # si el paquete trae varias versiones, la de "GLB format"
        preferidos = [x for x in glbs if "glb format" in x.lower()] or glbs
        carpetas = {str(Path(x).parent) for x in preferidos}
        for x in nombres:
            p = Path(x)
            if x in preferidos or (str(p.parent.parent) in carpetas and p.parent.name.lower() == "textures"):
                z.extract(x, tmp)
        for g in Path(tmp).rglob("*.glb"):
            n += _copiar_glb(g, slug)
    return n


def escribir_catalogo() -> dict:
    catalogo = {}
    for g in sorted(DESTINO.rglob("*.glb")):
        rel = g.relative_to(DESTINO)
        paquete = rel.parts[0]
        catalogo[f"{paquete}/{g.stem}"] = str(rel).replace("\\", "/")
    CATALOGO.write_text(json.dumps(catalogo, ensure_ascii=False, indent=0), encoding="utf-8")
    (DESTINO / "version.txt").write_text(str(VERSION))
    return catalogo


def preparar(forzar: bool = False) -> dict:
    """Baja lo que falte y deja el catálogo listo. Nunca falla."""
    lista = (DESTINO / "version.txt").exists() and (DESTINO / "version.txt").read_text().strip() == str(VERSION)
    if lista and CATALOGO.exists() and not forzar:
        cat = json.loads(CATALOGO.read_text(encoding="utf-8"))
        print(f"Modelos 3D: {len(cat)} en la biblioteca (de la caché)")
        return cat
    DESTINO.mkdir(parents=True, exist_ok=True)
    for paquete, repo in KITS_GITHUB.items():
        if not (DESTINO / paquete).exists():
            print(f"Modelos: {paquete} ← GitHub ({desde_github(paquete, repo)} modelos)")
    for slug in PAQUETES_KENNEY:
        if (DESTINO / slug).exists():
            continue
        try:
            print(f"Modelos: {slug} ← kenney.nl ({desde_kenney(slug)} modelos)")
        except Exception as e:  # noqa: BLE001
            print(f"Modelos: {slug} no disponible ({str(e).splitlines()[0][:120]})")
    cat = escribir_catalogo()
    paquetes = {k.split('/')[0] for k in cat}
    # completa solo si llegaron casi todos los paquetes de kenney.nl; si no, se reintenta la próxima vez
    if len(paquetes & set(PAQUETES_KENNEY)) < len(PAQUETES_KENNEY) - 4:
        (DESTINO / "version.txt").unlink(missing_ok=True)
    print(f"Modelos 3D: {len(cat)} en la biblioteca, de {len(paquetes)} paquetes")
    return cat


def resumen_para_claude(maximo_por_paquete: int = 140) -> str:
    """El catálogo en pocas líneas: 'paquete: modelo1, modelo2, ...'."""
    try:
        cat = json.loads(CATALOGO.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return ""
    paquetes: dict = {}
    for clave in cat:
        p, m = clave.split("/", 1)
        paquetes.setdefault(p, []).append(m)
    lineas = []
    for p, ms in sorted(paquetes.items()):
        ms = sorted(ms)
        extra = f" (+{len(ms) - maximo_por_paquete} más)" if len(ms) > maximo_por_paquete else ""
        lineas.append(f"- {p}: " + ", ".join(ms[:maximo_por_paquete]) + extra)
    return "\n".join(lineas)


if __name__ == "__main__":
    preparar(forzar="--forzar" in sys.argv)
