"""Caja de herramientas de Blender del estudio (se ejecuta DENTRO de Blender: blender -b -P escena.py).

Con estas funciones una escena se escribe en pocas líneas, rinde rápido en las máquinas de GitHub (CPU)
y se ve con luz realista. Pensada para que Claude escriba escenas cortas y sin errores:

    import sys; sys.path.insert(0, "blender"); from kit import *
    preparar(segundos=5)                       # render rápido: Cycles CPU, 720x1280, 24 fps, limpieza de ruido
    ambiente("atardecer", fuerza=1.0)          # luz y reflejos de un lugar real (HDRI de Poly Haven)
    suelo(color="#3a3a40")
    coche = modelo("carreras/vehicle-truck-red", largo=4.5)
    cam = camara(lente=35)
    mover(cam, 0, (6, -8, 1.6), 5, (2, -4, 1.0))            # cámara que avanza de 0 s a 5 s
    mirar(cam, coche)                                        # siempre apunta al objeto
    renderizar()                                             # respeta --inicio/--fin/--salida

Todo en metros, segundos y colores '#rrggbb'. Eje Z hacia arriba (convención de Blender).
"""
from __future__ import annotations

import json
import math
import os
import sys

import bpy

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODELOS = os.path.join(RAIZ, "lienzo", "modelos")
FPS = 24
_ARGS = {}


def _argumentos() -> dict:
    """Lo que viene después de '--' en la línea de comandos: --inicio N --fin N --salida carpeta --calidad baja|media|alta"""
    if _ARGS:
        return _ARGS
    extra = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for k, v in zip(extra[::2], extra[1::2]):
        _ARGS[k.lstrip("-")] = v
    return _ARGS


def _color(hex_: str, alfa: float = 1.0):
    h = str(hex_).strip().lstrip("#")
    if len(h) in (3, 4):  # '#222' → '#222222'
        h = "".join(ch * 2 for ch in h[:3])
    h = (h + "000000")[:6]
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return (*lin, alfa)


