"""Motor de lienzo: el video completo se dibuja en un canvas 2D, toma por toma.

Así se hicieron los videos de muestra que más gustaron. Claude escribe UN archivo JavaScript por
video (con el ejemplo de su página como guía), el bot lo prueba en Chrome sin pantalla, graba los
cuadros a 30 fps y los une con la voz de Gemini, los sonidos de cada corte y la música.

Ventajas frente al 3D: un solo pedido a Claude por video (gasta mucho menos), no hay errores de
compilación de escenas, y los personajes, insertos y cortes salen siempre con la misma calidad.
"""
from __future__ import annotations

import base64
import functools
import http.server
import json
import re
import shutil
import subprocess
import threading
from pathlib import Path

from .claude import Claude, extraer_codigo
from .config import PUBLICO, RAIZ, prompt
from .equipo import profesional

CARPETA = RAIZ / "lienzo"
FPS = 30


# ---------- datos para el motor ----------
def datos_voz(tiempos: dict) -> dict:
    """Palabras de la voz real con su segundo exacto (el motor corta y subtitula con esto)."""
    palabras = []
    for k, e in enumerate(tiempos["escenas"]):
        for p in e["palabras"]:
            palabras.append({"w": p["w"], "t": round(e["inicio"] + float(p["t"]), 3),
                             "d": round(float(p.get("d", 0.3)), 3), "frase": k})
    return {"palabras": palabras, "duracion": float(tiempos["total"])}


def _plan_tomas(plan: dict, guion: dict) -> str:
    """El plan de tomas (del montaje del bot) en texto, para que Claude lo siga."""
    lineas = []
    for i, (e, g) in enumerate(zip(plan["escenas"], guion["escenas"])):
        lineas.append(f"\nESCENA {i + 1} — voz: «{g['voz']}»\n  qué se ve: {g.get('visual', '')}")
        palabras = e.get("palabras") or []
        for k, t in enumerate(e.get("tomas") or [{"inicio": 0, "tipo": "personaje", "encuadre": "medio", "luz": "normal"}]):
            # la palabra donde corta (la primera cuyo tiempo llega al corte)
            desde = next((p["w"] for p in palabras if float(p["t"]) >= t["inicio"] - 0.1), palabras[0]["w"] if palabras else "")
            extra = []
            if t.get("ve"):
                extra.append(f"se ve: {t['ve']}")
            if t.get("inserto"):
                extra.append(f"inserto: {json.dumps(t['inserto'], ensure_ascii=False)}")
            if t.get("ficha"):
                extra.append(f"ficha: {t['ficha'].get('titulo', '')} / {t['ficha'].get('sub', '')}")
            if t.get("sello"):
                extra.append(f"sello: {t['sello']}")
            if t.get("3d"):
                extra.insert(0, "EN 3D")
            lineas.append(f"  - toma desde «{desde}» ({e['inicio'] + t['inicio']:.1f} s): {t['tipo']}, encuadre "
                          f"{t.get('encuadre', 'medio')}, luz {t.get('luz', 'normal')}" + ("; " + "; ".join(extra) if extra else ""))
    return "\n".join(lineas)


def _ritmo_viral(cfg: dict) -> str:
    try:
        from .ritmo_viral import bloque
        return bloque(cfg)
    except Exception:  # noqa: BLE001
        return ""


def _aprendido() -> str:
    """Lo que el bot aprendió solo, sin gastar Claude: su fórmula con tus datos y los errores que se repiten."""
    texto = ""
    try:
        from .virales import bloque_estilo
        texto += bloque_estilo()
    except Exception as e:  # noqa: BLE001
        print("Sin estilo de virales elegidos:", e)
    try:
        from .formula_propia import bloque as formula
        texto += formula()
    except Exception as e:  # noqa: BLE001
        print("Sin fórmula propia:", e)
    try:
        from .autocontrol import texto_reglas
        texto += texto_reglas("escenas", 8)
    except Exception as e:  # noqa: BLE001
        print("Sin reglas aprendidas:", e)
    return texto


