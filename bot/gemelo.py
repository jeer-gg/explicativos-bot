"""Versión gemela: cada video se publica también en otra página, en otro idioma.

Un solo guion y una sola animación salen en dos versiones (por ejemplo, español e inglés):
1. Claude traduce y adapta el guion (voz, portada, título, descripción, hashtags y textos en
   pantalla) al idioma de la página gemela. La versión marcada como "variada" lleva además un
   gancho y una portada distintos.
2. La voz de la página gemela narra el guion traducido (sus tiempos mandan, como siempre).
3. Los textos escritos dentro del código del video se traducen, y las anclas de cada toma pasan a
   la palabra equivalente de la nueva voz. La versión variada cambia un poco los colores.
4. Se graba, se iguala el volumen y se programa en la página gemela.

Orden de publicación: se alterna. Un video sale primero en un idioma y al día siguiente en el
otro; el video siguiente, al revés.
"""
from __future__ import annotations

import colorsys
import contextlib
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config


def ajustes(cfg: dict) -> dict:
    g = (cfg.get("gemelo") or {})
    return g if g.get("activo") and g.get("pagina") else {}


@contextlib.contextmanager
def en_pagina(canal: str):
    """Trabaja un rato en otra página (sus datos, su voz y sus secretos) y vuelve."""
    actual = config.CANAL
    config.usar_canal(canal)
    try:
        yield config.cargar_config(canal)
    finally:
        config.usar_canal(actual)


# ---------- orden de publicación ----------

def planear(cfg: dict, cuando: datetime | None, inicio: datetime) -> dict:
    """Decide a qué hora sale cada versión. Las dos salen el MISMO día: la propia en su horario y la
    gemela en el primer horario libre de su página después de que esté lista (si ese día ya no le
    queda horario, en el primero del día siguiente).

    Devuelve {"primero_gemelo": bool, "cuando": hora de la página propia, "cuando_gemelo": hora o None}.
    "cuando_gemelo" None = se calcula cuando la versión gemela esté lista."""
    from . import horarios
    g = ajustes(cfg)
    if not config.canal_listo(g["pagina"]):
        raise RuntimeError(f"la página gemela «{g['pagina']}» no tiene sus secretos de Facebook")
    if g.get("orden") != "gemelo_primero":
        return {"primero_gemelo": False, "cuando": cuando, "cuando_gemelo": None}
    with en_pagina(g["pagina"]) as cfg2:
        t_gemelo = horarios.proximo(cfg2, inicio)
    return {"primero_gemelo": True, "cuando": cuando, "cuando_gemelo": t_gemelo}