# ---------------------------------------------------------------- render
def preparar(segundos: float = 5.0, ancho: int = 720, alto: int = 1280, muestras: int | None = None):
    """Limpia la escena y deja el render listo para CPU: rápido y sin ruido."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    a = _argumentos()
    calidad = a.get("calidad", "media")
    escena = bpy.context.scene
    escena.render.engine = "CYCLES"
    escena.cycles.device = "CPU"
    escena.cycles.samples = muestras or {"previa": 6, "baja": 12, "media": 24, "alta": 64}.get(calidad, 24)
    if calidad == "previa":  # vista previa rápida: la mitad de resolución
        ancho, alto = ancho // 2, alto // 2
    escena.cycles.use_adaptive_sampling = True
    escena.cycles.adaptive_threshold = 0.05
    escena.cycles.use_denoising = True
    try:
        escena.cycles.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass
    escena.cycles.max_bounces = 4
    escena.cycles.diffuse_bounces = 2
    escena.cycles.glossy_bounces = 2
    escena.cycles.transmission_bounces = 4
    escena.cycles.transparent_max_bounces = 4
    escena.cycles.caustics_reflective = False
    escena.cycles.caustics_refractive = False
    escena.render.use_persistent_data = True          # no rehace la escena en cada cuadro
    escena.render.resolution_x, escena.render.resolution_y = ancho, alto
    escena.render.resolution_percentage = 100
    escena.render.fps = FPS
    escena.frame_start = 1
    escena.frame_end = max(1, int(round(segundos * FPS)))
    escena.render.image_settings.file_format = "JPEG"
    escena.render.image_settings.quality = 92
    try:
        escena.view_settings.view_transform = "AgX"
        escena.view_settings.look = "AgX - Punchy"
    except TypeError:
        escena.view_settings.view_transform = "Filmic"
    escena.view_settings.exposure = 0.6   # imagen luminosa: en el celular lo oscuro no se entiende
    return escena


def renderizar():
    """Renderiza el tramo pedido (--inicio/--fin) en --salida como f_0001.jpg, f_0002.jpg..."""
    a = _argumentos()
    escena = bpy.context.scene
    if a.get("inicio"):
        escena.frame_start = max(1, int(a["inicio"]))
    if a.get("fin"):
        escena.frame_end = min(escena.frame_end, int(a["fin"]))
    salida = a.get("salida", os.path.join(RAIZ, "salida", "blender"))
    os.makedirs(salida, exist_ok=True)
    if a.get("cuadros"):  # vista previa: solo algunos cuadros sueltos (uno por toma)
        for f in [int(x) for x in str(a["cuadros"]).split(",") if x.strip()]:
            escena.frame_set(max(1, f))
            escena.render.filepath = os.path.join(salida, f"f_{f:04d}.jpg")
            bpy.ops.render.render(write_still=True)
        return
    escena.render.filepath = os.path.join(salida, "f_")
    if escena.frame_start <= escena.frame_end:
        bpy.ops.render.render(animation=True)


def guardar_blend(ruta: str):
    bpy.ops.wm.save_as_mainfile(filepath=ruta)


# ---------------------------------------------------------------- luz
def ambiente(nombre: str = "atardecer", fuerza: float = 1.0, fondo: bool = True, giro: float = 0.0,
             color_cielo: str = "#9ec9ff"):
    """Luz y reflejos de un lugar real (HDRI). Si no está el archivo, un cielo de color parecido."""
    mundo = bpy.data.worlds.new("mundo")
    bpy.context.scene.world = mundo
    mundo.use_nodes = True
    n, l = mundo.node_tree.nodes, mundo.node_tree.links
    n.clear()
    salida = n.new("ShaderNodeOutputWorld")
    fondo_n = n.new("ShaderNodeBackground")
    fondo_n.inputs["Strength"].default_value = fuerza
    ruta = os.path.join(MODELOS, "hdri", f"{nombre}.hdr")
    if os.path.exists(ruta):
        coord = n.new("ShaderNodeTexCoord")
        mapeo = n.new("ShaderNodeMapping")
        mapeo.inputs["Rotation"].default_value[2] = math.radians(giro)
        tex = n.new("ShaderNodeTexEnvironment")
        tex.image = bpy.data.images.load(ruta)
        l.new(coord.outputs["Generated"], mapeo.inputs["Vector"])
        l.new(mapeo.outputs["Vector"], tex.inputs["Vector"])
        l.new(tex.outputs["Color"], fondo_n.inputs["Color"])
    else:
        fondo_n.inputs["Color"].default_value = _color({"atardecer": "#ff9a5a", "noche": "#0b1030", "dia": "#9cc8ff",
                                                         "ciudad": "#b0b8c8", "estudio": "#d8d8d8",
                                                         "interior": "#e8d8c0"}.get(nombre, "#9cc8ff"))
    l.new(fondo_n.outputs["Background"], salida.inputs["Surface"])
    if not fondo:  # luz del HDRI pero cielo de color liso detrás (color_cielo)
        mezcla = n.new("ShaderNodeMixShader")
        camino = n.new("ShaderNodeLightPath")
        liso = n.new("ShaderNodeBackground")
        liso.inputs["Color"].default_value = _color(color_cielo)
        liso.inputs["Strength"].default_value = 1.0
        l.new(camino.outputs["Is Camera Ray"], mezcla.inputs["Fac"])
        l.new(fondo_n.outputs["Background"], mezcla.inputs[1])
        l.new(liso.outputs["Background"], mezcla.inputs[2])
        l.new(mezcla.outputs["Shader"], salida.inputs["Surface"])
    return mundo


def sol(direccion=(-40, 0, 35), fuerza: float = 3.0, color: str = "#fff1dc", suavidad: float = 2.0):
    """Luz principal tipo sol. direccion = (giro X, giro Y, giro Z) en grados."""
    datos = bpy.data.lights.new("sol", type="SUN")
    datos.energy = fuerza
    datos.color = _color(color)[:3]
    datos.angle = math.radians(suavidad)
    obj = bpy.data.objects.new("sol", datos)
    bpy.context.collection.objects.link(obj)
    obj.rotation_euler = tuple(math.radians(x) for x in direccion)
    return obj


def foco(pos, objetivo=None, fuerza: float = 800, color: str = "#ffffff", tam: float = 1.5):
    """Luz de área que ilumina al héroe de frente (evita siluetas)."""
    datos = bpy.data.lights.new("foco", type="AREA")
    datos.energy = fuerza
    datos.color = _color(color)[:3]
    datos.size = tam
    obj = bpy.data.objects.new("foco", datos)
    bpy.context.collection.objects.link(obj)
    obj.location = pos
    if objetivo is not None:
        mirar(obj, objetivo)
    return obj


def bombilla(pos, color: str = "#ffb066", fuerza: float = 50, radio: float = 0.1):
    datos = bpy.data.lights.new("bombilla", type="POINT")
    datos.energy = fuerza
    datos.color = _color(color)[:3]
    datos.shadow_soft_size = radio
    obj = bpy.data.objects.new("bombilla", datos)
    bpy.context.collection.objects.link(obj)
    obj.location = pos
    return obj


def halo(pos, color: str = "#ffcf8a", tam: float = 0.6, fuerza: float = 25.0):
    """Fuente de luz visible con resplandor (lámpara, foco del púlpito, sol bajo detrás del sujeto):
    una esfera que brilla y además ilumina. Con brillo() el resplandor se ve como halo."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=tam / 2, location=pos, segments=24, ring_count=12)
    o = bpy.context.object
    m = bpy.data.materials.new("halo")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    sal = nt.nodes.new("ShaderNodeOutputMaterial")
    emi = nt.nodes.new("ShaderNodeEmission")
    emi.inputs["Color"].default_value = _color(color)
    emi.inputs["Strength"].default_value = fuerza
    nt.links.new(emi.outputs[0], sal.inputs["Surface"])
    o.data.materials.append(m)
    return o