def pedido(cfg: dict, guion: dict, plan: dict, estilo: dict) -> str:
    colores = estilo.get("colores") or {}
    reparto = json.dumps(guion.get("personajes") or [], ensure_ascii=False)
    fondos = json.dumps(guion.get("fondos") or [], ensure_ascii=False)
    frases = json.dumps([e["voz"] for e in guion["escenas"]], ensure_ascii=False)
    return (f"VIDEO: «{guion['titulo']}» ({plan.get('duracion', 0) or ''})\n"
            f"Paleta de la página: {json.dumps(colores, ensure_ascii=False)}\n"
            f"Color de contorno: {cfg['estilo'].get('color_contorno', '#1B1B1F')}\n"
            f"Estilo de la página: {cfg['estilo'].get('descripcion_3d', '').strip()[:700]}\n"
            f"Dirección de arte: {json.dumps(guion.get('direccion_arte') or {}, ensure_ascii=False)}\n"
            f"REPARTO (personajes fijos): {reparto}\n"
            f"FONDOS (lugares de este video): {fondos}\n"
            f"Objeto que se repite: {guion.get('objeto_recurrente', '')}\n"
            f"frases (pásalas tal cual a armar): {frases}\n"
            f"Idioma de TODO texto en pantalla (títulos, rótulos, fichas, insertos, carteles): {cfg['canal']['idioma']}\n"
            + (f"{_ritmo_viral(cfg)}\n" if _ritmo_viral(cfg) else "")
            + _aprendido()
            + f"\nPLAN DE TOMAS (una toma por línea, en este orden):{_plan_tomas(plan, guion)}\n")


def _ejemplo(cfg: dict) -> str:
    pagina = (cfg.get("canal") or {}).get("id", "explicativos")
    ruta = CARPETA / "ejemplos" / f"{pagina}.js"
    if not ruta.exists():
        ruta = CARPETA / "ejemplos" / "explicativos.js"
    return ruta.read_text(encoding="utf-8")


def extras_disponibles() -> dict:
    """Qué librerías extra instaló el workflow en lienzo/npm."""
    base = CARPETA / "npm" / "node_modules"
    return {"gsap": (base / "gsap" / "dist" / "gsap.min.js").exists(),
            "morph": (base / "gsap" / "dist" / "MorphSVGPlugin.min.js").exists(),
            "fisica": (base / "@dimforge" / "rapier2d-deterministic-compat").exists(),
            "iconos": any((base / "@iconify-json").glob("*/icons.json")),
            "mapas": (base / "world-atlas" / "countries-110m.json").exists()
            and (base / "d3-geo" / "dist" / "d3-geo.min.js").exists(),
            "filtros": (base / "pixi-filters" / "dist" / "pixi-filters.js").exists()
            and (base / "pixi.js" / "dist" / "pixi.min.js").exists(),
            "trazos": (base / "perfect-freehand" / "package.json").exists(),
            "flechas": (base / "perfect-arrows" / "package.json").exists(),
            "ruido": (base / "simplex-noise" / "package.json").exists()}


