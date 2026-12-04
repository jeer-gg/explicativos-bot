"""Modelado DESDE CERO en Blender: el estilo propio del estudio (nada de bibliotecas ni dibujos 2D).

Estilo: 3D de animación (tipo película animada): formas suaves y redondeadas, colores limpios,
materiales creíbles (pintura que brilla, vidrio, goma, piel suave) y un contorno fino opcional.

Piezas para construir cualquier objeto en pocas líneas:
    m = mat("pintura", "#d4202a")                       # materiales con estilo: pintura, plastico, metal,
                                                        #   cromo, vidrio, goma, piel, tela, madera, piedra, luz
    cuerpo = bloque((4.2, 1.9, 0.9), (0, 0, 0.7), m, redondeo=0.25)   # caja redondeada y suave
    rueda = torno([(0, 0.2), (0.38, 0.2), (0.42, 0.1), (0.42, -0.1), (0.38, -0.2), (0, -0.2)], ...)
    tubo([(0,0,0), (0,1,0.5), (0,2,0)], radio=0.05, m=mat("cromo"))
    bola(0.3, pos, m, escala=(1, 1.4, 0.8))
    agrupar("coche", [cuerpo, rueda, ...])              # un solo objeto que se mueve entero
    contorno(objeto)                                     # línea de dibujo alrededor (opcional)

Personajes propios (mismo estilo, consistentes en todos los videos):
    ana = personaje3d({"piel": "#e8b68e", "pelo": "largo", "color_pelo": "#3b2416", "ropa": "#c0392b",
                       "pantalon": "#2c3e66", "alto": 1.7, "expresion": "sorpresa", "pose": "senala"})
    expresion(ana, "miedo"); pose(ana, "brazos_arriba", segundo=2.0)

Todo en metros; Z hacia arriba.
"""
from __future__ import annotations

import math

import bpy

from kit import _color, _cuadro, _vacio, pintar

# ---------------------------------------------------------------- materiales con estilo
_MATS = {}
_PRESETS = {
    "pintura": dict(metal=0.55, rugosidad=0.22, capa=1.0),
    "plastico": dict(metal=0.0, rugosidad=0.35),
    "metal": dict(metal=1.0, rugosidad=0.35),
    "cromo": dict(metal=1.0, rugosidad=0.06, color="#d8dde3"),
    "vidrio": dict(metal=0.0, rugosidad=0.02, transmision=1.0, color="#cfe6ff"),
    "goma": dict(metal=0.0, rugosidad=0.85, color="#1a1a1c"),
    "piel": dict(metal=0.0, rugosidad=0.55, sss=0.12),
    "tela": dict(metal=0.0, rugosidad=0.9, brillo_tela=0.5),
    "madera": dict(metal=0.0, rugosidad=0.6),
    "piedra": dict(metal=0.0, rugosidad=0.9),
    "luz": dict(metal=0.0, rugosidad=0.5, emision=6.0),
    "ojo": dict(metal=0.0, rugosidad=0.08, color="#ffffff"),
    "pupila": dict(metal=0.0, rugosidad=0.05, color="#141418"),
}


def mat(tipo: str = "plastico", color: str | None = None, nombre: str | None = None):
    """Material con estilo. tipo: pintura, plastico, metal, cromo, vidrio, goma, piel, tela, madera,
    piedra, luz, ojo, pupila. color '#rrggbb' (si no, el del tipo)."""
    p = dict(_PRESETS.get(tipo, _PRESETS["plastico"]))
    c = color or p.pop("color", "#cccccc")
    p.pop("color", None)
    clave = (tipo, c)
    if clave in _MATS:
        return _MATS[clave]
    m = bpy.data.materials.new(nombre or f"{tipo}_{c}")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = _color(c)
    b.inputs["Metallic"].default_value = p.get("metal", 0)
    b.inputs["Roughness"].default_value = p.get("rugosidad", 0.5)
    if p.get("capa"):
        b.inputs["Coat Weight"].default_value = p["capa"]
        b.inputs["Coat Roughness"].default_value = 0.05
    if p.get("transmision"):
        b.inputs["Transmission Weight"].default_value = p["transmision"]
        b.inputs["IOR"].default_value = 1.45
    if p.get("sss"):
        b.inputs["Subsurface Weight"].default_value = p["sss"]
        b.inputs["Subsurface Radius"].default_value = (0.6, 0.25, 0.15)
        b.inputs["Subsurface Scale"].default_value = 0.05
    if p.get("brillo_tela"):
        b.inputs["Sheen Weight"].default_value = p["brillo_tela"]
    if p.get("emision"):
        b.inputs["Emission Color"].default_value = _color(c)
        b.inputs["Emission Strength"].default_value = p["emision"]
    _MATS[clave] = m
    return m