def _dia_siguiente(cfg: dict, momento: datetime) -> datetime:
    """Las 00:00 del día siguiente a `momento`, en la zona horaria de las publicaciones."""
    from .horarios import _zona
    local = momento.astimezone(_zona(cfg))
    return (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


def hora_segunda(cfg2: dict, primera: datetime | None) -> datetime:
    """La versión gemela sale el MISMO día que la original: el primer horario libre de su página en
    ese día (antes o después de la original). Si ese día ya no le queda horario libre, el siguiente."""
    from . import horarios
    from .horarios import _zona
    ahora = datetime.now(timezone.utc)
    if not primera or primera <= ahora:
        return horarios.proximo(cfg2, ahora)
    dia = primera.astimezone(_zona(cfg2)).replace(hour=0, minute=0, second=0, microsecond=0)
    return horarios.proximo(cfg2, max(ahora, dia.astimezone(timezone.utc)))


# ---------- traducción del guion ----------

_TEXTOS_ESCENA = ("voz", "rotulo", "concepto", "palabra_clave")
_TEXTOS_GUION = ("titulo", "descripcion", "portada", "pregunta_comentarios")


def traducir_guion(claude, guion: dict, cfg: dict, cfg2: dict, variar: bool) -> dict:
    idioma = cfg2["canal"]["idioma"]
    escenas = [{k: e.get(k, "") for k in _TEXTOS_ESCENA if e.get(k)} for e in guion["escenas"]]
    base = {k: guion.get(k, "") for k in _TEXTOS_GUION if guion.get(k)}
    base["hashtags"] = guion.get("hashtags", [])
    base["escenas"] = escenas
    variacion = ("\nVARIACIÓN: esta versión NO debe ser idéntica. Reescribe la PRIMERA escena (el gancho) con "
                 "otro arranque igual de fuerte (otro ángulo de la misma idea, que encaje con la escena 2) y "
                 "usa otra portada y otro título. El resto, fiel al original.") if variar else ""
    system = ("Eres adaptador y guionista de Reels virales. Adaptas guiones a otro idioma para que suenen "
              "escritos por un nativo, no traducidos: mismo sentido, mismo ritmo, mismos datos.")
    usuario = f"""Adapta este video a: {idioma}. Público: {cfg2['canal']['publico']}.
Reglas:
- Devuelve EXACTAMENTE {len(escenas)} escenas, en el mismo orden, cada una con los mismos campos.
- "voz": natural para un nativo, con un número de palabras parecido (±15 %), frases cortas.
  Los números se escriben como se dicen. Las unidades se pasan a las que usa ese público.
- "rotulo", "concepto" y "palabra_clave" tienen que ser palabras que se DICEN en la "voz" nueva
  de esa misma escena (el video los muestra justo cuando se dicen).
- "portada": 3 a 6 palabras en mayúsculas. "titulo": máximo 60 caracteres. "hashtags": del idioma nuevo.
- No cambies ningún dato, fecha ni nombre propio.{variacion}

Original (JSON):
{json.dumps(base, ensure_ascii=False, indent=1)}

Devuelve solo el JSON adaptado con la misma estructura."""
    nuevo = claude.json(system, usuario, max_tokens=8000)
    if len(nuevo.get("escenas") or []) != len(guion["escenas"]):
        raise RuntimeError("la traducción no devolvió las mismas escenas")
    salida = json.loads(json.dumps(guion, ensure_ascii=False))
    for k in _TEXTOS_GUION:
        if nuevo.get(k):
            salida[k] = nuevo[k]
    if isinstance(nuevo.get("hashtags"), list) and nuevo["hashtags"]:
        salida["hashtags"] = nuevo["hashtags"]
    for e, n in zip(salida["escenas"], nuevo["escenas"]):
        for k in _TEXTOS_ESCENA:
            if isinstance(n, dict) and n.get(k):
                e[k] = n[k]
    salida.pop("gancho_b", None)
    return salida


# ---------- traducción del código del video ----------

_ANCLA = re.compile(r"""desde\s*:\s*$""")
_NO_TEXTO = re.compile(r"^(#[0-9a-fA-F]{3,8}|rgba?\(.*|hsla?\(.*|\./.*|.*\.(js|png|jpg|otf|wav|mp3)|[\d\s.,%:-]*"
                       r"|.*\d+px.*|.*sans-serif.*|[a-z][a-zA-Z0-9_-]*)$")


def cadenas(codigo: str) -> list[dict]:
    """Recorre el código y devuelve cada cadena de texto con su posición: {ini, fin, q, texto, ancla}.

    Entiende comentarios, cadenas con comillas simples y dobles, y plantillas `...${...}...` (de las
    plantillas solo se toman las que no llevan ${}, que son texto fijo)."""
    salida, i, n = [], 0, len(codigo)
    pila = []  # profundidad de ${ } dentro de plantillas
    while i < n:
        c = codigo[i]
        if c == "/" and codigo[i:i + 2] == "//":
            j = codigo.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "/" and codigo[i:i + 2] == "/*":
            j = codigo.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if pila and c == "}":
            pila[-1] -= 1
            if pila[-1] == 0:
                pila.pop()
                i = _plantilla(codigo, i + 1, salida, pila)
                continue
        if pila and c == "{":
            pila[-1] += 1
        if c in "'\"":
            j = i + 1
            while j < n and codigo[j] != c:
                j += 2 if codigo[j] == "\\" else 1
            antes = codigo[max(0, i - 20):i]
            salida.append({"ini": i, "fin": j + 1, "q": c, "texto": codigo[i + 1:j],
                           "ancla": bool(_ANCLA.search(antes))})
            i = j + 1
            continue
        if c == "`":
            i = _plantilla(codigo, i + 1, salida, pila, inicio=i)
            continue
        i += 1
    return salida


def _plantilla(codigo, i, salida, pila, inicio=None):
    """Lee una plantilla desde i (después de ` o de }) hasta ` o ${. Devuelve la nueva posición."""
    n, j, partes = len(codigo), i, []
    while j < n and codigo[j] != "`":
        if codigo[j] == "\\":
            j += 2
            continue
        if codigo[j:j + 2] == "${":
            pila.append(1)
            return j + 2
        j += 1
    if inicio is not None:  # plantilla sin ${}: texto fijo
        salida.append({"ini": inicio, "fin": j + 1, "q": "`", "texto": codigo[inicio + 1:j], "ancla": False})
    return j + 1


_PAISES: set | None = None


def _paises() -> set:
    """Nombres de países de los mapas reales (world-atlas): son claves, no textos de pantalla."""
    global _PAISES
    if _PAISES is None:
        _PAISES = set()
        base = config.RAIZ / "lienzo" / "npm" / "node_modules" / "world-atlas"
        for archivo in ("countries-110m.json", "countries-50m.json"):
            try:
                topo = json.loads((base / archivo).read_text(encoding="utf-8"))
                _PAISES |= {g["properties"]["name"] for g in topo["objects"]["countries"]["geometries"]
                            if (g.get("properties") or {}).get("name")}
            except Exception:  # noqa: BLE001
                pass
    return _PAISES


def _es_texto(s: str) -> bool:
    s = s.strip()
    if len(s) < 2 or not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]", s):
        return False
    # íconos ('ph:rocket-fill') y países de los mapas reales ('Spain') no se traducen
    if re.fullmatch(r"[a-z0-9-]+:[a-z0-9-]+", s) or s in _paises():
        return False
    # modelos 3D de la biblioteca ('car-kit/truck') y nombres de animación ('walk', 'Run')
    if re.fullmatch(r"[a-z0-9._-]+/[A-Za-z0-9._ -]+", s):
        return False
    if _NO_TEXTO.match(s):
        # una sola palabra en minúsculas suele ser una clave interna ('medio', 'suave'), salvo en
        # mayúsculas o con acentos/ñ, que son textos de pantalla
        return bool(re.search(r"[ÁÉÍÓÚÑáéíóúñ]", s)) and " " not in s and len(s) > 3
    return True


