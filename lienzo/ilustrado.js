// Estilo ILUSTRADO: cada toma es una ilustración pintada en SVG (por capas) que el motor anima con
// cámara, paralaje, luz, partículas y trazos que se dibujan solos. Coordenadas del mundo: 1080 × 1920.
// Las láminas se rasterizan UNA vez (no cada cuadro), así el video se graba rápido.
import { W, H, conCamara } from './engine.js';

const ESCALA = 1.3;            // resolución extra para los acercamientos
const cache = new Map();

/** Una lámina SVG (1080 × 1920 o el tamaño de su viewBox) lista para dibujar. Ponle un nombre claro
 *  y estable ('ojo-humano', 'tierra-desde-el-espacio'): las buenas se guardan en la biblioteca. */
export async function lamina(nombre, svg) {
  if (cache.has(nombre)) return cache.get(nombre);
  let texto = String(svg).trim();
  if (!/xmlns=/.test(texto)) texto = texto.replace('<svg', '<svg xmlns="http://www.w3.org/2000/svg"');
  const vb = /viewBox=["']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)/.exec(texto);
  const ancho = vb ? parseFloat(vb[1]) : 1080, alto = vb ? parseFloat(vb[2]) : 1920;
  const img = new Image();
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(texto);
  try { await img.decode(); } catch (e) { throw new Error(`la lámina «${nombre}» no es un SVG válido`); }
  const c = document.createElement('canvas');
  c.width = Math.round(ancho * ESCALA * (W / 1080) * 1.5);
  c.height = Math.round(alto * ESCALA * (W / 1080) * 1.5);
  c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
  const hecha = { nombre, c, ancho, alto };
  cache.set(nombre, hecha);
  // el bot guarda las láminas buenas en su biblioteca (las lee al terminar de probar el video)
  if (typeof window !== 'undefined' && !LEIDAS.has(nombre)) (window.LAMINAS ||= {})[nombre] = texto;
  return hecha;
}

/** Una pieza ya hecha de la biblioteca del estudio (ver la lista que te paso). */
const LEIDAS = new Set();
export async function biblioteca(nombre) {
  const r = await fetch(`biblioteca/${nombre}.svg`);
  if (!r.ok) throw new Error(`no hay «${nombre}» en la biblioteca`);
  LEIDAS.add(nombre);
  if (typeof window !== 'undefined') (window.USADAS ||= []).push(nombre);
  return lamina(nombre, await r.text());
}

// ---------------------------------------------------------------- cámara
const mezcla = (a, b, k) => a + (b - a) * k;
const suave = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));
/** Cámara de la toma: va de {x, y, z} a {x, y, z} con p de 0 a 1 (x, y = punto que mira; z = zoom). */
export function camara(p, desde, hasta = desde) {
  const k = suave(p);
  return { x: mezcla(desde.x, hasta.x, k), y: mezcla(desde.y, hasta.y, k), z: mezcla(desde.z ?? 1, hasta.z ?? 1, k) };
}
/** Entrada con rebote (0 → 1,08 → 1) a partir del segundo a de la toma. */
export function entra(tl, a = 0, d = 0.35) {
  const x = (tl - a) / d;
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  return x < 0.7 ? 1.08 * suave(x / 0.7) : 1.08 - 0.08 * suave((x - 0.7) / 0.3);
}

// Que una lámina de pantalla completa nunca deje ver sus bordes: limita a dónde mira la cámara
function dentro(cam, prof, lam) {
  if (lam.ancho < 1000 || lam.alto < 1800) return cam;
  const z = Math.max(1, 1 + (cam.z - 1) * prof);
  const lim = (v, centro, medio, tam) => {
    const f = centro + (v - centro) * prof;
    const ok = Math.min(tam - medio / z, Math.max(medio / z, f));
    return centro + (ok - centro) / prof;
  };
  return { x: lim(cam.x, 540, 540, lam.ancho), y: lim(cam.y, 960, 960, lam.alto), z: Math.max(cam.z, 1 + (1 - 1) / prof) };
}

/** Pinta las capas de la toma con paralaje: [{lam, prof}] — prof 0,4 fondo, 1 protagonista, 1,4 frente. */
export function plano(g, cam, capas, { limpiar = true } = {}) {
  if (limpiar) { g.fillStyle = '#000'; g.fillRect(0, 0, W, H); }
  for (const c of capas) {
    if (!c || !c.lam) continue;
    conCamara(g, dentro(cam, c.prof ?? 1, c.lam), c.prof ?? 1, (h) => {
      h.globalAlpha = c.alfa ?? 1;
      h.drawImage(c.lam.c, (c.x || 0), (c.y || 0), c.lam.ancho, c.lam.alto);
      h.globalAlpha = 1;
    });
  }
}

