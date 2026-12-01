"""El estudio: Claude dibuja cada escena como código de Remotion."""
import json
from pathlib import Path

from .claude import Claude, extraer_codigo
from .config import ESCENAS, REMOTION, prompt
from . import render
from .equipo import profesional

RESPALDO_3D = """import React from 'react';
import {EscenaProps, EscenaRespaldo3D} from '../lib3d';

export const {nombre}: React.FC<EscenaProps> = (props) => <EscenaRespaldo3D {...props} />;
"""

ENCUADRES = ["picado", "frente", "picado_izq", "cerca"]


def encuadre(indice: int) -> str:
    """Encuadre de cámara de cada escena (va rotando para dar dinamismo)."""
    return ENCUADRES[indice % len(ENCUADRES)]


MOTOR = {"actual": "2d"}  # lo fija producir al empezar ("3d" o "2d")
# Mundo compartido (3D): un solo lugar y un solo protagonista que evoluciona en todas las escenas.
MUNDO = {"activo": False, "codigo": ""}


def con_mundo(nombres: list[str]) -> list[str]:
    """Archivos que se compilan: las escenas y, si está activo, el mundo compartido."""
    return nombres + (["Mundo"] if MUNDO["activo"] and "Mundo" not in nombres else [])



def _lib3d() -> str:
    """lib3d completa más la API de la técnica 2.5D (piezas 3D listas y recortes 2D)."""
    lib = (REMOTION / "src" / "lib3d.tsx").read_text(encoding="utf-8")
    l25 = (REMOTION / "src" / "lib25d.tsx").read_text(encoding="utf-8")
    api = l25[l25.find("<<API2.5D") + 9: l25.find("API2.5D>>")] if "<<API2.5D" in l25 else ""
    return lib + "\n\n// ===== ../lib25d: técnica 2.5D (importa de '../lib25d') =====" + api

BLOQUE_MUNDO = """
## Mundo compartido (OBLIGATORIO en este video)
Todas las escenas pasan en el MISMO lugar y con el MISMO protagonista, que va cambiando escena a
escena (como los Reels 3D más virales). Ese mundo ya está hecho en el archivo `./Mundo`:
```tsx
{codigo}
```
- Además de los imports permitidos, importa lo que necesites de `./Mundo`
  (`import {Mundo, Ala} from './Mundo';`).
- Tu escena dibuja la base con `<Mundo paso={PASO} frame={frame} fps={fps} paleta={paleta} />`
  (PASO es el número de tu escena, te lo doy en el pedido). NO vuelvas a construir el
  protagonista ni el lugar: ya los dibuja Mundo. No lo muevas ni lo cambies de escala.
- Lo NUEVO de tu escena (la pieza que se agrega, lo que se llena, lo que se abre) lo animas tú:
  quítalo de Mundo con `ocultar={['nombre']}` y dibuja la parte exportada (`<Ala paleta={paleta} />`)
  dentro de un `<group>` animado (caer, aparecer, mover) hasta quedar en su sitio.
- Al TERMINAR tu escena el mundo debe verse EXACTAMENTE como `<Mundo paso={PASO + 1} />`: así el
  paso a la escena siguiente es invisible y parece un solo plano.
- Cuando la voz nombra una parte, resáltala justo en ese momento: añádela a `resaltar` (o pasa
  `resaltado` a su componente) durante 1 a 1,5 segundos y vuelve a su color.
- Si la escena muestra qué pasa SIN una pieza o cuando algo falla, exagéralo con física de
  dibujo animado (se ladea y se cae, se desborda, se rompe, sale volando) y, si la siguiente
  escena lo necesita, termina con el mundo de nuevo en su estado correcto.
- Si alguna regla aprendida dice "no repetir decorado" o "cada escena distinta", en este video
  significa: cambia el ENCUADRE, el momento y lo que pasa, pero el mundo y el protagonista son
  siempre los mismos.
- Lo tuyo encima del mundo: flechas de fuerza o de flujo, líneas punteadas de trayectoria,
  etiquetas cortas, medidas, partículas (agua, aire, chispas, tornillos que llueven).
"""

