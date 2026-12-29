"""Guion con investigación y verificación de datos."""
import json

from . import aprendizaje, habilidades
from .claude import Claude
from .equipo import profesional


from pathlib import Path as _Path

MANUAL_GUION = (_Path(__file__).parent / "prompts" / "manual_guion.md")


def manual_guion(cfg: dict | None = None) -> str:
    if not MANUAL_GUION.exists():
        return ""
    texto = MANUAL_GUION.read_text(encoding="utf-8").strip()
    m = ((cfg or {}).get("produccion") or {}).get("montaje") or {}
    for clave, defecto in (("toma_min", 1.2), ("toma_max", 4.0), ("toma_objetivo", 2.5)):
        texto = texto.replace("{" + clave + "}", f"{float(m.get(clave, defecto)):g}".replace(".", ","))
    return texto + "\n\n"


def _reglas_guion() -> str:
    from .autocontrol import texto_reglas
    return texto_reglas("guion")


def _bloque_serie(tema: dict, estilo: dict, cfg: dict | None = None) -> str:
    """Instrucciones extra para historias en partes y continuaciones."""
    parte = tema.get("serie")
    abierto = bool(((cfg or {}).get("series") or {}).get("final_abierto"))
    if parte and abierto and parte["parte"] < parte["total"]:
        return f"""
SERIE: este video es la PARTE {parte['parte']} de {parte['total']} de «{parte['serie']}».
Lo que ya se contó antes: {parte.get('anterior', '')}
- En una frase corta recuerda lo esencial («en la parte anterior viste que…») y sigue la historia.
- FINAL ABIERTO: corta en el momento de más tensión, justo antes de la revelación, y di que sigue en
  la parte {parte['parte'] + 1}. Lo que prometes tiene que ser verdad y llegar en esa parte.
- "portada" empieza con "PARTE {parte['parte']}:".
"""
    if parte:
        ultima = parte["parte"] >= parte["total"]
        return f"""
SERIE: este video es la PARTE {parte['parte']} de {parte['total']} de «{parte['serie']}».
Lo que ya se contó antes: {parte.get('anterior', '')}
- La primera frase engancha por sí sola a quien no vio lo anterior, y en una frase corta recuerda
  lo esencial ("en la parte anterior viste que..."), sin repetir la explicación.
- Este video responde por completo SU propia pregunta (nadie debe sentirse engañado).
- {"Es la ÚLTIMA parte: cierra la historia con un remate satisfactorio." if ultima else
   "NO es la última: la última frase deja una intriga concreta y verdadera sobre lo que viene en la parte " + str(parte['parte'] + 1) + " (por ejemplo «pero lo más raro pasó después... en la parte " + str(parte['parte'] + 1) + "»). En vez de final en bucle, final con intriga."}
- "portada" empieza con "PARTE {parte['parte']}:".
"""
    if "HISTORIA EN PARTES" in estilo.get("estructura", "") and abierto:
        return """
SERIE NUEVA CON FINAL ABIERTO: este video es la PARTE 1 de una historia real en 2 partes.
- Cuenta la historia con suspenso hasta el momento de más tensión (el giro, la pista clave, lo que
  encontraron…) y CORTA AHÍ, sin revelar la respuesta: la última frase deja la pregunta concreta en
  el aire y dice que la respuesta llega en la parte 2 («lo que encontraron detrás de esa puerta… te
  lo cuento en la parte 2»). Nada de «sígueme» ni de pedir likes.
- Todo lo que prometes es verdad y se revela en la parte 2: escribe también qué revela la parte 2.
- "portada" empieza con "PARTE 1:".
- Añade al JSON el plan de la parte 2 (que debe pagar todo lo prometido):
  "serie": {"titulo": "nombre corto de la serie", "total": 2,
            "siguientes": [{"parte": 2, "tema": "qué se revela", "angulo": "el dato o giro final"}]}
"""
    if "HISTORIA EN PARTES" in estilo.get("estructura", ""):
        return """
SERIE NUEVA: este video es la PARTE 1 de una historia en 2 o 3 partes.
- Responde por completo su propia pregunta (nadie debe sentirse engañado), pero la historia
  continúa: la última frase deja una intriga concreta y verdadera sobre la parte 2 («y lo que
  pasó después es aún más raro... en la parte 2»). En vez de final en bucle, final con intriga.
- "portada" empieza con "PARTE 1:".
- Añade al JSON el plan de las siguientes partes:
  "serie": {"titulo": "nombre corto de la serie", "total": 2 o 3,
            "siguientes": [{"parte": 2, "tema": "qué cuenta", "angulo": "lo sorprendente"}]}
"""
    return ""