def bloque_extras(cfg: dict) -> str:
    """Instrucciones de los extras para Claude, solo de lo que de verdad está instalado."""
    if not ((cfg.get("produccion") or {}).get("extras_lienzo") or {}).get("activo", True):
        return ""
    hay = extras_disponibles()
    if not any(hay.values()):
        print("Extras del lienzo: no instalados, sigo sin ellos")
        return ""
    print("Extras del lienzo:", ", ".join(k for k, v in hay.items() if v))
    partes = ["\n## Extras (desde './extras.js'): movimiento de estudio, física, íconos, mapas y efectos\n"
              "Úsalos donde mejoren de verdad la toma; el motor de arriba sigue siendo la base. "
              "Todas las funciones se crean UNA vez arriba del archivo (fuera de la función que dibuja) "
              "y dentro solo se consultan con t."]
    if hay["gsap"]:
        partes.append("- linea(inicial, (tl, o) => {...}, desde): línea de tiempo de GSAP con sus curvas "
                      "('power3.out', 'back.out(2)', 'elastic.out(1, 0.4)', 'bounce.out', 'expo.inOut'); "
                      "devuelve t => objeto con los valores en ese segundo. Ideal para entradas con rebote, "
                      "secuencias encadenadas y movimientos con peso.\n"
                      "- ease('nombre'): p => valor, para usar una curva de GSAP con tramo().")
    if hay["morph"]:
        partes.append("- morfo(caminoSvgA, caminoSvgB): p => Path2D. Transforma una forma en otra con suavidad "
                      "(gota que se vuelve círculo, nube que se vuelve idea, objeto que se deforma). Dibuja el "
                      "Path2D con g.fill(p) y g.stroke(p) dentro de save/translate/restore.\n"
                      "- curva(nombre, caminoSvg): curva de movimiento propia (CustomEase).")
    if hay["fisica"]:
        partes.append("- simular({suelo, paredes, cuerpos: [{id, forma: 'caja'|'bola', x, y, w, h, r, ang, rebote, "
                      "friccion, densidad, vx, vy, giro, fijo, desde}], desde, duracion}): física real 2D (Rapier "
                      "determinista) en coordenadas del mundo 1080 × 1920; devuelve .pos(id, t) => {x, y, ang}. "
                      "Para lo que cae, rebota, se apila, rueda por una rampa o choca. Dibuja cada cuerpo en su "
                      "pos con g.translate y g.rotate(ang). Máximo unos 40 cuerpos.")
    if hay["iconos"]:
        partes.append("- icono(nombre, {color, trazo}): ícono vectorial profesional (Iconify, más de 29 000, todos de "
                      "licencia libre). Nombres como en sus colecciones: 'ph:rocket-launch-fill', 'ph:brain-duotone', "
                      "'tabler:coin', 'mdi:sword', 'healthicons:heart-organ', 'icon-park-outline:castle', "
                      "'flat-color-icons:idea' (este último ya trae sus colores). Sin prefijo busca en todas por "
                      "palabra en inglés ('anchor', 'crown'). Devuelve un objeto con .dibujar(g, x, y, tamaño, "
                      "{giro, opacidad, escalaY}). Úsalo como PIEZA dentro de una ilustración elaborada (el objeto "
                      "que sostiene un personaje, los elementos de un esquema, accesorios del decorado), nunca "
                      "como sustituto de la escena: el estilo sigue siendo ilustración rica, no una diapositiva "
                      "de íconos. Nada de emojis.")
    if hay["mapas"]:
        partes.append("- mapa (impórtalo con otro nombre, porque el motor ya tiene su propio mapa inventado: "
                      "import {mapa as mapaReal} from './extras.js') — mapaReal({caja: [x, y, ancho, alto], proyeccion: 'naturalEarth'|'mercator'|'globo'|'plano', "
                      "enfoque: ['Spain', 'Mexico'], detalle: 'medio'|'alto'}): mapa REAL del mundo (Natural "
                      "Earth; países con su nombre en inglés: 'Dominican Rep.', 'United States of America', "
                      "'United Kingdom'...). Dentro: m.dibujar(g, {mar, tierra, borde, grosor, costa, reticula, "
                      "resaltar: {Spain: '#e0533d'}, zoom, centro: [lon, lat], rotar: [lon, lat] (solo globo)}); "
                      "m.punto([lon, lat]) → [x, y] (null si queda detrás del globo); m.ruta(g, [[lon, lat], ...], "
                      "p, {color, grosor, guiones}) dibuja un viaje hasta la fracción p y devuelve la punta, para "
                      "poner ahí un barco o un ejército; m.pais('Spain') → {centro, caja}. Llama a m.dibujar antes "
                      "que a punto, ruta o pais en cada cuadro. Úsalo SIEMPRE que la historia ocurra en lugares "
                      "reales: imperios, viajes, guerras, dónde pasa algo. Un mapa inventado a mano queda falso.")
    if hay["filtros"]:
        partes.append("- efecto(g, [filtros], dibujar?): efectos de luz y cámara (pixi-filters). Sin 'dibujar' se "
                      "aplica al cuadro ya dibujado (ponlo al final); con 'dibujar' = (c) => {...} solo a lo que "
                      "dibujes en c (mismas coordenadas). Filtros: {tipo: 'brillo', color, fuerza, distancia} "
                      "(aura de un objeto: la idea, el tesoro, lo importante); 'bloom' {umbral, fuerza}; 'rayos' "
                      "{angulo, intensidad, tiempo: t} (luz divina, revelación); 'movimiento' {velocidad: [x, y]} "
                      "(algo pasa rapidísimo); 'zoom' {fuerza, centro} (golpe de cámara); 'onda' {centro, tiempo: "
                      "segundos desde el impacto, amplitud} (explosión, impacto, descubrimiento); 'sombra' "
                      "{desplazar, desenfoque, opacidad}; 'contorno' {grosor, color}; 'grano' {fuerza, semilla: t}; "
                      "'desenfoque' {fuerza} (fondo fuera de foco); 'color' {saturacion, contraste, luz}; 'rgb' "
                      "{separar}; 'glitch' {fuerza, semilla}; 'ojo_de_pez' {centro, radio, fuerza}. Centros en "
                      "coordenadas del motor. Son para MOMENTOS (el gancho, un impacto, la revelación), no para "
                      "todo el video: cada efecto cuesta tiempo de render, así que úsalos en tramos cortos (máximo "
                      "una cuarta parte del video) y con uno o dos filtros a la vez.")
    if hay["trazos"]:
        partes.append("- trazo(g, [[x, y], ...], {grosor, color, p, afinar, vivo, t}): trazo de PINCEL con grosor "
                      "variable (perfect-freehand), como la línea de un ilustrador. Úsalo para los contornos de lo "
                      "importante, subrayados, círculos que rodean algo, rayas de movimiento, firmas y letras a "
                      "mano; con p (0→1) se va dibujando en pantalla. vivo: 1 a 2 px de temblor de dibujo animado.")
    if hay["flechas"]:
        partes.append("- flecha(g, [x1, y1], [x2, y2], {curva: 0.25, color, grosor, p}): flecha curva y elegante "
                      "(perfect-arrows) con trazo de pincel; p la va dibujando. Para señalar, unir causa y efecto, "
                      "mostrar recorridos y esquemas. Mucho mejor que una línea recta con un triángulo.")
    if hay["ruido"]:
        partes.append("- vivo(semilla) → (t, amplitud, {cuadros}) => {dx, dy, ang}: temblor orgánico (simplex "
                      "noise) para que nada esté muerto: un personaje que respira, un objeto inquieto, la cámara "
                      "en mano en momentos de tensión. Con {cuadros: 10} tiembla a saltos, como las líneas vivas "
                      "del dibujo animado. ruido(x, y) da el valor suelto entre -1 y 1.")
    return "\n".join(partes) + "\n"


