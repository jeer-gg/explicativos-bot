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


# Mapa real de la Tierra (NASA Blue Marble, dominio público). Lo usa tierraReal() del modo cine.
TIERRA = DESTINO / "tierra.jpg"
URLS_TIERRA = [
    "https://svs.gsfc.nasa.gov/vis/a000000/a002900/a002915/earth-2048_web.jpg",
    "https://eoimages.gsfc.nasa.gov/images/imagerecords/73000/73909/world.topo.bathy.200412.3x5400x2700.jpg",
]


def tierra_real() -> bool:
    """Baja una vez el mapa de la Tierra (equirectangular, 2048x1024). Nunca falla."""
    if TIERRA.exists() and TIERRA.stat().st_size > 50_000:
        return True
    import requests
    from PIL import Image
    DESTINO.mkdir(parents=True, exist_ok=True)
    for url in URLS_TIERRA:
        try:
            r = requests.get(url, headers=NAVEGADOR, timeout=90)
            r.raise_for_status()
            img = Image.open(io.BytesIO(r.content)).convert("RGB")
            if abs(img.width / img.height - 2) > 0.05:
                continue
            img.resize((2048, 1024)).save(TIERRA, "JPEG", quality=88)
            print("Mapa real de la Tierra listo (NASA Blue Marble)")
            return True
        except Exception as e:  # noqa: BLE001
            print("Mapa de la Tierra no disponible en", url.split("/")[2], str(e)[:100])
    return False


# Luz realista: un HDRI (foto 360° con la luz real de un lugar) por ambiente, de Poly Haven (CC0).
# Se eligen por la API los más descargados de cada categoría, así no dependen de nombres fijos.
HDRI = DESTINO / "hdri"
CATEGORIAS_HDRI = {"atardecer": "sunrise-sunset", "noche": "night", "dia": "skies", "ciudad": "urban",
                   "estudio": "studio", "interior": "indoor"}


def hdris() -> int:
    """Baja los HDRI que falten (1k, ~1,5 MB cada uno). Devuelve cuántos hay. Nunca falla."""
    import requests
    HDRI.mkdir(parents=True, exist_ok=True)
    cab = {"User-Agent": "explicativos-bot (Reels animados; CC0 Poly Haven)"}
    hay = 0
    for nombre, cat in CATEGORIAS_HDRI.items():
        destino = HDRI / f"{nombre}.hdr"
        if destino.exists() and destino.stat().st_size > 100_000:
            hay += 1
            continue
        try:
            activos = requests.get("https://api.polyhaven.com/assets", params={"t": "hdris", "c": cat},
                                   headers=cab, timeout=40).json()
            mejores = sorted(activos.items(), key=lambda kv: -int(kv[1].get("download_count") or 0))
            for ident, _ in mejores[:3]:
                archivos = requests.get(f"https://api.polyhaven.com/files/{ident}", headers=cab, timeout=40).json()
                url = (((archivos.get("hdri") or {}).get("1k") or {}).get("hdr") or {}).get("url")
                if not url:
                    continue
                r = requests.get(url, headers=cab, timeout=120)
                r.raise_for_status()
                destino.write_bytes(r.content)
                print(f"Luz realista: {nombre} ← Poly Haven «{ident}»")
                hay += 1
                break
        except Exception as e:  # noqa: BLE001
            print(f"Luz realista {nombre} no disponible:", str(e)[:120])
    return hay


def preparar(forzar: bool = False) -> dict:
    """Baja lo que falte y deja el catálogo listo. Nunca falla."""
    tierra_real()
    hdris()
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


# Palabras del guion (español) -> nombres de los modelos (inglés), para mostrarle a Claude solo lo útil
_SINONIMOS = {
    "coche": "car vehicle sedan sports race", "auto": "car vehicle sedan", "carro": "car vehicle", "camion": "truck",
    "lamborghini": "car vehicle sports race", "ferrari": "car vehicle sports race", "policia": "police", "ambulancia": "ambulance",
    "taxi": "taxi", "bus": "bus", "autobus": "bus", "tren": "train rail locomotive wagon", "via": "rail track",
    "barco": "boat ship", "bote": "boat", "submarino": "submarine", "avion": "plane airplane jet", "helicoptero": "helicopter",
    "cohete": "rocket", "nave": "ship craft rocket", "astronauta": "astronaut", "luna": "moon", "satelite": "satellite",
    "casa": "house home", "edificio": "building skyscraper", "puente": "bridge", "calle": "road street",
    "carretera": "road highway", "ciudad": "building road", "arbol": "tree", "bosque": "tree", "roca": "rock stone",
    "montana": "mountain rock", "playa": "palm sand", "isla": "palm", "cementerio": "grave tomb crypt fence",
    "tumba": "grave tomb", "ataud": "coffin", "calavera": "skull", "esqueleto": "skeleton", "fantasma": "ghost",
    "castillo": "castle tower wall", "pirata": "pirate ship", "tesoro": "chest", "mesa": "table desk",
    "silla": "chair", "cama": "bed", "puerta": "door", "comida": "food", "pan": "bread", "perro": "dog",
    "gato": "cat", "vaca": "cow", "caballo": "horse", "pez": "fish", "tiburon": "shark", "fabrica": "factory",
    "torre": "tower", "reloj": "clock", "lampara": "lamp", "fuego": "fire campfire", "tienda": "tent shop",
}


def _palabras_tema(texto: str) -> set:
    import unicodedata
    t = unicodedata.normalize("NFD", (texto or "").lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    palabras = set(re.findall(r"[a-z]{4,}", t))
    for w in list(palabras):
        for es, en in _SINONIMOS.items():
            if w.startswith(es):
                palabras.update(en.split())
    return palabras


def resumen_para_claude(maximo_por_paquete: int = 140, tema: str = "", base: int = 18) -> str:
    """El catálogo en pocas líneas: 'paquete: modelo1, modelo2, ...'. Con tema, de cada paquete van los
    modelos que tienen que ver con el video y unos pocos más (ahorra miles de tokens de Claude por video)."""
    try:
        cat = json.loads(CATALOGO.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return ""
    paquetes: dict = {}
    for clave in cat:
        p, m = clave.split("/", 1)
        paquetes.setdefault(p, []).append(m)
    claves = _palabras_tema(tema) if tema else set()
    lineas = []
    for p, ms in sorted(paquetes.items()):
        ms = sorted(ms)
        if claves:
            utiles = [m for m in ms if any(k in m.lower() for k in claves)]
            resto = [m for m in ms if m not in utiles]
            paso = max(1, len(resto) // base) if resto else 1
            elegidos = utiles[:60] + resto[::paso][:base]
            extra = f" (+{len(ms) - len(elegidos)} más)" if len(ms) > len(elegidos) else ""
            lineas.append(f"- {p}: " + ", ".join(sorted(elegidos)) + extra)
            continue
        extra = f" (+{len(ms) - maximo_por_paquete} más)" if len(ms) > maximo_por_paquete else ""
        lineas.append(f"- {p}: " + ", ".join(ms[:maximo_por_paquete]) + extra)
    return "\n".join(lineas)


if __name__ == "__main__":
    preparar(forzar="--forzar" in sys.argv)