def brillo(fuerza: float = 0.6, umbral: float = 1.0):
    """Resplandor de las luces (como en los virales: halo cálido alrededor de lámparas y faros).
    Se hace en el compositor, casi sin costo de render."""
    escena = bpy.context.scene
    escena.use_nodes = True
    nt = escena.node_tree
    capas = next((n for n in nt.nodes if n.type == "R_LAYERS"), None) or nt.nodes.new("CompositorNodeRLayers")
    comp = next((n for n in nt.nodes if n.type == "COMPOSITE"), None) or nt.nodes.new("CompositorNodeComposite")
    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "MEDIUM"
    glare.threshold = umbral
    glare.mix = max(-1.0, min(1.0, fuerza - 1.0))   # -1 = solo imagen, 0 = mitad, 1 = solo brillo
    glare.size = 8
    nt.links.new(capas.outputs["Image"], glare.inputs["Image"])
    nt.links.new(glare.outputs["Image"], comp.inputs["Image"])
    return glare


def multitud(n: int = 200, centro=(0, 0, 0), ancho: float = 20, fondo: float = 12, alto: float = 1.7,
             colores=("#c0392b", "#2f4f9e", "#e6b800", "#3b8f4f", "#ffffff", "#8e44ad", "#d35400"),
             semilla: int = 7, mirando: float = 0.0):
    """Muchas personas simples sin rasgos (cuerpo de color y cabeza), como en los virales de
    multitudes. Se dibujan como copias ligeras: cientos cuestan poco. mirando = hacia dónde (grados)."""
    import random
    rnd = random.Random(semilla)
    piel = material("piel_multitud", "#c99a74", rugosidad=0.6)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.18 * alto / 1.7, depth=0.75 * alto / 1.7, vertices=12)
    cuerpo_base = bpy.context.object
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12 * alto / 1.7, segments=12, ring_count=8)
    cabeza_base = bpy.context.object
    pintar(cabeza_base, piel)
    mats = [material(f"ropa_{c}", c, rugosidad=0.8) for c in colores]
    cuerpo_base.data.materials.append(mats[0])          # un hueco de material que cada copia cambia
    grupo = _vacio("multitud")
    for k in range(n):
        x = centro[0] + rnd.uniform(-ancho / 2, ancho / 2)
        y = centro[1] + rnd.uniform(-fondo / 2, fondo / 2)
        esc = rnd.uniform(0.9, 1.08)
        cuerpo = cuerpo_base.copy()                     # comparte la malla: copia ligera
        bpy.context.collection.objects.link(cuerpo)
        cuerpo.location = (x, y, centro[2] + 0.55 * alto * esc)
        cuerpo.scale = (esc, esc, esc)
        cuerpo.rotation_euler = (0, 0, math.radians(mirando + rnd.uniform(-20, 20)))
        cuerpo.material_slots[0].link = "OBJECT"        # color propio sin copiar la malla
        cuerpo.material_slots[0].material = mats[rnd.randrange(len(mats))]
        cuerpo.parent = grupo
        cab = cabeza_base.copy()
        bpy.context.collection.objects.link(cab)
        cab.location = (x, y, centro[2] + 1.02 * alto * esc)
        cab.scale = (esc, esc, esc)
        cab.parent = grupo
    bpy.data.objects.remove(cuerpo_base, do_unlink=True)
    bpy.data.objects.remove(cabeza_base, do_unlink=True)
    return grupo