def cine_disponible() -> bool:
    """El modo cine 3D necesita three.js y postprocessing (npm) y la biblioteca de modelos."""
    base = CARPETA / "npm" / "node_modules"
    return (base / "three" / "build" / "three.module.js").exists() and \
        (base / "postprocessing" / "build" / "index.js").exists() and (CARPETA / "modelos" / "catalogo.json").exists()


ULTIMAS_LAMINAS: dict = {}   # láminas SVG del último video probado (para la biblioteca ilustrada)
ULTIMAS_USADAS: list = []


def modo_ilustrado(cfg: dict) -> bool:
    """Estilo ilustrado: cada toma es una ilustración SVG pintada por capas que el motor anima."""
    return str((cfg.get("produccion") or {}).get("estilo_visual", "")).lower() == "ilustrado"


def _system_ilustrado(cfg: dict, guion: dict | None = None) -> str:
    from .biblioteca_ilustrada import bloque
    texto = prompt("ilustrado.md").replace("{biblioteca}", bloque(guion or {})) \
        .replace("{ejemplo}", (CARPETA / "ejemplos" / "ilustrado.js").read_text(encoding="utf-8"))
    guia = ((cfg.get("produccion") or {}).get("ilustrado") or {}).get("guia")
    if guia:
        texto += "\n## Estilo de ESTA página\n" + str(guia).strip() + "\n"
    return profesional("director_arte") + texto


def modo_cine(cfg: dict) -> bool:
    pedido_cine = bool(((cfg.get("produccion") or {}).get("cine3d") or {}).get("activo"))
    if pedido_cine and not cine_disponible():
        print("Modo cine 3D pedido pero three.js o la biblioteca de modelos no están; hago el video en 2D")
    return pedido_cine and cine_disponible()


def _system_cine(cfg: dict, guion: dict | None = None) -> str:
    from .modelos3d import resumen_para_claude
    c = (cfg.get("produccion") or {}).get("cine3d") or {}
    tema = ""
    if guion:
        tema = " ".join([str(guion.get("titulo", "")), str(guion.get("objeto_recurrente", "")),
                         json.dumps(guion.get("fondos") or [], ensure_ascii=False)]
                        + [str(e.get("voz", "")) + " " + str(e.get("visual", "")) for e in guion.get("escenas", [])])
    texto = prompt("cine.md").replace("{catalogo}", resumen_para_claude(tema=tema) or "(vacía: construye con THREE)") \
        .replace("{ejemplo}", (CARPETA / "ejemplos" / "cine.js").read_text(encoding="utf-8"))
    if c.get("guia"):
        texto += "\n## Estilo de ESTA página\n" + str(c["guia"]).strip() + "\n"
    return profesional("director_arte") + texto