RESPALDO = """import React from 'react';
import {EscenaProps, EscenaRespaldo} from '../lib';

export const {nombre}: React.FC<EscenaProps> = (props) => <EscenaRespaldo {...props} />;
"""


def _system(cfg: dict, nombre: str) -> str:
    tres = MOTOR["actual"] == "3d"
    lib = _lib3d() if tres else (REMOTION / "src" / "lib.tsx").read_text(encoding="utf-8")
    ejemplo = (ESCENAS / ("Ejemplo25D.tsx" if tres else "Ejemplo.tsx")).read_text(encoding="utf-8")
    estilo = cfg["estilo"]["descripcion_3d" if tres else "descripcion"].strip()
    from .autocontrol import texto_reglas
    from .habilidades import bloque_remotion
    extra = texto_reglas("escenas") + bloque_remotion(cfg)
    guia = (cfg.get("estilo") or {}).get("guia_escenas", "").strip()
    if guia:
        extra = "\n## Guía de esta página\n" + guia + "\n" + extra
    if tres and MUNDO["activo"] and MUNDO["codigo"] and nombre != "Mundo":
        extra = BLOQUE_MUNDO.replace("{codigo}", MUNDO["codigo"]) + extra
    return profesional("director_arte") + (prompt("escena3d.md" if tres else "escena.md").replace("Responde SOLO con", extra + "\nResponde SOLO con")
            .replace("{estilo}", estilo)
            .replace("{lib}", lib)
            .replace("{ejemplo}", ejemplo)
            .replace("{nombre}", nombre))


GANCHO = """
ESTA ES LA ESCENA DEL GANCHO: decide si la gente deja de hacer scroll. Desde el fotograma 0
(que es también la miniatura) debe verse algo llamativo, grande y en el centro, ya en plena
acción o a punto de pasar (algo que cae, se rompe, se tacha, sale volando, o un objeto
gigante en pleno movimiento). Nada de presentar el lugar con calma: el golpe principal
ocurre en el primer segundo y hay al menos 4 golpes visuales."""


FINAL = """
ESTA ES LA ÚLTIMA ESCENA (el remate): muestra el resultado o la respuesta de forma clara y
satisfactoria, y que la imagen final conecte con la del inicio (el video se repite en bucle)."""


def _pedido(escena: dict, tiempos: dict, guion: dict, indice: int, estilo: dict) -> str:
    palabras = " ".join(f"{p['w']}@{p['t']:.2f}s" for p in tiempos["palabras"])
    resumen = " / ".join(e["voz"] for e in guion["escenas"])
    arte = guion.get("direccion_arte") or {}
    direccion = "\n".join(f"- {k}: {v}" for k, v in arte.items()) or "- libre, coherente con el guion"
    return f"""Video: «{guion['titulo']}»
Dirección de arte común a TODAS las escenas (respétala al pie de la letra para que el
protagonista y el mundo se vean iguales en cada escena):
{direccion}

Guion completo (para contexto): {resumen}

Escena número {indice + 1} de {len(guion['escenas'])}. Dura {tiempos['duracion']:.2f} segundos.{_paso_mundo(guion, indice)}{GANCHO if indice == 0 else ''}{FINAL if indice == len(guion['escenas']) - 1 and MOTOR['actual'] == '3d' else ''}
Voz de esta escena: «{escena['voz']}»
Palabras con su tiempo dentro de la escena: {palabras}
Palabra clave (momento visual principal): {escena.get('palabra_clave', '')}
Rótulo: «{escena.get('rotulo', '')}»{(chr(10) + "Encuadre de cámara de esta escena: " + encuadre(indice)) if MOTOR['actual'] == '3d' else ''}{(chr(10) + "Tarjeta de datos que el video pone encima (no la dibujes tú): " + str(escena.get('grafico'))) if escena.get('grafico') else ''}
Lo que debe mostrar: {escena['visual']}{_vecinas(guion, indice)}
Paleta sorteada: fondo {estilo['colores']['fondo']}, tinta {estilo['colores']['tinta']}, acentos {', '.join(estilo['colores']['acentos'])}{' (acentos: objeto principal, secundario, resalte, extra, suelo)' if MOTOR['actual'] == '3d' else ''}

{"Todas las escenas están en el mismo mundo: el cielo, el suelo, el sol y las sombras ya los pone el video. Tú construyes solo lo de tu escenario." if MOTOR["actual"] == "3d" else "Las escenas vecinas comparten el mismo tablero y la cámara viaja entre ellas: mantén un fondo coherente con la paleta para que el paso sea fluido."}"""


