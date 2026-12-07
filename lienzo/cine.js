// MODO CINE 3D del motor de lienzo: escenas 3D reales con three.js (luces, sombras, niebla, cielo,
// modelos CC0 de Kenney) y efectos de cámara de cine (brillo, desenfoque de fondo, viñeta, tono ACES)
// con postprocessing. Cada toma pinta su escena 3D en el lienzo con pintar3d(g, escena, camara) y
// el motor pone encima los subtítulos, fichas, sellos, transiciones y sonidos como siempre.
//
// El workflow instala three y postprocessing en ./npm y baja la biblioteca de modelos a ./modelos.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import { EffectComposer, RenderPass, EffectPass, BloomEffect, DepthOfFieldEffect, VignetteEffect,
  ToneMappingEffect, ToneMappingMode } from 'postprocessing';
import { W, H } from './engine.js';
import { personaje } from './personajes2d.js';

export { THREE };
const ANCHO = 1080, ALTO = 1920;
const AVISOS = (typeof window !== 'undefined' && window.AVISOS_EXTRAS) || [];

// ---------------------------------------------------------------- render compartido
const lienzo3d = document.createElement('canvas');
lienzo3d.width = ANCHO; lienzo3d.height = ALTO;
const renderer = new THREE.WebGLRenderer({ canvas: lienzo3d, antialias: false, preserveDrawingBuffer: true });
renderer.setSize(ANCHO, ALTO, false);
renderer.setPixelRatio(1);
renderer.toneMapping = THREE.NoToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const composer = new EffectComposer(renderer, { frameBufferType: THREE.HalfFloatType });
const camBase = new THREE.PerspectiveCamera(38, ANCHO / ALTO, 0.05, 2000);
const pase = new RenderPass(new THREE.Scene(), camBase);
const brillo = new BloomEffect({ intensity: 1.5, luminanceThreshold: 0.75, luminanceSmoothing: 0.25, mipmapBlur: true, radius: 0.7 });
const foco = new DepthOfFieldEffect(camBase, { worldFocusDistance: 3, worldFocusRange: 2, bokehScale: 3, height: 480 });
const vineta = new VignetteEffect({ offset: 0.32, darkness: 0.6 });
const tono = new ToneMappingEffect({ mode: ToneMappingMode.ACES_FILMIC });
const efectos = new EffectPass(camBase, foco, brillo, vineta, tono);
composer.addPass(pase);
composer.addPass(efectos);

// azar repetible (nunca Math.random: el mismo video sale igual en cada cuadro)
export function azar3d(semilla = 7) {
  let s = semilla;
  return () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
}
const suave = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));

// ---------------------------------------------------------------- cielos y ambientes
const CIELOS = {
  atardecer: { arriba: '#090d21', medio: '#2a1f45', horizonte: '#ff8a3d', niebla: '#3b2a3c', hemi: ['#5b6aa8', '#3a2a24', 0.9],
    sol: ['#ff9a5a', 1.6, [-30, 8, -40]], estrellas: true },
  amanecer: { arriba: '#1c2a5a', medio: '#7a5c8f', horizonte: '#ffb27a', niebla: '#8a6f86', hemi: ['#a9b6e8', '#6a4c44', 1.0],
    sol: ['#ffc08a', 1.8, [30, 10, -40]], estrellas: false },
  dia: { arriba: '#2f6fd1', medio: '#79b2ec', horizonte: '#d9ecff', niebla: '#a9c9ea', hemi: ['#cfe6ff', '#6f6a55', 1.2],
    sol: ['#fff4dd', 2.4, [20, 40, 15]], estrellas: false },
  noche: { arriba: '#02040c', medio: '#0a1230', horizonte: '#1f2f5f', niebla: '#0c1226', hemi: ['#3a4a8a', '#101018', 0.55],
    sol: ['#9fb8ff', 0.7, [-20, 30, 10]], estrellas: true },
  tormenta: { arriba: '#14181f', medio: '#2a313b', horizonte: '#48525e', niebla: '#2b323a', hemi: ['#7d8894', '#22262b', 0.8],
    sol: ['#c7d2de', 0.8, [10, 30, -10]], estrellas: false },
  espacio: { arriba: '#000000', medio: '#01020a', horizonte: '#04081a', niebla: null, hemi: ['#1a2040', '#000000', 0.15],
    sol: ['#fff3e0', 2.6, [-40, 10, 25]], estrellas: true },
  interior: { arriba: '#120e0c', medio: '#1d1714', horizonte: '#2a201a', niebla: '#1a1512', hemi: ['#ffd9b0', '#2a1f18', 0.6],
    sol: ['#ffd49a', 1.2, [6, 10, 4]], estrellas: false },
};

