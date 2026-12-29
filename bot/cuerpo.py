"""Bot del cuerpo humano: videos explicativos de ~1 minuto hechos con Blender.

Usa la misma lógica del bot explicativo (tema, aprendizajes, gancho, verificación con fuentes, voz de
Gemini y Telegram), pero Claude NO modela: solo escribe el guion y elige tomas de una biblioteca 3D ya
hecha (blender/cuerpo). El render se reparte entre varias máquinas y no gasta tokens.

  python -m bot.cuerpo preparar     tema + guion + voz + plan de tomas   -> salida/cuerpo/
  python -m bot.cuerpo unir CARPETA cuadros + voz + textos + sonido      -> salida/cuerpo/video.mp4 y Telegram
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from . import config

CANAL = "cuerpo"
FPS = 24
BIBLIOTECA = config.RAIZ / "blender" / "cuerpo"
TRABAJO = config.SALIDA / "cuerpo"
TEMA_MANUAL = os.environ.get("TEMA_CUERPO", "").strip()


def catalogo() -> dict:
    return json.loads((BIBLIOTECA / "catalogo.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- guion
def escribir_guion(claude, cfg: dict, tema: dict, estilo: dict) -> dict:
    """Guion y tomas en una sola llamada (el del bot ilustrado pide mucho dibujo que aquí no hace falta)."""
    from . import aprendizaje, habilidades
    from .equipo import profesional
    from .guionista import guia_del_nicho
    from .ritmo_voz import real
    p, canal = cfg["produccion"], cfg["canal"]
    ritmo = real(float(p.get("palabras_por_segundo", 2.5)))
    minimo, maximo = int(p["duracion_min"] * ritmo), int(p["duracion_max"] * ritmo)
    system = (profesional("guionista") + "Eres guionista de videos cortos para Facebook Reels en "
              f"{canal['idioma']}. Cuentas cómo funciona el cuerpo humano como un viaje: frases cortas, ritmo natural "
              "y asombro. Cada dato es cierto y tiene fuente confiable: investiga antes de escribir.")
    tomas = "\n".join(f"- {k}: {v}" for k, v in catalogo().items())
    usuario = f"""Tema: {tema['tema']}
Ángulo: {tema.get('angulo', '')}
Gancho propuesto: {tema.get('gancho', '')}
Tipo de gancho: {estilo.get('tipo_gancho', '')}
Formato: {estilo.get('estructura', '')}
{aprendizaje.texto_lecciones()}{habilidades.bloque(cfg, "guion")}{guia_del_nicho(cfg)}
BIBLIOTECA DE TOMAS 3D (son las ÚNICAS imágenes que existen; escribe el guion para lo que se puede ver aquí):
{tomas}

Reglas:
- Entre {minimo} y {maximo} palabras en total, en 9 a 13 escenas. Cada escena, una idea de 3 a 6 segundos.
- La primera frase ES el gancho (6 a 12 palabras), sin saludo; promete algo que solo se cobra al final.
- Una sola historia con orden: cada escena lleva a la siguiente. Una vuelta de tuerca a mitad del video.
- La respuesta prometida se entrega antes del final, y la última frase se encadena con la primera.
- Explica cómo funciona, NUNCA qué es bueno o malo para la salud: sin consejos, enfermedades ni riesgos.
- Nombres técnicos solo si los explicas en la misma frase. Números escritos como se pronuncian.
- "tomas": 2 a 4 por escena, una cada 1,5 a 2 segundos de voz. "desde" es la palabra exacta de la voz donde
  entra esa toma (la primera entra con la escena). La toma muestra LO QUE SE DICE en ese momento; si nada
  encaja del todo, usa la del órgano del que se habla. No repitas la misma toma dos veces seguidas y usa cada
  una como mucho 2 veces en el video. Empieza por la más llamativa.
- "concepto": 1 a 4 palabras dichas TAL CUAL en la voz de esa escena (texto grande en pantalla).