def _vecinas(guion: dict, indice: int) -> str:
    """Lo de antes y lo de después, para que la escena continúe la anterior y prepare la siguiente."""
    escenas = guion["escenas"]
    texto = ""
    if escenas[indice].get("aparte"):
        e = escenas[indice]
        texto += (f"\nESTA ESCENA ES UN VIAJE DE EXPLICACIÓN: la cámara viaja SIN CORTAR desde el mundo "
                  f"principal hasta un lugar nuevo «{e.get('lugar', '')}» (plano: {e.get('plano', 'general')}, "
                  f"ambiente: {e.get('ambiente', 'libre')}). Constrúyelo completo tú: el `Decorado` del ambiente "
                  "detrás, lo que se explica en el centro, grande y claro desde el primer fotograma, y uno o dos "
                  "elementos cerca que enmarquen. Mantén la paleta, el contorno y los colores del protagonista. "
                  f"Justo antes, en el mundo principal, se vio: {escenas[indice - 1].get('visual', '')}.")
    elif indice > 0 and escenas[indice - 1].get("aparte"):
        texto += ("\nLa cámara VUELVE al mundo principal desde un viaje de explicación: arranca con el mundo "
                  "completo y aplica enseguida lo que se acaba de explicar.")
    elif indice > 0 and escenas[indice].get("corte"):
        texto += (f"\nESTA ESCENA EMPIEZA CON UN CORTE (cambio de plano): antes se vio "
                  f"{escenas[indice - 1].get('visual', '')}, pero tu escena NO tiene que continuar esa imagen. "
                  "Muestra el nuevo plano (otro lugar, otra escala, un detalle o un recuerdo) con la misma "
                  "paleta, el mismo estilo y el mismo protagonista, armado y claro desde el primer fotograma.")
    elif indice > 0:
        texto += f"\nJusto antes se vio: {escenas[indice - 1].get('visual', '')} (continúa desde ahí: mismos objetos, mismo lugar)."
    if indice < len(escenas) - 1:
        texto += f"\nJusto después se verá: {escenas[indice + 1].get('visual', '')} (deja todo listo para eso)."
    return texto


def _paso_mundo(guion: dict, indice: int) -> str:
    if not (MUNDO["activo"] and MUNDO["codigo"] and MOTOR["actual"] == "3d"):
        return ""
    escenas = guion["escenas"]
    antes = escenas[indice - 1].get("mundo", "") if indice > 0 else "el estado inicial del mundo"
    despues = escenas[indice].get("mundo", "")
    if escenas[indice].get("aparte"):
        return (f"\nPASO = {indice}. Esta escena NO usa <Mundo>: pasa en otro lugar o escala (viaje de "
                f"explicación). Al volver, el mundo principal sigue así: {despues or antes}")
    if indice > 0 and escenas[indice].get("corte"):
        return (f"\nPASO = {indice}. Esta escena es un CORTE: si muestra otro lugar u otra escala, no uses "
                f"<Mundo> (dibuja el nuevo plano tú mismo); si es un detalle del mismo mundo, usa "
                f"<Mundo paso={{{indice}}} ... /> con la cámara muy cerca. Al volver, el mundo sigue así: {despues}")
    return (f"\nPASO = {indice} (usa <Mundo paso={{{indice}}} ... />)."
            f"\nAl empezar, el mundo está así: {antes}"
            f"\nAl terminar tu escena debe quedar así (igual que <Mundo paso={{{indice + 1}}} />): {despues}")