REGLAS_MUNDO_EXPLICATIVO = """- UN MUNDO PRINCIPAL QUE EVOLUCIONA (así son los Reels 3D con millones de vistas): el video gira
  alrededor de un lugar y un protagonista (un objeto, una máquina, un sistema), y cada escena en
  ese mundo le cambia UNA cosa: se agrega una pieza, se llena, se abre, falla, se arregla.
  En cada escena escribe en "mundo" cómo queda al terminarla.
  · VIAJES DE EXPLICACIÓN: como mucho UNA escena puede salir del mundo principal hacia otra escala
    (por dentro, microscópico) y solo si no se puede mostrar en el mismo decorado; luego se vuelve.
    Lo demás (comparaciones, cifras, rutas, tiempos) se muestra DENTRO del mundo principal. La cámara VIAJA hasta allá sin cortar (sigue siendo un solo plano continuo),
    así el fondo cambia y el video se siente más grande. En esas escenas pon "lugar" con un nombre
    corto del sitio (por ejemplo "dentro_del_pan"); en las del mundo principal, "lugar": "mundo".
    Nunca en la primera escena, y la última vuelve al mundo principal (para el bucle).
  · Empieza muchas veces por la versión más simple o rota del objeto («ya tienes un avión: una
    tabla y un palo») y cada frase le agrega la pieza que resuelve el siguiente problema.
  · Muestra qué pasa SIN la pieza (se cae, se desborda, no sube, se rompe) justo antes de
    ponerla: el fallo exagerado es lo que más retiene.
  · Nombra cada parte con su nombre real («el flotador», «el estabilizador horizontal»): la
    gente se queda para aprender cómo se llama.
"""

REGLAS_VISUAL_EXPLICATIVO = """- Lo visual es protagonista: casi siempre un OBJETO o lugar cotidiano grande y detallado que se
  arma, se abre en corte, se compara o se transforma (no gente hablando). Cada escena dice
  qué pieza aparece, qué parte se señala con una etiqueta corta, qué se mide o qué flecha se ve.
"""

REGLAS_MUNDO_HISTORIA = """- HECHOS REALES: la historia pasó de verdad (fechas, lugares y nombres verificables con la
  búsqueda web; pon las fuentes en "datos"). Si un detalle no se sabe, no lo inventes: dilo
  («nadie sabe qué pasó en esos veinte minutos»), porque eso también da suspenso.
- SIN VÍCTIMAS: nada de muertes, tragedias, crímenes con víctimas ni accidentes con heridos.
  El suspenso sale de misterios, enigmas científicos, rescates sin muertos, experimentos,
  inventos, errores famosos, casualidades increíbles y secretos que se descubrieron.
- ESTRUCTURA DE SUSPENSO:
  · Arranca en el momento de máxima tensión o con el dato imposible («En 1977, un
    radiotelescopio captó una señal de 72 segundos… y nunca más volvió a sonar»).
  · Vuelve atrás solo lo necesario para entender, y sube la tensión con 2 o 3 giros.
  · Antes del desenlace, una pausa de intriga («pero lo que encontraron después…»).
  · El desenlace SIEMPRE llega: la respuesta, lo que se descubrió o la mejor explicación que
    hay hoy. Si sigue sin resolverse, dilo y cierra con la pregunta abierta.
  · Remate que deje pensando o que invite a comentar qué habrían hecho.
- Narra como un narrador de misterio: frases cortas, presente narrativo en los momentos de
  tensión («la puerta se abre… y no hay nadie»), sin exagerar lo que pasó.
- UN SOLO ESCENARIO QUE EVOLUCIONA: toda la historia pasa en un escenario de teatro en miniatura
  (el lugar que va con ESTA historia: un barco, un laboratorio, un pueblo, el espacio), con luz de
  cine y un foco cálido sobre el protagonista, donde la escena va cambiando (si la historia salta de
  lugar o de época, usa un corte con "corte": true): entran y salen figuras, aparece
  el objeto clave, cambia la luz. En cada escena escribe en "mundo" cómo queda el escenario al
  terminarla (quién está, qué objeto hay, qué cambió).
- Además de los cortes, puedes usar VIAJES (sin corte: la cámara se desplaza) para mostrar la ciencia
  o el detalle detrás de la historia ("lugar", "plano" y "ambiente" en esa escena, como en los
  explicativos): el objeto por dentro, el mapa, la línea de tiempo. Pon en "datos_clave" el dato
  científico o histórico que lo explica.
"""

