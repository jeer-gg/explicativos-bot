"""Motor «cuerpo»: la única diferencia con los demás videos del bot es cómo se hacen las imágenes.

Todo lo demás (temas virales, lecciones, series, gancho, verificación, voz, control de calidad, puntaje viral,
horarios y publicación) es el bot de siempre (producir.py). Aquí Claude NO dibuja: al escribir el guion elige
tomas de una biblioteca 3D ya hecha (blender/cuerpo). El render se reparte entre varias máquinas de GitHub
(.github/workflows/cuerpo.yml) y no gasta tokens.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path

from . import config

FPS = 24
BIBLIOTECA = config.RAIZ / "blender" / "cuerpo"
WORKFLOW = "cuerpo.yml"


def catalogo() -> dict:
    return json.loads((BIBLIOTECA / "catalogo.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- guion
def escribir_guion(claude, cfg: dict, tema: dict, estilo: dict) -> dict:
    """Guion y tomas en una sola llamada (el del bot ilustrado pide mucho dibujo que aquí no hace falta)."""
    from . import aprendizaje, habilidades
    from .equipo import profesional
    from .guionista import _bloque_serie, guia_del_nicho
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
Formato ganador: {estilo.get('estructura', '')}
{_bloque_serie(tema, estilo, cfg)}{aprendizaje.texto_lecciones()}{habilidades.bloque(cfg, "guion")}{guia_del_nicho(cfg)}
BIBLIOTECA DE TOMAS 3D (son las ÚNICAS imágenes que existen; escribe el guion para lo que se puede ver aquí):
{tomas}

Reglas:
- Entre {minimo} y {maximo} palabras en total, en 9 a 13 escenas. Cada escena, una idea de 3 a 6 segundos.
- La primera frase ES el gancho (6 a 12 palabras), sin saludo; promete algo que solo se cobra al final.
- Una sola historia con orden: cada escena lleva a la siguiente. Una vuelta de tuerca a mitad del video.
- La respuesta prometida se entrega antes del final, y la última frase se encadena con la primera
  (salvo que arriba se pida una SERIE con otro final).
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


# ---------------------------------------------------------------- render en GitHub
def _gh(*args, intentos: int = 4) -> str:
    error = ""
    for i in range(intentos):
        r = subprocess.run(["gh", *args], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
        error = (r.stderr or r.stdout)[-400:]
        time.sleep(10 * (i + 1))
    raise RuntimeError(f"GitHub no respondió ({' '.join(args[:2])}): {error}")


def _buscar(nombre: str) -> dict | None:
    datos = json.loads(_gh("run", "list", "--workflow", WORKFLOW, "--limit", "40", "--json",
                           "databaseId,displayTitle,status,conclusion") or "[]")
    return next((r for r in datos if r["displayTitle"] == nombre), None)


def _lanzar(plan: dict, nombre: str, p: dict) -> None:
    tomas = [{k: t[k] for k in ("escena", "vista", "cuadros", "inversa", "desfase")} for t in plan["tomas"]]
    n = max(1, min(15, int(p.get("maquinas", 12))))  # 15 como mucho: deja sitio a Alofoke
    rama = os.environ.get("GITHUB_REF_NAME", "")
    _gh("workflow", "run", WORKFLOW, *(["--ref", rama] if rama else []), "-f", f"nombre={nombre}",
        "-f", "plan=" + json.dumps({"tomas": tomas}, separators=(",", ":")), "-f", f"partes={json.dumps(list(range(n)))}",
        "-f", f"n={n}", "-f", f"calidad={p.get('calidad_render', 'normal')}")


def dibujar(plan: dict, trabajo: Path, avance: dict, p: dict, latido=None, dormir=time.sleep) -> Path:
    """Reparte el render, espera a que termine y baja los cuadros. Si falla una máquina, la repite una vez."""
    huella = hashlib.sha1(json.dumps(plan["tomas"], sort_keys=True).encode()).hexdigest()[:10]
    nombre = f"Render cuerpo {huella}"
    if avance.get("render_cuerpo") != nombre or not _buscar(nombre):  # si se reanuda, no se repite lo ya dibujado
        _lanzar(plan, nombre, p)
        avance["render_cuerpo"] = nombre
        print(f"Render en marcha: {plan['cuadros']} cuadros, {len(plan['tomas'])} tomas")
    inicio, repetido, ultimo_latido = time.monotonic(), False, time.monotonic()
    limite = float(p.get("minutos_render", 90)) * 60
    while True:
        dormir(30)
        run = _buscar(nombre)
        if run and run["status"] == "completed":
            if run["conclusion"] == "success" or repetido:
                break
            print("Falló alguna máquina; repito solo esas")
            _gh("run", "rerun", str(run["databaseId"]), "--failed")
            repetido = True
            dormir(60)
        if time.monotonic() - inicio > limite:
            raise RuntimeError(f"El render no terminó en {limite / 60:.0f} minutos")
        if latido and time.monotonic() - ultimo_latido > 1200:
            latido(); ultimo_latido = time.monotonic()
    cuadros = trabajo / "cuadros"
    shutil.rmtree(cuadros, ignore_errors=True)
    _gh("run", "download", str(run["databaseId"]), "-D", str(trabajo / "bajado"))
    cuadros.mkdir(parents=True)
    for f in (trabajo / "bajado").rglob("t*.png"):  # cada máquina deja su carpeta
        shutil.move(str(f), str(cuadros / f.name))
    shutil.rmtree(trabajo / "bajado", ignore_errors=True)
    print(f"Render listo en {(time.monotonic() - inicio) / 60:.0f} min")
    return cuadros


def renderizar(cfg: dict, guion: dict, tiempos: dict, trabajo: Path, avance: dict, musica: Path | None = None,
               latido=None) -> Path:
    """Plan de tomas + render repartido + montaje. Devuelve el video terminado (A.mp4)."""
    from . import reanudar
    from .cuerpo_montaje import montar
    p = cfg["produccion"]
    plan = planear(guion, tiempos, cfg)
    plan["textos"] = textos(guion, tiempos, cfg)
    (trabajo / "plan_cuerpo.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    # Si el render falla (GitHub caído…), el próximo turno sigue desde aquí sin volver a gastar Claude; a la
    # tercera se suelta el video para no quedarse atascado.
    avance["intentos_render"] = int(avance.get("intentos_render", 0)) + 1
    reanudar._guardar(reanudar.EN_CURSO, {k: v for k, v in avance.items() if k != "reanudado"})
    try:
        cuadros = dibujar(plan, trabajo, avance, p, latido)
        final = montar(plan, cuadros, config.PUBLICO / tiempos["audio"], trabajo, musica, float(p.get("volumen_musica", .16)))
    except Exception:
        avance.pop("render_cuerpo", None)
        if avance["intentos_render"] >= 3:
            reanudar.terminar()
        else:
            reanudar._guardar(reanudar.EN_CURSO, {k: v for k, v in avance.items() if k != "reanudado"})
        raise
    shutil.rmtree(cuadros, ignore_errors=True)
    return final