/** Una pieza suelta (lámina pequeña) centrada en x, y del mundo, con su ancho en el mundo. */
export function pieza(g, cam, lam, { x = 540, y = 960, ancho = null, escala = 1, giro = 0, alfa = 1, prof = 1 } = {}) {
  if (!lam || escala <= 0 || alfa <= 0) return;
  const w = (ancho ?? lam.ancho) * escala, h = w * lam.alto / lam.ancho;
  conCamara(g, cam, prof, (c) => {
    c.save();
    c.globalAlpha = Math.min(1, alfa);
    c.translate(x, y);
    c.rotate(giro);
    c.drawImage(lam.c, -w / 2, -h / 2, w, h);
    c.restore();
  });
}

// ---------------------------------------------------------------- luz y efectos (en el mundo)
/** Halo de luz suave detrás de algo. */
export function halo(g, cam, x, y, r, color = '#ffd34d', alfa = 0.45, prof = 1) {
  conCamara(g, cam, prof, (c) => {
    const gr = c.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, color);
    gr.addColorStop(1, 'rgba(0,0,0,0)');
    c.globalAlpha = alfa;
    c.globalCompositeOperation = 'lighter';
    c.fillStyle = gr;
    c.fillRect(x - r, y - r, r * 2, r * 2);
    c.globalCompositeOperation = 'source-over';
    c.globalAlpha = 1;
  });
}