REGLAS_VISUAL_HISTORIA = """- Lo visual cuenta la historia como una obra de teatro en miniatura: figuras estilizadas tipo
  maniquí, sin caras ni rasgos (el protagonista de un color fuerte, los demás grises), objetos
  clave grandes y detallados (la carta, el reloj, la antena, la puerta), lugares como maquetas
  de época, y cambios de luz para el suspenso (el foco se apaga, una luz roja, una sombra que
  crece). Nada de personas realistas ni retratos de gente real. Cada escena dice qué figura u
  objeto aparece, qué hace y qué se ilumina. Fechas y cifras clave como tarjeta ("grafico").
"""



def _estilos(cfg: dict) -> dict:
    return ((cfg["canal"].get("guia") or {}).get("estilos_por_tema") or {})


def guia_del_nicho(cfg: dict) -> str:
    """Lo que la investigación dice que funciona en este nicho y para cualquier Reel."""
    g = cfg["canal"].get("guia") or {}
    general = cfg.get("guia_general") or []
    if not g and not general:
        return ""
    partes = ["GUÍA DE CALIDAD (investigación de los videos que más funcionan; cúmplela):"]
    if g.get("emocion_objetivo"):
        partes.append(f"- Emoción que debe dejar el video: {g['emocion_objetivo']}.")
    for titulo, clave in (("Gancho", "gancho"), ("Retención", "retencion"), ("Evitar", "evitar")):
        for x in g.get(clave) or []:
            partes.append(f"- {titulo}: {x}")
    if g.get("ritmo"):
        partes.append(f"- Ritmo: {g['ritmo']}")
    partes += [f"- {x}" for x in general]
    return "\n".join(partes) + "\n\n"


def _ritmo(cfg: dict) -> str:
    try:
        from .ritmo_viral import bloque
        return bloque(cfg)
    except Exception:  # noqa: BLE001
        return ""


def _regla_planos(cfg: dict) -> str:
    """Montaje por tomas (ritmo de Reel editado); sin montaje: un solo plano o cortes si la historia lo pide."""
    m = cfg["produccion"].get("montaje") or {}
    if m.get("activo", True):
        return ("- Montaje por TOMAS cortas dentro de cada escena (lee el punto 12 del manual): la imagen cambia "
                f"de toma cada {m.get('toma_min', 1.2)} a {m.get('toma_max', 4.0)} segundos, cada una con su tipo, "
                "encuadre y luz. El lugar y los personajes son siempre los mismos; lo que cambia es desde dónde "
                "se mira y qué se muestra de cerca. Pon \"corte\": true solo cuando la historia cambia de lugar o época."
                + ("\n- " + _ritmo(cfg) if _ritmo(cfg) else ""))
    maximo = int(cfg["produccion"].get("cortes_maximos", 0) or 0)
    if maximo <= 0:
        return ("- Un solo plano continuo SIEMPRE: la cámara se mueve dentro del mismo mundo de principio "
                "a fin, sin cortes. Pon \"corte\": false en todas las escenas.")
    return ("- Planos: decide según la historia. Si se cuenta mejor en un solo lugar que evoluciona, todo "
            "en un solo plano continuo (\"corte\": false en todas). Si la historia cambia de lugar o de "
            "época, salta a un recuerdo o necesita mostrar un detalle de cerca, marca \"corte\": true en "
            f"la escena que empieza con el nuevo plano. Nunca en la primera escena y como mucho {maximo} "
            "cortes; cada corte debe ayudar a seguir la historia o a crear suspenso, no por adornar.")

