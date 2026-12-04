// Ejemplo del MODO CINE 3D: «¿Y si la Tierra se frenara en seco?»
// Dos mundos (la calle al atardecer y el espacio) definidos UNA vez arriba; cada toma solo mueve la
// cámara y los objetos y pinta con pintar3d. El motor pone subtítulos, sellos y transiciones.
import { armar, tramo, salida } from './engine.js';
import { ambiente, escena, modelo, faros, bombilla, planeta, linea3d, particulas, personaje2d, camara, viaje, orbitar,
  seguir, temblor, pintar3d, cifra, THREE } from './cine.js';

// ---------- mundo 1: una calle de ciudad al atardecer ----------
const calle = escena({ cielo: 'atardecer', niebla: 0.03, lucesLejanas: 1400 });
await ambiente(calle, 'atardecer', { fuerza: 1.1 });  // luz y reflejos realistas
for (let i = -22; i <= 22; i++) {
  const tramoCalle = await modelo(i % 2 ? 'ciudad-basica/road-straight-lightposts' : 'ciudad-basica/road-straight');
  tramoCalle.position.set(0, 0, i);
  calle.add(tramoCalle);
  for (const lado of [-1, 1]) {
    const acera = await modelo('ciudad-basica/pavement');
    acera.position.set(lado, 0, i);
    const tipos = ['building-small-a', 'building-small-b', 'building-small-c', 'building-small-d', 'building-garage', 'grass-trees-tall'];
    const edificio = await modelo('ciudad-basica/' + tipos[(((i * 7 + lado * 3) % tipos.length) + tipos.length) % tipos.length]);
    edificio.position.set(lado * 2, 0, i);
    edificio.rotation.y = lado > 0 ? -Math.PI / 2 : Math.PI / 2;
    calle.add(acera, edificio);
  }
  if (i % 2 === 0) for (const lado of [-1, 1]) {
    const foco = bombilla('#ffb066', 0.05, { fuerza: 2.6, luz: Math.abs(i) < 8 && lado > 0 });
    foco.position.set(lado * 0.42, 0.62, i);
    calle.add(foco);
  }
}
const camion = faros(await modelo('carreras/vehicle-truck-red', { largo: 0.62 }));
const camion2 = faros(await modelo('carreras/vehicle-truck-yellow', { largo: 0.62 }));
const moto = faros(await modelo('carreras/vehicle-motorcycle', { largo: 0.4 }));
// Personajes de caricatura 2D dentro del mundo 3D: "TÚ" (siempre con camiseta naranja) y una vecina
const tu = personaje2d({ pelo: 'corto', colorPelo: '#2B1B12', ropa: '#FF7A1A', pantalon: '#2C3E66' }, { alto: 0.42 });
const vecina = personaje2d({ pelo: 'largo', colorPelo: '#6B3A1E', ropa: '#7A4FD0', pantalon: '#3B3B48', accesorio: 'lentes' }, { alto: 0.4 });
calle.add(camion, camion2, moto, tu, vecina);
const polvo = calle.add(particulas({ tipo: 'polvo', n: 500, area: [3, 1.2, 6], centro: [0, 0, -2] }));
polvo.visible = false;  // solo aparece cuando todo sale disparado

// ---------- mundo 2: la Tierra desde el espacio ----------
const espacio = escena({ cielo: 'espacio', suelo: false, niebla: 0 });
await ambiente(espacio, 'noche', { fuerza: 1.1 });  // luz y reflejos realistas
const tierra = espacio.add(planeta('tierra', 5));
const giro = espacio.add(linea3d(Array.from({ length: 40 }, (_, k) => {
  const a = -0.4 + k * 0.09;
  return [Math.cos(a) * 5.7, Math.sin(a) * 0.9, Math.sin(a) * 5.7];
}), { color: '#ffb43a', grosor: 0.07 }));

const cam = camara(38);