def escribir(claude: Claude, cfg: dict, guion: dict, plan: dict, estilo: dict, error: str = "",
             previo: str = "", revision: str = "") -> str:
    ilustrado = modo_ilustrado(cfg)
    cine = not ilustrado and modo_cine(cfg)
    system = _system_ilustrado(cfg, guion) if ilustrado else _system_cine(cfg, guion) if cine else \
        profesional("director_arte") + prompt("lienzo.md").replace("{ejemplo}", _ejemplo(cfg))
    extra = "" if (cine or ilustrado) else bloque_extras(cfg)
    if extra:
        system = system.replace("\n## Partes 3D", extra + "\n## Partes 3D", 1) if "\n## Partes 3D" in system \
            else system + extra
    texto = pedido(cfg, guion, plan, estilo)
    if error:
        texto += (f"\n\nEsta versión falló al dibujarse:\n```js\n{previo}\n```\nError:\n{error[-2500:]}\n"
                  "Corrígela y devuelve el archivo completo.")
    elif revision:
        texto += f"\n\nVersión anterior:\n```js\n{previo}\n```\n{revision}\nDevuelve el archivo completo nuevo."
    salida = claude.texto(system, texto, modelo=claude.modelo_escenas, max_tokens=20000)
    codigo = extraer_codigo(salida)
    # siempre importa del motor del estudio
    codigo = re.sub(r"from\s+['\"]\.?/?extras(\.js)?['\"]", "from './extras.js'", codigo)
    codigo = re.sub(r"from\s+['\"]\.?/?cine(\.js)?['\"]", "from './cine.js'", codigo)
    codigo = re.sub(r"from\s+['\"]\.?/?ilustrado(\.js)?['\"]", "from './ilustrado.js'", codigo)
    if cine or ilustrado:  # subtítulos arriba, como los Reels de referencia: nunca tapan al héroe
        codigo = re.sub(r"modo:\s*['\"]viral['\"]", "modo: 'cine'", codigo)
    return re.sub(r"from\s+['\"]\.?/?engine(\.js)?['\"]", "from './engine.js'", codigo)


# ---------- Chrome sin pantalla ----------
class _Servidor:
    def __enter__(self):
        manejador = functools.partial(_Silencioso, directory=str(CARPETA))
        self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), manejador)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.s.server_address[1]}"
        return self

    def __exit__(self, *a):
        self.s.shutdown()


class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def _chrome():
    for nombre in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        ruta = shutil.which(nombre)
        if ruta:
            return ruta
    return None