function puntosSuaves(pts) {
  const largo = [0];
  for (let i = 1; i < pts.length; i++) largo.push(largo[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  return largo;
}
function enCamino(pts, u) {
  const largo = puntosSuaves(pts), total = largo[largo.length - 1] || 1, d = Math.max(0, Math.min(1, u)) * total;
  for (let i = 1; i < pts.length; i++) if (largo[i] >= d) {
    const k = (d - largo[i - 1]) / Math.max(1e-6, largo[i] - largo[i - 1]);
    return [mezcla(pts[i - 1][0], pts[i][0], k), mezcla(pts[i - 1][1], pts[i][1], k)];
  }
  return pts[pts.length - 1];
}

/** Un camino de luz que se dibuja solo: puntos [[x, y], ...], progreso de 0 a 1. */
export function trazo(g, cam, pts, progreso = 1, { color = '#6fe3ff', ancho = 10, brillo = true, prof = 1, alfa = 1 } = {}) {
  if (progreso <= 0 || pts.length < 2) return;
  const largo = puntosSuaves(pts), total = largo[largo.length - 1], hasta = total * Math.min(1, progreso);
  conCamara(g, cam, prof, (c) => {
    c.save();
    c.globalAlpha = alfa;
    c.lineCap = 'round';
    c.lineJoin = 'round';
    const camino = () => {
      c.beginPath();
      c.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) {
        if (largo[i] <= hasta) c.lineTo(pts[i][0], pts[i][1]);
        else { const p = enCamino(pts, hasta / total); c.lineTo(p[0], p[1]); break; }
      }
    };
    if (brillo) {
      c.shadowColor = color;
      c.shadowBlur = ancho * 2.2;
      c.strokeStyle = color;
      c.lineWidth = ancho * 1.6;
      c.globalAlpha = alfa * 0.45;
      camino(); c.stroke();
      c.globalAlpha = alfa;
    }
    c.shadowBlur = 0;
    c.strokeStyle = color;
    c.lineWidth = ancho;
    camino(); c.stroke();
    c.strokeStyle = 'rgba(255,255,255,0.75)';
    c.lineWidth = Math.max(2, ancho * 0.3);
    camino(); c.stroke();
    c.restore();
  });
}

/** Puntos de luz que viajan por un camino (señales, fotones, sangre, electricidad). */
export function pulsos(g, cam, pts, t, { n = 5, color = '#bff6ff', radio = 10, vuelta = 1.2, prof = 1, alfa = 1 } = {}) {
  conCamara(g, cam, prof, (c) => {
    c.save();
    c.globalCompositeOperation = 'lighter';
    for (let i = 0; i < n; i++) {
      const u = ((t / vuelta + i / n) % 1 + 1) % 1;
      const [x, y] = enCamino(pts, u);
      const a = Math.sin(u * Math.PI) * alfa;
      const gr = c.createRadialGradient(x, y, 0, x, y, radio * 3);
      gr.addColorStop(0, '#ffffff');
      gr.addColorStop(0.25, color);
      gr.addColorStop(1, 'rgba(0,0,0,0)');
      c.globalAlpha = a;
      c.fillStyle = gr;
      c.fillRect(x - radio * 3, y - radio * 3, radio * 6, radio * 6);
    }
    c.restore();
  });
}

function azar(s) { return () => ((s = (s * 16807) % 2147483647) / 2147483647); }

/** Partículas que flotan (polvo, burbujas, chispas). */
export function particulas(g, cam, t, { n = 14, color = '#ffffff', tam = [2, 5], velocidad = 25, alfa = 0.5, semilla = 3, prof = 0.7 } = {}) {
  const r = azar(semilla * 977 + 11);
  conCamara(g, cam, prof, (c) => {
    c.save();
    c.fillStyle = color;
    for (let i = 0; i < n; i++) {
      const x = r() * 1080, y0 = r() * 1920, v = velocidad * (0.5 + r()), s = tam[0] + r() * (tam[1] - tam[0]);
      const y = ((y0 - t * v) % 1920 + 1920) % 1920;
      c.globalAlpha = alfa * (0.5 + 0.5 * Math.sin(t * 2 + i));
      c.beginPath();
      c.arc(x + Math.sin(t + i) * 10, y, s, 0, Math.PI * 2);
      c.fill();
    }
    c.restore();
  });
}

/** Destellos en forma de estrella que aparecen y titilan: lista [[x, y, tamaño, color, segundo]]. */
export function destellos(g, cam, tl, lista, prof = 1) {
  conCamara(g, cam, prof, (c) => {
    c.save();
    c.globalCompositeOperation = 'lighter';
    lista.forEach(([x, y, r, color, a], i) => {
      const k = entra(tl, a ?? 0, 0.3);
      if (k <= 0) return;
      const titila = 0.75 + 0.25 * Math.sin(tl * 7 + i);
      const s = r * k;
      c.globalAlpha = Math.min(1, k) * titila;
      c.shadowColor = color;
      c.shadowBlur = s;
      c.fillStyle = color;
      c.beginPath();
      c.moveTo(x, y - s);
      c.quadraticCurveTo(x + s * 0.16, y - s * 0.16, x + s, y);
      c.quadraticCurveTo(x + s * 0.16, y + s * 0.16, x, y + s);
      c.quadraticCurveTo(x - s * 0.16, y + s * 0.16, x - s, y);
      c.quadraticCurveTo(x - s * 0.16, y - s * 0.16, x, y - s);
      c.fill();
      c.fillStyle = '#fff';
      c.beginPath();
      c.arc(x, y, s * 0.2, 0, Math.PI * 2);
      c.fill();
    });
    c.restore();
  });
}

/** Etiqueta corta (1–2 palabras) en cápsula, con línea guía opcional hasta [x2, y2]. */
export function etiqueta(g, cam, texto, x, y, tl, { color = '#6fe3ff', a = 0, guia = null, prof = 1 } = {}) {
  const k = entra(tl, a, 0.3);
  if (k <= 0) return;
  conCamara(g, cam, prof, (c) => {
    c.save();
    c.font = '900 40px "Inter Display", sans-serif';
    const w = c.measureText(texto).width + 60, h = 74;
    if (guia) {
      c.strokeStyle = color;
      c.lineWidth = 4;
      c.globalAlpha = Math.min(1, k);
      c.beginPath(); c.moveTo(x, y); c.lineTo(guia[0], guia[1]); c.stroke();
      c.beginPath(); c.arc(guia[0], guia[1], 8, 0, Math.PI * 2); c.fillStyle = color; c.fill();
    }
    c.translate(x, y);
    c.scale(k, k);
    c.globalAlpha = Math.min(1, k);
    c.fillStyle = 'rgba(6,12,30,0.85)';
    c.strokeStyle = color;
    c.lineWidth = 4;
    c.beginPath();
    c.roundRect(-w / 2, -h / 2, w, h, h / 2);
    c.fill(); c.stroke();
    c.fillStyle = '#ffffff';
    c.textAlign = 'center';
    c.textBaseline = 'middle';
    c.fillText(texto, 0, 2);
    c.restore();
  });
}

const grano = (() => {
  if (typeof document === 'undefined') return null;
  const c = document.createElement('canvas');
  c.width = 256; c.height = 256;
  const g = c.getContext('2d'), d = g.createImageData(256, 256), r = azar(99);
  for (let i = 0; i < d.data.length; i += 4) { const v = r() * 255; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 18; }
  g.putImageData(d, 0, 0);
  return c;
})();
/** Viñeta y grano: llámalo al final de cada toma. */
export function acabado(g, t) {
  const gr = g.createRadialGradient(W / 2, H / 2, H * 0.32, W / 2, H / 2, H * 0.75);
  gr.addColorStop(0, 'rgba(0,0,0,0)');
  gr.addColorStop(1, 'rgba(0,0,0,0.5)');
  g.fillStyle = gr;
  g.fillRect(0, 0, W, H);
  if (grano) {
    g.save();
    g.globalAlpha = 0.6;
    const dx = (Math.floor(t * 30) * 37) % 256, dy = (Math.floor(t * 30) * 91) % 256;
    g.translate(-dx, -dy);
    g.fillStyle = g.createPattern(grano, 'repeat');
    g.fillRect(0, 0, W + 256, H + 256);
    g.restore();
  }
}