export default armar({
  frases: [
    '¿Y si la Tierra se frenara en seco? Ahora mismo giras a mil seiscientos setenta kilómetros por hora.',
    'Si el planeta se detiene, tú no. Todo lo que no está atado sale disparado hacia el este.',
  ],
  subtitulos: { modo: 'cine', resalte: '#FFB020' },
  tomas: [
    { // GANCHO: el primer segundo es el momento más fuerte del video (todo ya está saliendo
      // disparado y TÚ en primer plano, asustado); la explicación viene después.
      t: 0,
      dibujar: (g, t, tl, p) => {
        const v = 0.35 + 0.4 * p;
        camion.rotation.set(-v * 0.9, 0.4, v * 0.7);
        camion.position.set(0.32, 0.05 + v * 0.45, -1.4 - v * 2.5);
        camion2.rotation.set(v * 0.8, Math.PI + v * 2.2, 0);
        camion2.position.set(-0.34, 0.04 + v * 0.35, -1.9 - v * 2);
        moto.rotation.set(0, 0, v * 2.4);
        moto.position.set(-0.12, 0.1 + v * 0.5, -1.1 - v * 2.2);
        tu.position.set(0.05, 0.05 + v * 0.15, 0);
        tu.pose({ expresion: 'asustado', pose: 'parado', habla: true }, tl);
        vecina.position.set(0, 0, 40);
        polvo.visible = true;
        polvo.mover(1 + tl * 3);
        viaje(cam, [0.1, 0.2, 1.35], [0.06, 0.2, 0.9], [0, 0.32, -1.5], [0, 0.34, -1.5], p);
        temblor(cam, t, 0.025);
        pintar3d(g, calle, cam, { foco: cam.position.distanceTo(tu.position) });
      },
    },
    { // plano alto: la ciudad entera girando con el planeta; la cifra en su cápsula
      desde: 'Ahora',
      dibujar: (g, t, tl, p) => {
        polvo.visible = false;
        camion.rotation.y = 0;
        camion.position.set(0.18, 0, 2 - tl * 0.9);
        camion2.position.set(-0.18, 0, -3 + tl * 0.5); camion2.rotation.y = Math.PI;
        moto.position.set(0.2, 0, -6 - tl * 0.8);
        tu.position.set(0, 0, 40); vecina.position.set(0, 0, 40);
        viaje(cam, [-1.6, 2.6, 6], [-1.0, 2.1, 4], [0, 0.6, -8], [0, 0.6, -8], p);
        pintar3d(g, calle, cam, { foco: 5 });
        cifra(g, '1.670', 'km/h', tl - 0.6);
      },
    },
    { // la Tierra desde el espacio: la flecha del giro se dibuja y el giro se frena
      desde: 'planeta',
      transicion: 'latigo',
      dibujar: (g, t, tl, p) => {
        tierra.girar(1.2 + p * 0.6 * (1 - tramo(p, 0.55, 0.8)));
        giro.progreso(tramo(p, 0, 0.5));
        orbitar(cam, [0, -0.4, 0], 24, 4, 0.4 + p * 0.15);
        pintar3d(g, espacio, cam, { foco: 20, desenfoque: 0.4 });
      },
    },
    { // TÚ en medio de la calle, quieto: la cámara gira a su alrededor
      desde: 'tú',
      dibujar: (g, t, tl, p) => {
        polvo.visible = false;
        tu.position.set(0.1, 0, 0);
        tu.pose({ expresion: tl < 0.8 ? 'serio' : 'asustado', pose: 'parado', habla: true, mira: -0.4 }, tl);
        vecina.position.set(-0.2, 0, -0.18);
        vecina.pose({ expresion: 'sorprendido', pose: 'senala', mira: 0.6 }, tl);
        camion.rotation.set(0, 0, 0); camion.position.set(0.18, 0, -3);
        camion2.rotation.set(0, Math.PI, 0); camion2.position.set(-0.18, 0, -4.5);
        moto.rotation.set(0, 0, 0); moto.position.set(0.2, 0, -6);
        orbitar(cam, [-0.04, 0.2, -0.08], 1.5, 0.04, -0.18 + p * 0.22);
        pintar3d(g, calle, cam, { foco: 1.5 });
      },
    },
    { // todo sale disparado: camiones, moto y polvo hacia delante, con temblor de cámara
      desde: 'Todo',
      transicion: 'flash',
      dibujar: (g, t, tl, p) => {
        const v = Math.pow(tramo(p, 0.08, 1), 2.2);
        camion.rotation.set(-v * 1.1, 0, v * 0.6);
        camion.position.set(0.18, v * 1.1, -0.6 - v * 7);
        camion2.rotation.set(v * 0.8, Math.PI + v * 2.2, 0);
        camion2.position.set(-0.18, v * 0.8, -1.6 - v * 6);
        moto.rotation.set(0, 0, v * 2.4);
        moto.position.set(0.22 + v * 0.4, v * 1.4, -2.6 - v * 5.5);
        tu.position.set(0.3, v * 0.9, -0.4 - v * 6);
        tu.pose({ expresion: 'asustado', pose: 'parado' }, tl);
        vecina.position.set(0, 0, 40);
        polvo.visible = true;
        polvo.mover(tl * 3);
        viaje(cam, [0.05, 0.32, 1.6], [0.05, 0.36, 1.5], [0, 0.25, -4], [0, 0.85, -4], v);
        temblor(cam, t, 0.03 * Math.min(1, v * 3));
        pintar3d(g, calle, cam, { foco: 3 + v * 4 });
      },
    },
  ],
});