function domo(c) {
  const col = (h) => new THREE.Color(h);
  return new THREE.Mesh(new THREE.SphereGeometry(900, 48, 24), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { a: { value: col(c.arriba) }, m: { value: col(c.medio) }, h: { value: col(c.horizonte) } },
    vertexShader: 'varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: `uniform vec3 a; uniform vec3 m; uniform vec3 h; varying vec3 vD;
      void main(){ float y = vD.y; vec3 c = mix(m, a, smoothstep(.05,.55,y));
        float banda = exp(-abs(y-.01)*26.);
        float lado = .55 + .45*max(dot(normalize(vec2(vD.x,vD.z)+1e-4), normalize(vec2(-.6,-1.))), 0.);
        c = mix(c, h*1.25, banda*lado);
        if (y < 0.) c = mix(m*.45, c, exp(y*40.));
        gl_FragColor = vec4(c, 1.); }`,
  }));
}

// puntos redondos y suaves (estrellas, luces lejanas, partículas), nunca cuadrados
let REDONDO = null;
function redondo() {
  if (REDONDO) return REDONDO;
  const c = document.createElement('canvas'); c.width = c.height = 64;
  const x = c.getContext('2d');
  const gr = x.createRadialGradient(32, 32, 0, 32, 32, 32);
  gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.35, 'rgba(255,255,255,.85)');
  gr.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = gr; x.fillRect(0, 0, 64, 64);
  REDONDO = new THREE.CanvasTexture(c);
  return REDONDO;
}
function matPuntos(opciones) {
  return new THREE.PointsMaterial({ map: redondo(), transparent: true, depthWrite: false, alphaTest: 0.02, ...opciones });
}

function puntos(n, fn, material) {
  const pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) fn(i, pos, col);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  return new THREE.Points(geo, material);
}

/**
 * Crea un mundo 3D. cielo: 'atardecer' | 'amanecer' | 'dia' | 'noche' | 'tormenta' | 'espacio' | 'interior'
 * (o {arriba, medio, horizonte} con tus colores). niebla: densidad (0 = sin niebla; 0,02 a 0,05 normal).
 * suelo: color o false. lucesLejanas: cuántas luces de ciudad desenfocadas en el horizonte (0 = ninguna).
 * Devuelve {escena, sol, add(...objetos)}.
 */
export function escena({ cielo = 'atardecer', niebla = 0.03, suelo = '#24222a', lucesLejanas = 0, estrellas = null,
  sombras = true, semilla = 7 } = {}) {
  const c = typeof cielo === 'string' ? (CIELOS[cielo] || CIELOS.atardecer) : { ...CIELOS.atardecer, ...cielo };
  const s = new THREE.Scene();
  const az = azar3d(semilla);
  if (c.niebla && niebla > 0) s.fog = new THREE.FogExp2(new THREE.Color(c.niebla), niebla);
  s.add(domo(c));
  const hemi = new THREE.HemisphereLight(new THREE.Color(c.hemi[0]), new THREE.Color(c.hemi[1]), c.hemi[2]);
  s.add(hemi);
  const sol = new THREE.DirectionalLight(new THREE.Color(c.sol[0]), c.sol[1]);
  sol.position.set(...c.sol[2]);
  if (sombras) {
    sol.castShadow = true;
    sol.shadow.mapSize.set(1024, 1024);
    Object.assign(sol.shadow.camera, { left: -30, right: 30, top: 30, bottom: -30, far: 200 });
    sol.shadow.bias = -0.0005;
  }
  s.add(sol);
  if (suelo) {
    const p = new THREE.Mesh(new THREE.PlaneGeometry(800, 800), new THREE.MeshStandardMaterial({ color: suelo, roughness: 0.95 }));
    p.rotation.x = -Math.PI / 2; p.position.y = -0.01; p.receiveShadow = true; s.add(p);
  }
  if (lucesLejanas > 0) {
    const tonos = [[1, 0.72, 0.38], [1, 0.9, 0.7], [0.7, 0.8, 1]];
    s.add(puntos(lucesLejanas, (i, pos, col) => {
      const ang = az() * Math.PI * 2, r = 45 + az() * 140;
      pos.set([Math.cos(ang) * r, az() < 0.85 ? 0.3 : 2 + az() * 6, Math.sin(ang) * r], i * 3);
      const t = tonos[Math.floor(az() * 3)]; col.set([t[0] * 3, t[1] * 3, t[2] * 3], i * 3);
    }, matPuntos({ size: 0.5, vertexColors: true, fog: false, toneMapped: false })));
  }
  if (estrellas ?? c.estrellas) {
    s.add(puntos(1500, (i, pos, col) => {
      const v = new THREE.Vector3().setFromSphericalCoords(800, Math.acos(az() * (cielo === 'espacio' ? 2 : 0.9) - (cielo === 'espacio' ? 1 : 0)), az() * Math.PI * 2);
      pos.set([v.x, v.y, v.z], i * 3);
      const b = 0.6 + az() * 0.8; col.set([b, b, b], i * 3);
    }, matPuntos({ size: 2.2, vertexColors: true, fog: false, opacity: 0.9 })));
  }
  return { escena: s, sol, hemi, add: (...o) => { o.forEach((x) => s.add(x)); return o[0]; } };
}

// ---------------------------------------------------------------- luz realista (HDRI de Poly Haven, CC0)
const pmrem = new THREE.PMREMGenerator(renderer);
const AMBIENTES = new Map();
/**
 * Luz y reflejos de un lugar real (foto HDRI de 360°): los modelos dejan de verse de plástico y
 * brillan como en los Reels 3D buenos. Usar con await arriba del archivo, una vez por mundo:
 *   await ambiente(mundo, 'atardecer');   // 'atardecer' | 'noche' | 'dia' | 'ciudad' | 'estudio' | 'interior'
 * fuerza: 0,6 a 1,5 (más = más luz y reflejos). fondo: true pone la foto como cielo (casi nunca:
 * el cielo del estudio queda mejor). Si no está disponible, no pasa nada (devuelve false).
 */
export async function ambiente(mundo, nombre = 'atardecer', { fuerza = 1, fondo = false } = {}) {
  try {
    if (!AMBIENTES.has(nombre)) {
      const tex = await new HDRLoader().loadAsync(`./modelos/hdri/${nombre}.hdr`);
      tex.mapping = THREE.EquirectangularReflectionMapping;
      AMBIENTES.set(nombre, { tex, env: pmrem.fromEquirectangular(tex).texture });
    }
    const a = AMBIENTES.get(nombre);
    mundo.escena.environment = a.env;
    mundo.escena.environmentIntensity = fuerza;
    if (fondo) mundo.escena.background = a.tex;
    return true;
  } catch (e) {
    return false;
  }
}

// ---------------------------------------------------------------- modelos CC0 (biblioteca)
const cargador = new GLTFLoader();
let CATALOGO = null;
const cache = new Map();

async function catalogo() {
  if (CATALOGO) return CATALOGO;
  try { CATALOGO = await (await fetch('./modelos/catalogo.json')).json(); } catch (e) { CATALOGO = {}; }
  return CATALOGO;
}

function buscar(cat, nombre) {
  if (cat[nombre]) return nombre;
  const n = String(nombre).toLowerCase();
  const claves = Object.keys(cat);
  const corto = n.split('/').pop();
  return claves.find((k) => k.endsWith('/' + corto)) || claves.find((k) => k.includes(corto)) ||
    claves.find((k) => corto.split('-').every((p) => k.includes(p))) || null;
}

/**
 * Carga un modelo de la biblioteca (nombres del CATÁLOGO, como 'car-kit/truck') y devuelve una copia
 * lista para la escena, ya con sombras. Usar con await arriba del archivo:
 *   const camion = await modelo('car-kit/truck', {alto: 0.6});
 * alto (o largo): tamaño final en metros del mundo. color: tiñe todo el modelo (el protagonista).
 * Si tiene animaciones (personajes): camion.animar('walk', tl) mueve la animación a ese segundo.
 */
export async function modelo(nombre, { alto = null, largo = null, color = null, sombra = true } = {}) {
  const cat = await catalogo();
  const clave = buscar(cat, nombre);
  let base;
  if (!clave) {
    AVISOS.push('modelo no encontrado: ' + nombre);
    base = { scene: new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color: color || '#888' })), animations: [] };
  } else {
    if (!cache.has(clave)) cache.set(clave, cargador.loadAsync('./modelos/' + cat[clave]));
    base = await cache.get(clave);
  }
  const obj = SkeletonUtils.clone(base.scene);
  obj.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = sombra; o.receiveShadow = true;
      if (color) {
        o.material = o.material.clone();
        o.material.color = new THREE.Color(color);
        if (o.material.map) o.material.map = null;
      }
    }
  });
  const caja = new THREE.Box3().setFromObject(obj);
  const tam = caja.getSize(new THREE.Vector3());
  const k = alto ? alto / Math.max(tam.y, 1e-6) : largo ? largo / Math.max(tam.x, tam.z, 1e-6) : 1;
  obj.scale.multiplyScalar(k);
  const envoltura = new THREE.Group();
  obj.position.y -= caja.min.y * k;  // apoyado en el suelo (y = 0)
  envoltura.add(obj);
  const mezclador = base.animations && base.animations.length ? new THREE.AnimationMixer(obj) : null;
  let actual = null;
  envoltura.animaciones = (base.animations || []).map((a) => a.name);
  envoltura.animar = (clip, segundo) => {
    if (!mezclador) return;
    const a = base.animations.find((x) => x.name === clip) ||
      base.animations.find((x) => x.name.toLowerCase().includes(String(clip).toLowerCase())) || base.animations[0];
    if (actual !== a) { mezclador.stopAllAction(); mezclador.clipAction(a).play(); actual = a; }
    mezclador.setTime(segundo % Math.max(a.duration, 0.01));
  };
  return envoltura;
}

// ---------------------------------------------------------------- piezas que brillan y efectos 3D
/** Esfera que brilla (bombilla, faro, estrella, chispa). Con luz: true ilumina lo de alrededor. */
export function bombilla(color = '#ffb066', tam = 0.05, { luz = false, fuerza = 3, alcance = 3 } = {}) {
  const c = new THREE.Color(color);
  const m = new THREE.Mesh(new THREE.SphereGeometry(tam, 12, 8),
    new THREE.MeshBasicMaterial({ color: c.clone().multiplyScalar(fuerza), toneMapped: false }));
  if (luz) m.add(new THREE.PointLight(c, 1.4, alcance, 1.6));
  return m;
}

/** Faros y luces traseras para un vehículo (modelo ya escalado): se añaden al objeto. */
export function faros(objeto, { ancho = null, alto = null, frente = null } = {}) {
  const caja = new THREE.Box3().setFromObject(objeto);
  const t = caja.getSize(new THREE.Vector3());
  const a = ancho ?? t.x * 0.32, y = alto ?? t.y * 0.35, z = frente ?? t.z * 0.5;
  const r = Math.max(t.x, t.z) * 0.045;
  for (const s of [-1, 1]) {
    const f = bombilla('#fff3d6', r, { fuerza: 5 }); f.position.set(s * a, y, z); objeto.add(f);
    const tr = bombilla('#ff2a1a', r * 0.8, { fuerza: 4 }); tr.position.set(s * a, y, -z); objeto.add(tr);
  }
  return objeto;
}

/** Un planeta procedural: 'tierra' | 'luna' | 'marte' | 'sol'. planeta.girar(angulo). */
export function planeta(tipo = 'tierra', radio = 5) {
  const g = new THREE.Group();
  const tipos = { tierra: 0, luna: 1, marte: 2, sol: 3 };
  const mat = new THREE.ShaderMaterial({
    uniforms: { luz: { value: new THREE.Vector3(-1, 0.3, 0.6).normalize() }, giro: { value: 0 }, tipo: { value: tipos[tipo] ?? 0 } },
    vertexShader: `varying vec3 vN; varying vec3 vP; varying vec3 vW;
      void main(){ vN = normalize(normalMatrix*normal); vP = position; vW = normalize((modelMatrix*vec4(normal,0.)).xyz);
      gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `uniform vec3 luz; uniform float giro; uniform float tipo; varying vec3 vN; varying vec3 vP; varying vec3 vW;
      float h(vec3 p){ return fract(sin(dot(p, vec3(12.9898,78.233,45.164)))*43758.5453); }
      float rd(vec3 p){ vec3 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
        return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),
                   mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z); }
      float fbm(vec3 p){ float s=0., a=.5; for(int k=0;k<5;k++){ s+=a*rd(p); p*=2.03; a*=.5; } return s; }
      void main(){
        float c = cos(giro), s = sin(giro);
        vec3 p = normalize(vec3(c*vP.x + s*vP.z, vP.y, -s*vP.x + c*vP.z))*2.;
        float d = max(dot(vW, luz), 0.);
        float borde = pow(1. - max(dot(vN, vec3(0,0,1)), 0.), 3.);
        vec3 col;
        if (tipo < .5) {
          float tierra = smoothstep(.5, .53, fbm(p*1.6+3.));
          float nubes = smoothstep(.55, .75, fbm(p*3.+vec3(giro*.3)));
          vec3 mar = mix(vec3(.02,.09,.25), vec3(.04,.2,.42), fbm(p*4.));
          vec3 suelo = mix(vec3(.13,.32,.12), vec3(.55,.45,.28), fbm(p*5.+7.));
          float hielo = smoothstep(.82,.9,abs(normalize(vP).y));
          col = mix(mix(mar, suelo, tierra), vec3(.95), max(hielo, nubes*.85));
          float noche = smoothstep(-.05, -.3, dot(vW, luz));
          vec3 ciudades = vec3(1.,.7,.35) * tierra * step(.86, rd(p*60.)) * noche * 1.6;
          gl_FragColor = vec4(col*(.08 + 1.1*d) + ciudades + vec3(.3,.55,1.)*borde*(.4+d), 1.);
        } else if (tipo < 1.5) {
          float cr = smoothstep(.62,.7,fbm(p*4.)) - smoothstep(.7,.78,fbm(p*4.));
          col = mix(vec3(.42), vec3(.7), fbm(p*3.)) - cr*.18;
          gl_FragColor = vec4(col*(.04 + 1.15*d), 1.);
        } else if (tipo < 2.5) {
          col = mix(vec3(.55,.2,.08), vec3(.85,.45,.25), fbm(p*3.));
          col = mix(col, vec3(.95,.9,.85), smoothstep(.85,.92,abs(normalize(vP).y)));
          gl_FragColor = vec4(col*(.05 + 1.1*d) + vec3(1.,.5,.3)*borde*.3*d, 1.);
        } else {
          col = mix(vec3(3.,1.4,.3), vec3(4.,2.6,1.), fbm(p*4.+vec3(giro)));
          gl_FragColor = vec4(col, 1.);
        }
      }`,
  });
  mat.toneMapped = tipo !== 'sol';
  const esfera = new THREE.Mesh(new THREE.SphereGeometry(radio, 96, 64), mat);
  g.add(esfera);
  if (tipo === 'tierra' || tipo === 'sol' || tipo === 'marte') {
    const colorAtm = tipo === 'sol' ? 'vec4(1.,.6,.2,1.)' : tipo === 'marte' ? 'vec4(1.,.55,.35,1.)' : 'vec4(.3,.6,1.,1.)';
    g.add(new THREE.Mesh(new THREE.SphereGeometry(radio * 1.05, 64, 48), new THREE.ShaderMaterial({
      transparent: true, side: THREE.BackSide, blending: THREE.AdditiveBlending, depthWrite: false,
      vertexShader: 'varying vec3 vN; void main(){ vN = normalize(normalMatrix*normal); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      fragmentShader: `varying vec3 vN; void main(){ float i = pow(.75 - dot(vN, vec3(0,0,1.)), 3.); gl_FragColor = ${colorAtm}*i*1.6; }`,
    })));
  }
  g.girar = (a) => { mat.uniforms.giro.value = a; };
  g.luz = (x, y, z) => { mat.uniforms.luz.value.set(x, y, z).normalize(); };
  return g;
}

