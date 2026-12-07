// Ejemplo del estilo ILUSTRADO: «¿Por qué el cielo es azul?» (otro tema; el tuyo tiene sus propias láminas).
// Cada toma = láminas SVG pintadas en capas (fondo, protagonista, frente) + piezas sueltas; el motor
// mueve la cámara con paralaje y encima van los trazos de luz, pulsos, partículas y etiquetas.
import { armar, tramo } from './engine.js';
import { lamina, camara, entra, plano, pieza, halo, trazo, pulsos, particulas, destellos, etiqueta, acabado } from './ilustrado.js';

// ---------- definiciones comunes (sombra, desenfoques) que se repiten en cada SVG
const DEFS = `
  <filter id="b4"><feGaussianBlur stdDeviation="4"/></filter>
  <filter id="b8"><feGaussianBlur stdDeviation="8"/></filter>
  <filter id="b30" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="30"/></filter>
  <filter id="sombra" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur in="SourceAlpha" stdDeviation="22"/><feOffset dx="14" dy="30"/>
    <feComponentTransfer><feFuncA type="linear" slope="0.45"/></feComponentTransfer>
    <feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>`;

// ---------- toma 1: el espacio (fondo) y la Tierra (protagonista)
const espacio = await lamina('fondo-espacio-sol', `<svg viewBox="0 0 1080 1920"><defs>${DEFS}
  <radialGradient id="e" cx="30%" cy="25%" r="100%"><stop offset="0" stop-color="#1b2550"/><stop offset="0.5" stop-color="#0b1030"/><stop offset="1" stop-color="#03050f"/></radialGradient>
  <radialGradient id="s" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#fff"/><stop offset="0.35" stop-color="#fff6c2"/><stop offset="0.7" stop-color="#ffc94a"/><stop offset="1" stop-color="#ff8a1f"/></radialGradient>
  <radialGradient id="c" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#ffd76a" stop-opacity="0.85"/><stop offset="0.5" stop-color="#ff9e3d" stop-opacity="0.25"/><stop offset="1" stop-color="#ff9e3d" stop-opacity="0"/></radialGradient></defs>
  <rect width="1080" height="1920" fill="url(#e)"/>
  <g fill="#fff">${Array.from({ length: 90 }, (_, i) => `<circle cx="${(i * 397) % 1080}" cy="${(i * 211) % 1500}" r="${1 + (i % 3)}" opacity="${0.3 + (i % 5) / 8}"/>`).join('')}</g>
  <circle cx="150" cy="560" r="330" fill="url(#c)"/><circle cx="150" cy="560" r="150" fill="url(#s)"/></svg>`);
const tierra = await lamina('tierra-desde-el-espacio', `<svg viewBox="0 0 1080 1920"><defs>${DEFS}
  <radialGradient id="o" cx="35%" cy="18%" r="85%"><stop offset="0" stop-color="#5fc3ff"/><stop offset="0.35" stop-color="#1f74d1"/><stop offset="0.75" stop-color="#0b3a8a"/><stop offset="1" stop-color="#051a45"/></radialGradient>
  <clipPath id="t"><circle cx="540" cy="2520" r="1320"/></clipPath></defs>
  <circle cx="540" cy="2520" r="1380" fill="#5fc3ff" opacity="0.35" filter="url(#b30)"/>
  <g filter="url(#sombra)"><circle cx="540" cy="2520" r="1320" fill="url(#o)"/>
  <g clip-path="url(#t)">
    <ellipse cx="230" cy="1330" rx="170" ry="70" fill="#5fae4c" filter="url(#b4)"/><ellipse cx="860" cy="1360" rx="200" ry="85" fill="#4f9a44" filter="url(#b4)"/>
    <ellipse cx="380" cy="1470" rx="140" ry="60" fill="#c9b06a" filter="url(#b4)"/><ellipse cx="700" cy="1520" rx="230" ry="90" fill="#5aa84a" filter="url(#b4)"/>
    <g fill="#fff" opacity="0.85" filter="url(#b4)"><ellipse cx="300" cy="1300" rx="120" ry="14"/><ellipse cx="760" cy="1420" rx="150" ry="16"/><ellipse cx="500" cy="1560" rx="110" ry="12"/></g>
    <circle cx="900" cy="2620" r="1320" fill="#020818" opacity="0.55" filter="url(#b30)"/></g>
  <circle cx="540" cy="2520" r="1320" fill="none" stroke="#9fe3ff" stroke-width="26" opacity="0.75" filter="url(#b8)"/>
  <circle cx="540" cy="2520" r="1332" fill="none" stroke="#bff0ff" stroke-width="6"/></g></svg>`);