# ---------------------------------------------------------------- piezas
def _suave(o, niveles: int = 2):
    _activar(o)
    bpy.ops.object.shade_smooth()
    if niveles:
        s = o.modifiers.new("suave", "SUBSURF")
        s.levels = s.render_levels = niveles
    return o


def _activar(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def _normales_afuera(o, modificador: str | None = None):
    """Aplica el modificador y deja todas las caras mirando hacia afuera."""
    _activar(o)
    if modificador:
        bpy.ops.object.modifier_apply(modifier=modificador)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def bloque(tam=(1, 1, 1), pos=(0, 0, 0), m=None, redondeo: float = 0.15, giro=(0, 0, 0)):
    """Caja de esquinas redondeadas (la base de casi todo: carrocerías, edificios, muebles, aparatos)."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.object
    o.scale = tam
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if redondeo > 0:
        b = o.modifiers.new("redondeo", "BEVEL")
        b.width = min(redondeo, min(tam) * 0.45)
        b.segments = 4
        b.limit_method = "ANGLE"
        b.harden_normals = True   # caras planas limpias y bordes suaves (sin manchas de sombreado)
        _suave(o, 0)
    o.rotation_euler = tuple(math.radians(x) for x in giro)
    if m:
        pintar(o, m)
    return o


def bola(radio: float = 0.5, pos=(0, 0, 0), m=None, escala=(1, 1, 1)):
    """Esfera suave deformable (cabezas, ojos, rocas, frutas, nubes)."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radio, location=pos, segments=48, ring_count=24)
    o = bpy.context.object
    o.scale = escala
    _suave(o, 1)
    if m:
        pintar(o, m)
    return o


def capsula(radio: float = 0.2, largo: float = 1.0, pos=(0, 0, 0), m=None, giro=(0, 0, 0)):
    """Cilindro con puntas redondas (brazos, piernas, tubos, dedos, cuerpos de insectos)."""
    bpy.ops.mesh.primitive_cylinder_add(radius=radio, depth=max(0.001, largo), location=(0, 0, 0), vertices=32)
    cil = bpy.context.object
    tapas = []
    for z in (largo / 2, -largo / 2):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=radio, location=(0, 0, z), segments=32, ring_count=16)
        tapas.append(bpy.context.object)
    o = unir_mallas([cil] + tapas, "capsula")
    _normales_afuera(o)
    o.location = pos
    o.rotation_euler = tuple(math.radians(x) for x in giro)
    _suave(o, 1)
    if m:
        pintar(o, m)
    return o


def torno(perfil, m=None, pos=(0, 0, 0), pasos: int = 48, giro=(0, 0, 0)):
    """Objeto de revolución a partir de un perfil [(radio, altura), ...]: ruedas, botellas, vasos,
    cohetes, lámparas, columnas, tornillos. El perfil gira alrededor del eje Z."""
    malla = bpy.data.meshes.new("torno")
    verts = [(r, 0.0, z) for r, z in perfil]
    edges = [(i, i + 1) for i in range(len(verts) - 1)]
    malla.from_pydata(verts, edges, [])
    o = bpy.data.objects.new("torno", malla)
    bpy.context.collection.objects.link(o)
    s = o.modifiers.new("giro", "SCREW")
    s.steps = s.render_steps = pasos
    s.use_merge_vertices = True
    s.use_smooth_shade = True
    _normales_afuera(o, "giro")
    _suave(o, 1)
    o.location = pos
    o.rotation_euler = tuple(math.radians(x) for x in giro)
    if m:
        pintar(o, m)
    return o