/** Terreno con relieve: 'desierto' | 'hierba' | 'nieve' | 'roca' | 'luna' | 'playa'. */
export function terreno({ tipo = 'hierba', tam = 120, relieve = 2.5, detalle = 160, semilla = 3 } = {}) {
  const colores = {
    desierto: ['#c9955a', '#e6c08a'], hierba: ['#2f5a26', '#6f8f3a'], nieve: ['#c9d6e6', '#ffffff'],
    roca: ['#4a4540', '#8a8076'], luna: ['#5a5a5e', '#b0b0b4'], playa: ['#d8c08e', '#f2e2b8'],
  }[tipo] || ['#2f5a26', '#6f8f3a'];
  const geo = new THREE.PlaneGeometry(tam, tam, detalle, detalle);
  geo.rotateX(-Math.PI / 2);
  const p = geo.attributes.position, col = new Float32Array(p.count * 3);
  const c1 = new THREE.Color(colores[0]), c2 = new THREE.Color(colores[1]);
  const az = azar3d(semilla), fase = [az() * 10, az() * 10, az() * 10];
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), z = p.getZ(i);
    const lejos = Math.min(1, Math.hypot(x, z) / (tam * 0.18));
    let y = (Math.sin(x * 0.11 + fase[0]) * Math.cos(z * 0.09 + fase[1]) + Math.sin(x * 0.27 + z * 0.21 + fase[2]) * 0.4) * relieve * lejos;
    if (tipo === 'luna') y += Math.max(0, 0.6 - Math.abs(Math.sin(x * 0.5) * Math.cos(z * 0.5))) * 0.4 * lejos;
    p.setY(i, y);
    const k = Math.min(1, Math.max(0, 0.5 + y / (relieve * 2 + 1e-6)));
    const cc = c1.clone().lerp(c2, k); col.set([cc.r, cc.g, cc.b], i * 3);
  }
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  geo.computeVertexNormals();
  const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95, flatShading: true }));
  m.receiveShadow = true;
  return m;
}