Devuelve JSON:
{{"titulo": "máx. 60 caracteres", "descripcion": "1 a 2 frases", "portada": "3 A 6 PALABRAS",
 "pregunta_comentarios": "pregunta corta", "hashtags": ["3 a 5, específicos"],
 "datos_clave": [{{"dato": "...", "fuente": "url"}}],
 "escenas": [{{"voz": "...", "concepto": "...", "palabra_clave": "palabra de la voz", "visual": "qué se ve",
   "tono_voz": "in English, how it is acted",
   "tomas": [{{"desde": "palabra", "toma": "corazon.frente"}}]}}]}}"""
    return claude.json(system, usuario, max_tokens=7000, web=True)


# ---------------------------------------------------------------- plan de tomas (sin Claude)
def _norm(s) -> str:
    s = unicodedata.normalize("NFD", str(s).lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in s if unicodedata.category(c) != "Mn"))


_PISTAS = [("sinapsis", "sinaps mensajer quimic neurotrans conexion"), ("neurona", "neuron impuls electric senal nervio"),
           ("cerebro", "cerebr memoria recuerd piens decid mente"), ("oido", "oido sonido oye oir escuch ruido"),
           ("ojo", "ojo pupila iris vista luz mir ves"), ("pulmon", "pulmon aire respir oxigen alveol"),
           ("corazon", "corazon latid late bombea"), ("sangre", "sangre globulo arteria vena"),
           ("estomago", "estomag acido trag bocado comida"), ("intestino", "intestin nutrient vellosidad absorb"),
           ("defensa", "bacteri defens microb invasor"), ("adn", "adn gen letras instruccion"),
           ("celula", "celula mitocondri energia nucleo"), ("hueso", "hueso medula esquelet"),
           ("musculo", "muscul fibra fuerza mueve contrae"), ("piel", "piel pelo sudor tacto poro")]


def _por_palabras(texto: str, cat: dict, anterior: str) -> str:
    """Toma de respaldo cuando la pedida no existe: el órgano que se nombra, o el de la toma anterior."""
    t = [_norm(x) for x in texto.split()]
    for escena, pistas in _PISTAS:
        if any(w.startswith(q) for q in pistas.split() for w in t):
            return next(k for k in cat if k.startswith(escena + "."))
    return anterior or "neurona.red"


def _otra_vista(toma: str, cat: dict, usos: dict) -> str:
    """Otra cámara de la misma escena, la menos usada."""
    escena = toma.split(".")[0]
    otras = [k for k in cat if k.startswith(escena + ".") and k != toma]
    return min(otras, key=lambda k: usos.get(k, 0)) if otras else toma


def planear(guion: dict, tiempos: dict, cfg: dict, cat: dict | None = None) -> dict:
    """Convierte las tomas del guion en cuadros exactos según la voz real. Total, siempre rellena todo."""
    cat = cat or catalogo()
    p = cfg["produccion"]
    corta, larga = float(p.get("toma_min", 1.2)), float(p.get("toma_max", 2.1))
    cortes = []  # (segundo, toma pedida, ¿abre escena?)
    anterior = ""
    for esc, t in zip(guion["escenas"], tiempos["escenas"]):
        palabras = t.get("palabras") or []
        pedidas = [x for x in (esc.get("tomas") or []) if isinstance(x, dict)] or [{}]
        desde, k0 = t["inicio"], 0
        for i, x in enumerate(pedidas):
            toma = str(x.get("toma", "")).strip().lower()
            if toma not in cat:
                toma = _por_palabras(esc.get("voz", ""), cat, anterior)
            if i:
                buscada = _norm(x.get("desde", "").split()[0] if str(x.get("desde", "")).split() else "")
                hallada = next((k for k in range(k0 + 1, len(palabras)) if buscada and _norm(palabras[k]["w"]) == buscada), None)
                if hallada is None:  # la palabra cambió al corregir el guion: se reparte por igual
                    desde = max(desde + .05, t["inicio"] + t["duracion"] * i / len(pedidas))
                else:
                    k0, desde = hallada, t["inicio"] + float(palabras[hallada]["t"])
            cortes.append((desde, toma, i == 0)); anterior = toma
    total = float(tiempos["total"])
    cortes.sort(key=lambda c: c[0])
    cortes[0] = (0.0, cortes[0][1], True)
    limpios = [cortes[0]]
    for c in cortes[1:]:  # nada de tomas relámpago
        if c[0] - limpios[-1][0] >= corta * .75 and total - c[0] >= corta * .6:
            limpios.append(c)
        elif c[2] and not limpios[-1][2] and total - c[0] >= corta * .6:
            limpios[-1] = c  # manda la toma que abre la escena nueva
    usos, tomas = {}, []
    fin_total = max(1, round(total * FPS))
    for i, (ini, toma, _) in enumerate(limpios):
        a = round(ini * FPS)
        b = round(limpios[i + 1][0] * FPS) if i + 1 < len(limpios) else fin_total
        partes = max(1, -(-(b - a) // int(larga * FPS)))
        for j in range(partes):
            x, y = a + (b - a) * j // partes, a + (b - a) * (j + 1) // partes
            t = toma if j == 0 else _otra_vista(tomas[-1]["_id"], cat, usos)
            if tomas and t == tomas[-1]["_id"]:
                t = _otra_vista(t, cat, usos)
            n = usos.get(t, 0); usos[t] = n + 1
            escena, vista = t.split(".")
            tomas.append({"_id": t, "escena": escena, "vista": vista, "inicio": x, "cuadros": y - x,
                          "inversa": n % 2 == 1, "desfase": round(n * 1.37, 2)})
    assert sum(t["cuadros"] for t in tomas) == fin_total
    return {"fps": FPS, "cuadros": fin_total, "tomas": tomas}


def textos(guion: dict, tiempos: dict, cfg: dict) -> list:
    """Textos en pantalla: [{t0, t1, texto}] en segundos."""
    r, total = [], float(tiempos["total"])
    for esc, t in zip(guion["escenas"], tiempos["escenas"]):
        ps, fin = t.get("palabras") or [], t["inicio"] + t["duracion"]
        if cfg["produccion"].get("texto") == "palabras":
            for k in range(0, len(ps), 3):
                a = t["inicio"] + float(ps[k]["t"])
                b = t["inicio"] + float(ps[k + 3]["t"]) if k + 3 < len(ps) else fin
                r.append({"t0": a, "t1": min(b, total), "texto": " ".join(p["w"] for p in ps[k:k + 3])})
        elif esc.get("concepto"):
            c = [_norm(w) for w in esc["concepto"].split()]
            ws = [_norm(p["w"]) for p in ps]
            k = next((i for i in range(len(ws)) if ws[i:i + len(c)] == c), None)
            a = t["inicio"] + (float(ps[k]["t"]) if k is not None else .15)
            r.append({"t0": a, "t1": min(max(a + 1.2, min(fin, a + 2.6)), total), "texto": str(esc["concepto"])})
    for x, y in zip(r, r[1:]):
        x["t1"] = min(x["t1"], y["t0"])
    return r


# ---------------------------------------------------------------- pasos
def preparar():
    config.usar_canal(CANAL)
    cfg = config.cargar_config(CANAL)
    from . import telegram
    from .claude import Claude
    from .director import elegir_tema, sortear_estilo
    from .guionista import pulir_gancho, verificar_guion
    from .memoria import guardar_memoria, memoria
    from .producir import _hashtags
    from .voz import narrar_guion
    shutil.rmtree(TRABAJO, ignore_errors=True)
    TRABAJO.mkdir(parents=True)
    config.PUBLICO.mkdir(parents=True, exist_ok=True)
    claude = Claude()
    if not TEMA_MANUAL:
        # Igual que el bot explicativo: fórmulas que se repiten en los virales del nicho (cada 2 semanas) y
        # los virales que mandaste por Telegram. Si algo falla, el video sigue con lo que haya.
        from . import formulas, virales
        for nombre, paso in (("fórmulas", lambda: formulas.investigar(cfg, claude)),
                             ("virales enviados", lambda: virales.preparar(cfg, claude=claude))):
            try:
                paso()
            except Exception as e:  # noqa: BLE001
                if type(e).__name__ == "LimiteDeSuscripcion":
                    raise
                print(f"Sin {nombre}:", str(e)[:200])
    estilo = sortear_estilo(cfg)
    estilo["tendencia"] = False
    tema = ({"tema": TEMA_MANUAL, "angulo": "", "subtema": ""} if TEMA_MANUAL else elegir_tema(claude, cfg, estilo))
    origen = f"\nTema viral en el que se apoya: «{tema['inspirado_en']}»" if tema.get("inspirado_en") else ""
    print("Tema:", tema["tema"], origen)
    guion = verificar_guion(claude, pulir_gancho(claude, cfg, escribir_guion(claude, cfg, tema, estilo)))
    tiempos = narrar_guion(guion, cfg, TRABAJO / "voz", config.PUBLICO)["A"]
    shutil.copy(config.PUBLICO / tiempos["audio"], TRABAJO / "voz.wav")
    try:
        from . import ritmo_voz
        ritmo_voz.anotar(guion, float(tiempos["total"]))
    except Exception as e:  # noqa: BLE001
        print("Ritmo de voz no anotado:", e)
    plan = planear(guion, tiempos, cfg)
    plan["textos"] = textos(guion, tiempos, cfg)
    plan["titulo"] = guion["titulo"]
    plan["descripcion"] = "\n\n".join(x for x in (guion.get("descripcion", "").strip(),
                                                  (guion.get("pregunta_comentarios") or "").strip(),
                                                  " ".join(_hashtags(guion, cfg))) if x)
    (TRABAJO / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    (TRABAJO / "guion.json").write_text(json.dumps(guion, ensure_ascii=False, indent=1), encoding="utf-8")
    items = memoria()  # para no repetir tema
    ahora = datetime.now(timezone.utc)
    items.append({"id": ahora.strftime("%Y%m%d-%H%M"), "fecha": ahora.strftime("%Y-%m-%d"), "titulo": guion["titulo"],
                  "tema": tema["tema"], "subtema": tema.get("subtema", ""), "nicho_origen": tema.get("nicho_origen", ""), "estructura": estilo["estructura"],
                  "paleta": estilo["paleta"], "tipo_gancho": estilo["tipo_gancho"], "gancho": guion["escenas"][0]["voz"],
                  "duracion": tiempos["total"], "video_fb": "", "metricas": {}})
    guardar_memoria(items)
    print(f"{plan['cuadros']} cuadros en {len(plan['tomas'])} tomas; {claude.llamadas} llamadas a Claude")
    telegram.aviso_seguro(f"Cuerpo humano: guion y voz listos («{guion['titulo']}», {tiempos['total']:.0f} s). "
                          "Ahora se dibuja en Blender; te mando el video cuando termine." + origen)


def unir(cuadros: Path, enviar: bool = True) -> Path:
    from .cuerpo_montaje import montar
    plan = json.loads((TRABAJO / "plan.json").read_text(encoding="utf-8"))
    final = montar(plan, cuadros, TRABAJO / "voz.wav", TRABAJO)
    if enviar:
        config.usar_canal(CANAL)
        from . import telegram
        telegram.video(final, f"Cuerpo humano (no publicado): «{plan['titulo']}»\n\n{plan['descripcion']}"[:1000])
    return final


if __name__ == "__main__":
    paso = sys.argv[1] if len(sys.argv) > 1 else ""
    if paso not in ("preparar", "unir"):
        sys.exit(__doc__)
    try:
        preparar() if paso == "preparar" else unir(Path(sys.argv[2]))
    except Exception as e:  # noqa: BLE001
        from . import telegram
        telegram.aviso_seguro(f"El video del cuerpo humano falló al {paso}: {type(e).__name__}: {str(e)[:400]}")
        raise