def tubo(puntos, radio: float = 0.05, m=None, suave: bool = True):
    """Tubo que sigue una curva por varios puntos: cables, tuberías, cuernos, ramas, mangueras, colas."""
    curva = bpy.data.curves.new("tubo", "CURVE")
    curva.dimensions = "3D"
    curva.bevel_depth = radio
    curva.bevel_resolution = 4
    curva.use_fill_caps = True
    sp = curva.splines.new("BEZIER" if suave else "POLY")
    if suave:
        sp.bezier_points.add(len(puntos) - 1)
        for bp, p in zip(sp.bezier_points, puntos):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = "AUTO"
    else:
        sp.points.add(len(puntos) - 1)
        for pt, p in zip(sp.points, puntos):
            pt.co = (*p, 1)
    o = bpy.data.objects.new("tubo", curva)
    bpy.context.collection.objects.link(o)
    if m:
        curva.materials.append(m)
    return o


def extruir(contorno2d, grosor: float = 0.2, m=None, pos=(0, 0, 0), giro=(90, 0, 0), redondeo: float = 0.02):
    """Pieza plana con forma libre (silueta [(x, y), ...]) y grosor: alas, aletas, carteles, hojas,
    puertas, perfiles de coche. Por defecto queda de pie (giro 90 en X)."""
    malla = bpy.data.meshes.new("pieza")
    malla.from_pydata([(x, y, 0) for x, y in contorno2d], [], [list(range(len(contorno2d)))])
    o = bpy.data.objects.new("pieza", malla)
    bpy.context.collection.objects.link(o)
    s = o.modifiers.new("grosor", "SOLIDIFY")
    s.thickness = grosor
    s.offset = 0
    if redondeo:
        b = o.modifiers.new("redondeo", "BEVEL")
        b.width, b.segments, b.limit_method = redondeo, 3, "ANGLE"
        b.harden_normals = True
        _suave(o, 0)
    o.location = pos
    o.rotation_euler = tuple(math.radians(x) for x in giro)
    if m:
        pintar(o, m)
    return o


def restar(objeto, cortador):
    """Hace un hueco con la forma de otro objeto (ventanas, bocas, cráteres, puertas). Borra el cortador."""
    b = objeto.modifiers.new("hueco", "BOOLEAN")
    b.operation = "DIFFERENCE"
    b.object = cortador
    b.solver = "EXACT"
    cortador.hide_render = True
    cortador.hide_viewport = True
    return objeto