/** Agua animada: agua.mover(t). */
export function agua({ tam = 400, color = '#0b3a5a', claro = '#2b7fa8' } = {}) {
  const mat = new THREE.ShaderMaterial({
    fog: true,
    uniforms: { t: { value: 0 }, c1: { value: new THREE.Color(color) }, c2: { value: new THREE.Color(claro) },
      ...THREE.UniformsLib.fog },
    vertexShader: `uniform float t; varying float vA; varying vec3 vW;
      #include <fog_pars_vertex>
      void main(){ vec3 p = position; float a = sin(p.x*.35+t*1.4)*.12 + sin(p.y*.5-t*1.1)*.08 + sin((p.x+p.y)*.9+t*2.)*.04;
        p.z += a; vA = a; vec4 mv = modelViewMatrix*vec4(p,1.); vW = (modelMatrix*vec4(p,1.)).xyz;
        gl_Position = projectionMatrix*mv;
        #include <fog_vertex>
      }`,
    fragmentShader: `uniform vec3 c1; uniform vec3 c2; varying float vA; varying vec3 vW;
      #include <fog_pars_fragment>
      void main(){ vec3 c = mix(c1, c2, smoothstep(-.12,.2,vA)); c += vec3(1.,.8,.6)*pow(max(vA*4.,0.),4.)*.5;
        gl_FragColor = vec4(c,1.);
        #include <fog_fragment>
      }`,
  });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(tam, tam, 200, 200), mat);
  m.rotation.x = -Math.PI / 2;
  m.mover = (t) => { mat.uniforms.t.value = t; };
  return m;
}

/** Partículas: 'nieve' | 'lluvia' | 'polvo' | 'chispas' | 'burbujas'. particulas.mover(t). */
export function particulas({ tipo = 'polvo', n = 600, area = [20, 10, 20], centro = [0, 0, 0], semilla = 5 } = {}) {
  const ajustes = {
    nieve: ['#ffffff', 0.06, [0, -0.8, 0]], lluvia: ['#a9c4e8', 0.04, [0, -9, 0]], polvo: ['#d9b98a', 0.05, [0.4, 0.1, 0]],
    chispas: ['#ffb040', 0.05, [0, 1.5, 0]], burbujas: ['#bfe8ff', 0.07, [0, 0.9, 0]],
  }[tipo] || ['#ffffff', 0.05, [0, -1, 0]];
  const az = azar3d(semilla);
  const base = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) base.set([(az() - 0.5) * area[0], az() * area[1], (az() - 0.5) * area[2]], i * 3);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(base.slice(), 3));
  const brilla = tipo === 'chispas';
  const m = new THREE.Points(geo, matPuntos({
    color: new THREE.Color(ajustes[0]).multiplyScalar(brilla ? 4 : 1), size: ajustes[1], opacity: 0.85,
    toneMapped: !brilla }));
  m.position.set(...centro);
  m.mover = (t) => {
    const p = geo.attributes.position;
    for (let i = 0; i < n; i++) {
      const v = ajustes[2];
      let y = base[i * 3 + 1] + v[1] * t; y = ((y % area[1]) + area[1]) % area[1];
      p.setXYZ(i, base[i * 3] + v[0] * t + Math.sin(t + i) * 0.05, y, base[i * 3 + 2] + v[2] * t);
    }
    p.needsUpdate = true;
  };
  return m;
}

