// Extras del motor de lienzo: GSAP (curvas de movimiento, líneas de tiempo, transformación de
// formas con MorphSVG), Rapier (física 2D determinista), Iconify (miles de íconos vectoriales de
// licencia libre), world-atlas + d3-geo (mapas reales), pixi-filters (brillo, rayos de luz,
// desenfoque de movimiento, ondas de choque...), perfect-freehand y perfect-arrows (trazos de pincel
// y flechas curvas) y simplex-noise (temblor orgánico). El workflow los instala en ./npm.
// Todo es "puro": el mismo segundo t da siempre el mismo dibujo, aunque los cuadros se pidan
// en cualquier orden. Si una librería no está, su función lanza un error claro.

export const DISPONIBLE = {gsap: false, morph: false, fisica: false, iconos: false, mapas: false, filtros: false,
  trazos: false, flechas: false, ruido: false};
let RAPIER = null;

const BASE = './npm/node_modules/';

function cargarScript(src) {
  return new Promise((ok, mal) => {
    const s = document.createElement('script');
    s.src = src;
    s.onload = ok;
    s.onerror = () => mal(new Error('no carga ' + src));
    document.head.appendChild(s);
  });
}

/** Se llama una vez antes de cargar el video. Nunca falla: solo marca qué hay disponible. */
export async function iniciar() {
  try {
    await cargarScript(BASE + 'gsap/dist/gsap.min.js');
    DISPONIBLE.gsap = !!window.gsap;
    try {
      await cargarScript(BASE + 'gsap/dist/CustomEase.min.js');
      await cargarScript(BASE + 'gsap/dist/MorphSVGPlugin.min.js');
      window.gsap.registerPlugin(window.CustomEase, window.MorphSVGPlugin);
      DISPONIBLE.morph = !!window.MorphSVGPlugin;
    } catch (e) { /* sin plugins: sigue la base */ }
  } catch (e) { /* sin GSAP */ }
  const PAQ = BASE + '@dimforge/rapier2d-deterministic-compat/';
  let entradas = ['dist/rapier.mjs', 'rapier.mjs', 'rapier.es.js'];
  try {
    const info = await (await fetch(PAQ + 'package.json')).json();
    if (info.module) entradas = [info.module.replace(/^\.\//, ''), ...entradas];
  } catch (e) { /* sin package.json: prueba los nombres conocidos */ }
  for (const archivo of entradas) {
    try {
      const m = await import(PAQ + archivo);
      RAPIER = m.default || m;
      if (RAPIER.init) await RAPIER.init();
      DISPONIBLE.fisica = true;
      break;
    } catch (e) { /* prueba el siguiente nombre */ }
  }
  await Promise.all([cargarIconos(), cargarMapas(), cargarFiltros(), cargarTrazos()]);
  window.EXTRAS = DISPONIBLE;
  // el motor (engine.js) usa estos dos para las transiciones y la sacudida de cámara
  window.EXTRAS_FN = {efecto, ruido};
  return DISPONIBLE;
}

/** Espera a que estén listas las imágenes que pidió el video (íconos). La página la llama
 *  después de cargar el video y antes del primer cuadro. */
export async function listos() {
  await Promise.all(PENDIENTES.splice(0));
}
const PENDIENTES = [];
const AVISOS = [];   // nombres que Claude puede corregir (íconos, países)
const NOTAS = [];    // cosas del equipo (falta WebGL...): no son culpa del video
window.AVISOS_EXTRAS = AVISOS;
window.NOTAS_EXTRAS = NOTAS;

function exigir(clave, nombre) {
  if (!DISPONIBLE[clave]) throw new Error(nombre + ' no está disponible en este equipo');
}

/**
 * Línea de tiempo de GSAP que se consulta por segundo.
 *   const salto = linea({y: 0, giro: 0}, (tl, o) => {
 *     tl.to(o, {y: -300, duration: 0.5, ease: 'power2.out'})
 *       .to(o, {y: 0, duration: 0.6, ease: 'bounce.out'})
 *       .to(o, {giro: 360, duration: 1.1, ease: 'back.inOut(2)'}, 0);
 *   }, 2.0);              // empieza en el segundo 2 del video
 *   const {y, giro} = salto(t);
 */
export function linea(inicial, construir, desde = 0) {
  exigir('gsap', 'GSAP');
  const o = {...inicial};
  const tl = window.gsap.timeline({paused: true});
  construir(tl, o);
  return (t) => {
    tl.time(Math.max(0, t - desde), false);
    return o;
  };
}

/** Curva propia (CustomEase) a partir de un camino SVG de 0,0 a 1,1. Devuelve p → valor. */
export function curva(nombre, caminoSvg) {
  exigir('morph', 'CustomEase');
  const ease = window.CustomEase.create(nombre, caminoSvg);
  return (p) => ease(Math.max(0, Math.min(1, p)));
}

/** Facilidad de GSAP por nombre ('elastic.out(1, 0.4)', 'back.out(3)', 'expo.inOut'...). */
export function ease(nombre) {
  exigir('gsap', 'GSAP');
  const f = window.gsap.parseEase(nombre);
  return (p) => f(Math.max(0, Math.min(1, p)));
}

/**
 * Transforma una forma en otra (MorphSVG). Recibe dos caminos SVG ("M ... Z") en el mismo
 * sistema de coordenadas y devuelve p → Path2D listo para g.fill / g.stroke.
 *   const gota = morfo('M0,-60 C40,-10 40,40 0,40 C-40,40 -40,-10 0,-60Z', 'M-50,0 a50,50 0 1,0 100,0 a50,50 0 1,0 -100,0Z');
 *   g.save(); g.translate(x, y); const p = gota(tramo(t, 3, 4)); g.fill(p); g.stroke(p); g.restore();
 */
export function morfo(caminoA, caminoB, opciones = {}) {
  exigir('morph', 'MorphSVG');
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const el = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  el.setAttribute('d', caminoA);
  svg.appendChild(el);
  svg.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden';
  document.body.appendChild(svg);
  const tween = window.gsap.to(el, {morphSVG: {shape: caminoB, ...opciones}, duration: 1, ease: 'none', paused: true});
  const cache = new Map();
  return (p) => {
    const k = Math.round(Math.max(0, Math.min(1, p)) * 1000);
    if (!cache.has(k)) {
      tween.progress(k / 1000);
      cache.set(k, new Path2D(el.getAttribute('d')));
    }
    return cache.get(k);
  };
}

/**
 * Física 2D real (Rapier, versión determinista): se simula UNA vez al cargar y luego se consulta
 * la posición de cada cuerpo en cualquier segundo.
 *   const caida = simular({
 *     suelo: 1500,                      // y del suelo en el mundo (1080 × 1920); null = sin suelo
 *     paredes: true,                    // bordes izquierdo y derecho del mundo
 *     cuerpos: [
 *       {id: 'caja', forma: 'caja', x: 540, y: 300, w: 160, h: 120, rebote: 0.2, desde: 3.0},
 *       {id: 'pelota', forma: 'bola', x: 500, y: 100, r: 50, rebote: 0.8, vx: 200, desde: 3.4},
 *       {id: 'rampa', forma: 'caja', x: 600, y: 1100, w: 500, h: 30, ang: -0.3, fijo: true},
 *     ],
 *     desde: 3.0, duracion: 6,          // segundos del video que cubre la simulación
 *   });
 *   const {x, y, ang} = caida.pos('caja', t);   // ang en radianes
 * Cada cuerpo queda quieto en su sitio hasta su "desde" y entonces lo suelta la gravedad.
 */
export function simular({cuerpos = [], suelo = null, paredes = false, gravedad = 2400, desde = 0, duracion = 8,
  hz = 60, escala = 100, ancho = 1080, alto = 1920} = {}) {
  exigir('fisica', 'Rapier');
  const R = RAPIER;
  const mundo = new R.World({x: 0, y: gravedad / escala});
  mundo.timestep = 1 / hz;
  const fijo = (x, y, hx, hy, ang = 0) => {
    const b = mundo.createRigidBody(R.RigidBodyDesc.fixed().setTranslation(x / escala, y / escala).setRotation(ang));
    mundo.createCollider(R.ColliderDesc.cuboid(hx / escala, hy / escala).setFriction(0.7), b);
  };
  if (suelo != null) fijo(ancho / 2, suelo + 50, ancho * 2, 50);
  if (paredes) {
    fijo(-50, alto / 2, 50, alto * 2);
    fijo(ancho + 50, alto / 2, 50, alto * 2);
  }
  const lista = cuerpos.map((c) => {
    const quieto = !!c.fijo || (c.desde ?? desde) > desde;
    const desc = (quieto ? R.RigidBodyDesc.fixed() : R.RigidBodyDesc.dynamic())
      .setTranslation(c.x / escala, c.y / escala).setRotation(c.ang || 0);
    const cuerpo = mundo.createRigidBody(desc);
    const col = (c.forma === 'bola' ? R.ColliderDesc.ball((c.r || 40) / escala)
      : R.ColliderDesc.cuboid((c.w || 80) / 2 / escala, (c.h || 80) / 2 / escala))
      .setRestitution(c.rebote ?? 0.3).setFriction(c.friccion ?? 0.6).setDensity(c.densidad ?? 1);
    mundo.createCollider(col, cuerpo);
    return {c, cuerpo, suelta: c.fijo ? Infinity : (c.desde ?? desde), suelto: !quieto};
  });
  const pasos = Math.ceil(duracion * hz) + 1;
  const datos = new Map(lista.map((l) => [l.c.id, new Float32Array(pasos * 3)]));
  for (let i = 0; i < pasos; i++) {
    const tiempo = desde + i / hz;
    for (const l of lista) {
      if (!l.suelto && tiempo >= l.suelta) {
        l.cuerpo.setBodyType(R.RigidBodyType.Dynamic, true);
        if (l.c.vx || l.c.vy) l.cuerpo.setLinvel({x: (l.c.vx || 0) / escala, y: (l.c.vy || 0) / escala}, true);
        if (l.c.giro) l.cuerpo.setAngvel(l.c.giro, true);
        l.suelto = true;
      }
      const p = l.cuerpo.translation(), a = datos.get(l.c.id);
      a[i * 3] = p.x * escala;
      a[i * 3 + 1] = p.y * escala;
      a[i * 3 + 2] = l.cuerpo.rotation();
    }
    mundo.step();
  }
  mundo.free && mundo.free();
  return {
    pos(id, t) {
      const a = datos.get(id);
      if (!a) throw new Error('simular: no hay cuerpo «' + id + '»');
      const f = Math.max(0, Math.min(pasos - 1, (t - desde) * hz));
      const i = Math.floor(f), j = Math.min(pasos - 1, i + 1), k = f - i;
      const m = (n) => a[i * 3 + n] + (a[j * 3 + n] - a[i * 3 + n]) * k;
      return {x: m(0), y: m(1), ang: m(2)};
    },
  };
}


// ---------------------------------------------------------------- íconos (Iconify)
// Solo colecciones con licencia que no exige dar crédito (MIT, Apache-2.0, ISC, CC0).
const COLECCIONES = ['ph', 'tabler', 'mdi', 'healthicons', 'icon-park-outline', 'flat-color-icons'];
const LICENCIAS_LIBRES = ['MIT', 'Apache-2.0', 'ISC', 'CC0-1.0'];
const ICONOS = new Map();

async function cargarIconos() {
  await Promise.all(COLECCIONES.map(async (pref) => {
    try {
      const dir = BASE + '@iconify-json/' + pref + '/';
      const info = await (await fetch(dir + 'info.json')).json();
      if (!LICENCIAS_LIBRES.includes((info.license || {}).spdx)) return;
      ICONOS.set(pref, await (await fetch(dir + 'icons.json')).json());
    } catch (e) { /* esa colección no está */ }
  }));
  DISPONIBLE.iconos = ICONOS.size > 0;
}

function datosIcono(pref, nombre) {
  const col = ICONOS.get(pref);
  if (!col) return null;
  let n = nombre;
  for (let i = 0; i < 5 && col.aliases && col.aliases[n] && !col.icons[n]; i++) n = col.aliases[n].parent;
  const ic = col.icons[n];
  if (!ic) return null;
  return {body: ic.body, w: ic.width || col.width || 16, h: ic.height || col.height || 16,
    x: ic.left || col.left || 0, y: ic.top || col.top || 0};
}

function buscarIcono(texto) {
  const [pref, nombre] = texto.includes(':') ? texto.split(':', 2) : [null, texto];
  const orden = pref ? [pref] : COLECCIONES;
  for (const p of orden) {
    const d = datosIcono(p, nombre);
    if (d) return d;
  }
  // sin coincidencia exacta: el primer ícono cuyo nombre contenga la palabra
  const clave = nombre.toLowerCase().replace(/[^a-z0-9]+/g, '-');
  for (const p of orden) {
    const col = ICONOS.get(p);
    if (!col) continue;
    const hallado = Object.keys(col.icons).filter((k) => k.includes(clave)).sort((a, b) => a.length - b.length)[0];
    if (hallado) return datosIcono(p, hallado);
  }
  return null;
}

/**
 * Ícono vectorial listo para dibujar. Se crea UNA vez arriba del archivo:
 *   const cohete = icono('ph:rocket-launch-fill', {color: '#ff7043'});
 *   cohete.dibujar(g, x, y, 120);              // centro x, y y tamaño
 *   cohete.dibujar(g, x, y, 120, {giro: 0.3, opacidad: 0.8});
 * Si el nombre no existe busca uno parecido; si no hay ninguno, no dibuja nada.
 */
export function icono(nombre, {color = '#222', trazo = null} = {}) {
  exigir('iconos', 'Iconify');
  const d = buscarIcono(String(nombre));
  if (!d) {
    AVISOS.push('ícono no encontrado: ' + nombre);
    return {existe: false, dibujar() {}};
  }
  let cuerpo = d.body.replace(/currentColor/g, color);
  if (trazo) cuerpo = cuerpo.replace(/stroke-width="[^"]*"/g, `stroke-width="${trazo}"`);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="512" height="${Math.round(512 * d.h / d.w)}" ` +
    `viewBox="${d.x} ${d.y} ${d.w} ${d.h}">${cuerpo}</svg>`;
  const img = new Image();
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  PENDIENTES.push(img.decode().catch(() => AVISOS.push('ícono no se pudo dibujar: ' + nombre)));
  const prop = d.h / d.w;
  return {
    existe: true,
    dibujar(g, x, y, tam, {giro = 0, opacidad = 1, escalaY = 1} = {}) {
      if (!img.complete || !img.naturalWidth) return;
      g.save();
      g.globalAlpha *= opacidad;
      g.translate(x, y);
      if (giro) g.rotate(giro);
      g.drawImage(img, -tam / 2, -tam * prop * escalaY / 2, tam, tam * prop * escalaY);
      g.restore();
    },
  };
}

// ---------------------------------------------------------------- mapas (world-atlas + d3-geo)
const MUNDO = {};

async function cargarMapas() {
  try {
    await cargarScript(BASE + 'd3-array/dist/d3-array.min.js');
    await cargarScript(BASE + 'd3-geo/dist/d3-geo.min.js');
    await cargarScript(BASE + 'topojson-client/dist/topojson-client.min.js');
    for (const [clave, archivo] of [['medio', 'countries-110m.json'], ['alto', 'countries-50m.json']]) {
      const topo = await (await fetch(BASE + 'world-atlas/' + archivo)).json();
      MUNDO[clave] = {
        paises: window.topojson.feature(topo, topo.objects.countries).features,
        bordes: window.topojson.mesh(topo, topo.objects.countries, (a, b) => a !== b),
        tierra: window.topojson.feature(topo, topo.objects.land),
      };
    }
    DISPONIBLE.mapas = !!(window.d3 && window.d3.geoPath && MUNDO.medio);
  } catch (e) { DISPONIBLE.mapas = false; }
}

function normal(t) {
  return String(t).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
}

/**
 * Mapa real del mundo (Natural Earth). Se crea UNA vez arriba del archivo:
 *   const m = mapa({caja: [40, 260, 640, 640], proyeccion: 'naturalEarth', enfoque: ['Spain', 'Portugal']});
 * proyeccion: 'naturalEarth' | 'mercator' | 'globo' | 'plano'. enfoque: países (nombres en inglés,
 * como en Natural Earth) que deben llenar la caja; sin enfoque cabe el mundo entero.
 * Dentro de la función que dibuja:
 *   m.dibujar(g, {mar: '#bfe3f2', tierra: '#f3e6c4', borde: '#8a7350', grosor: 1.2,
 *                 resaltar: {Spain: '#e0533d'}, zoom: 1 + 0.4 * p, centro: [-3.7, 40.4], rotar: [lon, lat]});
 *   const [x, y] = m.punto([-3.7, 40.4]);           // lugar (longitud, latitud) → pantalla
 *   const punta = m.ruta(g, [[-6, 37], [-75, 18]], p, {color: '#222', grosor: 4, guiones: [14, 10]});
 *   const {centro, caja} = m.pais('Spain');
 * Llama a m.dibujar antes que a punto, ruta o pais en cada cuadro (usan la misma vista).
 */
export function mapa({caja = [0, 0, 720, 1280], proyeccion = 'naturalEarth', enfoque = null, margen = 20,
  detalle = 'medio'} = {}) {
  exigir('mapas', 'Mapas');
  const d3 = window.d3;
  const M = MUNDO[detalle] || MUNDO.medio;
  const buscar = (nombre) => {
    const n = normal(nombre);
    return M.paises.find((f) => normal(f.properties.name) === n || String(f.id) === String(nombre)) ||
      M.paises.find((f) => normal(f.properties.name).includes(n));
  };
  const fabricas = {naturalEarth: d3.geoNaturalEarth1, mercator: d3.geoMercator, globo: d3.geoOrthographic,
    plano: d3.geoEquirectangular};
  const pr = (fabricas[proyeccion] || d3.geoNaturalEarth1)();
  const [x0, y0, w, h] = caja;
  const objetivo = enfoque && enfoque.length
    ? {type: 'FeatureCollection', features: enfoque.map(buscar).filter(Boolean)} : {type: 'Sphere'};
  if (objetivo.features && !objetivo.features.length) AVISOS.push('mapa: no encontré ' + enfoque.join(', '));
  if (proyeccion === 'globo' && objetivo.features && objetivo.features.length) {
    const [lon, lat] = d3.geoCentroid(objetivo);
    pr.rotate([-lon, -lat]);
  }
  pr.fitExtent([[x0 + margen, y0 + margen], [x0 + w - margen, y0 + h - margen]],
    objetivo.features && !objetivo.features.length ? {type: 'Sphere'} : objetivo);
  const base = {escala: pr.scale(), mover: pr.translate(), rotar: pr.rotate()};
  const camino = d3.geoPath(pr);
  const vista = ({zoom = 1, centro = null, rotar = null} = {}) => {
    pr.rotate(rotar ? [-rotar[0], -rotar[1], 0] : base.rotar);
    pr.scale(base.escala * zoom);
    pr.translate(base.mover);
    if (zoom !== 1) {
      // el zoom crece desde el centro de la caja
      const cx = x0 + w / 2, cy = y0 + h / 2;
      pr.translate([cx + (base.mover[0] - cx) * zoom, cy + (base.mover[1] - cy) * zoom]);
    }
    if (centro && proyeccion !== 'globo') {
      const [px, py] = pr(centro);
      const [tx, ty] = pr.translate();
      pr.translate([tx + (x0 + w / 2 - px), ty + (y0 + h / 2 - py)]);
    }
  };
  const trazar = (g, geo) => { g.beginPath(); camino.context(g)(geo); };
  return {
    dibujar(g, {mar = null, tierra = '#efe3c2', borde = '#7a6548', grosor = 1, costa = null, reticula = null,
      resaltar = {}, zoom = 1, centro = null, rotar = null, recortar = true} = {}) {
      vista({zoom, centro, rotar});
      g.save();
      if (recortar) { g.beginPath(); g.rect(x0, y0, w, h); g.clip(); }
      if (mar) { trazar(g, {type: 'Sphere'}); g.fillStyle = mar; g.fill(); }
      if (reticula) { trazar(g, d3.geoGraticule10()); g.strokeStyle = reticula; g.lineWidth = 0.6; g.stroke(); }
      trazar(g, M.tierra); g.fillStyle = tierra; g.fill();
      for (const [nombre, color] of Object.entries(resaltar)) {
        const f = buscar(nombre);
        if (!f) { AVISOS.push('mapa: no encontré ' + nombre); continue; }
        trazar(g, f); g.fillStyle = color; g.fill();
      }
      if (borde) { trazar(g, M.bordes); g.strokeStyle = borde; g.lineWidth = grosor; g.lineJoin = 'round'; g.stroke(); }
      if (costa) { trazar(g, M.tierra); g.strokeStyle = costa; g.lineWidth = grosor * 1.6; g.stroke(); }
      g.restore();
    },
    punto(lugar) {
      if (proyeccion === 'globo' && d3.geoDistance(lugar, pr.invert([pr.translate()[0], pr.translate()[1]])) > Math.PI / 2) return null;
      return pr(lugar);
    },
    ruta(g, lugares, p = 1, {color = '#222', grosor = 4, guiones = null} = {}) {
      const linea = {type: 'LineString', coordinates: lugares};
      const total = d3.geoLength(linea);
      let falta = total * Math.max(0, Math.min(1, p));
      const parcial = [lugares[0]];
      for (let i = 1; i < lugares.length && falta > 0; i++) {
        const tramo = d3.geoDistance(lugares[i - 1], lugares[i]);
        if (tramo <= falta) { parcial.push(lugares[i]); falta -= tramo; } else {
          parcial.push(d3.geoInterpolate(lugares[i - 1], lugares[i])(falta / tramo)); falta = 0;
        }
      }
      if (parcial.length < 2) return pr(lugares[0]);
      g.save();
      trazar(g, {type: 'LineString', coordinates: parcial});
      g.strokeStyle = color; g.lineWidth = grosor; g.lineCap = 'round'; g.lineJoin = 'round';
      if (guiones) g.setLineDash(guiones);
      g.stroke();
      g.restore();
      return pr(parcial[parcial.length - 1]);
    },
    pais(nombre) {
      const f = buscar(nombre);
      if (!f) return null;
      const b = camino.bounds(f);
      return {centro: camino.centroid(f), caja: [b[0][0], b[0][1], b[1][0] - b[0][0], b[1][1] - b[0][1]],
        nombre: f.properties.name};
    },
  };
}

// ---------------------------------------------------------------- filtros (pixi-filters, WebGL)
let PIXI = null;
let RENDER = null;

async function cargarFiltros() {
  try {
    await cargarScript(BASE + 'pixi.js/dist/pixi.min.js');
    await cargarScript(BASE + 'pixi-filters/dist/pixi-filters.js');
    PIXI = window.PIXI;
    if (!PIXI || !PIXI.filters || !PIXI.filters.GlowFilter) return;
    RENDER = await PIXI.autoDetectRenderer({preference: 'webgl', width: 1080, height: 1920, backgroundAlpha: 0,
      antialias: false, preserveDrawingBuffer: true, autoDensity: false, resolution: 1});
    // prueba real: si WebGL no dibuja, los filtros quedan apagados y el video sale igual
    const c = document.createElement('canvas'); c.width = 8; c.height = 8;
    const x = c.getContext('2d'); x.fillStyle = '#f00'; x.fillRect(0, 0, 8, 8);
    aplicarFiltros(c, []);
    DISPONIBLE.filtros = true;
  } catch (e) { DISPONIBLE.filtros = false; NOTAS.push('filtros sin WebGL: ' + (e && e.message)); }
}

const color = (c) => (typeof c === 'number' ? c : new PIXI.Color(c).toNumber());

function crearFiltro(f, m) {
  const F = PIXI.filters;
  const punto = (p) => (p ? {x: m.a * p[0] + m.e, y: m.d * p[1] + m.f} : undefined);
  const k = Math.abs(m.a) || 1;
  switch (f.tipo) {
    case 'bloom': return new F.AdvancedBloomFilter({threshold: f.umbral ?? 0.55, bloomScale: f.fuerza ?? 1,
      brightness: f.luz ?? 1, blur: (f.desenfoque ?? 6) * k, quality: 6});
    case 'rayos': return new F.GodrayFilter({angle: f.angulo ?? 30, gain: f.intensidad ?? 0.5,
      lacunarity: f.detalle ?? 2.5, time: f.tiempo ?? 0, alpha: f.opacidad ?? 1, parallel: !f.centro,
      center: punto(f.centro)});
    case 'movimiento': return new F.MotionBlurFilter({velocity: {x: (f.velocidad || [30, 0])[0] * k,
      y: (f.velocidad || [30, 0])[1] * k}, kernelSize: 15});
    case 'zoom': return new F.ZoomBlurFilter({strength: f.fuerza ?? 0.15, center: punto(f.centro || [360, 640]),
      innerRadius: (f.radio ?? 80) * k});
    case 'onda': return new F.ShockwaveFilter({center: punto(f.centro || [360, 640]), time: f.tiempo ?? 0.5,
      speed: (f.velocidad ?? 600) * k, amplitude: f.amplitud ?? 30, wavelength: (f.ancho ?? 160) * k,
      brightness: f.luz ?? 1.1, radius: -1});
    case 'sombra': return new F.DropShadowFilter({offset: {x: (f.desplazar || [6, 8])[0] * k,
      y: (f.desplazar || [6, 8])[1] * k}, blur: f.desenfoque ?? 4, alpha: f.opacidad ?? 0.45,
      color: color(f.color || '#000000'), quality: 4});
    case 'contorno': return new F.OutlineFilter({thickness: (f.grosor ?? 4) * k, color: color(f.color || '#ffffff'),
      quality: 0.3});
    case 'grano': return new PIXI.NoiseFilter({noise: f.fuerza ?? 0.08, seed: f.semilla ?? 0.5});
    case 'desenfoque': return new F.KawaseBlurFilter({strength: (f.fuerza ?? 6) * k, quality: 4});
    case 'color': return new F.AdjustmentFilter({saturation: f.saturacion ?? 1, contrast: f.contraste ?? 1,
      brightness: f.luz ?? 1, gamma: f.gamma ?? 1});
    case 'rgb': {
      const d = (f.separar ?? 4) * k;
      return new F.RGBSplitFilter({red: {x: -d, y: 0}, green: {x: 0, y: 0}, blue: {x: d, y: 0}});
    }
    case 'glitch': return new F.GlitchFilter({slices: f.cortes ?? 8, offset: (f.fuerza ?? 40) * k,
      seed: f.semilla ?? 0.5, fillMode: 2});
    case 'ojo_de_pez': return new F.BulgePinchFilter({center: {x: (f.centro || [360, 640])[0] / 720,
      y: (f.centro || [360, 640])[1] / 1280}, radius: (f.radio ?? 300) * k, strength: f.fuerza ?? 0.5});
    default: {
      const Clase = F[f.tipo] || PIXI[f.tipo];
      if (!Clase) throw new Error('filtro desconocido: ' + f.tipo);
      const {tipo, ...resto} = f;
      return new Clase(resto);
    }
  }
}

function aplicarFiltros(lienzo, filtros) {
  const fuente = new PIXI.ImageSource({resource: lienzo});
  const tex = new PIXI.Texture({source: fuente});
  const spr = new PIXI.Sprite(tex);
  spr.filters = filtros;
  RENDER.resize(lienzo.width, lienzo.height);
  RENDER.render({container: spr, clear: true, clearColor: [0, 0, 0, 0]});
  spr.destroy();
  for (const f of filtros) f.destroy && f.destroy();
  tex.destroy(true);
  return RENDER.canvas;
}

/**
 * Efectos de cámara y luz (pixi-filters). Dos formas:
 *   efecto(g, [{tipo: 'rayos', angulo: 25, intensidad: 0.6}]);               // a todo el cuadro ya dibujado
 *   efecto(g, [{tipo: 'brillo', color: '#ffd54a', fuerza: 3}], (c) => {...});  // solo a lo que dibuje c
 * Las posiciones (centro) van en las coordenadas del motor (720 × 1280). Si este equipo no tiene
 * WebGL, dibuja sin el efecto: el video nunca se rompe por un filtro.
 */
export function efecto(g, filtros, dibujar = null) {
  const m = g.getTransform();
  const k = Math.abs(m.a) || 1;
  const lista = Array.isArray(filtros) ? filtros : [filtros];
  // El brillo se hace con la sombra nativa del lienzo: el GlowFilter de WebGL tarda segundos por
  // cuadro en un equipo sin tarjeta gráfica. Sin objeto propio, el brillo del cuadro entero es bloom.
  const brillos = dibujar ? lista.filter((f) => f.tipo === 'brillo') : [];
  const resto = lista.filter((f) => !brillos.includes(f))
    .map((f) => (f.tipo === 'brillo' ? {tipo: 'bloom', fuerza: (f.fuerza ?? 2.5) / 2.5} : f));
  let origen = g.canvas;
  if (dibujar) {
    origen = document.createElement('canvas');
    origen.width = g.canvas.width; origen.height = g.canvas.height;
    const c = origen.getContext('2d');
    c.setTransform(m);
    dibujar(c);
  }
  let salida = origen;
  if (resto.length && DISPONIBLE.filtros) {
    try {
      salida = aplicarFiltros(origen, resto.map((f) => crearFiltro(f, m)));
    } catch (e) {
      NOTAS.push('efecto falló: ' + (e && e.message));
      salida = origen;
    }
  }
  if (salida === g.canvas) return false;
  g.save();
  g.setTransform(1, 0, 0, 1, 0, 0);
  // sin borrar: en los bordes, donde los desenfoques se quedan sin imagen, queda la original
  for (const b of brillos) {
    const fuerza = Math.max(0, b.fuerza ?? 2.5);
    g.shadowColor = b.color || '#ffffff';
    g.shadowBlur = (b.distancia ?? 14) * k;
    for (let i = 0; i < Math.ceil(fuerza); i++) {
      g.globalAlpha = (b.opacidad ?? 1) * Math.min(1, fuerza - i);
      g.drawImage(salida, 0, 0);
    }
    g.globalAlpha = 1;
  }
  g.shadowColor = 'transparent';
  g.shadowBlur = 0;
  g.drawImage(salida, 0, 0);
  g.restore();
  return true;
}


// ---------------------------------------------------------------- trazos, flechas y temblor
let FREEHAND = null;
let FLECHAS = null;
let RUIDO = null;

async function cargarTrazos() {
  const cargar = async (paquete) => {
    const info = await (await fetch(BASE + paquete + '/package.json')).json();
    return import(BASE + paquete + '/' + String(info.module).replace(/^\.\//, ''));
  };
  try { FREEHAND = await cargar('perfect-freehand'); DISPONIBLE.trazos = !!FREEHAND.getStroke; } catch (e) { /* sin trazos */ }
  try { FLECHAS = await cargar('perfect-arrows'); DISPONIBLE.flechas = !!FLECHAS.getArrow; } catch (e) { /* sin flechas */ }
  try {
    const sn = await cargar('simplex-noise');
    // semilla fija: el mismo segundo da siempre el mismo temblor
    let a = 1779033703;
    const azar = () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let x = Math.imul(a ^ (a >>> 15), 1 | a);
      x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x; return ((x ^ (x >>> 14)) >>> 0) / 4294967296; };
    RUIDO = sn.createNoise2D(azar);
    DISPONIBLE.ruido = true;
  } catch (e) { /* sin simplex: se usa una mezcla de senos */ }
}

/** Ruido suave entre -1 y 1 (simplex). Siempre responde, aunque falte la librería. */
export function ruido(x, y = 0) {
  if (RUIDO) return RUIDO(x, y);
  return 0.5 * Math.sin(x * 1.7 + y * 3.1) + 0.3 * Math.sin(x * 3.9 + y * 0.7 + 1.3) + 0.2 * Math.sin(x * 7.3 + y * 5.1 + 2.1);
}

/**
 * Temblor orgánico para algo vivo (un personaje que respira, un objeto inquieto, una cámara en mano):
 *   const v = vivo(3);                  // semilla distinta para cada cosa
 *   const {dx, dy, ang} = v(t, 4);      // amplitud en píxeles
 * Con {cuadros: 10} el temblor va a saltos de 10 por segundo: las "líneas vivas" del dibujo animado.
 */
export function vivo(semilla = 0) {
  return (t, amp = 3, {cuadros = 0, velocidad = 1.2} = {}) => {
    const tt = cuadros ? Math.floor(t * cuadros) / cuadros * 9 : t * velocidad;
    return {dx: ruido(tt, semilla * 7.1) * amp, dy: ruido(tt + 40, semilla * 3.3) * amp,
      ang: ruido(tt + 90, semilla * 5.7) * amp * 0.004};
  };
}

function parcial(puntos, p) {
  if (p >= 1) return puntos;
  const L = [0];
  for (let i = 1; i < puntos.length; i++) L.push(L[i - 1] + Math.hypot(puntos[i][0] - puntos[i - 1][0], puntos[i][1] - puntos[i - 1][1]));
  const meta = L[L.length - 1] * Math.max(0, p);
  const salida = [puntos[0]];
  for (let i = 1; i < puntos.length; i++) {
    if (L[i] <= meta) { salida.push(puntos[i]); continue; }
    const k = (meta - L[i - 1]) / Math.max(1e-6, L[i] - L[i - 1]);
    salida.push([puntos[i - 1][0] + (puntos[i][0] - puntos[i - 1][0]) * k, puntos[i - 1][1] + (puntos[i][1] - puntos[i - 1][1]) * k]);
    break;
  }
  return salida;
}

function caminoDe(contorno) {
  const c = new Path2D();
  if (contorno.length < 3) return c;
  c.moveTo(contorno[0][0], contorno[0][1]);
  for (let i = 1; i < contorno.length; i++) {
    const [x0, y0] = contorno[i], [x1, y1] = contorno[(i + 1) % contorno.length];
    c.quadraticCurveTo(x0, y0, (x0 + x1) / 2, (y0 + y1) / 2);
  }
  c.closePath();
  return c;
}

/**
 * Trazo de pincel con grosor variable (perfect-freehand): contornos, subrayados, rayas de
 * movimiento, letras a mano, ilustración con línea de dibujante. p (0→1) lo va dibujando.
 *   trazo(g, [[100, 300], [180, 260], [260, 310], [340, 280]], {grosor: 10, color: '#1B1B1F', p});
 * Opciones: grosor, color, p, afinar (0 = parejo, 0,6 = muy de pincel), puntas (true), vivo (px de
 * temblor de dibujo animado), t (segundo, para el temblor).
 */
export function trazo(g, puntos, {grosor = 8, color = '#1B1B1F', p = 1, afinar = 0.5, suavizar = 0.6,
  puntas = true, vivo: temblor = 0, t = 0} = {}) {
  let pts = parcial(puntos, p);
  if (pts.length < 2) return;
  if (temblor) {
    const tt = Math.floor(t * 10);
    pts = pts.map(([x, y], i) => [x + ruido(tt * 1.3, i * 0.7) * temblor, y + ruido(i * 0.7, tt * 1.3 + 50) * temblor]);
  }
  g.save();
  g.fillStyle = color;
  if (DISPONIBLE.trazos) {
    const contorno = FREEHAND.getStroke(pts, {size: grosor, thinning: afinar, smoothing: suavizar, streamline: 0.4,
      simulatePressure: true, last: p >= 1, start: {taper: puntas ? grosor * 2 : 0, cap: true},
      end: {taper: puntas && p >= 1 ? grosor * 2 : 0, cap: true}});
    g.fill(caminoDe(contorno));
  } else {
    g.strokeStyle = color; g.lineWidth = grosor; g.lineCap = 'round'; g.lineJoin = 'round';
    g.beginPath(); g.moveTo(pts[0][0], pts[0][1]);
    for (const [x, y] of pts.slice(1)) g.lineTo(x, y);
    g.stroke();
  }
  g.restore();
}

/**
 * Flecha curva y elegante entre dos puntos (perfect-arrows), dibujada con trazo de pincel.
 *   flecha(g, [120, 400], [520, 700], {curva: 0.3, color: '#E0533D', grosor: 7, p});
 * curva: 0 = recta, 0,2 a 0,4 = arco natural (negativa = hacia el otro lado). p la va dibujando.
 */
export function flecha(g, desde, hasta, {curva = 0.25, color = '#1B1B1F', grosor = 7, p = 1, punta = null,
  separar = 0, vivo: temblor = 0, t = 0} = {}) {
  let sx, sy, cx, cy, ex, ey, ae;
  if (DISPONIBLE.flechas) {
    [sx, sy, cx, cy, ex, ey, ae] = FLECHAS.getArrow(desde[0], desde[1], hasta[0], hasta[1],
      {bow: curva, stretch: 0.5, stretchMin: 40, stretchMax: 420, padStart: separar, padEnd: separar, flip: curva < 0});
  } else {
    [sx, sy] = desde; [ex, ey] = hasta;
    const mx = (sx + ex) / 2, my = (sy + ey) / 2, d = Math.hypot(ex - sx, ey - sy);
    cx = mx - (ey - sy) / (d || 1) * d * curva; cy = my + (ex - sx) / (d || 1) * d * curva;
    ae = Math.atan2(ey - cy, ex - cx);
  }
  const n = 24, pts = [];
  for (let i = 0; i <= n; i++) {
    const k = i / n;
    pts.push([(1 - k) ** 2 * sx + 2 * (1 - k) * k * cx + k * k * ex, (1 - k) ** 2 * sy + 2 * (1 - k) * k * cy + k * k * ey]);
  }
  trazo(g, pts, {grosor, color, p, afinar: 0.25, puntas: false, vivo: temblor, t});
  const vis = parcial(pts, p);
  if (vis.length < 2) return;
  const [x1, y1] = vis[vis.length - 1], [x0, y0] = vis[vis.length - 2];
  const ang = p >= 1 ? ae : Math.atan2(y1 - y0, x1 - x0);
  const L = punta ?? grosor * 3.2;
  g.save();
  g.fillStyle = color;
  g.translate(x1, y1); g.rotate(ang);
  g.beginPath(); g.moveTo(L * 0.35, 0); g.lineTo(-L, L * 0.62); g.quadraticCurveTo(-L * 0.6, 0, -L, -L * 0.62); g.closePath();
  g.fill();
  g.restore();
}