def _pedido_mundo(guion: dict, estilo: dict) -> str:
    arte = guion.get("direccion_arte") or {}
    direccion = "\n".join(f"- {k}: {v}" for k, v in arte.items()) or "- libre, coherente con el guion"
    pasos = "\n".join(
        f"- Escena {i} (paso {i}). Voz: «{e['voz']}». Se ve: {e.get('visual', '')}. "
        f"Al terminar, el mundo queda así: {e.get('mundo', '(igual que antes)')}"
        for i, e in enumerate(guion["escenas"]))
    c = estilo["colores"]
    return f"""Video: «{guion['titulo']}»
Dirección de arte:
{direccion}

Escenas (cada una cambia algo del mismo mundo):
{pasos}

Paleta: fondo {c['fondo']}, tinta {c['tinta']}, acentos {', '.join(c['acentos'])} (objeto principal, secundario, resalte, extra, suelo).
Construye el archivo Mundo.tsx con PARTES, un componente por parte, y Mundo."""


def dibujar_mundo(claude: Claude, cfg: dict, guion: dict, estilo: dict) -> str:
    """Dibuja el mundo compartido (Mundo.tsx) una sola vez por video."""
    lib = _lib3d()
    ejemplo = (ESCENAS / "Ejemplo25D.tsx").read_text(encoding="utf-8")
    guia = (cfg.get("estilo") or {}).get("guia_escenas", "").strip()
    estilo_txt = cfg["estilo"]["descripcion_3d"].strip() + (("\n\nGuía de esta página:\n" + guia) if guia else "")
    system = profesional("director_arte") + (prompt("mundo3d.md").replace("{estilo}", estilo_txt)
              .replace("{lib}", lib).replace("{ejemplo}", ejemplo))
    from .habilidades import bloque_remotion
    system += bloque_remotion(cfg)
    texto = claude.texto(system, _pedido_mundo(guion, estilo) + reparto(guion) + fondos_txt(guion), modelo=claude.modelo_escenas, max_tokens=14000)
    codigo = extraer_codigo(texto)
    guardar_mundo(codigo)
    return codigo


def guardar_mundo(codigo: str) -> None:
    (ESCENAS / "Mundo.tsx").write_text(codigo, encoding="utf-8")
    MUNDO.update(activo=True, codigo=codigo)


def reparto(guion: dict) -> str:
    """Los personajes fijos del video (mismos rasgos en todas las escenas) y el objeto que se repite."""
    gente = [p for p in (guion.get("personajes") or []) if isinstance(p, dict) and p.get("nombre")][:4]
    texto = ""
    if gente:
        lineas = []
        for g in gente:
            props = {k: g[k] for k in ("pelo", "colorPelo", "piel", "ropa", "pantalon", "accesorio")
                     if g.get(k) and g.get(k) != "ninguno"}
            lineas.append(f"- {g['nombre']} ({g.get('rol', '')}): <Personaje " +
                          " ".join(f'{k}="{v}"' for k, v in props.items()) + " expresion=... pose=... />")
        texto += ("\nREPARTO (usa SIEMPRE estos rasgos exactos con <Personaje>; solo cambian la expresión, la "
                  "pose y si habla):\n" + "\n".join(lineas))
    if guion.get("objeto_recurrente"):
        texto += (f"\nOBJETO QUE SE REPITE en todo el video: {guion['objeto_recurrente']}. Dibújalo siempre igual "
                  "(misma forma y colores) y bien visible cuando la voz lo nombra.")
    return texto