def niebla(densidad: float = 0.02, color: str = "#c8d0e0"):
    """Niebla de volumen suave en toda la escena (da profundidad). Densidad baja: cuesta tiempo de render."""
    mundo = bpy.context.scene.world
    if not mundo:
        mundo = ambiente()
    n, l = mundo.node_tree.nodes, mundo.node_tree.links
    vol = n.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = densidad
    vol.inputs["Color"].default_value = _color(color)
    salida = next(x for x in n if x.type == "OUTPUT_WORLD")
    l.new(vol.outputs["Volume"], salida.inputs["Volume"])


# ---------------------------------------------------------------- materiales
def material(nombre: str, color: str = "#cccccc", metal: float = 0.0, rugosidad: float = 0.5,
             emision: str | None = None, fuerza_emision: float = 3.0, vidrio: bool = False, alfa: float = 1.0):
    """Material PBR: pintura de coche (metal 0.6, rugosidad 0.25), metal (1, 0.3), vidrio (vidrio=True),
    goma (0, 0.9), luz (emision='#ffcc66')."""
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = _color(color)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rugosidad
    if vidrio:
        p.inputs["Transmission Weight"].default_value = 1.0
        p.inputs["Roughness"].default_value = 0.02
        p.inputs["IOR"].default_value = 1.45
    if emision:
        p.inputs["Emission Color"].default_value = _color(emision)
        p.inputs["Emission Strength"].default_value = fuerza_emision
    if alfa < 1:
        p.inputs["Alpha"].default_value = alfa
    return m


def pintar(obj, mat):
    """Pone un material a un objeto (y a todos sus hijos)."""
    objs = [obj] + list(obj.children_recursive)
    for o in objs:
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(mat)
    return obj


# ---------------------------------------------------------------- objetos
def _vacio(nombre: str):
    obj = bpy.data.objects.new(nombre, None)
    bpy.context.collection.objects.link(obj)
    return obj


def modelo(nombre: str, alto: float | None = None, largo: float | None = None, pos=(0, 0, 0), giro: float = 0.0):
    """Un modelo de la biblioteca ('paquete/nombre', los mismos del catálogo). Devuelve un objeto padre
    que se mueve, gira y escala como uno solo. alto/largo en metros (escala proporcional)."""
    try:
        cat = json.load(open(os.path.join(MODELOS, "catalogo.json"), encoding="utf-8"))
    except (OSError, ValueError):
        cat = {}
    ruta = cat.get(nombre)
    padre = _vacio(nombre.split("/")[-1])
    if not ruta:
        print(f"AVISO kit: el modelo «{nombre}» no está en la biblioteca", flush=True)
        return padre
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELOS, ruta))
    nuevos = [o for o in bpy.data.objects if o not in antes]
    for o in nuevos:
        if o.parent is None:
            o.parent = padre
    bpy.context.view_layer.update()
    mallas = [o for o in nuevos if o.type == "MESH"]
    if mallas and (alto or largo):
        from mathutils import Vector
        puntos = [o.matrix_world @ Vector(c) for o in mallas for c in o.bound_box]
        dx = max(p.x for p in puntos) - min(p.x for p in puntos)
        dy = max(p.y for p in puntos) - min(p.y for p in puntos)
        dz = max(p.z for p in puntos) - min(p.z for p in puntos)
        escala = (alto / dz) if alto and dz else (largo / max(dx, dy)) if largo and max(dx, dy) else 1.0
        padre.scale = (escala, escala, escala)
    padre.location = pos
    padre.rotation_euler[2] = math.radians(giro)
    return padre


def caja(tam=(1, 1, 1), pos=(0, 0, 0), mat=None, bisel: float = 0.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.object
    o.scale = tam
    if bisel:
        b = o.modifiers.new("bisel", "BEVEL")
        b.width, b.segments = bisel, 3
    if mat:
        pintar(o, mat)
    return o


def esfera(radio: float = 1.0, pos=(0, 0, 0), mat=None, suave: bool = True):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radio, location=pos, segments=64, ring_count=32)
    o = bpy.context.object
    if suave:
        bpy.ops.object.shade_smooth()
    if mat:
        pintar(o, mat)
    return o


def cilindro(radio: float = 0.5, alto: float = 1.0, pos=(0, 0, 0), mat=None):
    bpy.ops.mesh.primitive_cylinder_add(radius=radio, depth=alto, location=pos, vertices=48)
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    if mat:
        pintar(o, mat)
    return o


def suelo(color: str = "#3a3a40", tam: float = 400, rugosidad: float = 0.85, metal: float = 0.0):
    bpy.ops.mesh.primitive_plane_add(size=tam, location=(0, 0, 0))
    o = bpy.context.object
    pintar(o, material("suelo", color, metal=metal, rugosidad=rugosidad))
    return o