def escribir_guion(claude: Claude, cfg: dict, tema: dict, estilo: dict) -> dict:
    p = cfg["produccion"]
    if p.get("motor") == "cuerpo":  # misma lógica; solo cambia lo visual: tomas de la biblioteca 3D
        from .cuerpo import escribir_guion as del_cuerpo
        return del_cuerpo(claude, cfg, tema, estilo)
    canal = cfg["canal"]
    historia = canal.get("formato") == "historia"
    if historia:
        system = (
            profesional("guionista_historias") + "Eres guionista de historias reales de suspenso para Facebook Reels en "
            f"{canal['idioma']}. Cuentas como un gran narrador de misterio: frases cortas, tensión "
            "que sube, giros y un desenlace que se paga. Todo lo que cuentas pasó de verdad y tiene "
            "fuente confiable: investiga con la búsqueda web antes de escribir y nunca inventes.")
        reglas_mundo, reglas_visual = REGLAS_MUNDO_HISTORIA, REGLAS_VISUAL_HISTORIA
        cierre_salud = "Cuenta lo que pasó, sin dar consejos."
    else:
        system = (
            profesional("guionista") + "Eres guionista de videos explicativos animados cortos para Facebook Reels en "
            f"{canal['idioma']}. Escribes como se habla, con frases cortas, ritmo ágil y natural y humor ligero. "
            "Cada dato que afirmas debe ser cierto y tener fuente confiable. Investiga antes de escribir."
        )
        reglas_mundo, reglas_visual = REGLAS_MUNDO_EXPLICATIVO, REGLAS_VISUAL_EXPLICATIVO
        cierre_salud = "Explica cómo funcionan las cosas, no qué le conviene a la gente."
    from .ritmo_voz import real as _ritmo_real
    ritmo = _ritmo_real(float(p.get("palabras_por_segundo", 2.5)))   # el ritmo medido de la voz real
    palabras_max = int(p["duracion_max"] * (ritmo + 0.1))
    palabras_min = int(p["duracion_min"] * (ritmo - 0.1))
    receta = canal.get("receta") or []
    bloque_receta = ("RECETA DEL NICHO (sacada de los videos que más vistas tienen hoy en este nicho; "
                     "en forma, orden y ritmo manda sobre las reglas generales de abajo, pero nunca sobre "
                     "las prohibiciones ni la verdad de los datos):\n"
                     + "".join(f"- {x.strip()}\n" for x in receta) + "\n") if receta else ""
    bloque_guia = guia_del_nicho(cfg)
    bloque_skills = habilidades.bloque(cfg, "guion")
    regla_planos = _regla_planos(cfg)
    usuario = f"""Tema: {tema['tema']}
Ángulo: {tema['angulo']}{(chr(10) + "Gancho propuesto por el director (úsalo o mejóralo, sin perder la idea): «" + tema['gancho'] + "»") if tema.get('gancho') else ""}{(chr(10) + "Tendencia del momento que lo inspira: " + tema['tendencia'] + " (menciónala en la primera frase para enganchar, sin inventar detalles: verifica con la búsqueda web)") if tema.get('tendencia') else ""}
Tipo de gancho: {estilo['tipo_gancho']}
Formato ganador: {estilo['estructura']}
{_bloque_serie(tema, estilo, cfg)}{aprendizaje.texto_lecciones()}{_reglas_guion()}
{bloque_skills}{bloque_receta}{bloque_guia}{manual_guion(cfg)}Reglas:
- IDIOMA: todo lo que se oye, se ve o se publica (voz, portada, rótulos, conceptos, título,
  descripción, hashtags, pregunta para comentarios y la palabra "PARTE" de las series) va en
  {canal['idioma']}. Las instrucciones de este mensaje están en español; el video no.
- La voz arranca en el segundo 0: la primera frase ES el gancho, de 6 a 12 palabras.
- Entre {palabras_min} y {palabras_max} palabras en total, en {p['escenas_min']} a {p['escenas_max']} escenas.
- En "visual" pide UNA acción principal por escena, con el mundo que ya existe y como mucho
  un objeto nuevo (nada de listas de utilería: lupa, globo, sello, moneda...).
- Cada escena dura entre 3 y 5 segundos de voz y muestra UNA idea visual clara (en los videos
  ganadores cambia algo cada 3 a 4 segundos). Muchas escenas
  cortas mantienen la atención mejor que pocas largas.
- Ritmo NATURAL, como alguien que te cuenta algo fascinante en persona: ágil pero sin
  atropellarse. Usa puntuación normal: punto al terminar cada idea y coma donde se respira,
  porque esas pausas son las que hacen que se entienda. Calcula unas {str(ritmo).replace(".", ",")} palabras por segundo
  de video (40 segundos ≈ {int(40 * ritmo)} palabras). Nada de frases de relleno.
- Retención: en los primeros 5 segundos promete algo concreto que se revela al final ("y lo
  más raro es lo que pasa al final"), mete una vuelta de tuerca o dato inesperado cada 2 o 3
  escenas, y termina con un remate que haga querer verlo otra vez o comentar.
- Lo que más premia Facebook es que lo vean COMPLETO, lo vuelvan a ver y lo ENVÍEN a alguien:
  · Una sola idea, bien contada. Nada de listas de cinco cosas.
  · Dura lo que la explicación necesita: sin relleno ni frases de más para alargar, y sin
    cortar información importante para acortar. El rango de palabras es orientativo.
  · El gancho promete algo que solo se cobra viendo: nunca da la respuesta en la primera frase.
  · Háblale al espectador de "tú" (lo que TÚ haces, lo que te pasa a TI), no "yo".
  · La respuesta prometida SIEMPRE se entrega antes del final: un gancho que no cumple hace
    que la gente oculte el video, y eso castiga a la página.
  · Pon al menos un dato o consejo que den ganas de enviárselo a alguien ("tengo que
    decirle esto a mi mamá").
  · Final en bucle: la última frase se encadena con la primera, para que al repetirse el
    video suene continuo y mucha gente lo vea dos veces.
- Nada de "hola", "en este video" ni "suscríbete". Termina con un remate curioso o una
  pregunta que invite a comentar.
- La descripción visual de cada escena debe ser concreta y dibujable: qué personajes u objetos
  hay, qué hacen, qué se mueve, qué metáfora visual explica la idea. Sin texto largo en pantalla
  (máximo 3 palabras de rótulo por escena).
{reglas_mundo}- "concepto" en cada escena: de 1 a 4 palabras que se DICEN TAL CUAL en la voz de esa escena y
  resumen el momento («LA BOLA SUBE», «EL FLOTADOR», «NO SUBE SOLA», «POCA FUERZA»). Es el texto
  grande que aparece arriba de la pantalla; si hay negación, que empiece por ella.
- Nada de afirmaciones de salud ni de dinero (qué es bueno o malo para el cuerpo, riesgos,
  enfermedades, precios, ahorrar o gastar): Facebook no recomienda esos videos a gente nueva.
  {cierre_salud}
- Escribe números como se pronuncian si pueden leerse mal ("dos mil" en vez de "2.000").
- Formato: sigue al pie de la letra la estructura sorteada; es un formato probado con cientos
  de miles de vistas.
{reglas_visual}- "portada": el título grande que aparece al inicio y en la miniatura, de 3 a 6 palabras en
  mayúsculas, que dé ganas de ver (como «ESTE TRIÁNGULO NO ES DE ADORNO» o «SI TE QUEMAS
  COCINANDO...»). Debe decir lo mismo que la primera frase, no otra cosa.
- "grafico" (opcional, en 2 o 3 escenas como máximo): una tarjeta con datos que aparece en
  pantalla. Tipos: {{"tipo": "barras", "items": [{{"etiqueta": "un panel", "valor": 450, "unidad": "W"}}, ...]}}
  (2 a 4 barras), {{"tipo": "mitos", "items": ["hielo", "pasta", "mantequilla"]}} (se tachan con
  una X roja), {{"tipo": "contador", "valor": 1839, "etiqueta": "año"}}. Usa solo datos verificados.
{"- Incluye la versión B del gancho: otra primera escena con un tipo de gancho distinto." if p.get("ab_gancho") else ""}
- Define una dirección de arte común: el mismo protagonista (mismos rasgos y misma ropa, aunque
  cambie de lugar) y UN solo decorado en todas las escenas. Nada de objetos sueltos que aparecen
  una vez y no tienen que ver con el lugar (una taza, una casa flotando, un reloj gigante).
{regla_planos}

Devuelve JSON:
{{
 "titulo": "título corto para Facebook (máx. 60 caracteres)",
 "descripcion": "descripción de 1 a 2 frases que invite a ver",
 "portada": "TÍTULO DE 3 A 6 PALABRAS",
 "pregunta_comentarios": "pregunta corta para el texto de la publicación que invite a comentar (por ejemplo, ¿tú también lo hacías?)",
 "hashtags": ["3 a 5 hashtags específicos del tema, en el idioma del video, sin genéricos"],
 "historia_ancla": {{"quien": "persona real o «tú»", "cuando": "año o momento", "donde": "lugar", "que_paso": "en una frase", "fuente": "url"}},
 "datos_clave": [{{"dato": "el dato científico exacto", "escala_humana": "la comparación que lo hace sentir", "fuente": "url de la institución o el estudio"}}],
 "escenas": [
   {{"voz": "texto narrado", "visual": "descripción detallada de la ilustración y su animación",
     "rotulo": "0 a 3 palabras o vacío", "palabra_clave": "palabra de la voz donde ocurre el momento visual principal",
     "concepto": "1 a 4 palabras dichas tal cual en la voz", "mundo": "cómo queda el mundo al terminar esta escena (qué piezas hay, en qué estado)", "corte": false,
     "tono_voz": "in English, how this scene is acted (e.g. leaning in, intrigued, slightly slower)",
     "lugar": "mundo | nombre_corto del sitio de un viaje de explicación",
     "plano": "general | detalle | por_dentro | microscopico | comparacion | historia | linea_tiempo | diagrama | antes_despues",
     "ambiente": "solo si el lugar no es el mundo: el id de uno de tus \"fondos\"",
     "grafico": null,
     "tomas": [{{"desde": "palabra exacta de la voz donde empieza (la primera toma empieza con la escena)", "tipo": "lugar | personaje | reaccion | detalle | accion | documento | pantalla | mapa | calendario | reloj | contador",
                "encuadre": "general | medio | cerca | detalle | picado | contrapicado | lateral", "luz": "normal | calida | fria | noche | peligro | dorada | misterio",
                "ve": "qué se ve en esta toma", "inserto": {{"solo en documento/pantalla/mapa/calendario/reloj/contador": "sus datos"}},
                "ficha": {{"titulo": "Hiroo Onoda", "sub": "nació en 1922"}}, "sello": "", "3d": false}}],
     "datos": [{{"afirmacion": "...", "fuente": "url o referencia"}}]}}
 ],
 "fondos": [{{"id": "id_corto_sin_espacios", "descripcion": "el lugar exacto de ESTE video, con época, detalles y luz (lo dibuja el ilustrador; nada genérico)", "cielo": ["#hex de arriba", "#hex de abajo"], "suelo": true, "luz": "cálida de atardecer | fría | noche con faroles | ..."}}],
 "personajes": [{{"nombre": "nombre", "rol": "protagonista | otro", "pelo": "puntas | corto | largo | cola | rizado | mono | calvo | gorra", "colorPelo": "#hex", "piel": "#hex", "ropa": "#hex (de la paleta)", "pantalon": "#hex", "accesorio": "ninguno | lentes | barba | bigote | casco | sombrero"}}],
 "objeto_recurrente": "el objeto que se repite y crece en todo el video",
{' "gancho_b": {"voz": "...", "visual": "...", "rotulo": "...", "palabra_clave": "...", "tipo": "..."},' if p.get("ab_gancho") else ""}
 "direccion_arte": {{
   "protagonista": "aspecto exacto del personaje o objeto que guía el video (forma, colores, ropa, rasgos) para dibujarlo igual en todas las escenas",
   "secundarios": "otros personajes u objetos que se repiten, con su aspecto",
   "ambiente": "el lugar principal del video (si es grande, como maqueta en corte); los viajes de explicación van en cada escena",
   "escenario": "cielo | exterior | interior | oscuro | estudio (el que mejor va con ESTE tema; cielo: cosas que vuelan o al aire libre con pasto; exterior: fachada, azotea, calle, de día; interior: dentro de un cuarto, la cocina, el baño, una oficina; oscuro: el cuerpo, la mente, sistemas por dentro, la noche o el suspenso; estudio: objetos pequeños sobre un fondo limpio). Los colores los pone la página: tú solo eliges el lugar",
   "partes": "las piezas del protagonista que se agregan, cambian o se señalan, con su aspecto",
   "metafora": "la metáfora visual central que explica el tema",
   "tono_visual": "uno de: {", ".join(_estilos(cfg).keys()) or "libre"} (el tratamiento visual que mejor va con ESTE tema{(": " + tema['tono_visual']) if tema.get('tono_visual') else ""})"
 }}
}}"""
    # Búsqueda web al ESCRIBIR solo donde cambia el guion: historias reales y temas de tendencia. En los
    # escenarios de ciencia («qué pasaría si») los datos se comprueban igual, con búsqueda, al verificar.
    buscar = bool(cfg["claude"].get("busqueda_al_escribir", True)) or historia or bool(tema.get("tendencia"))
    if not buscar:
        system = system.replace(" Investiga antes de escribir.",
                                " Usa solo datos que conozcas con certeza: después se comprueban uno por uno con búsqueda web.")
    guion = claude.json(system, usuario, max_tokens=12000, web=buscar)
    # El tono visual elegido viaja con su descripción a cada escena (va en la dirección de arte).
    arte = guion.get("direccion_arte")
    estilos = _estilos(cfg)
    if isinstance(arte, dict) and estilos:
        clave = str(arte.get("tono_visual") or tema.get("tono_visual") or "").split(":")[0].strip().lower()
        if clave in estilos:
            arte["tono_visual"] = f"{clave}: {estilos[clave]}"
    return guion


