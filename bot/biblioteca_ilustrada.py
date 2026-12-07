"""Biblioteca del estilo ilustrado: el bot guarda las láminas SVG buenas de cada video y las reutiliza.

- cosechar(): después de un video que pasó la revisión, guarda sus láminas (lamina('nombre', `<svg>`))
  en data/biblioteca_ilustrada/. Si una lámina con el mismo nombre ya existía y la nueva es más rica en
  detalle, la reemplaza (la anterior queda como versión vieja): así los dibujos mejoran con el tiempo.
- bloque(): para el pedido a Claude, la lista de piezas que encajan con el tema (nombre, de qué video
  salió, cuántas veces se usó) y UNA lámina completa como referencia de acabado.
- preparar(): copia los SVG a lienzo/biblioteca/ para que el motor los cargue con biblioteca('nombre').
- puntuar(): cuando llegan las métricas de un video, las piezas que usó suben o bajan de puntos.
"""
from __future__ import annotations

import json
import re
import shutil
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from .config import DATOS_PRINCIPAL, RAIZ

CARPETA = DATOS_PRINCIPAL / "biblioteca_ilustrada"
INDICE = CARPETA / "indice.json"
DESTINO_MOTOR = RAIZ / "lienzo" / "biblioteca"


def _leer() -> dict:
    try:
        return json.loads(INDICE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"piezas": {}}


def _guardar(datos: dict):
    CARPETA.mkdir(parents=True, exist_ok=True)
    INDICE.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


def _palabras(texto: str) -> set[str]:
    t = unicodedata.normalize("NFKD", str(texto).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z]{4,}", t)}


def _riqueza(svg: str) -> int:
    """Medida simple de detalle: elementos dibujados y degradados (más capas = más acabado)."""
    return len(re.findall(r"<(path|circle|ellipse|rect|polygon|line|use)\b", svg)) + \
        3 * len(re.findall(r"<(radialGradient|linearGradient)\b", svg)) + 2 * len(re.findall(r"<filter\b", svg))


def cosechar(laminas: dict, usadas: list, guion: dict, video_id: str = "") -> int:
    """Guarda las láminas del video (ya armadas por el motor: {nombre: svg}). Devuelve cuántas entraron
    o mejoraron. Las piezas tomadas de la biblioteca suman un uso."""
    datos = _leer()
    piezas = datos.setdefault("piezas", {})
    tema = str(guion.get("titulo", ""))
    hechas = 0
    ahora = datetime.now(timezone.utc).date().isoformat()
    for nombre, svg in (laminas or {}).items():
        nombre = re.sub(r"[^a-z0-9-]", "-", str(nombre).lower()).strip("-")[:60]
        if not nombre or not isinstance(svg, str) or not svg.lstrip().startswith("<svg"):
            continue
        if len(svg) < 400 or len(svg) > 80000:
            continue
        riqueza = _riqueza(svg)
        viejo = piezas.get(nombre)
        if viejo and riqueza <= int(viejo.get("riqueza", 0)):
            continue
        archivo = CARPETA / f"{nombre}.svg"
        CARPETA.mkdir(parents=True, exist_ok=True)
        if viejo and archivo.exists():
            shutil.copy(archivo, CARPETA / f"{nombre}.v{int(viejo.get('version', 1))}.svg.viejo")
        archivo.write_text(svg, encoding="utf-8")
        vb = re.search(r'viewBox="[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)"', svg)
        piezas[nombre] = {
            "tema": tema[:120], "video": video_id, "fecha": ahora, "riqueza": riqueza,
            "version": int((viejo or {}).get("version", 0)) + 1, "usos": int((viejo or {}).get("usos", 0)),
            "puntos": float((viejo or {}).get("puntos", 0)), "tam": f"{vb.group(1)}x{vb.group(2)}" if vb else "",
            "palabras": sorted(_palabras(nombre.replace("-", " ") + " " + tema))[:30],
            "videos": ((viejo or {}).get("videos") or [])[-19:] + [video_id],
        }
        hechas += 1
    for nombre in set(usadas or []):
        if nombre in piezas:
            piezas[nombre]["usos"] = int(piezas[nombre].get("usos", 0)) + 1
            piezas[nombre]["videos"] = (piezas[nombre].get("videos") or [])[-19:] + [video_id]
    if hechas or usadas:
        _guardar(datos)
    return hechas