def _tomas_txt(escena: dict, tiempos: dict, cfg: dict) -> str:
    from . import montaje
    tomas = montaje.poner_en_tiempo(escena, tiempos.get("palabras") or [], float(tiempos.get("duracion") or 0), cfg)
    if not tomas:
        return ""
    lineas = []
    for k, t in enumerate(tomas):
        if t["tipo"] in montaje.TIPOS_INSERTO:
            lineas.append(f"- toma {k} desde {t['inicio']:.1f} s: INSERTO {t['tipo']} (lo dibuja el video a pantalla "
                          "completa; tu escena no se ve, sigue igual por debajo)")
        else:
            lineas.append(f"- toma {k} desde {t['inicio']:.1f} s: {t['tipo']}, encuadre {t['encuadre']}, luz {t['luz']}"
                          + (f" — se ve: {t['ve']}" if t.get("ve") else ""))
    return ("\nMONTAJE DE ESTA ESCENA: el video corta la cámara en cada toma (cerca, medio, general, desde otro "
            "lado). Tu escena recibe la prop `toma` ({indice, tipo, encuadre, ve} o null). Arma la escena para que "
            "lo importante quede en el centro (0, 0.6 a 1.2, 0), a la altura de los ojos de los personajes, y "
            "cambia lo que pide cada toma justo cuando empieza (la expresión del que reacciona, el objeto que "
            "aparece). Cada toma tiene que tener algo que se mueva desde su primer fotograma.\n" + "\n".join(lineas))


def dibujar(claude: Claude, cfg: dict, nombre: str, escena: dict, tiempos: dict, guion: dict,
            indice: int, estilo: dict, comentarios: str = "", codigo_previo: str = "", foto=None) -> str:
    pedido = _pedido(escena, tiempos, guion, indice, estilo) + reparto(guion) + fondos_txt(guion) + _tomas_txt(escena, tiempos, cfg)
    if comentarios:
        pedido += (f"\n\nEsta es una versión anterior de la escena:\n```tsx\n{codigo_previo}\n```\n"
                   f"Problemas detectados que debes corregir: {comentarios}\n"
                   "Rehaz la escena corrigiéndolos y subiendo la calidad de la ilustración.")
    if foto:
        from .claude import imagen
        pedido = [{"type": "text", "text": pedido + "\n\nAsí se veía la versión anterior "
                   "(izquierda: inicio de la escena; derecha: más adelante):"}, imagen(foto)]
    texto = claude.texto(_system(cfg, nombre), pedido, modelo=claude.modelo_escenas, max_tokens=12000)
    codigo = extraer_codigo(texto)
    (ESCENAS / f"{nombre}.tsx").write_text(codigo, encoding="utf-8")
    return codigo


def reparar(claude: Claude, cfg: dict, nombre: str, error: str) -> None:
    ruta = ESCENAS / f"{nombre}.tsx"
    codigo = ruta.read_text(encoding="utf-8")
    if nombre == "Mundo":
        lib = _lib3d()
        sistema = profesional("director_arte") + (prompt("mundo3d.md").replace("{estilo}", cfg["estilo"]["descripcion_3d"].strip())
                   .replace("{lib}", lib).replace("{ejemplo}", "(no hace falta)"))
    else:
        sistema = _system(cfg, nombre)
    texto = claude.texto(
        sistema,
        f"Este archivo falla al compilar o renderizar.\n```tsx\n{codigo}\n```\nError:\n{error[-3000:]}\n"
        "Corrige el error sin bajar la calidad de la ilustración. Devuelve el archivo completo.",
        modelo=claude.modelo_escenas, max_tokens=14000)
    nuevo = extraer_codigo(texto)
    ruta.write_text(nuevo, encoding="utf-8")
    if nombre == "Mundo":
        MUNDO["codigo"] = nuevo


RESPALDO_MUNDO = """import React from 'react';
import type {Paleta} from '../lib3d';

export type ParteProps = {paleta: Paleta; resaltado?: boolean; frame?: number};
export type MundoProps = {paso: number; frame: number; fps: number; paleta: Paleta; ocultar?: string[]; resaltar?: string[]};
export const PARTES = [] as const;
export const Mundo: React.FC<MundoProps> = () => <group />;
"""


def usar_respaldo(nombre: str):
    from .autocontrol import ESTADO_VIDEO
    ESTADO_VIDEO["respaldos"].append(nombre)
    if nombre == "Mundo":
        # Las escenas importan partes de Mundo: con el mundo vacío, las que fallen se repararán
        # (o pasarán a respaldo) en la compilación.
        (ESCENAS / "Mundo.tsx").write_text(RESPALDO_MUNDO, encoding="utf-8")
        MUNDO["codigo"] = RESPALDO_MUNDO
        return
    plantilla = RESPALDO_3D if MOTOR["actual"] == "3d" else RESPALDO
    (ESCENAS / f"{nombre}.tsx").write_text(plantilla.replace("{nombre}", nombre), encoding="utf-8")