def pulir_gancho(claude: Claude, cfg: dict, guion: dict) -> dict:
    """Escribe varios arranques posibles, los puntúa y se queda con el más fuerte.

    El primer segundo decide si la gente se detiene: se juzga la imagen inicial (que también
    es la miniatura), el título de portada y la primera frase que se oye.
    """
    system = (profesional("editor_ganchos") + f"Eres editor de Reels virales en {cfg['canal']['idioma']}. Sabes que el 70 % de la gente decide en el "
              "primer segundo si se queda. Juzgas ganchos con frialdad, por lo que hace detenerse "
              "a alguien que está haciendo scroll con el sonido apagado o encendido.")
    usuario = f"""Guion actual (JSON):
{json.dumps(guion, ensure_ascii=False)}

{aprendizaje.texto_lecciones()}
{habilidades.bloque(cfg, "gancho")}Escribe 6 arranques alternativos para la PRIMERA escena (distintos entre sí: negación de lo
obvio, advertencia directa, número imposible, pregunta que duele, imagen absurda, error común).
Cada uno con: "voz" (primera frase, 6 a 12 palabras, que encaje con la escena 2 del guion),
"portada" (3 a 6 palabras en mayúsculas, dice lo mismo que la voz), "visual" (qué se VE en el
fotograma 0 y qué pasa en el primer segundo: algo grande, raro o a punto de romperse; nunca una
pantalla tranquila, y en el mismo mundo del resto del guion), "palabra_clave" (palabra de la voz
del golpe visual), "rotulo" y "concepto" (1 a 4 palabras dichas tal cual en la voz).

Reglas que separan un gancho que retiene de uno que se salta (datos de 2026):
- No da la respuesta: promete algo que solo se cobra viendo hasta el final.
- Habla de "tú", no de "yo". Empieza por la acción o el error, sin introducción.
- La imagen arranca en plena acción, con lo que es parte de la historia (el objeto, o la persona
  que vive la situación).

Puntúa cada uno de 1 a 10 en: imagen que detiene el scroll en silencio, curiosidad que solo se
cierra viendo hasta el final, claridad en menos de un segundo, emoción (sorpresa, miedo a
equivocarse, risa) y ganas de enviárselo a alguien. Elige el de mejor suma. Si el arranque
actual es mejor, elígelo.

Devuelve JSON: {{"candidatos": [{{"voz": "...", "portada": "...", "visual": "...", "palabra_clave": "...",
"rotulo": "...", "concepto": "...", "notas": {{"imagen": n, "curiosidad": n, "claridad": n, "emocion": n, "compartir": n}}}}],
"elegido": 0}}"""
    try:
        datos = claude.json(system, usuario, max_tokens=4000)
        mejor = datos["candidatos"][int(datos.get("elegido", 0))]
    except Exception as e:  # noqa: BLE001  (si falla, se queda el gancho original)
        print("No se pudo pulir el gancho:", e)
        return guion
    primera = guion["escenas"][0]
    for clave in ("voz", "visual", "palabra_clave", "rotulo", "concepto"):
        if mejor.get(clave):
            primera[clave] = mejor[clave]
    if mejor.get("portada"):
        guion["portada"] = mejor["portada"]
    print("Gancho elegido:", primera["voz"])
    return guion