/** Línea brillante en 3D por varios puntos (ruta, trayectoria, órbita). linea.progreso(p) la dibuja de 0 a 1. */
export function linea3d(puntosLista, { color = '#ffb43a', grosor = 0.06, fuerza = 3 } = {}) {
  const curva = new THREE.CatmullRomCurve3(puntosLista.map((p) => new THREE.Vector3(...p)));
  const geo = new THREE.TubeGeometry(curva, 200, grosor, 10, false);
  const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(fuerza), toneMapped: false }));
  const total = geo.index ? geo.index.count : geo.attributes.position.count;
  m.progreso = (p) => geo.setDrawRange(0, Math.max(0, Math.floor(total * Math.min(1, Math.max(0, p)) / 6) * 6));
  m.curva = curva;
  return m;
}

/**
 * La Tierra REAL (mapa de la NASA, continentes en su sitio) con ciudades y rutas en sus coordenadas.
 * Usar con await arriba del archivo:  const tierra = await tierraReal(5);  mundo.add(tierra);
 *   tierra.punto(lat, lon, alto)  → posición 3D (en el grupo) de un lugar: Cabo -33.9, 18.4
 *   tierra.ruta([[lat, lon], ...], {color}) → linea3d que sigue la superficie (ruta.progreso(p))
 *   tierra.marca(lat, lon, color) → bombilla brillante sobre ese lugar
 *   tierra.mirar(lat, lon) → gira el planeta para que ese lugar quede de frente a +Z
 * Si el mapa no está disponible usa el planeta procedural (las funciones siguen sirviendo).
 */
export async function tierraReal(radio = 5) {
  const g = new THREE.Group();
  let mapa = null;
  try { mapa = await new THREE.TextureLoader().loadAsync('./modelos/tierra.jpg'); } catch (e) { mapa = null; }
  if (mapa) {
    mapa.colorSpace = THREE.SRGBColorSpace;
    mapa.anisotropy = 4;
    const esfera = new THREE.Mesh(new THREE.SphereGeometry(radio, 128, 96), new THREE.MeshStandardMaterial({
      map: mapa, roughness: 0.85, metalness: 0, emissive: new THREE.Color('#0b1630'), emissiveIntensity: 0.35,
    }));
    g.add(esfera);
    g.add(new THREE.Mesh(new THREE.SphereGeometry(radio * 1.04, 64, 48), new THREE.ShaderMaterial({
      transparent: true, side: THREE.BackSide, blending: THREE.AdditiveBlending, depthWrite: false,
      vertexShader: 'varying vec3 vN; void main(){ vN = normalize(normalMatrix*normal); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      fragmentShader: 'varying vec3 vN; void main(){ float i = pow(.75 - dot(vN, vec3(0,0,1.)), 3.); gl_FragColor = vec4(.3,.6,1.,1.)*i*1.6; }',
    })));
    // luz propia suave para que el planeta nunca quede en sombra total
    const luz = new THREE.DirectionalLight('#ffffff', 1.6); luz.position.set(radio * 2, radio, radio * 3); g.add(luz);
  } else {
    g.add(planeta('tierra', radio));
  }
  g.real = !!mapa;
  // misma convención que el mapa equirectangular de three.js (u = 0 en longitud -180)
  g.punto = (lat, lon, alto = 0) => {
    const r = radio * (1 + alto), phi = (lon + 180) * Math.PI / 180, theta = (90 - lat) * Math.PI / 180;
    return new THREE.Vector3(-r * Math.cos(phi) * Math.sin(theta), r * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta));
  };
  g.ruta = (lugares, { color = '#ffb43a', grosor = radio * 0.012, alto = 0.015 } = {}) => {
    const pts = [];
    for (let k = 0; k < lugares.length - 1; k++) {
      const a = g.punto(lugares[k][0], lugares[k][1]).normalize(), b = g.punto(lugares[k + 1][0], lugares[k + 1][1]).normalize();
      const ang = a.angleTo(b), n = Math.max(8, Math.ceil(ang * 40));
      for (let i = 0; i <= n; i++) {
        if (k > 0 && i === 0) continue;
        const v = a.clone().lerp(b, i / n).normalize().multiplyScalar(radio * (1 + alto + Math.sin(Math.PI * i / n) * ang * 0.02));
        pts.push([v.x, v.y, v.z]);
      }
    }
    const l = linea3d(pts, { color, grosor });
    g.add(l);
    return l;
  };
  g.marca = (lat, lon, color = '#ff3b30') => {
    const b = bombilla(color, radio * 0.018, { fuerza: 5 });
    b.position.copy(g.punto(lat, lon, 0.01));
    g.add(b);
    return b;
  };
  g.mirar = (lat, lon) => {
    g.rotation.set(0, 0, 0);
    const v = g.punto(lat, lon).normalize();
    g.quaternion.setFromUnitVectors(v, new THREE.Vector3(0, 0, 1));
  };
  return g;
}

// ---------------------------------------------------------------- personajes 2D dentro del mundo 3D
/**
 * Personaje de caricatura 2D (el mismo de pj del motor) metido en el mundo 3D como un recorte que
 * siempre mira a la cámara, con colores limpios (no le afecta la luz 3D) y sombra en el suelo.
 *   const ana = personaje2d({pelo: 'largo', ropa: '#C0392B', expresion: 'feliz'}, {alto: 0.45});
 *   mundo.add(ana);  ana.position.set(x, 0, z);
 *   En cada toma: ana.pose({expresion: 'sorprendido', pose: 'senala', habla: true}, tl);
 * rasgos = los de pj (pelo, colorPelo, piel, ropa, pantalon, accesorio, expresion, pose, habla, mira).
 * ana.espejo = true lo voltea. alto en metros (0,4 a 0,5 junto a la biblioteca de ciudad).
 */