def _relevantes(guion: dict, maximo: int = 24) -> list[tuple[str, dict, float]]:
    piezas = _leer().get("piezas", {})
    texto = " ".join([str(guion.get("titulo", ""))] + [str(e.get("voz", "")) + " " + str(e.get("visual", ""))
                                                       for e in guion.get("escenas", [])])
    clave = _palabras(texto)
    lista = []
    for nombre, d in piezas.items():
        if not (CARPETA / f"{nombre}.svg").exists():
            continue
        comun = len(clave & set(d.get("palabras", [])))
        generica = any(x in nombre for x in ("fondo", "frente", "nube", "particula", "cielo", "suelo"))
        valor = comun * 3 + (1 if generica else 0) + float(d.get("puntos", 0)) + min(3, d.get("riqueza", 0) / 80)
        if comun or generica:
            lista.append((nombre, d, valor))
    lista.sort(key=lambda x: -x[2])
    return lista[:maximo]


def bloque(guion: dict) -> str:
    lista = _relevantes(guion)
    if not lista:
        return ("## BIBLIOTECA del estudio\n(vacía todavía: todo lo dibujas tú; tus láminas buenas se guardarán "
                "con su nombre para los próximos videos)\n")
    lineas = [f"- {n} ({d.get('tam') or 'pantalla completa'}; de «{d.get('tema', '')[:60]}»; v{d.get('version', 1)}, "
              f"usada {d.get('usos', 0)} veces)" for n, d, _ in lista]
    mejor = lista[0][0]
    try:
        referencia = (CARPETA / f"{mejor}.svg").read_text(encoding="utf-8")[:7000]
    except OSError:
        referencia = ""
    return ("## BIBLIOTECA del estudio (láminas ya pintadas que encajan con este tema)\n"
            "Para usar una tal cual: const x = await biblioteca('nombre'); (cuesta casi nada y mantiene el estilo).\n"
            "Si la necesitas mejor o distinta, vuelve a pintarla con MÁS detalle con lamina('mismo-nombre', `...`):\n"
            "la versión más rica reemplaza a la vieja. No repitas la misma pieza en dos videos seguidos si el tema no la pide.\n"
            + "\n".join(lineas)
            + (f"\n\nReferencia de acabado (la lámina «{mejor}» de la biblioteca; iguala o supera este nivel):\n"
               f"```svg\n{referencia}\n```\n" if referencia else "\n"))


def preparar():
    """Copia la biblioteca a lienzo/biblioteca/ (la carpeta que sirve el motor)."""
    if not CARPETA.exists():
        return
    DESTINO_MOTOR.mkdir(parents=True, exist_ok=True)
    for svg in CARPETA.glob("*.svg"):
        destino = DESTINO_MOTOR / svg.name
        if not destino.exists() or destino.stat().st_mtime < svg.stat().st_mtime:
            shutil.copy(svg, destino)


def puntuar(video_id: str, rendimiento: float):
    """rendimiento > 1 = el video retuvo más que lo normal de la página; < 1, menos. Las láminas que salieron
    en ese video suben o bajan de puntos (las que retienen se ofrecen primero)."""
    datos = _leer()
    for d in datos.get("piezas", {}).values():
        if video_id and video_id in (d.get("videos") or []):
            d["puntos"] = round(0.7 * float(d.get("puntos", 0)) + 0.3 * (rendimiento - 1) * 5, 2)
    _guardar(datos)
