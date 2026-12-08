"""Revisión visual del video ANTES de publicarlo, gastando lo mínimo de Claude.

1. Gratis (sin Claude): mide cada toma en los cuadros ya grabados — casi negra, plana, quieta,
   demasiado larga, ráfagas de tomas cortísimas — y el video entero (medidas_video.py).
2. Una lámina: el cuadro del medio de cada toma, numerado, en UNA sola imagen.
3. Claude mira esa lámina UNA vez y responde en pocas líneas qué tomas no se entienden
   (objeto principal irreconocible, siluetas, algo que tapa, rótulo cortado, no muestra lo que dice
   la voz). Es una llamada corta: una imagen y una lista.
4. Solo si hay tomas malas: Claude devuelve PARCHES (buscar → reemplazar) para esas tomas, no el
   archivo entero. Se aplican, se prueba que dibuje y se vuelve a grabar. Una sola ronda.
Si algo falla, se publica la versión que ya estaba (nunca se pierde el video por esto).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import medidas_video

# Límites medidos en los Reels de referencia y en videos del bot (diciembre de 2026)
CASI_NEGRA_OSCURO = 75.0   # % de la zona importante casi negra
CASI_NEGRA_BRILLO = 32.0
PLANA_CONTRASTE = 14.0
QUIETA_MOVIMIENTO = 0.6    # diferencia media entre el principio y el final de la toma
TOMA_LARGA = 3.0           # segundos (las tomas van de 1,4 a 2 s)
TOMA_CORTA = 0.7
REPETIDA = 0.62            # diferencia de huellas por debajo de la cual dos tomas se ven casi iguales


def ajustes(cfg: dict) -> dict:
    a = (cfg.get("produccion") or {}).get("calidad_visual") or {}
    return {"activo": bool(a.get("activo", True)), "mirar": bool(a.get("revisar_con_claude", True)),
            "corregir": bool(a.get("corregir", True)), "max_tomas": int(a.get("max_tomas", 4)),
            "rehacer_si": float(a.get("rehacer_si_malas", 0.5))}


def chequeos_gratis(medidas: list[dict]) -> dict[int, list[str]]:
    """{toma: [problemas]} medidos sin Claude."""
    malas: dict[int, list[str]] = {}
    for i, m in enumerate(medidas):
        p = []
        if m["oscuro"] >= CASI_NEGRA_OSCURO or m["brillo"] <= CASI_NEGRA_BRILLO:
            p.append(f"casi negra ({m['oscuro']:.0f} % de la imagen sin luz): sube la luz principal de frente al "
                     "objeto y evita el contraluz")
        elif m["contraste"] <= PLANA_CONTRASTE:
            p.append("imagen plana y lavada: separa el objeto del fondo con luz y color")
        if m.get("seg_pared", 0) >= 0.5:
            p.append(f"TAPADA {m['seg_pared']:.1f} s: una superficie lisa (pared, columna, tabla) llena la pantalla; "
                     "la cámara quedó dentro o pegada a un objeto. Aléjala a más de 0,5 m, que mire al sujeto y "
                     "pasa sujeto: en pintar3d")
        if m.get("seg_negro", 0) >= 0.5:
            p.append(f"pantalla negra {m['seg_negro']:.1f} s: la toma se queda sin imagen; que siempre haya algo "
                     "iluminado en cuadro")
        if m["duracion"] >= 2.0 and m["movimiento"] <= QUIETA_MOVIMIENTO:
            p.append(f"quieta {m['duracion']:.1f} s: que la cámara avance o algo se mueva durante la toma")
        if m["duracion"] >= TOMA_LARGA:
            p.append(f"dura {m['duracion']:.1f} s: pasa algo nuevo a mitad de la toma (pieza que aparece, cambio de luz)")
        if p:
            malas[m["toma"]] = p
    # tomas repetidas: se ven casi iguales a otra anterior (el mismo globo diez veces aburre)
    import numpy as np
    for i, m in enumerate(medidas):
        if m.get("huella") is None:
            continue
        for o in medidas[:i]:
            if o.get("huella") is not None and float(np.abs(m["huella"] - o["huella"]).mean()) < REPETIDA:
                malas.setdefault(m["toma"], []).append(
                    f"se ve casi igual a la toma {o['toma'] + 1}: muestra algo nuevo (otro ángulo, otro objeto, "
                    "otra parte de la historia) o únela con esa")
                break
    # ráfagas: 3 tomas seguidas de menos de 0,7 s marean y no se entienden
    for i in range(len(medidas) - 2):
        if all(medidas[i + k]["duracion"] < TOMA_CORTA for k in range(3)):
            malas.setdefault(medidas[i]["toma"], []).append(
                "ráfaga de tomas cortísimas: une estas tomas en una con un movimiento de cámara")
    return malas


def lamina(cuadros: Path, medidas: list[dict], destino: Path, fps: int = 30, maximo: int = 24) -> Path | None:
    """El cuadro del medio de cada toma, con su número, en una sola imagen (6 columnas)."""
    from PIL import Image, ImageDraw
    elegidas = medidas[:maximo]
    if not elegidas:
        return None
    ancho, alto, cols = 180, 320, 6
    filas = (len(elegidas) + cols - 1) // cols
    hoja = Image.new("RGB", (ancho * cols, alto * filas), "white")
    dib = ImageDraw.Draw(hoja)
    for k, m in enumerate(elegidas):
        ruta = cuadros / f"f{int(m['medio'] * fps):05d}.jpg"
        if not ruta.exists():
            continue
        x, y = (k % cols) * ancho, (k // cols) * alto
        hoja.paste(Image.open(ruta).convert("RGB").resize((ancho, alto)), (x, y))
        dib.rectangle([x, y, x + 34, y + 22], fill="black")
        dib.text((x + 5, y + 5), str(m["toma"] + 1), fill="yellow")
    hoja.save(destino, "JPEG", quality=82)
    return destino


def _voz_de_toma(datos: dict, m: dict) -> str:
    palabras = [p["w"] for p in datos.get("palabras", []) if m["inicio"] - 0.05 <= p["t"] < m["inicio"] + m["duracion"]]
    return " ".join(palabras)[:140]


APRENDIDO_GRAFICOS: list[dict] = []  # reglas de gráficos que salen de comparar con tus virales


def _referencia() -> Path | None:
    """La lámina del viral elegido por el dueño más reciente de esta página (para comparar el nivel gráfico)."""
    try:
        from . import config
        from .virales import lista
        for d in reversed(lista()):
            ruta = d.get("lamina")
            if ruta:
                p = Path(ruta) if Path(ruta).is_absolute() else config.RAIZ / ruta
                if p.exists():
                    return p
    except Exception:  # noqa: BLE001
        pass
    return None


def mirar(claude, guion: dict, datos: dict, medidas: list[dict], hoja: Path, gratis: dict,
          ilustrado: bool = False) -> dict[int, list[str]]:
    """Una llamada corta: Claude mira la lámina y dice qué tomas no se entienden. Si hay un viral tuyo
    estudiado, lo ve al lado y dice qué tomas quedan por debajo de su nivel gráfico y cómo acercarlas."""
    from .claude import imagen
    ref = _referencia()
    lineas = []
    for m in medidas[:24]:
        extra = ("  [medido: " + "; ".join(gratis[m["toma"]]) + "]") if m["toma"] in gratis else ""
        lineas.append(f"{m['toma'] + 1}. ({m['duracion']:.1f} s) voz: «{_voz_de_toma(datos, m)}»{extra}")
    contenido = [
        {"type": "text", "text": (
            f"Video: «{guion.get('titulo', '')}». Te muestro el cuadro del medio de cada toma, numerado.\n"
            + "\n".join(lineas) + "\n\n"
            "Para cada toma pregúntate como un espectador que la ve 2 segundos en el celular:\n"
            "- ¿Se reconoce al instante qué es el objeto principal? (no cajas, tubos o manchas sin forma)\n"
            "- ¿Se ve, o es una silueta negra a contraluz?\n"
            "- ¿Algo tapa media pantalla (un pilar, un objeto pegado a la cámara)?\n"
            "- ¿Muestra lo que dice la voz en ese momento?\n"
            "- ¿Los rótulos se leen enteros y dentro de la pantalla?\n"
            "Solo apunta tomas que de verdad confunden; un plano nocturno bien iluminado no es error.")},
        imagen(hoja),
    ]
    if ref:
        contenido += [
            {"type": "text", "text": (
                "Y este es un Reel viral que el dueño eligió como referencia (cuadros con su segundo). Compara el "
                "NIVEL GRÁFICO: luz, materiales, detalle de los objetos, composición, cámara, rótulos. Apunta también "
                "como malas las tomas que quedan claramente por debajo, con el arreglo para acercarlas a ese nivel "
                "con el motor (ambiente() para luz realista, modelos de la biblioteca, lente, niebla, brillo). En "
                "\"graficos\" deja de 1 a 3 reglas generales de gráficos que sirvan para TODOS los videos.")},
            imagen(ref),
        ]
    if ilustrado:
        contenido.append({"type": "text", "text": (
            "Son ilustraciones pintadas en SVG. Además, como director de arte exigente: ¿qué le falta al ACABADO "
            "para parecer una ilustración de libro de divulgación de primer nivel? (detalle del protagonista, "
            "textura del material, luz de borde, sombra de contacto, profundidad, color de acento). En \"detalle\" "
            "deja de 1 a 3 reglas concretas y reutilizables para pintar mejor TODOS los próximos videos "
            "(por ejemplo: «los ojos llevan iris con fibras radiales y dos reflejos»), no comentarios sueltos.")})
    contenido.append({"type": "text", "text": ('JSON: {"malas": [{"toma": 3, "problema": "corto y concreto", '
                                               '"arreglo": "qué cambiar en esa toma (cámara, luz, objeto, rótulo)"}]'
                                               + (', "graficos": ["regla general de gráficos"]' if ref else "")
                                               + (', "detalle": ["regla de acabado"]' if ilustrado else "") + '}')})
    try:
        r = claude.json("Eres el director de fotografía de un estudio de Reels animados. Exigente y breve.",
                        contenido, max_tokens=1500)
    except Exception as e:  # noqa: BLE001
        print("Calidad visual: no se pudo mirar la lámina:", str(e)[:200])
        return {}
    APRENDIDO_GRAFICOS[:] = [{"area": "escenas", "grave": False, "problema": "nivel gráfico por debajo del viral de referencia",
                              "regla": str(g)[:220]} for g in (r.get("graficos") or [])[:3] if str(g).strip()]
    APRENDIDO_GRAFICOS.extend({"area": "escenas", "grave": False, "problema": "acabado de las ilustraciones",
                               "regla": str(g)[:220]} for g in (r.get("detalle") or [])[:3] if str(g).strip())
    malas: dict[int, list[str]] = {}
    for x in r.get("malas") or []:
        try:
            k = int(x.get("toma")) - 1
        except (TypeError, ValueError):
            continue
        if any(m["toma"] == k for m in medidas):
            malas.setdefault(k, []).append(f"{x.get('problema', '')} → {x.get('arreglo', '')}".strip(" →"))
    return malas


def _aplicar(codigo: str, cambios: list) -> tuple[str, int]:
    hechos = 0
    for c in cambios or []:
        buscar, poner = c.get("buscar"), c.get("reemplazar")
        if not isinstance(buscar, str) or not isinstance(poner, str) or not buscar.strip():
            continue
        if codigo.count(buscar) != 1:
            continue
        codigo = codigo.replace(buscar, poner, 1)
        hechos += 1
    return codigo, hechos


def corregir(claude, codigo: str, malas: dict[int, list[str]], medidas: list[dict], hoja: Path | None) -> str | None:
    """Claude devuelve parches solo para las tomas malas (mucho más barato que reescribir el video)."""
    from .claude import imagen
    inicio = {m["toma"]: m["inicio"] for m in medidas}
    pedido = "\n".join(f"- Toma {k + 1} (empieza en el segundo {inicio.get(k, 0):.1f}): " + " | ".join(v)
                       for k, v in sorted(malas.items()))
    contenido = [{"type": "text", "text": (
        "Este es el archivo del video (motor del estudio). La toma N es el elemento N del arreglo "
        "`tomas` (la primera es la 1).\n```js\n" + codigo + "\n```\n\n"
        "Arregla SOLO estas tomas, sin tocar las demás ni las anclas `desde`:\n" + pedido + "\n\n"
        "Reglas: el objeto principal se reconoce de un vistazo y ocupa buena parte del cuadro; luz "
        "principal de frente (nada de siluetas); nada pegado a la cámara tapando; rótulos grandes y "
        "dentro de la pantalla; la cámara se mueve un poco durante la toma.\n"
        "Devuelve cambios pequeños de buscar y reemplazar: `buscar` es un trozo EXACTO del archivo que "
        "aparece una sola vez (unas líneas), y `reemplazar` su versión nueva.")}]
    if hoja:
        contenido.append(imagen(hoja))
    contenido.append({"type": "text", "text": 'JSON: {"cambios": [{"buscar": "...", "reemplazar": "..."}]}'})
    try:
        r = claude.json("Eres el animador del estudio. Corriges tomas con cambios mínimos y precisos.",
                        contenido, modelo=claude.modelo_escenas, max_tokens=8000)
    except Exception as e:  # noqa: BLE001  (incluido el límite de Claude: se publica lo que ya hay)
        print("Calidad visual: no se pudo corregir:", str(e)[:200])
        return None
    nuevo, hechos = _aplicar(codigo, r.get("cambios"))
    print(f"Calidad visual: {hechos} cambio(s) aplicados")
    return nuevo if hechos else None


def revisar(claude, cfg: dict, guion: dict, datos: dict, codigo: str, cuadros: Path, tomas: list,
            trabajo: Path) -> dict:
    """Devuelve {"codigo": nuevo o None, "malas": {...}, "medidas": [...], "resumen": "..."}."""
    a = ajustes(cfg)
    salida = {"codigo": None, "malas": {}, "medidas": [], "resumen": "", "rehacer": ""}
    if not a["activo"] or not tomas:
        return salida
    medidas = medidas_video.por_tomas(cuadros, tomas, float(datos["duracion"]))
    salida["medidas"] = medidas
    por_toma = {m["toma"]: m for m in medidas}
    gratis = chequeos_gratis(medidas)
    malas = dict(gratis)
    hoja = None
    if a["mirar"] and claude is not None:
        hoja = lamina(cuadros, medidas, trabajo / "lamina_tomas.jpg")
        if hoja:
            from .lienzo import modo_ilustrado
            vistas = mirar(claude, guion, datos, medidas, hoja, gratis, ilustrado=modo_ilustrado(cfg))
            # Claude decide cuáles confunden de verdad (una noche bien iluminada no es error); de las
            # medidas solo se quedan sin su visto bueno las extremas (casi todo negro o ráfagas)
            graves = {k: v for k, v in gratis.items()
                      if any(("ráfaga" in x or x.startswith("TAPADA") or x.startswith("pantalla negra")) for x in v)
                      or por_toma[k]["oscuro"] >= 88}
            malas = dict(graves)
            for k, v in vistas.items():
                malas.setdefault(k, []).extend(gratis.get(k, []) if k not in graves else [])
                malas[k].extend(v)
    salida["malas"] = malas
    salida["resumen"] = (f"{len(malas)} de {len(medidas)} tomas con problemas" if malas
                         else f"las {len(medidas)} tomas se ven bien")
    print("Calidad visual:", salida["resumen"], json.dumps({k + 1: v for k, v in malas.items()}, ensure_ascii=False)[:600])
    if malas and a["corregir"] and claude is not None and len(malas) > a["rehacer_si"] * len(medidas):
        # Demasiadas tomas malas: parchear no basta, se rehace el video completo (una vez)
        salida["rehacer"] = ("Esta versión ya se grabó y la revisé: " + salida["resumen"] + ". Problemas:\n"
                             + "\n".join(f"- Toma {k + 1}: " + " | ".join(v) for k, v in sorted(malas.items()))[:3500]
                             + "\nRehaz el video COMPLETO con menos tomas y mejor armadas: cada una muestra algo "
                               "nuevo y reconocible, con luz de frente y la cámara moviéndose.")
        return salida
    if malas and a["corregir"] and claude is not None:
        peores = dict(sorted(malas.items(), key=lambda kv: -len(kv[1]))[: a["max_tomas"]])
        salida["codigo"] = corregir(claude, codigo, peores, medidas, hoja)
    return salida


def reglas_de(malas: dict[int, list[str]]) -> list[dict]:
    """Problemas repetibles para la memoria de reglas del autocontrol (se aplican a los próximos videos)."""
    reglas = list(APRENDIDO_GRAFICOS)
    texto = " ".join(" ".join(v) for v in malas.values()).lower()
    if re.search(r"negra|silueta|contraluz|oscur", texto):
        reglas.append({"area": "escenas", "grave": False, "problema": "tomas oscuras o a contraluz",
                       "regla": "Luz principal siempre de frente al objeto principal: nunca siluetas a contraluz."})
    if re.search(r"tapa|pegado|pilar", texto):
        reglas.append({"area": "escenas", "grave": False, "problema": "objetos que tapan el cuadro",
                       "regla": "Nada pegado a la cámara tapando el cuadro: entre cámara y héroe, aire."})
    if re.search(r"reconoce|no se entiende|irreconocible|sin forma|caja|tubo", texto):
        reglas.append({"area": "escenas", "grave": False, "problema": "objeto principal irreconocible",
                       "regla": "El objeto principal se reconoce de un vistazo: modelo de la biblioteca o "
                                "dibujo 2D claro, nunca armado con cajas y tubos."})
    if re.search(r"r[óo]tulo|cortad|texto", texto):
        reglas.append({"area": "edicion", "grave": False, "problema": "rótulos cortados o ilegibles",
                       "regla": "Rótulos grandes, dentro de la pantalla y uno a la vez."})
    return reglas