export function personaje2d(rasgos = {}, { alto = 0.45, contorno = '#1B1B1F', sombra = true, borde = 'negro' } = {}) {
  // borde: 'negro' (caricatura con contorno), 'ninguno' (plano, sin líneas), 'sticker' (recorte con borde blanco)
  const lienzo = document.createElement('canvas');
  lienzo.width = 558; lienzo.height = 900;
  const ctx = lienzo.getContext('2d');
  const tex = new THREE.CanvasTexture(lienzo);
  tex.colorSpace = THREE.SRGBColorSpace;
  const ancho = alto * 0.62;
  const plano = new THREE.Mesh(new THREE.PlaneGeometry(ancho, alto),
    new THREE.MeshBasicMaterial({ map: tex, transparent: true, alphaTest: 0.08, side: THREE.DoubleSide, fog: false }));
  plano.position.y = alto / 2;
  const grupo = new THREE.Group();
  grupo.add(plano);
  if (sombra) {
    const s = new THREE.Mesh(new THREE.CircleGeometry(ancho * 0.42, 24),
      new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.32, depthWrite: false }));
    s.rotation.x = -Math.PI / 2; s.position.y = 0.004; s.scale.set(1, 0.45, 1);
    grupo.add(s);
  }
  let base = { ...rasgos };
  grupo.mirarCamara = true;
  grupo.plano = plano;
  grupo.pose = (cambios = {}, t = 0) => {
    ctx.clearRect(0, 0, 558, 900);
    const o = { t, c: { piel: base.piel || '#E8B68E', ropa: '#2F4F9E', contorno }, contorno: borde !== 'ninguno', ...base, ...cambios };
    if (borde === 'sticker') {
      const tmp = document.createElement('canvas'); tmp.width = 558; tmp.height = 900;
      const t2 = tmp.getContext('2d');
      t2.translate(279, 450); t2.scale(0.9, 0.9); t2.translate(-279, -450);
      personaje(t2, 558, 900, o);
      for (let k = 0; k < 24; k++) { const a = k / 24 * Math.PI * 2; ctx.drawImage(tmp, Math.cos(a) * 14, Math.sin(a) * 14); }
      ctx.globalCompositeOperation = 'source-in'; ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, 558, 900);
      ctx.globalCompositeOperation = 'source-over'; ctx.drawImage(tmp, 0, 0);
    } else personaje(ctx, 558, 900, o);
    tex.needsUpdate = true;
    plano.scale.x = grupo.espejo ? -1 : 1;
    return grupo;
  };
  grupo.rasgos = (nuevos) => { base = { ...base, ...nuevos }; return grupo; };
  grupo.pose({}, 0);
  return grupo;
}

// ---------------------------------------------------------------- objetos ilustrados en 2D dentro del 3D
/**
 * Un objeto DIBUJADO con detalle (canvas 2D) metido en el mundo 3D, en el mismo estilo que los
 * personajes. Úsalo para el objeto principal cuando la biblioteca no lo tiene o lo tiene de juguete:
 * un Lamborghini, un submarino, un órgano del cuerpo, una momia, una bomba atómica, un microchip...
 *   const coche = ilustracion2d((ctx, w, h, t) => { ...dibujo detallado con caminos, degradados,
 *     brillos, sombras y contorno... }, {alto: 0.5, proporcion: 2.2});
 *   mundo.add(coche); coche.position.set(x, 0, z);   coche.dibujar(t) lo redibuja (para animarlo)
 * proporcion = ancho / alto del dibujo. mirarCamara: true (gira hacia la cámara, como un recorte) o
 * false (plano fijo, por ejemplo un cartel en una pared). borde: 'sticker' | 'ninguno'.
 */
export function ilustracion2d(dibujar, { alto = 0.5, proporcion = 1, mirarCamara = true, borde = 'ninguno', sombra = true, res = 1024 } = {}) {
  const wpx = proporcion >= 1 ? res : Math.round(res * proporcion);
  const hpx = proporcion >= 1 ? Math.round(res / proporcion) : res;
  const lienzo = document.createElement('canvas');
  lienzo.width = wpx; lienzo.height = hpx;
  const ctx = lienzo.getContext('2d');
  const tex = new THREE.CanvasTexture(lienzo);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  const ancho = alto * proporcion;
  const plano = new THREE.Mesh(new THREE.PlaneGeometry(ancho, alto),
    new THREE.MeshBasicMaterial({ map: tex, transparent: true, alphaTest: 0.05, side: THREE.DoubleSide, fog: false }));
  plano.position.y = alto / 2;
  const grupo = new THREE.Group();
  grupo.add(plano);
  if (sombra) {
    const sm = new THREE.Mesh(new THREE.CircleGeometry(ancho * 0.45, 24),
      new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.3, depthWrite: false }));
    sm.rotation.x = -Math.PI / 2; sm.position.y = 0.004; sm.scale.set(1, 0.25, 1);
    grupo.add(sm);
  }
  grupo.mirarCamara = mirarCamara;
  grupo.plano = plano;
  grupo.dibujar = (t = 0) => {
    ctx.clearRect(0, 0, wpx, hpx);
    try {
      if (borde === 'sticker') {
        const tmp = document.createElement('canvas'); tmp.width = wpx; tmp.height = hpx;
        const t2 = tmp.getContext('2d');
        t2.translate(wpx / 2, hpx / 2); t2.scale(0.92, 0.92); t2.translate(-wpx / 2, -hpx / 2);
        dibujar(t2, wpx, hpx, t);
        for (let k = 0; k < 24; k++) { const a = k / 24 * Math.PI * 2; ctx.drawImage(tmp, Math.cos(a) * 12, Math.sin(a) * 12); }
        ctx.globalCompositeOperation = 'source-in'; ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, wpx, hpx);
        ctx.globalCompositeOperation = 'source-over'; ctx.drawImage(tmp, 0, 0);
      } else dibujar(ctx, wpx, hpx, t);
    } catch (e) {
      if (typeof window !== 'undefined') (window.ERRORES = window.ERRORES || []).push('ilustracion2d: ' + e.message);
    }
    tex.needsUpdate = true;
    plano.scale.x = grupo.espejo ? -1 : 1;
    return grupo;
  };
  grupo.dibujar(0);
  return grupo;
}

// ---------------------------------------------------------------- muñeco 3D estilo juguete
let rampaToon = null;
function matToon(color) {
  if (!rampaToon) {
    rampaToon = new THREE.DataTexture(new Uint8Array([90, 90, 90, 255, 175, 175, 175, 255, 255, 255, 255, 255]), 3, 1);
    rampaToon.minFilter = rampaToon.magFilter = THREE.NearestFilter; rampaToon.needsUpdate = true;
  }
  return new THREE.MeshToonMaterial({ color, gradientMap: rampaToon, emissive: new THREE.Color(color).multiplyScalar(0.22) });
}
/** Personaje 3D de caricatura (cabeza grande, cuerpo de juguete) hecho con formas. estilo: 'toon'
 * (luces en bloques, con contorno negro) o 'suave' (plástico brillante, sin contorno). */