def tierra(radio: float = 5.0, pos=(0, 0, 0)):
    """La Tierra con el mapa real de la NASA (si está). tierra_punto(lat, lon) da la posición de un lugar."""
    o = esfera(radio, pos)
    m = bpy.data.materials.new("tierra")
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Roughness"].default_value = 0.7
    ruta = os.path.join(MODELOS, "tierra.jpg")
    if os.path.exists(ruta):
        nt = m.node_tree
        N, L = nt.nodes.new, nt.links.new
        # Mapa equirectangular calculado a mano (así tierra_punto coincide exacto con el dibujo):
        # u = 0,5 - atan2(y, x) / 2π ; v = 0,5 + atan2(z, √(x²+y²)) / π
        coord, sep = N("ShaderNodeTexCoord"), N("ShaderNodeSeparateXYZ")
        L(coord.outputs["Object"], sep.inputs[0])

        def op(tipo, *entradas):
            n = N("ShaderNodeMath")
            n.operation = tipo
            for k, e in enumerate(entradas):
                if isinstance(e, (int, float)):
                    n.inputs[k].default_value = e
                else:
                    L(e, n.inputs[k])
            return n.outputs[0]
        x, y, z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
        u = op("ADD", op("MULTIPLY", op("ARCTAN2", y, x), -1 / (2 * math.pi)), 0.5)
        h = op("SQRT", op("ADD", op("MULTIPLY", x, x), op("MULTIPLY", y, y)))
        v = op("ADD", op("MULTIPLY", op("ARCTAN2", z, h), 1 / math.pi), 0.5)
        uv = N("ShaderNodeCombineXYZ")
        L(u, uv.inputs[0])
        L(v, uv.inputs[1])
        tex = N("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(ruta)
        tex.extension = "REPEAT"
        L(uv.outputs[0], tex.inputs["Vector"])
        L(tex.outputs["Color"], p.inputs["Base Color"])
    else:
        p.inputs["Base Color"].default_value = _color("#2a5fa8")
    pintar(o, m)
    o["radio"] = radio
    return o


def tierra_punto(t, lat: float, lon: float, alto: float = 0.0):
    """Posición 3D de un lugar sobre la Tierra hecha con tierra() (misma proyección del mapa)."""
    from mathutils import Vector
    r = float(t.get("radio", 5.0)) * (1 + alto)
    la, lo = math.radians(lat), math.radians(lon)
    local = Vector((r * math.cos(la) * math.cos(lo), -r * math.cos(la) * math.sin(lo), r * math.sin(la)))
    return t.matrix_world @ local


def texto3d(texto: str, pos=(0, 0, 0), tam: float = 0.5, color: str = "#ffffff", grosor: float = 0.05, brillo: float = 0):
    """Texto 3D (cartel, cifra dentro del mundo)."""
    bpy.ops.object.text_add(location=pos)
    o = bpy.context.object
    o.data.body = texto
    o.data.size = tam
    o.data.extrude = grosor
    o.data.align_x = "CENTER"
    o.rotation_euler = (math.radians(90), 0, 0)
    pintar(o, material("texto", color, emision=color if brillo else None, fuerza_emision=brillo))
    return o


def imagen_plana(ruta: str, alto: float = 1.0, pos=(0, 0, 0), mirar_a=None):
    """Una imagen PNG (con transparencia) como recorte dentro del mundo: personajes, dibujos detallados."""
    if not os.path.exists(ruta):
        print(f"AVISO kit: no existe la imagen {ruta}", flush=True)
        return _vacio("imagen")
    img = bpy.data.images.load(ruta)
    ancho = alto * img.size[0] / max(1, img.size[1])
    bpy.ops.mesh.primitive_plane_add(size=1, location=pos)
    o = bpy.context.object
    o.scale = (ancho, alto, 1)
    o.rotation_euler = (math.radians(90), 0, 0)
    m = bpy.data.materials.new("imagen")
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], p.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], p.inputs["Alpha"])
    nt.links.new(tex.outputs["Color"], p.inputs["Emission Color"])
    p.inputs["Emission Strength"].default_value = 0.6
    p.inputs["Roughness"].default_value = 1.0
    try:
        m.blend_method = "HASHED"
    except (AttributeError, TypeError):
        pass
    pintar(o, m)
    if mirar_a is not None:
        mirar(o, mirar_a)
    return o