def escribir_indice(nombres: list[str]):
    lineas = ["// Generado por el bot. No editar a mano.",
              "import type React from 'react';",
              "import type {EscenaProps} from '../lib';",
              "import {Ejemplo} from './Ejemplo';",
              "import {Ejemplo3D} from './Ejemplo3D';",
              "import {Ejemplo25D} from './Ejemplo25D';"]
    lineas += [f"import {{{n}}} from './{n}';" for n in nombres]
    lineas.append("")
    lineas.append("export const ESCENAS: Record<string, React.FC<EscenaProps>> = {")
    lineas.append("  Ejemplo,")
    lineas.append("  Ejemplo3D,")
    lineas.append("  Ejemplo25D,")
    lineas += [f"  {n}," for n in nombres]
    lineas.append("};")
    (ESCENAS / "index.ts").write_text("\n".join(lineas) + "\n", encoding="utf-8")


_REPAROS: dict = {}


FONDOS_VACIO = ("// Fondos de ESTE video (los dibuja Claude en cada video). Vacío = fondos de respaldo.\n"
                "export const FONDOS: {[id: string]: any} = {};\n")


def fondos_del_guion(guion: dict) -> list[dict]:
    """Los lugares que el guion pide dibujar para este video (id, descripción, colores, suelo)."""
    import re as _re
    vistos, lista = set(), []
    for f in guion.get("fondos") or []:
        if not isinstance(f, dict):
            continue
        fid = _re.sub(r"[^a-z0-9_]", "_", str(f.get("id") or "").strip().lower())[:30].strip("_")
        if not fid or fid in vistos or not str(f.get("descripcion") or "").strip():
            continue
        vistos.add(fid)
        lista.append({"id": fid, "descripcion": str(f["descripcion"])[:400],
                      "cielo": [c for c in (f.get("cielo") or []) if isinstance(c, str) and c.startswith("#")][:2],
                      "suelo": f.get("suelo") is not False, "luz": str(f.get("luz") or "")[:80]})
    return lista[:5]