def _con_pagina(datos: dict, codigo: str, fn):
    from playwright.sync_api import sync_playwright
    try:
        from .biblioteca_ilustrada import preparar
        preparar()
    except Exception as e:  # noqa: BLE001
        print("Biblioteca ilustrada no disponible:", e)
    (CARPETA / "datos.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    (CARPETA / "video.js").write_text(codigo, encoding="utf-8")
    with _Servidor() as srv, sync_playwright() as p:
        ruta = _chrome()
        navegador = p.chromium.launch(executable_path=ruta, args=["--no-sandbox"]) if ruta else \
            p.chromium.launch(args=["--no-sandbox"])
        try:
            pg = navegador.new_page(viewport={"width": 1080, "height": 1920})
            errores = []
            pg.on("pageerror", lambda e: errores.append(str(e)))
            pg.goto(f"{srv.url}/pagina.html?v=video")
            pg.wait_for_function("window.listo === true || window.fallo", timeout=30000)
            fallo = pg.evaluate("window.fallo || ''")
            if fallo:
                raise RuntimeError("El archivo del video no carga: " + fallo[:1500])
            return fn(pg, errores)
        finally:
            navegador.close()


AVISO = "Aviso de extras (usa otro nombre): "


def probar(datos: dict, codigo: str) -> str:
    """Dibuja cuadros repartidos por todo el video. Devuelve el error, o '' si todo funciona."""
    total = datos["duracion"]
    muestras = [round(total * k / 23, 2) for k in range(24)]

    def revisar(pg, errores):
        for t in muestras:
            pg.evaluate(f"window.cuadro({t})")
        propios = pg.evaluate("window.ERRORES || []")
        try:   # láminas del estilo ilustrado, para guardarlas en la biblioteca si el video sale bien
            ULTIMAS_LAMINAS.clear()
            ULTIMAS_LAMINAS.update(pg.evaluate("window.LAMINAS || {}") or {})
            ULTIMAS_USADAS[:] = list(pg.evaluate("window.USADAS || []") or [])
        except Exception:  # noqa: BLE001
            pass
        graves = (errores + list(propios))[:8]
        # íconos o países que no existen: Claude los corrige si puede, pero nunca tumban el video
        avisos = sorted(set(pg.evaluate("window.AVISOS_EXTRAS || []")))[:6]
        return "\n".join(graves + [AVISO + a for a in avisos])

    try:
        return _con_pagina(datos, codigo, revisar)
    except Exception as e:  # noqa: BLE001
        return str(e)[:2500]


def grabar(datos: dict, codigo: str, carpeta: Path) -> tuple[list, list]:
    """Graba todos los cuadros (30 fps). Devuelve (tomas, errores)."""
    carpeta.mkdir(parents=True, exist_ok=True)
    for f in carpeta.glob("*.jpg"):
        f.unlink()
    n = int(datos["duracion"] * FPS) + 1

    def todo(pg, errores):
        for i in range(n):
            url = pg.evaluate(f"window.cuadro({i / FPS})")
            (carpeta / f"f{i:05d}.jpg").write_bytes(base64.b64decode(url.split(",", 1)[1]))
        return pg.evaluate("window.tomas || []"), list(pg.evaluate("window.ERRORES || []"))

    return _con_pagina(datos, codigo, todo)


# ---------- sonido y video ----------
def _sonidos(carpeta: Path) -> tuple[Path, Path]:
    whoosh, golpe = carpeta / "whoosh.wav", carpeta / "golpe.wav"
    if not whoosh.exists():
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.4:c=pink:a=0.9",
                        "-af", "bandpass=f=1400:width_type=o:w=2,afade=t=in:d=0.18,afade=t=out:st=0.2:d=0.2,volume=0.5",
                        str(whoosh)], check=True)
    if not golpe.exists():
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=70:d=0.35",
                        "-f", "lavfi", "-i", "anoisesrc=d=0.06:c=white:a=0.6", "-filter_complex",
                        "[0]afade=t=out:st=0.02:d=0.3,volume=1.6[a];[1]lowpass=f=2500[b];[a][b]amix=inputs=2:normalize=0,volume=0.8",
                        str(golpe)], check=True)
    return whoosh, golpe


def unir(cuadros: Path, voz: Path, tomas: list, destino: Path, duracion: float, trabajo: Path) -> Path:
    """Cuadros + voz + un 'whoosh' en cada corte y un golpe en cada sello. Usa los sonidos reales de
    Freesound si están descargados; si no, los sintetizados de siempre."""
    from . import sonidos_freesound as sf_reales
    whoosh, golpe = _sonidos(trabajo)
    lista = tomas[:40]
    semilla = f"{duracion:.2f}-{len(lista)}"
    cortes = iter(sf_reales.elegir("corte", len(lista), semilla))
    sellos = iter(sf_reales.elegir("sello", len(lista), semilla + "s"))
    volumen = float(sf_reales.OPCIONES.get("volumen", 0.6))
    entradas = ["-framerate", str(FPS), "-i", str(cuadros / "f%05d.jpg"), "-i", str(voz)]
    filtros, etiquetas, n = [], ["[1]"], 1
    for i, tm in enumerate(lista):
        for tipo, usar in (("corte", i > 0), ("sello", tm.get("sello"))):
            if not usar:
                continue
            real = next(cortes if tipo == "corte" else sellos, None)
            if real:  # el punto más fuerte del sonido cae justo en el corte (o 0,4 s después del sello)
                archivo, retraso = real[0], (tm["t"] + 0.05 if tipo == "corte" else tm["t"] + 0.4) - real[1]
            else:
                archivo, retraso = (whoosh, tm["t"] - 0.12) if tipo == "corte" else (golpe, tm["t"] + 0.4)
            n += 1
            ms = max(0, int(retraso * 1000))
            entradas += ["-i", str(archivo)]
            filtros.append(f"[{n}]volume={volumen if real else 0.6},adelay={ms}|{ms}[s{n}]")
            etiquetas.append(f"[s{n}]")
    filtros.append("".join(etiquetas) + f"amix=inputs={len(etiquetas)}:normalize=0:duration=first[a]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *entradas, "-filter_complex", ";".join(filtros),
                    "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{duracion:.2f}",
                    str(destino)], check=True)
    return destino