# ---------------------------------------------------------------- cámara y movimiento
def camara(lente: float = 35, pos=(0, -6, 1.6), desenfoque: float = 0.0, foco_en=None):
    """Cámara activa. desenfoque: 0 (todo nítido) a 1 (mucho); foco_en: objeto que queda nítido."""
    datos = bpy.data.cameras.new("camara")
    datos.lens = lente
    datos.sensor_fit = "VERTICAL"
    if desenfoque > 0:
        datos.dof.use_dof = True
        datos.dof.aperture_fstop = max(1.2, 8 - 6.5 * desenfoque)
        if foco_en is not None:
            datos.dof.focus_object = foco_en
    obj = bpy.data.objects.new("camara", datos)
    bpy.context.collection.objects.link(obj)
    obj.location = pos
    bpy.context.scene.camera = obj
    return obj


def mirar(obj, objetivo):
    """El objeto (cámara o luz) apunta siempre al objetivo, aunque se mueva."""
    for c in [c for c in obj.constraints if c.type == "TRACK_TO"]:
        obj.constraints.remove(c)
    c = obj.constraints.new("TRACK_TO")
    c.target = objetivo
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"
    return obj


def _cuadro(segundo: float) -> int:
    return 1 + int(round(segundo * FPS))


def mover(obj, desde_s: float, desde_pos, hasta_s: float, hasta_pos, suave: bool = True):
    """Mueve un objeto (o la cámara) de una posición a otra entre dos segundos."""
    obj.location = desde_pos
    obj.keyframe_insert("location", frame=_cuadro(desde_s))
    obj.location = hasta_pos
    obj.keyframe_insert("location", frame=_cuadro(hasta_s))
    _curvas(obj, suave)
    return obj


def girar(obj, desde_s: float, desde_grados, hasta_s: float, hasta_grados, suave: bool = True):
    """Gira un objeto (grados en X, Y, Z) entre dos segundos."""
    obj.rotation_euler = tuple(math.radians(x) for x in desde_grados)
    obj.keyframe_insert("rotation_euler", frame=_cuadro(desde_s))
    obj.rotation_euler = tuple(math.radians(x) for x in hasta_grados)
    obj.keyframe_insert("rotation_euler", frame=_cuadro(hasta_s))
    _curvas(obj, suave)
    return obj


def escalar(obj, desde_s: float, desde, hasta_s: float, hasta, suave: bool = True):
    obj.scale = (desde,) * 3 if isinstance(desde, (int, float)) else desde
    obj.keyframe_insert("scale", frame=_cuadro(desde_s))
    obj.scale = (hasta,) * 3 if isinstance(hasta, (int, float)) else hasta
    obj.keyframe_insert("scale", frame=_cuadro(hasta_s))
    _curvas(obj, suave)
    return obj


def orbitar(obj, centro, radio: float, altura: float, desde_s: float, desde_grados: float,
            hasta_s: float, hasta_grados: float, pasos: int = 12):
    """La cámara da vueltas alrededor de un punto (o del objeto que se le pase)."""
    c = centro.location if hasattr(centro, "location") else centro
    for k in range(pasos + 1):
        f = k / pasos
        ang = math.radians(desde_grados + (hasta_grados - desde_grados) * f)
        obj.location = (c[0] + radio * math.sin(ang), c[1] - radio * math.cos(ang), c[2] + altura)
        obj.keyframe_insert("location", frame=_cuadro(desde_s + (hasta_s - desde_s) * f))
    _curvas(obj, True)
    return obj


def visible(obj, segundo: float, si: bool):
    """Aparece o desaparece un objeto en un segundo (para tomas distintas en la misma escena)."""
    for o in [obj] + list(obj.children_recursive):
        o.hide_render = not si
        o.keyframe_insert("hide_render", frame=_cuadro(segundo))
    return obj


def corte(segundo: float, cam_pos, objetivo, lente: float | None = None):
    """Corte de toma: en ese segundo la cámara salta a otra posición (sin movimiento intermedio)."""
    cam = bpy.context.scene.camera
    f = _cuadro(segundo)
    cam.location = cam_pos
    cam.keyframe_insert("location", frame=f)
    if lente:
        cam.data.lens = lente
        cam.data.keyframe_insert("lens", frame=f)
    mirar(cam, objetivo)
    for fc in _fcurves(cam):
        for k in fc.keyframe_points:
            if int(k.co[0]) == f:
                k.interpolation = "CONSTANT"
    return cam


def _fcurves(obj):
    ad = obj.animation_data
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except AttributeError:  # Blender 4.4+: acciones por capas
        curvas = []
        for capa in getattr(ad.action, "layers", []):
            for tira in capa.strips:
                for bolsa in getattr(tira, "channelbags", []):
                    curvas.extend(bolsa.fcurves)
        return curvas