export function muneco3d(rasgos = {}, { alto = 0.45, estilo = 'toon' } = {}) {
  const r = { piel: '#E8B68E', ropa: '#2F4F9E', pantalon: '#2C3E66', colorPelo: '#2B1B12', pelo: 'corto', ...rasgos };
  const mat = (c) => (estilo === 'toon' ? matToon(c) : new THREE.MeshStandardMaterial({ color: c, roughness: 0.45, emissive: new THREE.Color(c).multiplyScalar(0.18) }));
  const g = new THREE.Group(), cuerpo = new THREE.Group();
  const add = (geo, color, x, y, z, padre = cuerpo) => {
    const m = new THREE.Mesh(geo, mat(color)); m.position.set(x, y, z); m.castShadow = true; padre.add(m);
    if (estilo === 'toon') {
      const borde = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: 0x15151a, side: THREE.BackSide }));
      borde.scale.setScalar(1.06); m.add(borde);
    }
    return m;
  };
  // proporciones sobre 1 de alto; luego se escala
  const piernas = [-0.07, 0.07].map((x) => add(new THREE.CapsuleGeometry(0.045, 0.12, 6, 12), r.pantalon, x, 0.1, 0));
  piernas.forEach((p) => add(new THREE.SphereGeometry(0.055, 14, 10), '#22222a', 0, -0.09, 0.02, p).scale.set(1, 0.6, 1.4));
  const torso = add(new THREE.CapsuleGeometry(0.12, 0.12, 8, 16), r.ropa, 0, 0.33, 0);
  torso.scale.set(1, 1, 0.8);
  const brazos = [-1, 1].map((l) => {
    const pivote = new THREE.Group(); pivote.position.set(l * 0.15, 0.42, 0); cuerpo.add(pivote);
    add(new THREE.CapsuleGeometry(0.035, 0.13, 6, 10), r.ropa, 0, -0.08, 0, pivote);
    add(new THREE.SphereGeometry(0.04, 12, 10), r.piel, 0, -0.18, 0, pivote);
    pivote.rotation.z = l * 0.12; return pivote;
  });
  const cabeza = new THREE.Group(); cabeza.position.y = 0.68; cuerpo.add(cabeza);
  add(new THREE.SphereGeometry(0.2, 32, 24), r.piel, 0, 0, 0, cabeza).scale.set(1, 0.95, 0.92);
  [-1, 1].forEach((l) => add(new THREE.SphereGeometry(0.04, 12, 10), r.piel, l * 0.195, -0.01, 0, cabeza));
  const pelo = add(new THREE.SphereGeometry(0.212, 32, 16, 0, Math.PI * 2, 0, Math.PI * (r.pelo === 'largo' ? 0.62 : 0.45)),
    r.colorPelo, 0, 0.035, -0.02, cabeza);
  pelo.rotation.x = -0.2;
  if (r.pelo === 'largo') add(new THREE.CapsuleGeometry(0.17, 0.16, 8, 16), r.colorPelo, 0, -0.1, -0.07, cabeza).scale.set(1.1, 1, 0.55);
  const ojos = [-1, 1].map((l) => {
    const blanco = new THREE.Mesh(new THREE.SphereGeometry(0.045, 16, 12), new THREE.MeshBasicMaterial({ color: '#d9d9d9' }));
    blanco.position.set(l * 0.07, 0.02, 0.165); blanco.scale.set(1, 1.15, 0.5); cabeza.add(blanco);
    const nina = new THREE.Mesh(new THREE.SphereGeometry(0.026, 14, 10), new THREE.MeshBasicMaterial({ color: '#15151a' }));
    nina.position.set(0, 0, 0.03); blanco.add(nina);
    const brillo = new THREE.Mesh(new THREE.SphereGeometry(0.008, 8, 6), new THREE.MeshBasicMaterial({ color: '#cfcfcf' }));
    brillo.position.set(0.01, 0.012, 0.025); nina.add(brillo);
    return blanco;
  });
  const boca = new THREE.Mesh(new THREE.TorusGeometry(0.035, 0.008, 6, 16, Math.PI), new THREE.MeshBasicMaterial({ color: '#5a1f1f' }));
  boca.position.set(0, -0.08, 0.18); boca.rotation.z = Math.PI; cabeza.add(boca);
  g.add(cuerpo); g.scale.setScalar(alto / 0.9);
  const s = new THREE.Mesh(new THREE.CircleGeometry(0.2, 24),
    new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.32, depthWrite: false }));
  s.rotation.x = -Math.PI / 2; s.position.y = 0.004; s.scale.set(1, 0.6, 1); g.add(s);
  g.pose = ({ expresion = 'feliz', pose = 'parado', habla = false } = {}, t = 0) => {
    cuerpo.position.y = Math.abs(Math.sin(t * (pose === 'camina' ? 8 : 2))) * (pose === 'camina' ? 0.03 : 0.008);
    const abre = habla ? 0.5 + 0.5 * Math.abs(Math.sin(t * 13)) : 0;
    const sorpresa = expresion === 'sorprendido' || expresion === 'asustado';
    boca.rotation.z = expresion === 'triste' || expresion === 'asustado' ? 0 : Math.PI;
    boca.scale.set(sorpresa ? 0.7 : 1, 0.6 + abre * 0.6 + (sorpresa ? 0.6 : 0), 1);
    ojos.forEach((o) => o.scale.set(1, sorpresa ? 1.4 : 1.15, 0.5));
    cabeza.rotation.z = Math.sin(t * 1.7) * 0.05;
    brazos.forEach((b, i) => {
      const l = i ? 1 : -1;
      b.rotation.x = pose === 'camina' ? Math.sin(t * 8 + i * Math.PI) * 0.6 : 0;
      b.rotation.z = l * (pose === 'senala' && i ? 1.5 : sorpresa ? 0.9 : 0.12);
    });
    piernas.forEach((p, i) => { p.rotation.x = pose === 'camina' ? Math.sin(t * 8 + i * Math.PI) * 0.5 : 0; });
    return g;
  };
  g.pose({}, 0);
  return g;
}

// ---------------------------------------------------------------- cámara de cine
/** Una cámara (lente en grados: 30 = tele, 38 = normal, 55 = gran angular). */
export function camara(lente = 38) {
  return new THREE.PerspectiveCamera(lente, ANCHO / ALTO, 0.05, 2000);
}
const v3 = (a) => (a.isVector3 ? a : new THREE.Vector3(...a));
/** Viaje de cámara: de un punto a otro mirando de un sitio a otro, con p de 0 a 1 (suavizado). */
export function viaje(cam, desde, hasta, mirarDesde, mirarHasta = mirarDesde, p = 0) {
  const k = suave(p);
  cam.position.copy(v3(desde).lerp(v3(hasta), k));
  cam.lookAt(v3(mirarDesde).lerp(v3(mirarHasta), k));
  return cam;
}
/** Gira alrededor de un centro (ángulo en radianes). */
export function orbitar(cam, centro, radio, altura, angulo) {
  const c = v3(centro);
  cam.position.set(c.x + Math.sin(angulo) * radio, c.y + altura, c.z + Math.cos(angulo) * radio);
  cam.lookAt(c);
  return cam;
}
/** Sigue a un objeto desde un desplazamiento (en metros) mirando un poco por delante. */
export function seguir(cam, objeto, desplazamiento = [0.6, 0.3, 1.4], mirar = [0, 0.2, -1]) {
  const o = objeto.getWorldPosition(new THREE.Vector3());
  cam.position.copy(o.clone().add(v3(desplazamiento)));
  cam.lookAt(o.clone().add(v3(mirar)));
  return cam;
}
/** Temblor de cámara (impactos, explosiones): fuerza en metros. */
export function temblor(cam, t, fuerza = 0.03) {
  cam.position.x += Math.sin(t * 61) * fuerza;
  cam.position.y += Math.sin(t * 47 + 1) * fuerza;
  return cam;
}

