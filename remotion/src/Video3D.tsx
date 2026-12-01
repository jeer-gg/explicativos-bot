// Video 3D. Dos modos:
// - continuo (por defecto): UN solo mundo en el mismo lugar que evoluciona escena a escena (como
//   los Reels 3D más virales: el objeto se arma pieza por pieza, se llena, falla, se arregla) y la
//   cámara se mueve dentro de él.
// - escenarios: un "escenario" por escena y la cámara viaja de uno al siguiente.
import React from 'react';
import {AbsoluteFill, Audio, Easing, Sequence, continueRender, delayRender, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import {useThree} from '@react-three/fiber';
import * as THREE from 'three';
import {ANCHO, ALTO} from './lib';
import {ASPECTO, EscenaRespaldo3D, FUENTE, V3} from './lib3d';
import {ESTILO25D, oscurecer} from './lib25d';
import {DURACION_PORTADA, Portada, TarjetaDatos} from './Tarjetas';
import {Ficha, Inserto, Luz, Sello, TIPOS_INSERTO} from './Insertos';
import {ESCENAS} from './escenas';
import {Conceptos, Subtitulos} from './Subtitulos';
import {fuente} from './fuente';
import type {PlanVideo} from './Video';

const SEPARACION = 11; // metros entre escenarios
export const estacion = (i: number): V3 => [i * SEPARACION, 0, i % 2 === 0 ? 0 : -1.5];
const ORIGEN: V3 = [0, 0, 0];
// En el mundo continuo todo pasa en el origen, salvo los viajes de explicación (otro lugar o escala),
// que están a un lado: la cámara viaja hasta allí y vuelve sin cortar.
const lugar = (plan: PlanVideo, i: number): V3 => (!plan.continuo ? estacion(i) : plan.escenas[i]?.aparte ? estacion(i) : ORIGEN);
const mismoLugar = (plan: PlanVideo, a: number, b: number) => {
  const x = lugar(plan, a), y = lugar(plan, b);
  return x[0] === y[0] && x[1] === y[1] && x[2] === y[2];
};

// Encuadres (desde dónde mira la cámara respecto al centro del escenario).
const ENCUADRES: Record<string, {ojo: V3; mira: V3}> = {
  // Más cerca que antes: el objeto debe llenar la pantalla, sin mucho piso vacío alrededor.
  picado: {ojo: [1.7, 2.3, 3.2], mira: [0, 0.6, 0]},
  frente: {ojo: [0, 1.15, 4.0], mira: [0, 0.85, 0]},
  picado_izq: {ojo: [-1.8, 2.2, 3.1], mira: [0, 0.6, 0]},
  cerca: {ojo: [0.8, 1.4, 2.5], mira: [0, 0.7, 0]},
};
const encuadre = (nombre?: string) => ENCUADRES[nombre ?? 'picado'] ?? ENCUADRES.picado;

// Encuadres de las tomas del montaje (cada corte cambia de distancia y de lado, como en un Reel editado)
const ENCUADRES_TOMA: Record<string, {ojo: V3; mira: V3}> = {
  general: {ojo: [2.4, 2.7, 5.0], mira: [0, 0.8, 0]},
  medio: {ojo: [1.1, 1.55, 3.3], mira: [0, 0.95, 0]},
  cerca: {ojo: [0.45, 1.35, 2.15], mira: [0, 1.05, 0]},
  detalle: {ojo: [0.25, 1.05, 1.35], mira: [0, 0.8, 0]},
  picado: {ojo: [0.5, 4.3, 2.3], mira: [0, 0.35, 0]},
  contrapicado: {ojo: [0.9, 0.35, 2.7], mira: [0, 1.35, 0]},
  lateral: {ojo: [3.3, 1.35, 0.7], mira: [0, 0.95, 0]},
};
const encuadreToma = (plan: PlanVideo, escena: number, k: number) => {
  const t = plan.escenas[escena]?.tomas?.[k];
  if (!t) return null;
  const e = ENCUADRES_TOMA[t.encuadre] ?? ENCUADRES_TOMA.medio;
  // Lado alterno en cada toma: el corte se siente intencional y nunca es un salto feo
  const lado = (escena + k) % 2 === 0 ? 1 : -1;
  return {ojo: [e.ojo[0] * lado, e.ojo[1], e.ojo[2]] as V3, mira: e.mira};
};
/** Toma actual de una escena según el segundo local. */
export const tomaActual = (plan: PlanVideo, escena: number, localSeg: number) => {
  const tomas = plan.escenas[escena]?.tomas ?? [];
  let k = -1;
  for (let i = 0; i < tomas.length; i++) if (localSeg >= tomas[i].inicio) k = i;
  return k;
};

const SUAVE = Easing.bezier(0.65, 0, 0.35, 1);
const mezclar = (a: V3, b: V3, p: number): V3 => [a[0] + (b[0] - a[0]) * p, a[1] + (b[1] - a[1]) * p, a[2] + (b[2] - a[2]) * p];
const sumar = (a: V3, b: V3): V3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const girarY = (v: V3, ang: number): V3 => [v[0] * Math.cos(ang) + v[2] * Math.sin(ang), v[1], -v[0] * Math.sin(ang) + v[2] * Math.cos(ang)];
const escalar = (v: V3, k: number): V3 => [v[0] * k, v[1] * k, v[2] * k];

const calcularCamara = (frame: number, fps: number, plan: PlanVideo) => {
  // Un viaje a otro lugar dura un poco más que un cambio de encuadre en el mismo sitio.
  const duracionPaso = (i: number) => Math.round((i > 0 && !mismoLugar(plan, i - 1, i) ? 1.0 : 0.6) * fps);
  const inicios = plan.escenas.map((e) => Math.round(e.inicio * fps));
  let actual = 0;
  // Con corte, la escena cambia de golpe en su primer fotograma; sin corte, la cámara viaja suave.
  const adelanto = (i: number) => (plan.escenas[i].corte ? 0 : Math.round(duracionPaso(i) * 0.5));
  for (let i = 0; i < inicios.length; i++) if (frame >= inicios[i] - adelanto(i)) actual = i;
  const T = duracionPaso(actual);
  const llegada = inicios[actual] - adelanto(actual);
  const corte = actual > 0 && !!plan.escenas[actual].corte;
  const p = actual === 0 || corte ? 1 : interpolate(frame, [llegada, llegada + T], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: SUAVE});
  const local = Math.max(0, frame - inicios[actual]);
  const dur = Math.max(1, Math.round(plan.escenas[actual].duracion * fps));
  const avance = Math.min(1, local / dur);
  // Dentro de la escena: gira despacio alrededor del objeto y se acerca; empujón en la palabra clave.
  let cerca = 1 - 0.14 * avance;
  const clave = plan.escenas[actual].clave;
  if (clave != null) {
    const f = local - Math.round(clave * fps);
    if (f >= 0 && f <= 16) cerca -= Math.sin((f / 16) * Math.PI) * 0.1;
  }
  // Tras un corte, un pequeño empujón de cámara para que el cambio se sienta intencional.
  if (corte) cerca *= interpolate(local, [0, 10], [0.86, 1], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  // Arranque con golpe: el video empieza muy cerca y se abre de golpe en el primer medio segundo.
  if (actual === 0) cerca *= interpolate(local, [0, 14], [0.62, 1], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const giro = (avance - 0.5) * 0.3;
  const anterior = Math.max(0, actual - 1);
  const ultimaPrevia = Math.max(0, (plan.escenas[anterior].tomas?.length ?? 1) - 1);
  const previo = encuadreToma(plan, anterior, ultimaPrevia) ?? encuadre(plan.escenas[anterior].camara);
  const este = encuadreToma(plan, actual, 0) ?? encuadre(plan.escenas[actual].camara);
  const desde = lugar(plan, Math.max(0, actual - 1));
  const hasta = lugar(plan, actual);
  const base = mezclar(desde, hasta, p);
  const otroLugar = actual > 0 && !mismoLugar(plan, actual - 1, actual);
  // En el mismo sitio solo cambia el encuadre, suave; a otro lugar la cámara sube y viaja en arco.
  const viaje = Math.sin(Math.PI * p) * (otroLugar ? 1 : 0);
  const offOjo = mezclar(previo.ojo, escalar(girarY(este.ojo, giro), cerca), p);
  const offMira = mezclar(previo.mira, este.mira, p);
  let ojo = sumar(base, sumar(offOjo, [0, viaje * 0.8, viaje * 1.2]));
  let mira = sumar(base, offMira);
  // Zoom de inmersión: la cámara entra en el objeto (por dentro, microscópico) y sale en la nueva escala.
  // Al entrar a un viaje se usa su transición; al volver, la del viaje del que se sale.
  const zoom = otroLugar && !corte && (plan.escenas[actual].aparte ? plan.escenas[actual].transicion : plan.escenas[actual - 1].transicion) === 'zoom';
  let inmersion = 0;
  if (zoom && p < 1) {
    if (p < 0.5) {
      const q = SUAVE(p / 0.5);
      ojo = sumar(desde, mezclar(previo.ojo, previo.mira, q * 0.9));
      mira = sumar(desde, previo.mira);
    } else {
      const q = SUAVE((p - 0.5) / 0.5);
      ojo = sumar(hasta, mezclar(este.mira, escalar(girarY(este.ojo, giro), cerca), 0.1 + 0.9 * q));
      mira = sumar(hasta, este.mira);
    }
    inmersion = Math.max(0, 1 - Math.abs(p - 0.5) / 0.16);
  }
  // Montaje: dentro de la escena, corte seco a cada toma nueva con su encuadre y un empujón lento
  const toma = tomaActual(plan, actual, local / fps);
  let tomaLocal = local;
  if (toma >= 0) {
    const tomas = plan.escenas[actual].tomas!;
    const ini = Math.round(tomas[toma].inicio * fps);
    tomaLocal = local - ini;
    if (toma > 0 && p >= 1 && inmersion === 0) {
      const fin = toma + 1 < tomas.length ? Math.round(tomas[toma + 1].inicio * fps) : dur;
      const avT = Math.min(1, tomaLocal / Math.max(1, fin - ini));
      const enc = encuadreToma(plan, actual, toma)!;
      const empuje = 1 - 0.12 * Easing.out(Easing.quad)(avT);
      const deriva = (avT - 0.5) * 0.18;
      ojo = sumar(hasta, escalar(girarY(enc.ojo, deriva), empuje));
      mira = sumar(hasta, enc.mira);
    }
  }
  return {ojo, mira, actual, inicios, corte, local, p, otroLugar, inmersion, toma, tomaLocal};
};

const Camara: React.FC<{ojo: V3; mira: V3}> = ({ojo, mira}) => {
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  camera.position.set(...ojo);
  camera.lookAt(...mira);
  camera.updateProjectionMatrix();
  return null;
};

const Reflector: React.FC<{donde: V3; color: string; sombras: boolean}> = ({donde, color, sombras}) => {
  const objetivo = React.useMemo(() => new THREE.Object3D(), []);
  return (
    <>
      <primitive object={objetivo} position={[donde[0], 0.6, donde[2]]} />
      <spotLight
        position={[donde[0] + 0.6, 7.5, donde[2] + 2.2]}
        target={objetivo}
        color={color}
        angle={0.32}
        penumbra={0.75}
        intensity={5.5}
        decay={0}
        castShadow={sombras}
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-bias={-0.0004}
      />
    </>
  );
};

/** Textura del suelo: manchas suaves del mismo color (pasto, madera, cemento). */
const texturasSuelo = new Map<string, THREE.CanvasTexture>();
const texturaSuelo = (color: string) => {
  const hecha = texturasSuelo.get(color);
  if (hecha) return hecha;
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, 256, 256);
  const base = new THREE.Color(color);
  let semilla = 7;
  const azar = () => ((semilla = (semilla * 16807) % 2147483647) / 2147483647);
  for (let i = 0; i < 1400; i++) {
    const k = (azar() - 0.5) * 0.08;
    ctx.fillStyle = base.clone().offsetHSL(0, 0, k).getStyle();
    ctx.fillRect(azar() * 256, azar() * 256, 1 + azar() * 3, 2 + azar() * 7);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(60, 20);
  tex.colorSpace = THREE.SRGBColorSpace;
  texturasSuelo.set(color, tex);
  return tex;
};

const Sol: React.FC<{donde: V3}> = ({donde}) => {
  const objetivo = React.useMemo(() => new THREE.Object3D(), []);
  return (
    <>
      <primitive object={objetivo} position={donde} />
      <directionalLight
        position={[donde[0] + 4, 9, donde[2] + 5]}
        target={objetivo}
        intensity={1.55}
        color="#FFF3E2"
        castShadow
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-left={-6}
        shadow-camera-right={6}
        shadow-camera-top={6}
        shadow-camera-bottom={-6}
        shadow-camera-near={1}
        shadow-camera-far={30}
        shadow-bias={-0.0005}
      />
    </>
  );
};

// ---------- Diseño de sonido: variado, corto y por debajo de la voz ----------
const WHOOSH = ['whoosh1', 'whoosh3', 'whoosh2', 'whoosh4'];
const GOLPES = ['pop1', 'toc1', 'pop3', 'clic', 'toc2', 'pop2'];

const Efecto: React.FC<{nombre: string; en: number; vol: number; dur?: number}> = ({nombre, en, vol, dur = 1.4}) => {
  const {fps} = useVideoConfig();
  return (
    <Sequence from={Math.max(0, Math.round(en * fps))} durationInFrames={Math.round(dur * fps)}>
      <Audio src={staticFile(`sfx/${nombre}.mp3`)} volume={vol} />
    </Sequence>
  );
};

const Sonidos: React.FC<{plan: PlanVideo}> = ({plan}) => {
  const n = plan.escenas.length;
  const ultima = plan.escenas[n - 1];
  const efectos: React.ReactNode[] = [];
  efectos.push(<Efecto key="impacto" nombre="impacto" en={0} vol={0.2} dur={0.5} />);
  if (plan.portada) efectos.push(<Efecto key="swish" nombre="swish" en={DURACION_PORTADA - 0.2} vol={0.14} />);
  plan.escenas.forEach((e, i) => {
    // Transición: se alternan cuatro barridos distintos y uno de cada tres pasos va en silencio.
    if (i > 0 && i % 3 !== 2) efectos.push(<Efecto key={`w${i}`} nombre={WHOOSH[i % WHOOSH.length]} en={e.inicio - 0.3} vol={0.16} />);
    if (e.grafico) {
      efectos.push(<Efecto key={`d${i}`} nombre={i % 2 ? 'ding2' : 'ding1'} en={e.inicio + 0.2} vol={0.2} />);
    } else if (e.clave != null && i > 0) {
      efectos.push(<Efecto key={`g${i}`} nombre={GOLPES[(i * 5) % GOLPES.length]} en={e.inicio + e.clave} vol={0.13} />);
    }
  });
  // Subida de tensión justo antes de la revelación final
  if (n > 3) efectos.push(<Efecto key="riser" nombre="riser" en={ultima.inicio - 1.25} vol={0.12} dur={1.4} />);
  return <>{efectos}</>;
};

const Rotulo: React.FC<{plan: PlanVideo}> = ({plan}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  const e = plan.escenas.find((x) => x.rotulo && t >= x.inicio + 0.25 && t < x.inicio + x.duracion - 0.12);
  if (!e) return null;
  const pop = spring({frame: frame - Math.round((e.inicio + 0.25) * fps), fps, config: {damping: 13, stiffness: 200}});
  const luz = plan.paleta.acentos[2] ?? '#FFC27A';
  return (
    <div style={{position: 'absolute', left: 0, right: 0, top: 1300, display: 'flex', justifyContent: 'center'}}>
      <div
        style={{
          transform: `scale(${0.8 + 0.2 * pop})`,
          opacity: Math.min(1, pop * 1.5),
          background: 'rgba(14,14,18,0.74)',
          border: '2px solid rgba(255,255,255,0.14)',
          borderRadius: 30,
          padding: '14px 46px 22px',
          textAlign: 'center',
          boxShadow: '0 20px 60px rgba(0,0,0,0.45)',
        }}
      >
        <div style={{width: 70, height: 8, borderRadius: 4, background: luz, margin: '0 auto 10px'}} />
        <div style={{fontSize: 96, fontWeight: 900, color: plan.paleta.tinta, letterSpacing: -1, lineHeight: 1.05}}>{e.rotulo}</div>
      </div>
    </div>
  );
};

export const Video3D: React.FC<PlanVideo> = (plan) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const [listo, setListo] = React.useState(false);
  const [espera] = React.useState(() => delayRender('Cargando la fuente'));
  React.useEffect(() => {
    fuente.waitUntilDone().then(() => {
      FUENTE.familia = fuente.fontFamily;
      setListo(true);
      continueRender(espera);
    });
  }, [espera]);

  const cam = calcularCamara(frame, fps, plan);
  // En el mundo continuo todas las escenas están en el mismo sitio: se ve solo la actual.
  // En un viaje de explicación también se ve, mientras la cámara viaja, el lugar de donde viene.
  const visibles = plan.continuo
    ? cam.otroLugar && cam.p < 1 ? [cam.actual - 1, cam.actual] : [cam.actual]
    : [cam.actual - 1, cam.actual, cam.actual + 1].filter((i) => i >= 0 && i < plan.escenas.length);
  const previa = Math.max(0, cam.actual - 1);
  // El suelo se desvanece en los ambientes que no tienen (espacio, micro, cuerpo, océano)
  const hayPiso = (i: number) => (plan.escenas[i]?.suelo === false ? 0 : 1);
  const piso = cam.actual === 0 ? hayPiso(0) : hayPiso(previa) + (hayPiso(cam.actual) - hayPiso(previa)) * cam.p;
  const conceptos = plan.estilo_subtitulos === 'concepto';
  const cielo = new THREE.Color(plan.paleta.fondo);
  const dia = cielo.getHSL({h: 0, s: 0, l: 0}).l > 0.45;
  // Estilo de animación de la página: dibujo (contorno + caricatura) o plastilina (mate, sin contorno)
  const plastilina = plan.acabado === 'plastilina';
  ASPECTO.dibujo = dia && !plastilina;
  ASPECTO.contorno = !plastilina;
  ASPECTO.colorContorno = plan.color_contorno || '#1B1B1F';
  ASPECTO.rugosidad = plastilina ? 0.92 : 0;
  // Técnica 2.5D: los recortes 2D usan la misma paleta y el mismo contorno que el 3D
  const [ac0, ac1, ac2, , ac4] = plan.paleta.acentos;
  ESTILO25D.contorno = !plastilina;
  ESTILO25D.colores.contorno = ASPECTO.colorContorno;
  ESTILO25D.colores.ropa = ac0 || ESTILO25D.colores.ropa;
  ESTILO25D.colores.ropaSombra = oscurecer(ESTILO25D.colores.ropa, 0.72);
  ESTILO25D.colores.principal = ac0 || ESTILO25D.colores.principal;
  ESTILO25D.colores.resalte = ac2 || ESTILO25D.colores.resalte;
  ESTILO25D.pared = plan.paleta.fondo;
  ESTILO25D.piso = ac4 || ac1 || ESTILO25D.piso;
  ESTILO25D.luz = dia ? '#FFF8EC' : oscurecer(plan.paleta.fondo, 1.25);
  const [, , luz] = plan.paleta.acentos;
  const colorSuelo = plan.paleta.acentos[4] ?? cielo.clone().lerp(new THREE.Color('#ffffff'), 0.07).getStyle();
  const horizonte = cielo.clone().lerp(new THREE.Color('#ffffff'), 0.3).getStyle();
  const oscuro = cielo.clone().multiplyScalar(0.78).getStyle();
  // Fondo según el escenario del tema
  const fondoCss =
    plan.fondo_css ||
    (plan.escenario === 'cielo'
      ? 'linear-gradient(180deg, #3C8DDE 0%, #6FB2EC 38%, #B9DDF7 72%, #D9EEFB 100%)'
      : plan.escenario === 'exterior'
        ? 'linear-gradient(180deg, #8FC0E6 0%, #C4DEEF 45%, #EAF1F2 80%, #F1EEE6 100%)'
        : dia
          ? `radial-gradient(ellipse 90% 70% at 50% 40%, ${horizonte} 0%, ${plan.paleta.fondo} 55%, ${oscuro} 100%)`
          : `radial-gradient(ellipse 80% 55% at 50% 42%, #2A2B33 0%, ${plan.paleta.fondo} 62%, #07070A 100%)`);
  // La luz principal: la de la página para ese escenario (en el oscuro, cálida como un teatro)
  const colorFoco = plan.foco || (plan.escenario === 'oscuro' ? '#FFE0B0' : luz);
  // Cada lugar puede tener su propio fondo: se funde con el anterior mientras la cámara viaja.
  const fondoDe = (i: number) => plan.escenas[i]?.fondo_css || fondoCss;
  const fondoPrevio = cam.actual === 0 ? fondoDe(0) : fondoDe(previa);
  const fondoActual = fondoDe(cam.actual);
  const conFondoPropio = !!(plan.escenas[cam.actual]?.fondo_css || plan.escenas[previa]?.fondo_css);
  const derivaNubes = (frame / fps) * 6;

  return (
    <AbsoluteFill
      style={{
        background: fondoCss,
        fontFamily: fuente.fontFamily,
      }}
    >
      {fondoPrevio !== fondoCss ? <AbsoluteFill style={{background: fondoPrevio}} /> : null}
      {fondoActual !== fondoPrevio ? <AbsoluteFill style={{background: fondoActual, opacity: cam.p}} /> : null}
      {plan.escenario === 'cielo' ? (
        <AbsoluteFill style={{pointerEvents: 'none'}}>
          {[
            [8, 9, 330, 120],
            [58, 15, 420, 140],
            [22, 27, 300, 100],
            [70, 33, 260, 90],
          ].map(([x, y, w, h], k) => (
            <div
              key={k}
              style={{
                position: 'absolute',
                left: `${x}%`,
                top: `${y}%`,
                width: w,
                height: h,
                transform: `translateX(${derivaNubes * (k % 2 === 0 ? 1 : -0.7)}px)`,
                borderRadius: h,
                background: 'radial-gradient(ellipse at 50% 60%, rgba(255,255,255,0.95) 0%, rgba(255,255,255,0.75) 45%, rgba(255,255,255,0) 72%)',
              }}
            />
          ))}
        </AbsoluteFill>
      ) : null}
      {listo ? (
        <ThreeCanvas width={ANCHO} height={ALTO} shadows gl={{alpha: true, antialias: true}} camera={{fov: 40, near: 0.1, far: 140, position: cam.ojo}}>
          <Camara ojo={cam.ojo} mira={cam.mira} />
          {dia || plan.escenario === 'oscuro' || conFondoPropio ? null : <color attach="background" args={[plan.paleta.fondo]} />}
          <fog attach="fog" args={dia ? [plan.paleta.fondo, 12, 34] : [plan.paleta.fondo, 10, 28]} />
          {dia ? (
            <>
              <ambientLight intensity={0.5} />
              <hemisphereLight args={['#F6F1EA', colorSuelo, 0.85]} />
              <Sol donde={lugar(plan, cam.actual)} />
            </>
          ) : (
            <>
              <ambientLight intensity={0.32} />
              <hemisphereLight args={['#ffffff', plan.paleta.fondo, 0.35]} />
              <directionalLight position={[cam.mira[0] - 4, 5, cam.mira[2] - 6]} intensity={0.6} color="#cfd8ff" />
              {visibles.map((i) => (
                <Reflector key={`r${i}`} donde={lugar(plan, i)} color={colorFoco} sombras={i === cam.actual} />
              ))}
            </>
          )}
          {piso > 0.01 ? (
            <mesh rotation={[-Math.PI / 2, 0, 0]} position={[plan.escenas.length * SEPARACION * 0.5, 0, 0]} receiveShadow>
              <planeGeometry args={[plan.escenas.length * SEPARACION + 80, 80]} />
              <meshStandardMaterial color="#FFFFFF" map={texturaSuelo(colorSuelo)} roughness={0.95} transparent={piso < 0.99} opacity={piso} />
            </mesh>
          ) : null}
          {visibles.map((i) => {
            const e = plan.escenas[i];
            const Escena = ESCENAS[e.componente] ?? EscenaRespaldo3D;
            return (
              <group key={i} position={lugar(plan, i)}>
                <Escena
                  frame={Math.max(0, frame - cam.inicios[i])}
                  fps={fps}
                  duracion={Math.round(e.duracion * fps)}
                  palabras={e.palabras}
                  paleta={plan.paleta}
                  rotulo={e.rotulo}
                  toma={i === cam.actual && cam.toma >= 0 ? {...e.tomas![cam.toma], indice: cam.toma} : null}
                />
              </group>
            );
          })}
        </ThreeCanvas>
      ) : null}
      {(() => {
        const t = cam.toma >= 0 ? plan.escenas[cam.actual].tomas![cam.toma] : null;
        if (!t) return null;
        const f = cam.tomaLocal;
        return (
          <>
            <Luz luz={t.luz} />
            {TIPOS_INSERTO.includes(t.tipo) ? <Inserto toma={t} f={f} fps={fps} paleta={plan.paleta} /> : null}
            {t.ficha ? <Ficha titulo={t.ficha.titulo} sub={t.ficha.sub} f={f} fps={fps} /> : null}
            {t.sello ? <Sello texto={t.sello} f={f} fps={fps} /> : null}
          </>
        );
      })()}
      {cam.inmersion > 0.01 ? (
        // Zoom de inmersión: al cruzar al interior, el color del nuevo lugar llena la pantalla un instante
        <AbsoluteFill style={{background: `radial-gradient(circle at 50% 45%, transparent 0%, transparent ${Math.round(38 - cam.inmersion * 38)}%, rgba(0,0,0,0) ${Math.round(40 - cam.inmersion * 36)}%), ${fondoActual}`, opacity: cam.inmersion * 0.92}} />
      ) : null}

      {dia ? (
        <>
          <AbsoluteFill style={{background: 'radial-gradient(ellipse 85% 70% at 50% 45%, rgba(0,0,0,0) 60%, rgba(30,24,18,0.22) 100%)'}} />
          <TarjetaDatos plan={plan} />
          <Portada plan={plan} />
          {plan.subtitulos && conceptos ? <Conceptos plan={plan} desde={plan.portada ? DURACION_PORTADA : 0} /> : null}
          {plan.subtitulos && !conceptos ? <Subtitulos plan={plan} titular desde={plan.portada ? DURACION_PORTADA : 0} /> : null}
        </>
      ) : (
        <>
          <AbsoluteFill style={{background: 'radial-gradient(ellipse 75% 62% at 50% 46%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.55) 100%)'}} />
          {conceptos ? null : <Rotulo plan={plan} />}
          <TarjetaDatos plan={plan} />
          <Portada plan={plan} />
          {plan.subtitulos && conceptos ? <Conceptos plan={plan} oscuro desde={plan.portada ? DURACION_PORTADA : 0} /> : null}
          {plan.subtitulos && !conceptos ? <Subtitulos plan={plan} cine desde={plan.portada ? DURACION_PORTADA : 0} /> : null}
        </>
      )}

      {cam.corte && cam.local < 6 ? (
        // Destello corto en el corte de plano (claro de día, oscuro de noche)
        <AbsoluteFill style={{background: dia ? '#FFFFFF' : '#000000', opacity: interpolate(cam.local, [0, 6], [0.55, 0], {extrapolateRight: 'clamp'})}} />
      ) : null}

      <Audio src={staticFile(plan.audio)} />
      {plan.musica ? <Audio src={staticFile(`musica/${plan.musica}`)} volume={0.07} loop /> : null}
      <Sonidos plan={plan} />
    </AbsoluteFill>
  );
};