def unir_mallas(objs, nombre: str = "pieza"):
    """Junta varias mallas en una sola (para que se suavicen juntas)."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.object
    o.name = nombre
    return o


def agrupar(nombre: str, piezas, pos=(0, 0, 0)):
    """Un objeto padre con todas sus piezas: se mueve, gira y escala como uno solo."""
    padre = _vacio(nombre)
    for p in piezas:
        p.parent = padre
    padre.location = pos
    return padre


_CONTORNO = None


_SIN_CONTORNO = ("brillo", "pupila", "boca", "ceja", "parpado", "lente", "rizo")


def contorno(obj, grosor: float = 0.015, color: str = "#141418"):
    """Línea de dibujo alrededor del objeto (OPCIONAL: los virales de referencia no la usan).
    Se hace con una copia aparte, un poco inflada, que solo se ve por detrás: el objeto original no se
    toca, así nunca queda tapado ni negro."""
    global _CONTORNO
    if _CONTORNO is None:
        m = bpy.data.materials.new("contorno")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        sal = nt.nodes.new("ShaderNodeOutputMaterial")
        mez = nt.nodes.new("ShaderNodeMixShader")
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        trans = nt.nodes.new("ShaderNodeBsdfTransparent")
        emi = nt.nodes.new("ShaderNodeEmission")
        emi.inputs["Color"].default_value = _color(color)
        # la cara de la copia que mira a la cámara es invisible; la de atrás asoma por el borde en negro
        nt.links.new(geo.outputs["Backfacing"], mez.inputs["Fac"])
        nt.links.new(trans.outputs[0], mez.inputs[1])
        nt.links.new(emi.outputs[0], mez.inputs[2])
        nt.links.new(mez.outputs[0], sal.inputs["Surface"])
        try:
            m.shadow_method = "NONE"
        except (AttributeError, TypeError):
            pass
        _CONTORNO = m
    for o in [obj] + list(obj.children_recursive):
        if o.type != "MESH" or o.name.split("_")[0] in _SIN_CONTORNO or o.name.startswith("contorno"):
            continue
        copia = o.copy()
        copia.data = o.data.copy()
        copia.name = "contorno_" + o.name
        bpy.context.collection.objects.link(copia)
        copia.parent = o
        copia.matrix_parent_inverse = o.matrix_world.inverted()
        copia.matrix_world = o.matrix_world.copy()
        copia.data.materials.clear()
        copia.data.materials.append(_CONTORNO)
        inflar = copia.modifiers.new("inflar", "DISPLACE")
        inflar.strength = grosor
        inflar.mid_level = 0.0
        inflar.direction = "NORMAL"
        try:  # que no proyecte sombras ni se vea en reflejos
            copia.visible_shadow = False
            copia.visible_glossy = False
            copia.visible_transmission = False
            copia.visible_diffuse = False
        except AttributeError:
            pass
    return obj


# ---------------------------------------------------------------- personajes propios
_EXPRESIONES = {
    # cejas: (altura, inclinación hacia el centro en grados); boca: (ancho, curva +sonrisa/-triste, abierta 0-1)
    "neutral": dict(cejas=(0.0, 0), boca=(1.0, 0.1, 0.0), parpado=0.0),
    "feliz": dict(cejas=(0.02, -5), boca=(1.15, 0.6, 0.25), parpado=0.15),
    "sorpresa": dict(cejas=(0.06, 0), boca=(0.55, 0.0, 1.0), parpado=0.0),
    "miedo": dict(cejas=(0.05, 18), boca=(0.9, -0.35, 0.6), parpado=0.0),
    "enojo": dict(cejas=(-0.02, -22), boca=(0.9, -0.4, 0.15), parpado=0.25),
    "triste": dict(cejas=(0.02, 18), boca=(0.8, -0.5, 0.0), parpado=0.35),
    "pensando": dict(cejas=(0.03, -8), boca=(0.6, -0.1, 0.0), parpado=0.2),
    "asco": dict(cejas=(-0.01, -12), boca=(0.9, -0.3, 0.1), parpado=0.4),
}
_POSES = {
    # rotaciones en grados de (hombro izq, hombro der, codo izq, codo der) alrededor del eje Y frontal
    "parado": ((8, -8), (0, 0)),
    "senala": ((8, -95), (0, 10)),
    "brazos_arriba": ((-160, 160), (0, 0)),
    "brazos_cruzados": ((40, -40), (95, -95)),
    "manos_cabeza": ((-130, 130), (-110, 110)),
    "saluda": ((8, -150), (0, 40)),
    "encogido": ((25, -25), (60, -60)),
}


def personaje3d(r: dict | None = None, pos=(0, 0, 0)):
    """Personaje 3D propio (cabezón, estilo película animada), hecho de piezas con nombre para animarlo.
    r: piel, pelo ('corto'|'largo'|'rizado'|'calvo'|'gorra'), color_pelo, ropa, pantalon, zapatos,
       alto (m), complexion (0.8 delgado a 1.3 ancho), expresion, pose, gafas (bool), barba (bool), contorno (bool)."""
    r = {"piel": "#e8b68e", "pelo": "corto", "color_pelo": "#2b1b12", "ropa": "#2f4f9e", "pantalon": "#2c3e66",
         "zapatos": "#1d1d22", "alto": 1.7, "complexion": 1.0, "expresion": "neutral", "pose": "parado",
         "gafas": False, "barba": False, "contorno": False, **(r or {})}
    h = float(r["alto"]) / 1.7          # todo se escala desde un personaje de 1,7 m
    c = float(r["complexion"])
    piel, ropa, pant = mat("piel", r["piel"]), mat("tela", r["ropa"]), mat("tela", r["pantalon"])
    raiz = _vacio("personaje")
    piezas = {}

    def pieza(nombre, o, padre=raiz):
        o.name = nombre
        o.parent = padre
        piezas[nombre] = o
        return o

    # piernas y zapatos
    for lado, x in (("izq", 0.11), ("der", -0.11)):
        pieza(f"pierna_{lado}", capsula(0.075 * c * h, 0.5 * h, (x * c * h, 0, 0.36 * h), pant))
        pieza(f"zapato_{lado}", bola(0.09 * h, (x * c * h, -0.04 * h, 0.06 * h), mat("goma", r["zapatos"]),
                                     escala=(1.0, 1.6, 0.6)))
    # torso (camiseta) redondeado
    torso = pieza("torso", bloque((0.42 * c * h, 0.26 * c * h, 0.5 * h), (0, 0, 0.88 * h), ropa, redondeo=0.11 * h))
    _suave(torso, 2)
    # brazos: un pivote en el hombro para poder posar (el brazo cuelga del pivote)
    for lado, s in (("izq", 1), ("der", -1)):
        hombro = pieza(f"hombro_{lado}", _vacio(f"hombro_{lado}"))
        hombro.location = (s * 0.25 * c * h, 0, 1.08 * h)
        brazo = capsula(0.06 * c * h, 0.26 * h, (0, 0, -0.15 * h), ropa)
        pieza(f"brazo_{lado}", brazo, hombro)
        codo = pieza(f"codo_{lado}", _vacio(f"codo_{lado}"), hombro)
        codo.location = (0, 0, -0.3 * h)
        pieza(f"antebrazo_{lado}", capsula(0.05 * c * h, 0.22 * h, (0, 0, -0.13 * h), piel), codo)
        pieza(f"mano_{lado}", bola(0.065 * h, (0, 0, -0.28 * h), piel, escala=(0.9, 0.7, 1.1)), codo)
    # cuello y cabeza grande (estilo animación)
    pieza("cuello", capsula(0.06 * h, 0.08 * h, (0, 0, 1.17 * h), piel))
    cabeza = pieza("cabeza", _vacio("cabeza"))
    cabeza.location = (0, 0, 1.38 * h)
    pieza("craneo", bola(0.23 * h, (0, 0, 0), piel, escala=(1.0, 0.95, 1.05)), cabeza)
    pieza("nariz", bola(0.035 * h, (0, -0.22 * h, -0.02 * h), piel, escala=(0.9, 1.0, 1.1)), cabeza)
    for lado, s in (("izq", 1), ("der", -1)):
        pieza(f"oreja_{lado}", bola(0.05 * h, (s * 0.225 * h, 0, -0.01 * h), piel, escala=(0.5, 0.9, 1.2)), cabeza)
        # ojos grandes y blancos con pupila negra (como los personajes de los virales)
        pieza(f"ojo_{lado}", bola(0.07 * h, (s * 0.09 * h, -0.18 * h, 0.04 * h), mat("ojo"),
                                        escala=(0.9, 0.6, 1.15)), cabeza)
        pieza(f"pupila_{lado}", bola(0.034 * h, (s * 0.09 * h, -0.222 * h, 0.035 * h), mat("pupila")), cabeza)
        pieza(f"brillo_{lado}", bola(0.011 * h, (s * 0.078 * h, -0.25 * h, 0.052 * h), mat("luz", "#ffffff")), cabeza)
        pieza(f"parpado_{lado}", bola(0.073 * h, (s * 0.09 * h, -0.18 * h, 0.1 * h), piel, escala=(0.95, 0.65, 0.25)), cabeza)
        pieza(f"ceja_{lado}", bloque((0.08 * h, 0.02 * h, 0.018 * h), (s * 0.09 * h, -0.21 * h, 0.13 * h),
                                     mat("tela", r["color_pelo"]), redondeo=0.008 * h), cabeza)
    pieza("boca", torno([(0.0, 0.0), (0.04 * h, 0.0), (0.045 * h, 0.006 * h), (0.0, 0.012 * h)],
                        mat("plastico", "#5a1e22"), pos=(0, -0.205 * h, -0.1 * h), giro=(90, 0, 0)), cabeza)
    _pelo(r, h, cabeza, pieza)
    if r.get("gafas"):
        for s in (1, -1):
            pieza(f"lente_{s}", torno([(0.05 * h, 0.004 * h), (0.055 * h, 0.0), (0.05 * h, -0.004 * h)], mat("metal", "#222"),
                                     pos=(s * 0.085 * h, -0.235 * h, 0.04 * h), giro=(90, 0, 0)), cabeza)
    if r.get("barba"):
        pieza("barba", bola(0.2 * h, (0, -0.06 * h, -0.13 * h), mat("tela", r["color_pelo"]), escala=(1.0, 0.8, 0.6)), cabeza)
    raiz.location = pos
    raiz["piezas"] = list(piezas)
    raiz["alto_base"] = h
    if r.get("contorno"):
        contorno(raiz, grosor=0.008 * h)
    expresion(raiz, r["expresion"])
    pose(raiz, r["pose"])
    return raiz


def _pelo(r, h, cabeza, pieza):
    color = mat("tela", r["color_pelo"])
    tipo = r.get("pelo", "corto")
    if tipo == "calvo":
        return
    if tipo == "gorra":
        pieza("gorra", bola(0.245 * h, (0, 0, 0.06 * h), mat("tela", r.get("color_gorra", "#c0392b")), escala=(1.02, 1.0, 0.6)), cabeza)
        pieza("visera", bloque((0.24 * h, 0.16 * h, 0.02 * h), (0, -0.25 * h, 0.08 * h), mat("tela", r.get("color_gorra", "#c0392b")),
                               redondeo=0.008 * h), cabeza)
        return
    pieza("pelo", bola(0.245 * h, (0, 0.02 * h, 0.06 * h), color, escala=(1.03, 1.0, 0.82)), cabeza)
    if tipo == "largo":
        pieza("pelo_largo", bloque((0.46 * h, 0.2 * h, 0.4 * h), (0, 0.1 * h, -0.12 * h), color, redondeo=0.09 * h), cabeza)
    elif tipo == "rizado":
        for k in range(9):
            a = k / 9 * math.tau
            pieza(f"rizo_{k}", bola(0.08 * h, (0.2 * h * math.cos(a), 0.2 * h * math.sin(a) * 0.6 + 0.04 * h, 0.15 * h),
                                    color), cabeza)


def _hijo(raiz, nombre):
    for o in raiz.children_recursive:
        if o.name.split(".")[0] == nombre:
            return o
    return None


def expresion(raiz, cual: str = "neutral", segundo: float | None = None):
    """Cambia la cara: neutral, feliz, sorpresa, miedo, enojo, triste, pensando, asco.
    Con segundo, el cambio queda animado en ese momento."""
    e = _EXPRESIONES.get(cual, _EXPRESIONES["neutral"])
    h = float(raiz.get("alto_base", 1.0))
    for lado, s in (("izq", 1), ("der", -1)):
        ceja = _hijo(raiz, f"ceja_{lado}")
        if ceja:
            ceja.location.z = 0.13 * h + e["cejas"][0] * h
            ceja.rotation_euler = (0, math.radians(-s * e["cejas"][1]), 0)
            _clave(ceja, segundo, ("location", "rotation_euler"))
        parp = _hijo(raiz, f"parpado_{lado}")
        if parp:
            parp.location.z = (0.1 - 0.06 * e["parpado"]) * h
            _clave(parp, segundo, ("location",))
    boca = _hijo(raiz, "boca")
    if boca:
        ancho, curva, abierta = e["boca"]
        boca.scale = (ancho, 1 + 2.5 * abierta, 1)
        boca.rotation_euler = (math.radians(90 - 25 * curva), 0, 0)
        _clave(boca, segundo, ("scale", "rotation_euler"))
    return raiz


def pose(raiz, cual: str = "parado", segundo: float | None = None):
    """Pone el cuerpo en una pose: parado, senala, brazos_arriba, brazos_cruzados, manos_cabeza, saluda,
    encogido. Con segundo, queda animada (el cuerpo pasa suave de una pose a otra)."""
    (hi, hd), (ci, cd) = _POSES.get(cual, _POSES["parado"])
    for lado, ang_h, ang_c in (("izq", hi, ci), ("der", hd, cd)):
        hom, codo = _hijo(raiz, f"hombro_{lado}"), _hijo(raiz, f"codo_{lado}")
        if hom:
            hom.rotation_euler = (0, math.radians(ang_h), 0)
            _clave(hom, segundo, ("rotation_euler",))
        if codo:
            codo.rotation_euler = (0, math.radians(ang_c), 0)
            _clave(codo, segundo, ("rotation_euler",))
    return raiz


def mirar_a(raiz, objetivo, segundo: float | None = None):
    """Gira la cabeza del personaje hacia un objeto o punto."""
    cab = _hijo(raiz, "cabeza")
    if cab is None:
        return raiz
    p = objetivo.location if hasattr(objetivo, "location") else objetivo
    w = cab.matrix_world.translation
    cab.rotation_euler = (0, 0, math.atan2(p[0] - w[0], -(p[1] - w[1])) - raiz.rotation_euler[2])
    _clave(cab, segundo, ("rotation_euler",))
    return raiz


def _clave(o, segundo, props):
    if segundo is None:
        return
    for p in props:
        o.keyframe_insert(p, frame=_cuadro(segundo))