def _curvas(obj, suave: bool):
    for fc in _fcurves(obj):
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER" if suave else "LINEAR"


# ---------------------------------------------------------------- tomas y luz en un solo comando
_PUNTO = {}


def _punto_de_mira():
    """Un punto invisible al que mira la cámara (se mueve y salta con cada toma)."""
    if "obj" not in _PUNTO:
        cam = bpy.context.scene.camera or camara()
        p = _vacio("punto_de_mira")
        mirar(cam, p)
        if cam.data.dof.use_dof and cam.data.dof.focus_object is None:
            cam.data.dof.focus_object = p
        _PUNTO["obj"] = p
    return _PUNTO["obj"]


def _donde(x):
    """Posición real en el mundo de un objeto (o el punto tal cual)."""
    if hasattr(x, "matrix_world"):
        bpy.context.view_layer.update()      # que la posición esté al día aunque se acabe de mover
        t = tuple(x.matrix_world.translation)
        return t if len(t) == 3 else tuple(x.location)
    return tuple(x)


def _clave_pos(obj, segundo: float, pos, salto: bool = True):
    """Clave de posición al empezar una toma. Las tomas terminan un cuadro antes de la siguiente, así el
    paso de una a otra es un corte seco y no un viaje de la cámara."""
    obj.location = pos
    obj.keyframe_insert("location", frame=_cuadro(segundo))


def _fin(inicio: float, fin: float) -> int:
    return max(_cuadro(inicio) + 1, _cuadro(fin) - 1)


def toma(inicio: float, fin: float, movimiento: str, sujeto, distancia: float = 4.0, altura: float = 1.4,
         lado: float = 0.0, lente: float | None = None, fuerza: float = 1.0):
    """UNA toma completa en un comando: corta en 'inicio' y mueve la cámara hasta 'fin' mirando al sujeto.
    movimiento:
      'acercar'  → se acerca despacio al sujeto (el más usado en los virales)
      'alejar'   → se aleja y descubre el lugar
      'lateral'  → avanza de lado (travelling) manteniendo al sujeto en cuadro
      'orbitar'  → gira alrededor del sujeto
      'subir'    → sube mirando hacia abajo (revela la escala: multitudes, ciudades)
      'seguir'   → acompaña al sujeto si este se mueve (úsalo con mover() del sujeto)
      'fija'     → casi quieta, con un respiro mínimo
    sujeto: objeto o punto (x, y, z). distancia en metros; lado en grados (0 = de frente, 90 = de lado).
    fuerza: cuánto se mueve (0.5 suave, 1 normal, 1.5 marcado)."""
    cam = bpy.context.scene.camera or camara()
    p = _punto_de_mira()
    cx, cy, cz = _donde(sujeto)
    mira = (cx, cy, cz + altura * 0.35)
    ang = math.radians(lado)

    def pos(d, extra_ang=0.0, dz=0.0):
        a = ang + extra_ang
        return (cx + d * math.sin(a), cy - d * math.cos(a), cz + altura + dz)

    m = movimiento
    if m == "acercar":
        a, b = pos(distancia * (1 + 0.35 * fuerza)), pos(distancia)
    elif m == "alejar":
        a, b = pos(distancia), pos(distancia * (1 + 0.5 * fuerza), dz=0.4 * fuerza)
    elif m == "lateral":
        a, b = pos(distancia, -0.35 * fuerza), pos(distancia, 0.35 * fuerza)
    elif m == "orbitar":
        pasos = 6
        _clave_pos(cam, inicio, pos(distancia, -0.6 * fuerza), True)
        for k in range(1, pasos + 1):
            f = k / pasos
            cam.location = pos(distancia, -0.6 * fuerza + 1.2 * fuerza * f)
            cam.keyframe_insert("location", frame=_fin(inicio, fin) if k == pasos else _cuadro(inicio + (fin - inicio) * f))
        _clave_pos(p, inicio, mira, True)
        p.location = mira
        p.keyframe_insert("location", frame=_fin(inicio, fin))
        a = b = None
    elif m == "subir":
        a, b = pos(distancia, dz=-0.3), pos(distancia * 1.2, dz=2.5 * fuerza)
    elif m == "seguir" and hasattr(sujeto, "location"):
        # dónde está el sujeto al empezar y al terminar la toma (si se mueve, la cámara lo acompaña)
        escena = bpy.context.scene
        puntos = []
        for f in (_cuadro(inicio), _fin(inicio, fin)):
            escena.frame_set(f)
            puntos.append(tuple(sujeto.matrix_world.translation))
        escena.frame_set(1)
        (x0, y0, z0), (x1, y1, z1) = puntos
        off = (distancia * math.sin(ang), -distancia * math.cos(ang), altura)
        _clave_pos(cam, inicio, (x0 + off[0], y0 + off[1], z0 + off[2]), True)
        cam.location = (x1 + off[0] * 0.9, y1 + off[1] * 0.9, z1 + off[2])
        cam.keyframe_insert("location", frame=_fin(inicio, fin))
        _clave_pos(p, inicio, (x0, y0, z0 + altura * 0.35), True)
        p.location = (x1, y1, z1 + altura * 0.35)
        p.keyframe_insert("location", frame=_fin(inicio, fin))
        a = b = None
    else:  # fija
        a, b = pos(distancia), pos(distancia * (1 - 0.04 * fuerza))
    if a is not None:
        _clave_pos(cam, inicio, a, True)
        cam.location = b
        cam.keyframe_insert("location", frame=_fin(inicio, fin))
        _clave_pos(p, inicio, mira, True)
        p.location = mira
        p.keyframe_insert("location", frame=_fin(inicio, fin))
    if lente:
        cam.data.lens = lente
        cam.data.keyframe_insert("lens", frame=_cuadro(inicio))
        for fc in _fcurves(cam.data):
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"   # el lente cambia de golpe en el corte
    return cam