// ---------- toma 2: dentro del aire (fondo) y una molécula (pieza que se repite)
const aire = await lamina('fondo-aire-azul', `<svg viewBox="0 0 1080 1920"><defs>${DEFS}
  <radialGradient id="a" cx="35%" cy="25%" r="95%"><stop offset="0" stop-color="#1d4f9e"/><stop offset="0.55" stop-color="#0e2c66"/><stop offset="1" stop-color="#06143a"/></radialGradient></defs>
  <rect width="1080" height="1920" fill="url(#a)"/><circle cx="420" cy="760" r="520" fill="#6fe3ff" opacity="0.18" filter="url(#b30)"/></svg>`);
const molecula = await lamina('molecula-de-aire', `<svg viewBox="0 0 220 160"><defs>${DEFS}
  <radialGradient id="m" cx="35%" cy="30%" r="70%"><stop offset="0" stop-color="#fff"/><stop offset="0.35" stop-color="#cfe2ff"/><stop offset="0.8" stop-color="#6f8fd0"/><stop offset="1" stop-color="#3b5596"/></radialGradient></defs>
  <ellipse cx="114" cy="128" rx="80" ry="14" fill="#020814" opacity="0.35" filter="url(#b8)"/>
  <circle cx="78" cy="78" r="44" fill="url(#m)"/><circle cx="142" cy="82" r="44" fill="url(#m)"/>
  <circle cx="64" cy="62" r="11" fill="#fff" opacity="0.85"/><circle cx="128" cy="66" r="11" fill="#fff" opacity="0.85"/>
  <circle cx="110" cy="80" r="76" fill="none" stroke="#9ff0ff" stroke-width="3" opacity="0.3"/></svg>`);

// ---------- toma 3: cielo y montañas (fondo), colina con casa, árbol y niño (protagonista), pasto (frente)
const cielo = await lamina('fondo-cielo-montanas', `<svg viewBox="0 0 1080 1920"><defs>${DEFS}
  <linearGradient id="c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1f62c9"/><stop offset="0.45" stop-color="#4f9bea"/><stop offset="0.75" stop-color="#9fd2fb"/><stop offset="1" stop-color="#d9f0ff"/></linearGradient>
  <radialGradient id="s" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#fff"/><stop offset="0.25" stop-color="#fffbe0"/><stop offset="1" stop-color="#fff3b0" stop-opacity="0"/></radialGradient>
  <linearGradient id="m" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8fb8e6"/><stop offset="1" stop-color="#b9d8f5"/></linearGradient></defs>
  <rect width="1080" height="1920" fill="url(#c)"/><circle cx="850" cy="520" r="230" fill="url(#s)"/><circle cx="850" cy="520" r="70" fill="#fffef2"/>
  <path d="M-20 1260 L 60 1020 L 230 1140 L 430 930 L 640 1120 L 820 980 L 1100 1180 L 1100 1400 L -20 1400 Z" fill="url(#m)" filter="url(#b4)"/></svg>`);
const nube = await lamina('nube-blanda', `<svg viewBox="0 0 400 260"><defs>${DEFS}
  <radialGradient id="n" cx="40%" cy="30%" r="75%"><stop offset="0" stop-color="#fff"/><stop offset="0.6" stop-color="#f1f7ff"/><stop offset="1" stop-color="#b8cfe8"/></radialGradient></defs>
  <g filter="url(#sombra)"><circle cx="200" cy="150" r="90" fill="url(#n)"/><circle cx="110" cy="175" r="65" fill="url(#n)"/><circle cx="295" cy="170" r="70" fill="url(#n)"/>
  <circle cx="160" cy="110" r="70" fill="url(#n)"/><circle cx="245" cy="105" r="75" fill="url(#n)"/></g>
  <ellipse cx="170" cy="90" rx="50" ry="18" fill="#fff" opacity="0.8" filter="url(#b4)"/></svg>`);