def verificar_guion(claude: Claude, guion: dict) -> dict:
    """Revisa cada afirmación. Corrige o elimina lo que no se pueda sostener."""
    system = (
        profesional("verificador") + "Eres verificador de datos. Revisas guiones de divulgación antes de publicarse. "
        "Compruebas cada afirmación con fuentes confiables y corriges lo exagerado o falso, "
        "manteniendo el mismo idioma, tono, ritmo y longitud aproximada."
    )
    usuario = (
        "MÉTODO (el de Loki, github.com/Libr-AI/OpenFactVerification), en 5 etapas y sin saltarte ninguna:\n"
        "1) Separa: divide la voz de cada escena en afirmaciones sueltas, una idea comprobable por línea.\n"
        "2) Filtra: marca cuáles se pueden comprobar (datos, fechas, cifras, nombres, mecanismos). "
        "Las opiniones, chistes y frases de transición no se verifican.\n"
        "3) Busca: para cada afirmación comprobable, piensa la búsqueda que la confirmaría o la "
        "desmentiría y hazla con la búsqueda web.\n"
        "4) Evidencia: quédate con fuentes confiables (científicas, oficiales, enciclopedias, medios serios).\n"
        "5) Juzga cada una: cierta, exagerada, falsa o sin confirmar. Las cifras deben coincidir con la fuente.\n"
        "Revisa este guion. Si una afirmación es falsa, dudosa o exagerada, reescribe esa parte "
        "de la voz para que sea correcta. Comprueba en especial la historia ancla (nombre, año y lugar) y "
        "cada dato de \"datos_clave\" con su fuente; si una historia no se puede confirmar, cámbiala por "
        "una verdadera o dila como leyenda. No cambies lo que ya es correcto. Devuelve el guion "
        "completo con la misma estructura JSON, añadiendo el campo \"verificacion\": "
        "{\"cambios\": [\"...\"], \"afirmaciones\": [{\"texto\": \"...\", \"veredicto\": "
        "\"cierta|exagerada|falsa|sin confirmar\", \"fuente\": \"...\"}], \"confianza\": \"alta|media|baja\"}.\n\n"
        + json.dumps(guion, ensure_ascii=False, indent=1)
    )
    revisado = claude.json(system, usuario, max_tokens=10000, web=True)
    if not revisado.get("escenas") or len(revisado["escenas"]) != len(guion["escenas"]):
        return guion
    # Conserva lo que el verificador no debía tocar.
    for clave in ("titulo", "descripcion", "portada", "pregunta_comentarios", "hashtags", "serie", "gancho_b",
                  "direccion_arte", "historia_ancla", "datos_clave", "personajes", "objeto_recurrente"):
        if not revisado.get(clave) and guion.get(clave):
            revisado[clave] = guion[clave]
    for nueva, vieja in zip(revisado["escenas"], guion["escenas"]):
        for clave in ("grafico", "concepto", "mundo", "tono_voz", "lugar", "plano", "ambiente", "tomas"):
            if vieja.get(clave) and not nueva.get(clave):
                nueva[clave] = vieja[clave]
    return revisado