def temblor(inicio: float, fin: float, fuerza: float = 0.05):
    """Sacudida de cámara (golpes, explosiones, frenazos) entre dos segundos."""
    cam = bpy.context.scene.camera
    if cam is None:
        return
    if not cam.animation_data or not _fcurves(cam):
        cam.keyframe_insert("location", frame=_cuadro(inicio))
    for fc in _fcurves(cam):
        if fc.data_path != "location":
            continue
        ruido = fc.modifiers.new("NOISE")
        ruido.scale = 2.0
        ruido.strength = fuerza * 2
        ruido.use_restricted_range = True
        ruido.frame_start = _cuadro(inicio)
        ruido.frame_end = _cuadro(fin)
        ruido.blend_in = ruido.blend_out = 2


_ESTILOS_LUZ = {
    # (color principal, fuerza principal, color relleno, fuerza relleno, color borde, fuerza borde)
    "calida": ("#ffd6a0", 1.0, "#ffe9d0", 0.45, "#ffb070", 0.7),
    "dramatica": ("#ffcf8a", 1.2, "#2a3550", 0.18, "#ffb060", 1.1),
    "dia": ("#fff6e8", 1.0, "#cfe3ff", 0.6, "#ffffff", 0.5),
    "noche": ("#cfdcff", 0.9, "#1c2a50", 0.3, "#7fa8ff", 1.0),
    "misterio": ("#a8c0ff", 0.9, "#1a1830", 0.15, "#ff7a3a", 1.0),
    "peligro": ("#ff6a4a", 1.1, "#301818", 0.2, "#ffb060", 1.0),
}


def iluminar(sujeto, estilo: str = "calida", fuerza: float = 1.0, distancia: float = 5.0, halo_atras: bool = True):
    """Luz de cine en un comando (nunca siluetas): principal de frente-lado, relleno del otro lado, borde
    por detrás y, si se pide, un halo visible detrás del sujeto como en los virales.
    estilo: 'calida' | 'dramatica' | 'dia' | 'noche' | 'misterio' | 'peligro'."""
    cp, fp, cr, fr, cb, fb = _ESTILOS_LUZ.get(estilo, _ESTILOS_LUZ["calida"])
    if not hasattr(sujeto, "matrix_world"):  # un punto: se crea un objetivo invisible ahí
        punto = _vacio("luz_objetivo")
        punto.location = tuple(sujeto)
        sujeto = punto
    x, y, z = _donde(sujeto)
    d = distancia
    base = 220 * d * d * fuerza            # fuerza que llega igual sin importar la distancia
    luces = [
        foco((x + 0.6 * d, y - 0.9 * d, z + 0.8 * d), sujeto, fuerza=base * fp, color=cp, tam=d * 0.6),
        foco((x - 0.9 * d, y - 0.5 * d, z + 0.4 * d), sujeto, fuerza=base * fr, color=cr, tam=d * 0.8),
        foco((x - 0.3 * d, y + 0.9 * d, z + 0.7 * d), sujeto, fuerza=base * fb, color=cb, tam=d * 0.4),
    ]
    if halo_atras:
        luces.append(halo((x + 0.15 * d, y + 1.6 * d, z + 0.55 * d), color=cb, tam=0.25 * d, fuerza=20 * fuerza))
    return luces