const colina = await lamina('colina-casa-arbol-nino', `<svg viewBox="0 0 1080 1920"><defs>${DEFS}
  <linearGradient id="h" x1="0" y1="0" x2="0.3" y2="1"><stop offset="0" stop-color="#8fd46a"/><stop offset="0.5" stop-color="#4fa64a"/><stop offset="1" stop-color="#2c6e3a"/></linearGradient>
  <radialGradient id="a" cx="35%" cy="30%" r="75%"><stop offset="0" stop-color="#9fe07a"/><stop offset="0.5" stop-color="#3f9a45"/><stop offset="1" stop-color="#1c5a2c"/></radialGradient></defs>
  <path d="M-20 1380 Q 200 1200 560 1320 T 1100 1300 L 1100 1920 L -20 1920 Z" fill="url(#h)"/>
  <g filter="url(#sombra)"><rect x="610" y="1210" width="190" height="130" fill="#f6e4c8"/><polygon points="590,1215 705,1125 820,1215" fill="#d8513a"/>
  <rect x="650" y="1250" width="44" height="44" rx="4" fill="#8fd3ff" stroke="#7a5a3a" stroke-width="4"/><rect x="725" y="1265" width="44" height="75" rx="4" fill="#8a5a36"/></g>
  <rect x="318" y="1170" width="34" height="150" rx="10" fill="#7a4e2c"/>
  <g filter="url(#sombra)"><circle cx="335" cy="1130" r="105" fill="url(#a)"/><circle cx="270" cy="1170" r="70" fill="url(#a)"/><circle cx="400" cy="1175" r="72" fill="url(#a)"/></g>
  <g filter="url(#sombra)" transform="translate(-150 -175) scale(1.05)">
    <rect x="505" y="1560" width="26" height="100" rx="12" fill="#2d3e66"/><rect x="545" y="1560" width="26" height="100" rx="12" fill="#2d3e66"/>
    <path d="M490 1470 Q 538 1440 588 1470 L 592 1580 Q 538 1596 486 1580 Z" fill="#ffb020"/>
    <path d="M585 1482 Q 640 1420 660 1340" stroke="#ffb020" stroke-width="30" stroke-linecap="round" fill="none"/><circle cx="664" cy="1326" r="18" fill="#c98a62"/>
    <ellipse cx="487" cy="1418" rx="10" ry="15" fill="#c98a62"/><ellipse cx="589" cy="1418" rx="10" ry="15" fill="#c98a62"/><circle cx="538" cy="1410" r="52" fill="#2b1b14"/></g></svg>`);
const pasto = await lamina('frente-pasto-flores', `<svg viewBox="0 0 1080 1920"><defs>
  <linearGradient id="p" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5dbb52"/><stop offset="1" stop-color="#1f5a2c"/></linearGradient></defs>
  <path d="M-20 1560 Q 300 1450 700 1540 T 1100 1520 L 1100 1920 L -20 1920 Z" fill="url(#p)"/>
  <g fill="#ffd34d">${Array.from({ length: 9 }, (_, i) => `<circle cx="${80 + i * 115}" cy="${1620 + (i % 3) * 70}" r="10"/>`).join('')}</g></svg>`);

// ---------- caminos de luz (coordenadas del mundo 1080 × 1920)
const RAYO = [[250, 620], [745, 1255]];
const COLORES = ['#ff4d4d', '#ff9a3c', '#ffe14d', '#5fdc6a', '#4db4ff'];
const REBOTES = [[[540, 870], [380, 1080], [300, 1420]], [[540, 870], [880, 780]], [[540, 870], [760, 1060], [620, 1290]], [[540, 870], [420, 620]]];
const MOLES = [[540, 870, 1.1], [760, 1060, 0.9], [380, 1080, 0.85], [620, 1290, 1.0], [880, 780, 0.7], [300, 1420, 0.75]];