// ---------------------------------------------------------------- pintar
/**
 * Pinta la escena en el lienzo de la toma. foco: distancia (metros) a lo que está nítido (por defecto,
 * lo que mira la cámara a 3 m); desenfoque: 0 a 1; brillo: fuerza del resplandor de las luces.
 */
// ---------------------------------------------------------------- nada tapa al sujeto
// Lo que queda entre la cámara y el sujeto de la toma (un pilar, una pared, un riel pegado al lente) se
// vuelve casi transparente SOLO en ese cuadro; y si la cámara quedó dentro o pegada a un objeto (la
// pantalla se llena de una pared lisa), ese objeto también. Así nunca sale un cuadro tapado o en blanco.
const _rayo = new THREE.Raycaster();
const _fantasmas = new WeakMap();
function _fantasma(m) {
  if (!_fantasmas.has(m)) {
    const f = m.clone();
    f.transparent = true;
    f.opacity = 0.12;
    f.depthWrite = false;
    _fantasmas.set(m, f);
  }
  return _fantasmas.get(m);
}
function _esFondo(o) {
  const n = (o.name || '').toLowerCase();
  if (o.userData?.fondo || /suelo|terreno|cielo|domo|agua|piso|fondo/.test(n)) return true;
  if (!o.geometry) return true;
  if (!o.geometry.boundingSphere) o.geometry.computeBoundingSphere();
  const e = o.getWorldScale(new THREE.Vector3());
  return o.geometry.boundingSphere.radius * Math.max(e.x, e.y, e.z) > 25;   // suelos, cielos, montañas
}
function _dentroDe(o, raiz) {
  for (let p = o; p; p = p.parent) if (p === raiz) return true;
  return false;
}
function _esPersonaje(o) {
  for (let p = o; p; p = p.parent) if (p.mirarCamara || p.userData?.personaje) return true;
  return false;
}
function despejar(sc, cam, sujeto) {
  const cambiados = [];
  const vistos = new Set();
  let hasta = 0.45;                                   // sin sujeto: solo lo que está pegado al lente
  if (sujeto) {
    const caja = new THREE.Box3().setFromObject(sujeto);
    const centro = caja.getCenter(new THREE.Vector3());
    hasta = Math.max(0.45, cam.position.distanceTo(centro) - caja.getSize(new THREE.Vector3()).length() * 0.35);
  }
  const puntos = [[0, 0], [0, 0.22], [0, -0.22], [0.2, 0], [-0.2, 0], [0.2, 0.3], [-0.2, -0.3], [0, 0.45], [0, -0.45]];
  for (const [px, py] of puntos) {
    _rayo.setFromCamera({ x: px, y: py }, cam);
    _rayo.near = 0;
    _rayo.far = hasta;
    for (const h of _rayo.intersectObjects(sc.children, true)) {
      const o = h.object;
      if (!o.isMesh || !o.visible || vistos.has(o)) continue;
      if (sujeto && _dentroDe(o, sujeto)) continue;
      if (_esFondo(o) || (_esPersonaje(o) && h.distance > 0.45)) continue;
      vistos.add(o);
      cambiados.push([o, o.material]);
      o.material = Array.isArray(o.material) ? o.material.map(_fantasma) : _fantasma(o.material);
    }
  }
  return () => { for (const [o, m] of cambiados) o.material = m; };
}

export function pintar3d(g, mundo, cam, { foco: distFoco = null, rango = null, desenfoque = 1, brillo: fuerzaBrillo = 1.5, sujeto = null } = {}) {
  const sc = mundo.escena || mundo;
  // los personajes 2D giran para mirar siempre a la cámara (solo sobre el eje vertical)
  cam.updateMatrixWorld();
  sc.traverse((o) => {
    if (o.mirarCamara && o.visible) {
      const w = o.getWorldPosition(new THREE.Vector3());
      o.rotation.y = Math.atan2(cam.position.x - w.x, cam.position.z - w.z);
    }
  });
  pase.mainScene = sc;
  pase.mainCamera = cam;
  efectos.mainCamera = cam;
  let d = distFoco;
  if (d == null && sujeto) d = cam.position.distanceTo(new THREE.Box3().setFromObject(sujeto).getCenter(new THREE.Vector3()));
  d = d ?? 3;
  let restaurar = () => {};
  try { restaurar = despejar(sc, cam, sujeto); } catch (e) { /* si algo falla, se pinta igual */ }
  foco.cocMaterial.worldFocusDistance = d;
  foco.cocMaterial.worldFocusRange = rango ?? d * 0.7;
  foco.bokehScale = 3 * desenfoque;
  brillo.intensity = fuerzaBrillo;
  composer.render();
  restaurar();
  g.drawImage(lienzo3d, 0, 0, W, H);
}

/** Etiqueta de cifra como en los virales: número grande en una cápsula oscura (x, y en 720 × 1280). */
export function cifra(g, valor, unidad = '', tl = 1, { x = W / 2, y = H * 0.4, color = '#FFC23A' } = {}) {
  const s = 0.85 + 0.15 * suave(tl / 0.25);
  g.save();
  g.globalAlpha = suave(tl / 0.18);
  g.translate(x, y); g.scale(s, s);
  g.font = '900 70px "Inter Display", sans-serif';
  const a = g.measureText(String(valor)).width;
  g.font = '700 32px "Inter Display", sans-serif';
  const b = unidad ? g.measureText(unidad).width + 14 : 0;
  const ancho = a + b + 70;
  g.fillStyle = 'rgba(14,16,28,.82)';
  g.beginPath(); g.roundRect(-ancho / 2, -54, ancho, 108, 28); g.fill();
  g.textBaseline = 'middle'; g.textAlign = 'left';
  g.font = '900 70px "Inter Display", sans-serif'; g.fillStyle = color;
  g.fillText(String(valor), -ancho / 2 + 35, 4);
  if (unidad) { g.font = '700 32px "Inter Display", sans-serif'; g.fillStyle = '#fff'; g.fillText(unidad, -ancho / 2 + 35 + a + 14, 14); }
  g.restore();
}