# ---------- todo el paso ----------
def corregir(claude: Claude, cfg: dict, guion: dict, codigo: str, error: str) -> str | None:
    """Arregla un fallo de dibujo con PARCHES (buscar → reemplazar) en vez de reescribir el archivo.
    Mismo modelo y mismas instrucciones que al escribirlo; solo cambia que Claude devuelve las líneas
    a cambiar y no el archivo entero. Si los parches no encajan, devuelve None."""
    from .calidad_visual import _aplicar
    cine = not modo_ilustrado(cfg) and modo_cine(cfg)
    system = _system_ilustrado(cfg, guion) if modo_ilustrado(cfg) else _system_cine(cfg, guion) if cine else \
        profesional("director_arte") + prompt("lienzo.md").replace("{ejemplo}", _ejemplo(cfg))
    usuario = (f"Este archivo del video falla al dibujarse:\n```js\n{codigo}\n```\nError:\n{error[-2500:]}\n\n"
               "Arréglalo con cambios pequeños de buscar y reemplazar: `buscar` es un trozo EXACTO del archivo "
               "(cópialo tal cual, con sus espacios, y que aparezca una sola vez) y `reemplazar` lo que va en su "
               "lugar. Cambia solo lo necesario para que funcione; no toques lo que está bien.\n"
               'JSON: {"cambios": [{"buscar": "...", "reemplazar": "..."}]}')
    try:
        respuesta = claude.json(system, usuario, modelo=claude.modelo_escenas, max_tokens=6000)
    except Exception as e:  # noqa: BLE001
        print("Sin parches para el fallo:", str(e)[:200])
        return None
    nuevo, aplicados = _aplicar(codigo, respuesta.get("cambios") or [])
    return nuevo if aplicados and nuevo != codigo else None


def hacer_codigo(claude: Claude, cfg: dict, guion: dict, plan: dict, estilo: dict, datos: dict,
                 guardado: str = "", al_escribir=None) -> str:
    """Pide el archivo del video y lo prueba; si falla, Claude lo corrige (máximo 2 veces).
    al_escribir(codigo) guarda cada versión, para no perderla si se acaba el límite de Claude."""
    nota = al_escribir or (lambda _c: None)
    codigo = guardado or escribir(claude, cfg, guion, plan, estilo)
    nota(codigo)
    error = probar(datos, codigo)
    intentos = int(cfg["produccion"].get("lienzo_correcciones", 2))
    for k in range(intentos):
        if not error:
            break
        print("El video no se dibuja bien; lo corrijo:", error[:300])
        # primero con parches (mucho más barato); el último intento, si los parches no bastan, reescribe
        parchado = corregir(claude, cfg, guion, codigo, error)
        if parchado:
            error_parche = probar(datos, parchado)
            if not error_parche or k < intentos - 1:
                codigo, error = parchado, error_parche
                nota(codigo)
                continue
        codigo = escribir(claude, cfg, guion, plan, estilo, error=error, previo=codigo)
        nota(codigo)
        error = probar(datos, codigo)
    if error and all(linea.startswith(AVISO) for linea in error.splitlines()):
        print("Sigo con avisos menores del video:", error[:300])
        error = ""
    if error:
        raise RuntimeError("El video no se pudo dibujar: " + error[:500])
    return codigo


ULTIMAS_TOMAS: list = []  # las tomas de la última grabación (calidad_visual las mide)


def renderizar(codigo: str, tiempos: dict, trabajo: Path, destino: Path) -> tuple[Path, list]:
    datos = datos_voz(tiempos)
    tomas, errores = grabar(datos, codigo, trabajo / "cuadros")
    ULTIMAS_TOMAS[:] = list(tomas or [])
    if errores:
        print(f"Aviso: {len(errores)} cuadro(s) usaron la toma anterior:", errores[:3])
    unir(trabajo / "cuadros", PUBLICO / tiempos["audio"], tomas, destino, datos["duracion"], trabajo)
    return destino, errores
