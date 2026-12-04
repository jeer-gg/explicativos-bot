"""Video COMPLETO hecho con Blender (prueba): el bot elige el tema, escribe el guion y graba la voz como
siempre; Claude escribe la escena de Blender con nuestra caja de herramientas; se revisa con una vista
previa; se renderiza repartido en varias máquinas y al final se le ponen subtítulos y voz.

Pasos (los lanza el workflow «Prueba de video con Blender»):
    python -m bot.blender_video preparar   → salida/blender_video/: escena.py, voz, subtítulos, info.json
    (las máquinas renderizan: blender -b -P salida/blender_video/escena.py -- --inicio A --fin B --salida cuadros)
    python -m bot.blender_video unir       → salida/blender_video/video.mp4 y lo manda a Telegram
No publica nada en Facebook ni toca la memoria del bot: es solo para ver cómo queda.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import config, telegram
from .config import PUBLICO, RAIZ, SALIDA, cargar_config, prompt

CARPETA = SALIDA / "blender_video"
BLENDER = os.environ.get("BLENDER", str(Path.home() / "blender" / "blender"))
FPS = 24


# ---------------------------------------------------------------- Claude escribe la escena
def _system() -> str:
    from .manual_estilo import bloque
    ejemplo = (RAIZ / "blender" / "prueba.py").read_text(encoding="utf-8")
    ejemplo = re.sub(r"(?s)^.*?import sys\n\nsys\.path\.insert\(0, os\.path\.dirname\(os\.path\.abspath\(__file__\)\)\)\n",
                     "import os, sys\nsys.path.insert(0, os.path.join(os.getcwd(), \"blender\"))\n", ejemplo)
    return (prompt("blender.md").replace("{manual}", bloque("animacion")).replace("{ejemplo}", ejemplo))


def _pedido(cfg: dict, guion: dict, tomas: list, duracion: float) -> str:
    lineas = [f"- Toma {k + 1}: desde el segundo {t['inicio']:.2f} hasta {t['fin']:.2f}. Voz: «{t['voz']}». "
              f"Qué se ve: {t['ve']}" for k, t in enumerate(tomas)]
    return (f"VIDEO: «{guion['titulo']}». DURACION = {duracion:.2f} segundos (preparar(segundos={duracion:.2f})).\n"
            f"Idioma de todo texto en el mundo: {cfg['canal']['idioma']}.\n"
            f"Reparto (personajes): {json.dumps(guion.get('personajes') or [], ensure_ascii=False)}\n"
            f"Decorado: {json.dumps(guion.get('fondos') or [], ensure_ascii=False)}\n"
            f"Objeto que se repite: {guion.get('objeto_recurrente', '')}\n"
            f"Dirección de arte: {json.dumps(guion.get('direccion_arte') or {}, ensure_ascii=False)}\n\n"
            "PLAN DE TOMAS (cada una empieza en su segundo exacto; los subtítulos los pone el bot arriba):\n"
            + "\n".join(lineas))


def _plano(claude, cfg: dict, guion: dict, tomas: list, duracion: float) -> dict:
    """Plano de la escena ANTES del código (como SceneCraft): qué objetos y personajes hay, dónde van, qué
    luz, cómo es cada toma y qué rótulos van encima. Llamada corta, solo texto."""
    from .manual_estilo import bloque
    usuario = (_pedido(cfg, guion, tomas, duracion) + "\n" + bloque("animacion")
               + "\n\nAntes de programar, diseña el PLANO DE LA ESCENA en JSON:\n"
               '{"decorado": "un solo lugar y cómo es", "paleta": ["#..", "#..", "#.."], "cielo": "#..",\n'
               ' "ambiente": "atardecer|noche|dia|ciudad|estudio|interior", "luz": "calida|dramatica|dia|noche|misterio|peligro",\n'
               ' "objetos": [{"nombre": "..", "piezas": "cómo se modela con bloques, bolas, tornos, tubos... y materiales",'
               ' "donde": [x, y, z], "tam": "medidas reales en metros"}],\n'
               ' "personajes": [{"nombre": "..", "rasgos": {"ropa": "#..", "pelo": "..", ...}, "donde": [x, y, z]}],\n'
               ' "tomas": [{"n": 1, "movimiento": "acercar|alejar|lateral|orbitar|subir|seguir|fija", "sujeto": "nombre",'
               ' "distancia": 4, "lado": 0, "que_pasa": "qué se mueve o cambia en la toma", "temblor": false}],\n'
               ' "rotulos": [{"tipo": "cifra|lugar|sello|reloj|pregunta", "texto": "..", "unidad": "..", "desde": s, "hasta": s,'
               ' "de": 180, "a": 87, "opciones": ["A ..", "B .."]}]}\n'
               "Reglas de los rótulos: cifras de la voz como 'cifra' (texto corto: «918», unidad «muertos»), el lugar real "
               "como 'lugar' al presentarlo, como mucho un 'sello' en la palabra más fuerte, 'reloj' solo si el guion "
               "tiene una cuenta atrás (de/a en segundos del reloj), 'pregunta' al final solo si el guion cierra con una "
               "elección A/B. Uno a la vez, cada uno 1,5 a 3 s, en el segundo en que la voz lo dice. Una entrada en "
               "'tomas' por cada toma del plan, en orden.")
    try:
        return claude.json("Eres el director de escena del estudio: planificas antes de animar. Concreto y realista.",
                           usuario, max_tokens=5000)
    except Exception as e:  # noqa: BLE001
        print("Plano de la escena no disponible:", str(e)[:200])
        return {}


def _codigo(texto: str) -> str:
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", texto, re.S)
    return (m.group(1) if m else texto).strip() + "\n"


def _blender(escena: Path, salida: Path, extra: list[str], tiempo: int = 1800) -> tuple[bool, str]:
    salida.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([BLENDER, "-b", "-noaudio", "--python-exit-code", "1", "-P", str(escena), "--",
                           "--salida", str(salida), *extra], capture_output=True, text=True, cwd=RAIZ, timeout=tiempo)
    log = "\n".join(l for l in (proc.stdout + proc.stderr).splitlines() if not l.startswith("Fra:"))
    return proc.returncode == 0, log[-3000:]


def _tomas(plan: dict, guion: dict, duracion: float) -> list[dict]:
    """Las tomas del montaje del bot en segundos absolutos, con lo que dice la voz y lo que se ve."""
    tomas = []
    for e, g in zip(plan["escenas"], guion["escenas"]):
        lista = e.get("tomas") or [{"inicio": 0, "tipo": "lugar"}]
        for k, t in enumerate(lista):
            ini = e["inicio"] + float(t.get("inicio", 0))
            fin = e["inicio"] + (float(lista[k + 1]["inicio"]) if k + 1 < len(lista) else e["duracion"])
            palabras = [p["w"] for p in e.get("palabras", []) if ini - 0.05 <= e["inicio"] + float(p["t"]) < fin]
            ve = t.get("ve") or g.get("visual", "")
            tomas.append({"inicio": round(ini, 2), "fin": round(min(fin, duracion), 2), "voz": " ".join(palabras),
                          "ve": f"{t.get('tipo', '')}, encuadre {t.get('encuadre', 'medio')}: {ve}"[:300]})
    return tomas


def _lamina(cuadros: Path, tomas: list, destino: Path) -> Path | None:
    from PIL import Image, ImageDraw
    fotos = sorted(cuadros.glob("f_*.jpg"))
    if not fotos:
        return None
    ancho, alto, cols = 180, 320, 6
    hoja = Image.new("RGB", (ancho * cols, alto * ((len(fotos) + cols - 1) // cols)), "white")
    d = ImageDraw.Draw(hoja)
    for k, f in enumerate(fotos):
        x, y = (k % cols) * ancho, (k // cols) * alto
        hoja.paste(Image.open(f).convert("RGB").resize((ancho, alto)), (x, y))
        d.rectangle([x, y, x + 30, y + 20], fill="black")
        d.text((x + 5, y + 4), str(k + 1), fill="yellow")
    hoja.save(destino, "JPEG", quality=82)
    return destino


def _revisar(claude, codigo: str, tomas: list, lamina: Path) -> str | None:
    """Una llamada: Claude mira la vista previa (un cuadro por toma) y devuelve parches para lo que no se
    entiende o se ve mal. None si está bien o no se pudo."""
    from .claude import imagen
    contenido = [
        {"type": "text", "text": (
            "Vista previa del video (un cuadro del medio de cada toma, en baja calidad; la luz y el detalle final "
            "serán mejores). Tomas:\n" + "\n".join(f"{k + 1}. {t['voz']} — {t['ve'][:120]}" for k, t in enumerate(tomas))
            + "\n\nRevisa como un espectador en el celular: ¿se reconoce el sujeto de cada toma?, ¿está iluminado "
              "(nada de siluetas ni negros)?, ¿algo tapa la cámara?, ¿el encuadre es cercano y vertical?, ¿muestra lo "
              "que dice la voz? Si todo está bien, devuelve cambios vacíos.")},
        imagen(lamina),
        {"type": "text", "text": "Este es el script:\n```python\n" + codigo + "\n```\n"
                                 'Devuelve JSON: {"problemas": ["..."], "cambios": [{"buscar": "trozo EXACTO que aparece una '
                                 'sola vez", "reemplazar": "versión nueva"}]}'},
    ]
    try:
        r = claude.json("Eres el director de fotografía del estudio. Exigente y preciso; cambios mínimos.",
                        contenido, modelo=claude.modelo_escenas, max_tokens=6000)
    except Exception as e:  # noqa: BLE001
        print("Revisión de la vista previa no disponible:", str(e)[:200])
        return None
    print("Revisión:", r.get("problemas"))
    nuevo, hechos = codigo, 0
    for c in r.get("cambios") or []:
        b, p = c.get("buscar"), c.get("reemplazar")
        if isinstance(b, str) and isinstance(p, str) and b.strip() and nuevo.count(b) == 1:
            nuevo = nuevo.replace(b, p, 1)
            hechos += 1
    return nuevo if hechos else None


# ---------------------------------------------------------------- subtítulos (estilo de los virales)
def _ass(palabras: list[dict], duracion: float, destino: Path, resalte: str = "&H00FFFFFF&"):
    """Subtítulos arriba: grupos de 2 a 4 palabras; la que se dice en blanco y el resto en gris."""
    def t(s):
        s = max(0.0, s)
        return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"
    cab = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
           "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
           "MarginR, MarginV, Encoding\n"
           "Style: Sub,DejaVu Sans,76,&H00FFFFFF,&H00FFFFFF,&H00141414,&H64000000,1,0,0,0,100,100,0,0,1,5,2,8,60,60,330,1\n\n"
           "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    grupos, actual = [], []
    for p in palabras:
        actual.append(p)
        if len(actual) >= 3 or str(p["w"]).endswith((".", ",", "?", "!", ":")):
            grupos.append(actual)
            actual = []
    if actual:
        grupos.append(actual)
    lineas = []
    for g in grupos:
        for k, p in enumerate(g):
            ini = float(p["t"])
            fin = float(g[k + 1]["t"]) if k + 1 < len(g) else min(duracion, ini + max(0.35, float(p.get("d", 0.4))) + 0.25)
            texto = " ".join(("{\\c" + resalte + "}" if j == k else "{\\c&H00A8A8A8&}") + str(q["w"]).replace("{", "")
                             for j, q in enumerate(g))
            lineas.append(f"Dialogue: 0,{t(ini)},{t(fin)},Sub,,0,0,0,,{texto}")
    destino.write_text(cab + "\n".join(lineas) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 1. preparar
def preparar(canal: str | None = None):
    from .claude import Claude
    from .director import elegir_tema, sortear_estilo
    from .guionista import escribir_guion, pulir_gancho, verificar_guion
    from .lienzo import datos_voz
    from .producir import armar_plan
    from .voz import narrar_guion

    if canal:
        config.usar_canal(canal)
    cfg = cargar_config(canal)
    shutil.rmtree(CARPETA, ignore_errors=True)
    CARPETA.mkdir(parents=True, exist_ok=True)
    claude = Claude()
    telegram.mensaje("Prueba de video con Blender: elijo el tema y escribo el guion…")
    estilo = sortear_estilo(cfg)
    tema = elegir_tema(claude, cfg, estilo)
    guion = verificar_guion(claude, pulir_gancho(claude, cfg, escribir_guion(claude, cfg, tema, estilo)))
    guion["escenas"] = guion["escenas"][: cfg["produccion"]["escenas_max"]]
    (CARPETA / "guion.json").write_text(json.dumps(guion, ensure_ascii=False, indent=1), encoding="utf-8")

    tiempos = narrar_guion(guion, cfg, CARPETA / "voz", PUBLICO)
    audio = PUBLICO / tiempos["A"]["audio"]
    shutil.copy(audio, CARPETA / ("voz" + audio.suffix))
    datos = datos_voz(tiempos["A"])
    duracion = float(datos["duracion"])
    plan = armar_plan(cfg, tiempos["A"], [f"Escena{i}" for i in range(len(guion["escenas"]))], guion, estilo, "A")
    tomas = _tomas(plan, guion, duracion)
    _ass(datos["palabras"], duracion, CARPETA / "subtitulos.ass")

    plano = _plano(claude, cfg, guion, tomas, duracion)
    (CARPETA / "plano.json").write_text(json.dumps(plano, ensure_ascii=False, indent=1), encoding="utf-8")
    rotulos = [r for r in (plano.get("rotulos") or []) if isinstance(r, dict)]
    system = _system()
    pedido = (_pedido(cfg, guion, tomas, duracion) + "\n\nPLANO DE LA ESCENA (síguelo):\n"
              + json.dumps({k: v for k, v in plano.items() if k != "rotulos"}, ensure_ascii=False, indent=1))
    codigo = _codigo(claude.texto(system, pedido, modelo=claude.modelo_escenas, max_tokens=20000))
    escena = CARPETA / "escena.py"
    cuadros = ",".join(str(1 + int(round((t["inicio"] + t["fin"]) / 2 * FPS))) for t in tomas)
    previa = CARPETA / "previa"
    ok, log = False, ""
    for intento in range(3):  # probar con una vista previa; si falla, Claude lo corrige
        escena.write_text(codigo, encoding="utf-8")
        shutil.rmtree(previa, ignore_errors=True)
        ok, log = _blender(escena, previa, ["--calidad", "previa", "--cuadros", cuadros])
        if ok and list(previa.glob("f_*.jpg")):
            break
        print("La escena no corre; la corrijo:", log[-800:])
        codigo = _codigo(claude.texto(system, pedido + "\n\nEsta versión falló en Blender:\n```python\n" + codigo
                                      + "\n```\nError:\n" + log[-2500:] + "\nCorrígela y devuelve el script completo.",
                                      modelo=claude.modelo_escenas, max_tokens=20000))
    if not ok:
        raise RuntimeError("La escena de Blender no corrió tras 3 intentos:\n" + log[-1200:])

    lamina = _lamina(previa, tomas, CARPETA / "previa.jpg")
    if lamina:
        nuevo = _revisar(claude, codigo, tomas, lamina)
        if nuevo:
            escena.write_text(nuevo, encoding="utf-8")
            ok2, log2 = _blender(escena, CARPETA / "previa2", ["--calidad", "previa", "--cuadros", cuadros.split(",")[0]])
            if ok2:
                codigo = nuevo
                print("Vista previa corregida por Claude")
            else:
                escena.write_text(codigo, encoding="utf-8")
                print("La corrección no corrió; sigo con la versión anterior:", log2[-400:])
        try:
            telegram.foto(lamina, f"Vista previa de «{guion['titulo']}» ({len(tomas)} tomas). "
                                  "Ahora renderizo en varias máquinas.")
        except Exception as e:  # noqa: BLE001
            print("No pude mandar la vista previa:", e)

    info = {"titulo": guion["titulo"], "tema": tema.get("tema", ""), "duracion": duracion,
            "cuadros": int(round(duracion * FPS)), "tomas": len(tomas), "audio": "voz" + audio.suffix,
            "cortes": [t["inicio"] for t in tomas], "rotulos": rotulos}
    (CARPETA / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Listo para renderizar:", info)
    return info


# ---------------------------------------------------------------- 2. unir
def unir(cuadros: str = "cuadros"):
    info = json.loads((CARPETA / "info.json").read_text(encoding="utf-8"))
    carpeta = RAIZ / cuadros
    hechos = sorted(carpeta.glob("f_*.jpg"))
    if not hechos:
        telegram.mensaje("La prueba de video con Blender no generó cuadros: revisa el paso de render.")
        return
    from . import capa_grafica, render
    crudo, armado, final = CARPETA / "crudo.mp4", CARPETA / "armado.mp4", CARPETA / "video.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-start_number", "1",
                    "-i", str(carpeta / "f_%04d.jpg"), "-vf", "scale=1080:1920:flags=lanczos,format=yuv420p",
                    "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", str(crudo)], check=True)
    # rótulos, subtítulos, voz y efectos de sonido encima (como los virales); luego música y volumen de redes
    capa_grafica.aplicar(crudo, CARPETA / info["audio"], info.get("rotulos") or [], info.get("cortes") or [],
                         armado, CARPETA / "capa", CARPETA / "subtitulos.ass")
    try:
        render.preparar_para_facebook(armado, final, render.elegir_musica(config.PUBLICO / "musica", 0), 0.14)
    except Exception as e:  # noqa: BLE001
        print("Sin pulido final de audio:", e)
        shutil.copy(armado, final)
    tiempos = []
    for f in carpeta.glob("tiempo_*.json"):
        try:
            tiempos.append(json.loads(f.read_text()))
        except ValueError:
            pass
    lento = max((t.get("segundos", 0) for t in tiempos), default=0)
    texto = (f"Prueba de video completo con Blender: «{info['titulo']}»\n"
             f"{info['tomas']} tomas, {info['duracion']:.0f} s, {len(hechos)} de {info['cuadros']} cuadros. "
             f"Render: la máquina más lenta tardó {lento // 60} min {lento % 60} s. No se publicó.")
    telegram.video(final, texto)
    print(texto)


if __name__ == "__main__":
    paso = sys.argv[1] if len(sys.argv) > 1 else "preparar"
    try:
        if paso == "preparar":
            preparar(sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else None)
        elif paso == "unir":
            unir()
    except Exception as e:  # noqa: BLE001
        telegram.aviso_seguro(f"La prueba de video con Blender falló en «{paso}»: {type(e).__name__}: {str(e)[:1200]}")
        raise