def _citar(texto: str, q: str) -> str:
    """Escribe el texto como cadena JS. Respeta los \\n que ya vienen escritos como en el original."""
    t = texto.replace("\\n", "\n")
    t = t.replace("\\", "\\\\").replace(q, "\\" + q).replace("\n", "\\n")
    return q + t + q


def _normal(w: str) -> str:
    """Igual que normal() del motor: minúsculas, sin tildes, solo letras y números."""
    w = unicodedata.normalize("NFD", str(w).lower())
    w = "".join(ch for ch in w if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9ñ]", "", w)


def _tokens(guion: dict) -> list[tuple[int, str]]:
    """(escena, palabra) de toda la voz, en el mismo orden que las palabras que recibe el motor."""
    return [(i, w) for i, e in enumerate(guion["escenas"]) for w in str(e.get("voz", "")).split()]


def posiciones_anclas(originales: list, propuestas: list, guion: dict, guion2: dict) -> list:
    """Convierte cada ancla en el NÚMERO de palabra de la voz traducida donde debe cortar la toma.

    Antes se pasaba una palabra suelta en inglés y el motor la buscaba: si esa palabra salía antes,
    después o no salía, una toma se quedaba 20 segundos y las demás se amontonaban al final. Ahora se
    ubica la toma en el mismo punto de la historia: misma escena y misma posición relativa dentro de
    ella, afinada con la palabra que propone Claude si está cerca."""
    t1, t2 = _tokens(guion), _tokens(guion2)
    if not t1 or not t2:
        return [None] * len(originales)
    inicio2, largo2 = {}, {}
    for k, (e, _) in enumerate(t2):
        inicio2.setdefault(e, k)
        largo2[e] = largo2.get(e, 0) + 1
    inicio1, largo1 = {}, {}
    for k, (e, _) in enumerate(t1):
        inicio1.setdefault(e, k)
        largo1[e] = largo1.get(e, 0) + 1
    resultado, previa1, previa2 = [], 0, 0
    for n, ancla in enumerate(originales):
        buscada = _normal(str(ancla).split(" ")[0])
        # dónde corta en el original (mismo criterio que el motor: la siguiente que empieza igual)
        ix1 = next((k for k in range(previa1 + 1, len(t1)) if buscada and _normal(t1[k][1]).startswith(buscada)), None)
        if ix1 is None:
            resultado.append(None)
            continue
        previa1 = ix1
        esc = t1[ix1][0]
        if esc not in inicio2:
            resultado.append(None)
            continue
        rel = (ix1 - inicio1[esc]) / max(1, largo1[esc])
        esperado = inicio2[esc] + min(largo2[esc] - 1, round(rel * largo2[esc]))
        elegido = esperado
        prop = propuestas[n] if n < len(propuestas) and isinstance(propuestas[n], str) else ""
        objetivo = _normal(prop.strip().split(" ")[0]) if prop.strip() else ""
        if objetivo:
            candidatos = [k for k in range(inicio2[esc], inicio2[esc] + largo2[esc])
                          if _normal(t2[k][1]).startswith(objetivo)]
            if candidatos:
                cerca = min(candidatos, key=lambda k: abs(k - esperado))
                if abs(cerca - esperado) <= max(3, largo2[esc] // 3):
                    elegido = cerca
        elegido = max(elegido, previa2 + 1)
        if elegido >= len(t2):
            resultado.append(None)
            continue
        previa2 = elegido
        resultado.append(elegido)
    return resultado


def reanclar(codigo: str, codigo2: str, guion: dict, guion2: dict) -> str:
    """Pasa a número de palabra las anclas de un código ya traducido que todavía usa palabras."""
    orig = [c["texto"] for c in cadenas(codigo) if c["ancla"]]
    trad = [c for c in cadenas(codigo2) if c["ancla"]]
    if not orig or len(orig) != len(trad):
        return codigo2
    nuevas = posiciones_anclas(orig, [c["texto"] for c in trad], guion, guion2)
    piezas, pos = [], 0
    for c, n in zip(trad, nuevas):
        if n is None:
            continue
        piezas.append(codigo2[pos:c["ini"]])
        piezas.append(str(n))
        pos = c["fin"]
    piezas.append(codigo2[pos:])
    return "".join(piezas)


def traducir_codigo(claude, codigo: str, guion: dict, guion2: dict, cfg2: dict) -> str:
    """Traduce los textos de pantalla del archivo del video y mueve las anclas de las tomas."""
    todas = cadenas(codigo)
    anclas = [c for c in todas if c["ancla"]]
    textos = []
    for c in todas:
        if not c["ancla"] and _es_texto(c["texto"]) and c["texto"] not in textos:
            antes = codigo[max(0, c["ini"] - 8):c["ini"]].rstrip()
            if not antes.endswith(("import", "from")):
                textos.append(c["texto"])
    if not textos and not anclas:
        return codigo

    def escena_de(palabra):
        w = palabra.split(" ")[0]
        return next((i for i, e in enumerate(guion["escenas"])
                     if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", e.get("voz", ""), re.I)), None)

    lista_anclas = [{"ancla": a["texto"], "escena": escena_de(a["texto"])} for a in anclas]
    voces = [{"original": a.get("voz", ""), "nueva": b.get("voz", "")} for a, b in zip(guion["escenas"], guion2["escenas"])]
    system = "Traduces los textos que aparecen en pantalla en un video animado. Respondes solo JSON."
    usuario = f"""Idioma de destino: {cfg2['canal']['idioma']}.
Voz original y voz nueva de cada escena (en orden):
{json.dumps(voces, ensure_ascii=False, indent=1)}

1) "textos": tradúcelos en el mismo orden. Son textos que se ven en pantalla (títulos, rótulos, carteles,
   fichas, frases). Mantén mayúsculas/minúsculas, los saltos de línea (\\n) y un largo parecido. Si alguno
   NO es texto para el espectador (un nombre de color, una clave interna, una fuente), devuélvelo igual.
   Las frases de la voz original se reemplazan por la frase equivalente de la voz nueva.
   Si la voz nueva usa otras unidades (millas, pies, °F), los textos de pantalla usan LAS MISMAS que la
   voz: una unidad suelta ('km') pasa a la de la voz ('mi') y una cifra con unidad se convierte
   ('40.000 km' → '25,000 mi'), con el formato de números del idioma de destino.
2) "anclas": cada toma empieza cuando la voz dice su "ancla" (en la escena indicada). Para cada una, da la
   palabra de la voz NUEVA de esa escena donde debe empezar esa toma: una sola palabra, tal como está
   escrita en la voz nueva.

Textos: {json.dumps(textos, ensure_ascii=False)}
Anclas: {json.dumps(lista_anclas, ensure_ascii=False)}

JSON: {{"textos": ["..."], "anclas": ["..."]}}"""
    r = claude.json(system, usuario, max_tokens=8000)
    trad = r.get("textos") or []
    palabras_nuevas = r.get("anclas") or []
    nuevas = posiciones_anclas([a["texto"] for a in anclas], palabras_nuevas, guion, guion2)
    mapa = ({o: t for o, t in zip(textos, trad) if isinstance(t, str) and t.strip()}
            if len(trad) == len(textos) else {})
    if textos and not mapa:
        print("La traducción de los textos de pantalla no cuadró; quedan como estaban")
    piezas, pos, k = [], 0, 0
    for c in todas:
        nuevo = None
        if c["ancla"]:
            if k < len(nuevas) and nuevas[k] is not None:
                # número de palabra exacto: la toma corta en el mismo punto de la historia
                piezas.append(codigo[pos:c["ini"]])
                piezas.append(str(nuevas[k]))
                pos = c["fin"]
            elif k < len(palabras_nuevas) and isinstance(palabras_nuevas[k], str) and palabras_nuevas[k].strip():
                nuevo = re.sub(r"[^\w'’-]", "", palabras_nuevas[k].strip().split(" ")[0]) or None
            k += 1
            if nuevo is None:
                continue
        elif c["texto"] in mapa:
            nuevo = mapa[c["texto"]]
        if nuevo is None:
            continue
        piezas.append(codigo[pos:c["ini"]])
        if c["q"] == "`":
            piezas.append("`" + nuevo.replace("\\", "\\\\").replace("`", "'").replace("${", "$ {") + "`")
        else:
            piezas.append(_citar(nuevo, c["q"]))
        pos = c["fin"]
    piezas.append(codigo[pos:])
    return "".join(piezas)


def variar_colores(codigo: str, grados: float = 14.0) -> str:
    """Gira un poco el tono de los colores con color (no toca negros, blancos ni grises)."""
    def girar(m):
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
        if ss < 0.18 or ll < 0.12 or ll > 0.93:
            return m.group(0)
        r, g, b = colorsys.hls_to_rgb((hh + grados / 360) % 1, ll, ss)
        return "#" + "".join(f"{round(x * 255):02X}" for x in (r, g, b))
    return re.sub(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", girar, codigo)


# ---------- la versión completa ----------

def hacer(claude, cfg: dict, guion: dict, codigo: str, info: dict, trabajo: Path, primera: datetime | None,
          cuando_gemelo: datetime | None, publicar_video: bool = True, guardado: dict | None = None,
          al_traducir=None) -> dict:
    """Crea la versión gemela, la publica (o programa) en la otra página y devuelve un resumen.
    publicar_video=False (videos de prueba): solo la hace y devuelve la ruta, sin publicar nada."""
    from . import lienzo, render, telegram
    from .config import RAIZ, PUBLICO
    from .voz import narrar_guion
    g = ajustes(cfg)
    pagina = g["pagina"]
    variar = bool(g.get("variar", True))
    carpeta = trabajo / f"gemelo_{pagina}"
    carpeta.mkdir(parents=True, exist_ok=True)
    with en_pagina(pagina) as cfg2:
        etiqueta = cfg2["canal"].get("etiqueta", pagina)
        guardado = guardado or {}
        # Lo que ya tradujo Claude en un intento anterior no se repite: solo se rehace la voz (Gemini)
        guion2 = guardado.get("guion2") or traducir_guion(claude, guion, cfg, cfg2, variar)
        if al_traducir and not guardado.get("guion2"):
            al_traducir({"guion2": guion2})
        (carpeta / "guion.json").write_text(json.dumps(guion2, ensure_ascii=False, indent=1), encoding="utf-8")
        tiempos2 = narrar_guion(guion2, cfg2, carpeta / "voz", PUBLICO)
        codigo2 = guardado.get("codigo2")
        if codigo2:  # traducciones guardadas con anclas de palabra suelta: se corrigen sin gastar Claude
            codigo2 = reanclar(codigo, codigo2, guion, guion2)
        if not codigo2:
            codigo2 = traducir_codigo(claude, codigo, guion, guion2, cfg2)
            if variar:
                codigo2 = variar_colores(codigo2, float(g.get("giro_color", 14)))
            if al_traducir:
                al_traducir({"codigo2": codigo2})
        datos = lienzo.datos_voz(tiempos2["A"])
        error = lienzo.probar(datos, codigo2)
        if error and variar:  # si el cambio de colores rompió algo, sin él
            codigo2 = traducir_codigo(claude, codigo, guion, guion2, cfg2)
            error = lienzo.probar(datos, codigo2)
        if error:
            raise RuntimeError("la versión traducida no se dibuja: " + error[:300])
        (carpeta / "video.js").write_text(codigo2, encoding="utf-8")
        crudo, final = carpeta / "crudo.mp4", carpeta / "A.mp4"
        lienzo.renderizar(codigo2, tiempos2["A"], carpeta, crudo)
        from .memoria import estado, guardar_estado, memoria
        pista = render.elegir_musica(PUBLICO / "musica", len(memoria()) + (1 if variar else 0))
        render.preparar_para_facebook(crudo, final, pista, cfg2["produccion"].get("volumen_musica", 0.16))
        if not publicar_video:
            return {"pagina": pagina, "etiqueta": etiqueta, "titulo": guion2["titulo"], "video": final}
        cuando = cuando_gemelo or hora_segunda(cfg2, primera)
        id2 = f"{info['id']}-{pagina}"
        est = estado()
        est["pendientes"][id2] = {
            **{k: v for k, v in info.items() if k != "id"},
            "titulo": guion2["titulo"],
            "descripcion": (guion2.get("descripcion", "").strip()
                            + (("\n\n" + guion2["pregunta_comentarios"].strip()) if guion2.get("pregunta_comentarios") else "")),
            "hashtags": guion2.get("hashtags") or cfg2["publicacion"].get("hashtags", []),
            "duracion": tiempos2["A"]["total"],
            "ganchos": {"A": guion2["escenas"][0]["voz"], "B": ""},
            "gemelo_de": info["id"],
            "creado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        guardar_estado(est)
        from .publicador import publicar
        from . import horarios, plataforma
        if cuando <= datetime.now(timezone.utc) + timedelta(minutes=12):
            cuando = None
        if not telegram.video(final, f"Vista previa de versión gemela: «{guion2['titulo']}»", avisar_fallo=False):
            from .publicador import subir_pendiente
            subir_pendiente(id2, [final], guion2["titulo"])
            telegram.mensaje(f"No pude entregar la vista previa de «{guion2['titulo']}». No lo publiqué. "
                             "El original está guardado; decide si autorizas publicarlo sin vista previa.",
                             [[{"text": "Publicar", "callback_data": f"pub:{id2}:A"},
                               {"text": "Descartar", "callback_data": f"descartar:{id2}"}]])
            return {"pagina": pagina, "titulo": guion2["titulo"], "cuando": None, "video_fb": None}
        video_fb = publicar(id2, "A", final, cuando)
        programado = bool(plataforma.actual().ULTIMA.get("programado"))
        aviso = (f"[{etiqueta}] Versión gemela " + (f"programada para {horarios.texto(cuando)}" if programado and cuando
                                                    else "publicada ya") + f": «{guion2['titulo']}»")
        telegram.mensaje(aviso + "\nSi no te gusta, puedes cancelarla:",
                         [[{"text": "Cancelar publicación", "callback_data": f"borrar:{video_fb}"}]])
    return {"pagina": pagina, "titulo": guion2["titulo"], "cuando": cuando, "video_fb": video_fb}


# ---------- cola de versiones gemelas ----------
# Si la traducción no sale (se acabó Claude, falló la voz de Gemini, se cortó la tarea...), la
# versión gemela NO se pierde: queda en esta cola y se hace en la próxima producción, antes que
# cualquier video nuevo, hasta que salga.

COLA = "gemelos_pendientes.json"
MAX_INTENTOS = 12


def _ruta_cola() -> Path:
    return config.DATOS_PRINCIPAL / COLA


def cola() -> list[dict]:
    try:
        return json.loads(_ruta_cola().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _guardar_cola(items: list[dict]):
    _ruta_cola().parent.mkdir(parents=True, exist_ok=True)
    _ruta_cola().write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def encolar(cfg: dict, guion: dict, codigo: str, info: dict, cuando: datetime | None = None):
    """Apunta la versión gemela de un video ya publicado (con todo lo necesario para hacerla luego).
    cuando = la hora de la original (la gemela sale ese mismo día)."""
    items = [x for x in cola() if x.get("id") != info["id"]]
    items.append({"id": info["id"], "canal": config.CANAL, "pagina": ajustes(cfg)["pagina"],
                  "cuando_original": cuando.isoformat() if cuando else None,
                  "guion": guion, "codigo": codigo, "info": info, "intentos": 0,
                  "creado": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    _guardar_cola(items)


def _quitar(id_video: str):
    _guardar_cola([x for x in cola() if x.get("id") != id_video])


def procesar_cola(claude, solo: str | None = None, maximo: int = 1) -> int:
    """Hace las versiones gemelas pendientes (la más vieja primero). Devuelve cuántas salieron.
    Si se acabó Claude, lanza LimiteDeSuscripcion (la gemela sigue en la cola); si falla la voz u
    otra cosa, la deja en la cola para el próximo intento."""
    from . import telegram
    from .claude import LimiteDeSuscripcion
    from .config import SALIDA
    hechas = 0
    for item in list(cola()):
        if hechas >= maximo:
            break
        if solo and item["id"] != solo:
            continue
        actual = config.CANAL
        try:
            config.usar_canal(item["canal"])
            cfg = config.cargar_config(item["canal"])
            if not ajustes(cfg):
                _quitar(item["id"])
                continue
            trabajo = SALIDA / f"gemelo-{item['id']}"
            trabajo.mkdir(parents=True, exist_ok=True)
            print(f"Haciendo la versión gemela de «{item['guion'].get('titulo', '')}» para {item['pagina']}"
                  + (f" (intento {item['intentos'] + 1})" if item["intentos"] else ""))
            original = datetime.fromisoformat(item["cuando_original"]) if item.get("cuando_original") else None
            hacer(claude, cfg, item["guion"], item["codigo"], item["info"], trabajo, original, None,
                  guardado=item.get("traducido"),
                  al_traducir=lambda partes, i=item["id"]: _guardar_traduccion(i, partes))
            _quitar(item["id"])
            hechas += 1
        except LimiteDeSuscripcion:
            raise  # no cuenta como intento: se hace cuando se renueve el límite
        except Exception as e:  # noqa: BLE001  (voz de Gemini, render, Facebook...): sigue en la cola
            motivo = str(e)[:250] or type(e).__name__
            print("La versión gemela no salió:", motivo)
            if not _sumar_intento(item, motivo):
                telegram.aviso_seguro(f"Después de {MAX_INTENTOS} intentos no pude hacer la versión para "
                                      f"{item['pagina']} de «{item['guion'].get('titulo', '')}»: {motivo}. "
                                      "La saqué de la cola.")
            break  # lo más probable es que la siguiente falle por lo mismo: se reintenta luego
        finally:
            config.usar_canal(actual)
    return hechas


def _guardar_traduccion(id_video: str, partes: dict):
    """Guarda en la cola lo que ya tradujo Claude, para que un reintento solo rehaga la voz."""
    items = cola()
    for x in items:
        if x["id"] == id_video:
            x.setdefault("traducido", {}).update(partes)
    _guardar_cola(items)


def _sumar_intento(item: dict, motivo: str, avisar: bool = True) -> bool:
    """Cuenta un intento fallido. False si ya se agotaron los intentos (y la quita de la cola)."""
    from . import telegram
    items = cola()
    for x in items:
        if x["id"] == item["id"]:
            x["intentos"] = int(x.get("intentos", 0)) + 1
            x["ultimo_error"] = motivo
            if x["intentos"] >= MAX_INTENTOS:
                _guardar_cola([y for y in items if y["id"] != item["id"]])
                return False
            _guardar_cola(items)
            if avisar and x["intentos"] == 1:
                telegram.aviso_seguro(f"La versión para {x['pagina']} de «{x['guion'].get('titulo', '')}» no salió "
                                      f"({motivo}). No se pierde: queda en cola y la hago en la próxima producción, "
                                      "antes que cualquier video nuevo.")
            return True
    return True