def _valido_js(codigo: str) -> str:
    """Comprueba con node que el archivo de fondos no rompe la compilación. Devuelve el error o ''."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        ruta = Path(d) / "fondos.mjs"
        prueba = ("\nconst _g = () => ({addColorStop() {}});\n"
                  "const _x = new Proxy({}, {get: (t, k) => (k === 'createLinearGradient' || k === 'createRadialGradient' "
                  "|| k === 'createPattern') ? _g : () => {}, set: () => true});\n"
                  "if (!Object.keys(FONDOS).length) throw new Error('sin fondos');\n"
                  "for (const k of Object.keys(FONDOS)) {\n"
                  "  for (const n of ['lejos', 'medio', 'particulas']) if (typeof FONDOS[k][n] !== 'function') throw new Error(k + ' sin ' + n);\n"
                  "  FONDOS[k].lejos(_x, 1024, 820, '#222222', true); FONDOS[k].medio(_x, 1024, 450, '#222222', true);\n"
                  "  for (const s of [0, 1.7, 9.3]) FONDOS[k].particulas(_x, 512, 360, s);\n}\n")
        ruta.write_text(codigo + prueba, encoding="utf-8")
        r = subprocess.run(["node", str(ruta)], capture_output=True, text=True, timeout=30)
        return "" if r.returncode == 0 else (r.stderr or r.stdout)[-1500:]


def dibujar_fondos(claude: Claude, cfg: dict, guion: dict, estilo: dict) -> str:
    """Claude dibuja los fondos propios de este video (uno por lugar). Si fallan, quedan los de respaldo."""
    lista = fondos_del_guion(guion)
    destino = ESCENAS / "Fondos.ts"
    if not lista:
        destino.write_text(FONDOS_VACIO, encoding="utf-8")
        return ""
    ejemplo = (REMOTION / "src" / "decorados2d.ts").read_text(encoding="utf-8")
    system = profesional("director_arte") + prompt("fondos.md").replace("{ejemplo}", ejemplo[:14000])
    colores = estilo.get("colores") or {}
    pedido = (f"Video: {guion.get('titulo', '')}\nPaleta de la página: {json.dumps(colores, ensure_ascii=False)}\n"
              f"Estilo de la página: {cfg['estilo'].get('descripcion_3d', '').strip()[:600]}\n\nFondos a dibujar:\n" +
              "\n".join(f"- id «{f['id']}»: {f['descripcion']}" + (f" Luz: {f['luz']}." if f['luz'] else "") +
                        ("" if f["suelo"] else " (sin suelo: todo flota)") for f in lista))
    codigo, error = "", ""
    for intento in range(2):
        extra = (f"\n\nTu versión anterior falló así:\n{error}\nCorrígela." if error else "")
        texto = claude.texto(system, pedido + extra, modelo=claude.modelo_escenas, max_tokens=14000)
        codigo = extraer_codigo(texto)
        error = _valido_js(codigo)
        if not error:
            break
    if error:
        print("Los fondos propios fallaron; se usan los de respaldo:", error[:300])
        destino.write_text(FONDOS_VACIO, encoding="utf-8")
        return ""
    # cada fondo guarda si tiene suelo
    codigo += "\n" + "".join(f"if (FONDOS['{f['id']}']) FONDOS['{f['id']}'].suelo = {str(f['suelo']).lower()};\n" for f in lista)
    destino.write_text("// @ts-nocheck\n" + codigo, encoding="utf-8")
    return codigo


def guardar_fondos(codigo: str) -> None:
    (ESCENAS / "Fondos.ts").write_text(("// @ts-nocheck\n" + codigo) if codigo else FONDOS_VACIO, encoding="utf-8")


def fondos_txt(guion: dict) -> str:
    lista = fondos_del_guion(guion)
    if not lista:
        return ""
    return ("\nFONDOS DIBUJADOS PARA ESTE VIDEO (úsalos con <Decorado tema=\"id\" />): " +
            "; ".join(f"«{f['id']}» = {f['descripcion'][:120]}" for f in lista))


def limpiar_escenas_viejas():
    _REPAROS.clear()
    MUNDO.update(activo=False, codigo="")
    (ESCENAS / "Fondos.ts").write_text(FONDOS_VACIO, encoding="utf-8")
    for f in ESCENAS.glob("*.tsx"):
        if f.name not in ("Ejemplo.tsx", "Ejemplo3D.tsx", "Ejemplo25D.tsx"):
            f.unlink()


def compilar(claude: Claude, cfg: dict, nombres: list[str], intentos: int = 3) -> None:
    """Empaqueta el proyecto; si una escena rompe la compilación, la repara o la reemplaza."""
    nombres = con_mundo(nombres)
    for _ in range(intentos * len(nombres) + 1):
        ok, salida = render.empaquetar()
        if ok:
            return
        culpable = render.escena_con_error(salida, nombres)
        print("Error de compilación:", salida[-1500:])
        if not culpable:
            raise RuntimeError("Error de compilación fuera de las escenas:\n" + salida[-2000:])
        _REPAROS[culpable] = _REPAROS.get(culpable, 0) + 1
        # Ahorro: sin reparar con Claude, la escena que no compila va directo a la de respaldo
        # (los fondos y el mundo sí se intentan reparar una vez: sin ellos se cae todo el video)
        limite = intentos if cfg["claude"].get("reparar_con_claude", False) else (1 if culpable == "Mundo" else 0)
        if _REPAROS[culpable] <= limite:
            reparar(claude, cfg, culpable, salida)
        else:
            print(f"La escena {culpable} no compila; uso la escena de respaldo.")
            usar_respaldo(culpable)
    raise RuntimeError("No se pudo compilar el proyecto.")
