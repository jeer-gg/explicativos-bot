"""Prueba de 5 segundos (dos tomas) con el ESTILO NUEVO: todo modelado desde cero en Blender.

Un deportivo rojo (carrocería, cabina de vidrio, ruedas con rin cromado, faros encendidos y alerón)
y un personaje propio que lo señala sorprendido, en una calle al atardecer con luz realista (HDRI),
un foco de frente (nada de siluetas) y la cámara acercándose. Sirve para medir el tiempo de render y
ver el estilo. Uso: blender -b -P blender/prueba.py -- --inicio 1 --fin 24 --salida cuadros --calidad media
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import ambiente, brillo, camara, halo, iluminar, preparar, renderizar, suelo, toma  # noqa: E402
from modelar import (agrupar, bloque, expresion, extruir, mat, mirar_a, personaje3d,  # noqa: E402
                     pose, torno)


def deportivo(color="#d4202a", pos=(0, 0, 0)):
    """Coche deportivo hecho desde cero: así es como Claude construye los objetos de cada video."""
    pintura, vidrio, goma, cromo, luz = mat("pintura", color), mat("vidrio"), mat("goma"), mat("cromo"), mat("luz", "#fff4d0")
    piezas = [
        bloque((4.4, 1.95, 0.62), (0, 0, 0.62), pintura, redondeo=0.28),               # carrocería baja
        bloque((2.1, 1.6, 0.5), (0.2, 0, 1.08), vidrio, redondeo=0.22),                # cabina de vidrio
        bloque((2.0, 1.55, 0.06), (0.2, 0, 1.34), pintura, redondeo=0.03),             # techo
        extruir([(-0.2, 0), (0.25, 0), (0.25, 0.08), (-0.25, 0.1)], 1.9, pintura, pos=(-2.15, 0.95, 1.05)),  # alerón
    ]
    for x in (1.35, -1.35):                                                              # 4 ruedas
        for y in (0.98, -0.98):
            llanta = torno([(0.0, 0.16), (0.33, 0.16), (0.4, 0.12), (0.42, 0.0), (0.4, -0.12), (0.33, -0.16), (0.0, -0.16)],
                           goma, pos=(x, y, 0.42), giro=(90, 0, 0))
            rin = torno([(0.0, 0.17), (0.24, 0.17), (0.26, 0.14), (0.0, 0.14)], cromo, pos=(x, y, 0.42),
                        giro=(90 if y > 0 else -90, 0, 0))
            piezas += [llanta, rin]
    for y in (0.62, -0.62):                                                              # faros y luces traseras
        piezas.append(bloque((0.08, 0.42, 0.1), (2.2, y, 0.75), luz, redondeo=0.03))
        piezas.append(bloque((0.06, 0.4, 0.08), (-2.2, y, 0.78), mat("luz", "#ff2a1a"), redondeo=0.02))
    return agrupar("deportivo", piezas, pos)   # sin contorno: los virales de referencia no lo usan


preparar(segundos=5)
ambiente("atardecer", fuerza=1.3, fondo=False, color_cielo="#f3b98c")   # luz del HDRI, cielo liso detrás (más limpio)
suelo("#2b2b30", rugosidad=0.6)
asfalto, linea = mat("piedra", "#1c1c20"), mat("plastico", "#f2f2f2")
bloque((200, 8, 0.02), (0, 0, 0.01), asfalto, redondeo=0)
for k in range(-25, 25):
    bloque((1.6, 0.15, 0.01), (k * 4, 0, 0.025), linea, redondeo=0)

coche = deportivo(pos=(0, 0, 0))
coche.rotation_euler[2] = 0.5
yo = personaje3d({"ropa": "#f39c12", "pantalon": "#2c3e66", "pelo": "corto", "gafas": True,
                  "expresion": "sorpresa", "pose": "senala"}, pos=(1.9, -2.6, 0))
mirar_a(yo, coche)
expresion(yo, "neutral", segundo=0.0)
expresion(yo, "sorpresa", segundo=1.2)
pose(yo, "parado", segundo=0.0)
pose(yo, "senala", segundo=1.4)

# luz de cine en un comando (principal, relleno, borde y halo detrás): nada queda en silueta
iluminar(coche, "calida", distancia=6)
iluminar(yo, "calida", fuerza=0.6, distancia=3, halo_atras=False)
halo((-7, 9, 4.5), color="#ffcf8a", tam=0.7, fuerza=30)   # farola detrás
brillo(0.6)

# dos tomas: el coche (la cámara se acerca) y el personaje sorprendido (de lado)
camara(lente=30, desenfoque=0.2)
toma(0.0, 2.6, "acercar", coche, distancia=9, altura=1.6, lado=25)
toma(2.6, 5.0, "orbitar", yo, distancia=3.2, altura=1.5, lado=-20, fuerza=0.6)
renderizar()