export default armar({
  frases: ['La luz del sol parece blanca, pero el aire rebota mucho más el azul... y por eso lo ves en todo el cielo.'],
  subtitulos: { modo: 'cine', resalte: '#FFD34D' },
  tomas: [
    { // la luz viaja del Sol a la Tierra; al final la cámara se mete donde la luz toca el aire
      t: 0,
      dibujar: (g, t, tl, p) => {
        const entrar = tramo(p, 0.82, 1);
        const cam = camara(p, { x: 600, y: 1100, z: 1.0 }, { x: 745, y: 1255, z: 1.12 });
        cam.z += 4 * entrar * entrar;
        plano(g, cam, [{ lam: espacio, prof: 0.5 }, { lam: tierra, prof: 1 }]);
        trazo(g, cam, RAYO, tramo(tl, 0.2, 1.2), { color: '#fffbe6', ancho: 26 });
        pulsos(g, cam, RAYO, t, { n: 6, color: '#fff6c2' });
        halo(g, cam, 745, 1255, 90 + 20 * Math.sin(t * 8), '#ffffff', 0.6 * tramo(tl, 1.1, 1.6));
        acabado(g, t);
      },
    },
    { // dentro del aire: la luz se abre en colores; el azul rebota en las moléculas, el rojo pasa
      desde: 'pero',
      dibujar: (g, t, tl, p) => {
        const cam = camara(p, { x: 540, y: 1000, z: 1.12 }, { x: 560, y: 1000, z: 1.0 });
        plano(g, cam, [{ lam: aire, prof: 0.4 }]);
        particulas(g, cam, t, { n: 16, color: '#9fc4ff', prof: 0.4 });
        trazo(g, cam, [[-60, 200], [150, 420]], 1, { color: '#ffffff', ancho: 24 });
        COLORES.forEach((c, i) => trazo(g, cam, i === 4 ? [[150, 420], [540, 870]] : [[150, 420], [1180, 1380 + i * 75]],
          tramo(tl, 0.1 + i * 0.07, 0.9 + i * 0.07), { color: c, ancho: 9, brillo: i === 4 }));
        REBOTES.forEach((r, i) => trazo(g, cam, r, tramo(tl, 0.9 + i * 0.14, 1.6 + i * 0.14), { color: '#4db4ff', ancho: 10 }));
        MOLES.forEach(([x, y, s], i) => pieza(g, cam, molecula, { x: x + Math.sin(t * 2 + i) * 8, y: y + Math.cos(t * 1.6 + i) * 8, ancho: 200 * s, escala: entra(tl, i * 0.06) }));
        etiqueta(g, cam, 'rebota', 255, 1540, tl, { color: '#6fe3ff', a: 1.0 });
        etiqueta(g, cam, 'pasa', 815, 1540, tl, { color: '#ff6b6b', a: 1.3 });
        acabado(g, t);
      },
    },
    { // desde el suelo: el cielo se llena de luz azul que rebota
      desde: 'y',
      dibujar: (g, t, tl, p) => {
        const cam = camara(p, { x: 540, y: 900, z: 1.3 }, { x: 560, y: 960, z: 1.05 });
        plano(g, cam, [{ lam: cielo, prof: 0.5 }]);
        [[260, 640, 1.0, 0.6], [760, 860, 0.8, 0.7], [140, 980, 0.6, 0.65]].forEach(([x, y, s, pr], i) =>
          pieza(g, cam, nube, { x: x + t * 14 * (i + 1) * 0.4, y, ancho: 380 * s, prof: pr }));
        for (let i = 0; i < 6; i++) {
          const x = 120 + i * 160, y = 420 + (i % 3) * 140;
          pulsos(g, cam, [[x, y], [x + 120, y + 90], [x + 40, y + 200], [x + 170, y + 280]], t + i * 0.3, { n: 3, color: '#7fe0ff', radio: 8, prof: 0.6 });
        }
        plano(g, cam, [{ lam: colina, prof: 1 }, { lam: pasto, prof: 1.4 }], { limpiar: false });
        acabado(g, t);
      },
    },
  ],
});
