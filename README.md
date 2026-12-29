## Nuevo secreto único FB_PAGINAS

Crea `FB_PAGINAS` en GitHub Actions Secrets. Pega la respuesta JSON completa de `me/accounts`
(con `data` y `paging`), o una lista con `nombre`, `id`, `token` como en Alofoke.
El bot identifica sus cuatro páginas por ID fijo, sin depender del orden o nombre. Ignora las demás.
Incluye las cuatro páginas; si falta alguna, la producción normal se detiene antes de generar videos.
Los ocho secretos anteriores son opcionales y solo se usan cuando FB_PAGINAS está vacío.
No guardes tokens en archivos del repositorio. Actualiza también `.github/workflows/bot.yml`.

## Páginas (diciembre de 2026)

| Página | Archivo | Idioma | Secretos de Facebook |
|---|---|---|---|
| ¿Qué pasaría si…? (principal) | `canales/principal.yaml` | español | `META_PAGE_ID`, `META_PAGE_TOKEN` |
| What If…? | `canales/whatif.yaml` | inglés (gemela) | `META_PAGE_ID_WHATIF`, `META_PAGE_TOKEN_WHATIF` |
| Curiosidades Oscuras | `canales/curiosidades.yaml` | español | `META_PAGE_ID_CURIOSIDADES`, `META_PAGE_TOKEN_CURIOSIDADES` |
| Dark Facts | `canales/darkfacts.yaml` | inglés (gemela) | `META_PAGE_ID_DARKFACTS`, `META_PAGE_TOKEN_DARKFACTS` |

Cada video se hace en español y su versión en inglés sale en la página gemela al día siguiente
(alternando cuál sale primero). Video de prueba sin publicar: Actions → Bot de videos → Run workflow
→ `prueba` (página vacía = ¿Qué pasaría si…?, `curiosidades` = Curiosidades Oscuras); llegan las dos
versiones a Telegram. Las páginas anteriores quedaron en `canales/archivo/`.

# Bot de videos explicativos

Produce cada día un Reel animado de "explicativos de la vida cotidiana" y lo publica en tu
página de Facebook. Se publica solo; por Telegram te avisa y puedes cancelar.

## Cómo funciona

1. **Director:** lee lo ya publicado y las estadísticas de tus Reels, sortea paleta, gancho y
   estructura, y elige un tema nuevo con demanda.
2. **Guion:** Claude investiga, escribe el guion con dos versiones del gancho (A y B) y otra
   llamada verifica cada dato.
   Antes de escribir, el bot descarga las guías de ganchos y Reels de
   [content-skills](https://github.com/vyralcontent/content-skills) y se las pasa al guionista y al
   editor de ganchos (`produccion.habilidades_guion` en `config.yaml`; `activo: false` las apaga).
3. **Voz:** Edge TTS narra cada escena. Su duración y el momento de cada palabra marcan el ritmo
   de toda la animación.
4. **Estudio:** Claude dibuja primero el **mundo compartido** (el lugar y el objeto protagonista)
   y luego cada escena encima de él: el objeto se arma pieza por pieza, se llena, falla y se
   arregla en un solo mundo, como los Reels 3D con millones de vistas. Arriba aparece en grande
   el concepto que dice la voz («EL FLOTADOR», «NO SUBE SOLA»).
5. **Revisor:** Claude mira un fotograma real de cada escena, la puntúa y manda a rehacer las
   flojas.
6. **Render:** Remotion y ffmpeg generan el MP4 vertical con las especificaciones de Reels.
7. **Control y arreglo:** se revisa el video terminado. Si tiene un error grave, el bot lo
   arregla solo (rehace la voz o las escenas afectadas) y lo vuelve a revisar.
8. **Publicación y aprendizaje:** se sube el Reel a tu página y, al día siguiente, el bot lee
   sus métricas para elegir mejor el próximo tema.

Todo corre en GitHub Actions: tu iPhone puede estar apagado.

---

## Configuración (una sola vez, unos 30 minutos)

Consejo para el iPhone: en Safari, toca **aA** y luego **Solicitar sitio web de escritorio**
cuando estés en GitHub o en Meta for Developers.

### 1. Clave de Claude
1. Entra a [console.anthropic.com](https://console.anthropic.com), ve a **API Keys** y toca
   **Create Key**.
2. Copia la clave (empieza por `sk-ant-`). Solo se muestra una vez.
3. En **Billing**, carga saldo. Puedes poner un límite mensual de gasto.

### 1b. O usar tu suscripción de Claude (sin pagar API)
En una terminal (computadora o Codespace) ejecuta:
`npm install -g @anthropic-ai/claude-code && claude setup-token`
Abre el enlace, autoriza con tu cuenta de Claude, pega el código y copia el token que empieza
por `sk-ant-oat`. Guárdalo en el mismo secreto `ANTHROPIC_API_KEY`: el bot detecta solo que
es un token de suscripción y usa Claude Code. Comparte el límite de uso de tu plan.

### 1c. Voz natural con Google Gemini (gratis)
En https://aistudio.google.com/apikey crea una clave y guárdala como secreto `GEMINI_API_KEY`.
Si falta o falla, el bot usa la voz de respaldo (Edge) y te avisa por Telegram.

### 2. Bot de Telegram
1. En Telegram, abre **@BotFather** y envía `/newbot`. Ponle nombre y usuario.
2. Copia el **token** que te da.
3. Abre tu bot nuevo y envíale `/start` (si no, no podrá escribirte).
4. Abre **@userinfobot**, envíale cualquier mensaje y copia tu **Id** (un número).

### 3. Token de tu página de Facebook
1. Entra a [developers.facebook.com](https://developers.facebook.com) → **Mis apps** →
   **Crear app**. Elige el caso de uso para administrar páginas. Como la app es solo para tu
   propia página, no hace falta pasar la revisión de Meta.
2. Abre el [Explorador de la API Graph](https://developers.facebook.com/tools/explorer/),
   elige tu app y toca **Generate Access Token** con estos permisos:
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `read_insights`.
3. Copia ese token, ábrelo en el
   [Depurador de tokens](https://developers.facebook.com/tools/debug/accesstoken/) y toca
   **Extend Access Token**. Copia el token largo.
4. Vuelve al Explorador, pega el token largo y consulta `me/accounts`. Busca tu página y copia:
   - su `id` → será **META_PAGE_ID**
   - su `access_token` → será **META_PAGE_TOKEN** (este no caduca)

### 3b. Subir el código a GitHub (solo con el iPhone)
1. En tu repo: **Add file → Create new file**. Como nombre escribe
   `.github/workflows/bot.yml`, pega el contenido de ese archivo y toca **Commit changes**.
2. Luego **Add file → Upload files**, elige `explicativos-bot.zip` y toca **Commit changes**.
3. En **Actions** verás la tarea **Bot de videos** instalándose. En un minuto el repo tendrá
   todas las carpetas del bot.

### 4. Secretos en GitHub
En tu repo: **Settings → Secrets and variables → Actions → New repository secret**. Crea:

| Nombre | Valor |
| --- | --- |
| `ANTHROPIC_API_KEY` | la clave de Claude |
| `GEMINI_API_KEY` | la clave de Google AI Studio (voz) |
| `TELEGRAM_BOT_TOKEN` | el token de @BotFather |
| `TELEGRAM_CHAT_ID` | tu Id de @userinfobot |
| `META_PAGE_ID` | el id de tu página |
| `META_PAGE_TOKEN` | el token de tu página |

Los secretos nunca se ven en el código, aunque el repositorio sea público.

### 5. Permisos de Actions
**Settings → Actions → General → Workflow permissions → Read and write permissions → Save.**

### 6. Comprobar las claves
**Actions → Bot de videos → Run workflow**, elige la tarea `diagnostico` y toca **Run workflow**. En un minuto te llega a Telegram qué
funciona y qué falta, sin producir ni publicar nada.

### 7. Primera prueba
**Actions → Bot de videos → Run workflow**, con la tarea `producir`. Tarda de 20 a 40 minutos. Al terminar te llegan
los videos a Telegram. Recomendado: haz las primeras pruebas con una página de Facebook de
prueba.

---

## Repositorios especializados

Cada paso usa una herramienta hecha para eso. Si alguna falla o no se instala, el bot hace ese paso como antes.

| Paso | Repositorio | Qué hace | Ajuste en `config.yaml` |
| --- | --- | --- | --- |
| Temas probados | [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Shorts de YouTube que rindieron varias veces más de lo normal en tu nicho; el director prefiere temas de esa familia | `canal.referencias` |
| Ilustración (íconos) | [Iconify](https://github.com/iconify/icon-sets) | Más de 29 000 íconos vectoriales (solo colecciones MIT/Apache) como piezas de la ilustración | `produccion.extras_lienzo` |
| Mapas | [world-atlas](https://github.com/topojson/world-atlas) + [d3-geo](https://github.com/d3/d3-geo) | Mapas reales, globos que giran y rutas animadas | `produccion.extras_lienzo` |
| Efectos de luz y cámara | [pixi-filters](https://github.com/pixijs/filters) | Rayos de luz, bloom, ondas de choque, desenfoque de movimiento, zoom... (el brillo usa la sombra del lienzo, que es instantánea) | `produccion.extras_lienzo` |
| Ritmo de edición | [yt-dlp](https://github.com/yt-dlp/yt-dlp) + [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | Mide cada semana cada cuánto cortan los Reels virales del nicho y ajusta las tomas a ese ritmo | `produccion.ritmo_viral` |
| Transiciones virales | motor propio + pixi-filters | Zoom de golpe, barrido tipo látigo con desenfoque, flash y sacudida en los sellos, alternados solos en cada corte | `edicion` en cada video |
| Trazos y flechas | [perfect-freehand](https://github.com/steveruizok/perfect-freehand) + [perfect-arrows](https://github.com/steveruizok/perfect-arrows) | Línea de pincel con grosor variable que se dibuja sola y flechas curvas | `produccion.extras_lienzo` |
| Temblor orgánico | [simplex-noise](https://github.com/jwagner/simplex-noise.js) | Sacudida de cámara, cosas que respiran y líneas vivas de dibujo animado | `produccion.extras_lienzo` |
| Efectos de sonido | [Freesound](https://freesound.org/docs/api/) | Whoosh y golpes grabados (CC0) en cada corte; se bajan una vez a `data/sfx-freesound` | `produccion.sonidos_reales` + secreto `FREESOUND_API_KEY` |
| Fórmulas ganadoras | [yt-dlp](https://github.com/yt-dlp/yt-dlp) (subtítulos) + Claude | Cada semana estudia los videos que más rindieron a otros creadores y usa solo las fórmulas repetidas en varios videos y creadores | `formulas` |
| Modo cine 3D | [three.js](https://github.com/mrdoob/three.js) + [postprocessing](https://github.com/pmndrs/postprocessing) + modelos CC0 de [Kenney](https://kenney.nl) | Escenas 3D reales con luz de cine, niebla, brillo y desenfoque de fondo; biblioteca de modelos en `lienzo/modelos` | `produccion.cine3d` en cada página |
| Puntuación de viralidad (`bot/viralidad.py`) | Nota 0–100 de cada video (tema, gancho, ritmo, duración, fórmula, calidad) que se calibra sola con las vistas reales |
| Nichos hermanos (`bot/hermanos.py`) | Cada página también saca temas de nichos parecidos que ya funcionan (configurados en `canal.nichos_hermanos`), convertidos a su formato; aprende cuál rinde más |
| Cola de versiones gemelas (`bot/gemelo.py`) | Si la traducción falla (Claude, voz de Gemini, render, Facebook), queda en cola y se hace en la próxima producción antes que un video nuevo; sale el mismo día que la original |
| Virales por Telegram (`bot/virales.py`) | Pegas el enlace de un viral de Facebook, Instagram, TikTok o YouTube; eliges la página con un botón y pasa a ser de los primeros temas ganadores (se transcribe para entender el tema) |
| Temas ganadores (`bot/ganadores.py`) | Cada video es la versión propia del mismo tema de uno de los videos que más funcionaron (ranking por vistas); cada tema se usa una vez |
| Enganche viral | Subtítulos grandes en el centro, primera toma con el momento más fuerte, escalada por pasos y reenganche cada 6 a 8 s en el guion, voz con más tensión |
| Voz (realce) | [resemble-enhance](https://github.com/resemble-ai/resemble-enhance) | Reconstruye los agudos que Gemini no entrega: de 24 a 44,1 kHz | `produccion.acabado_voz.realce` |
| Voz (acabado) | [pedalboard](https://github.com/spotify/pedalboard) | Cadena de locutor: graves, ecualización, compresión, sala leve y limitador | `produccion.acabado_voz` |
| Tendencias | [trendspyg](https://github.com/flack0x/trendspyg) | Lo que se busca hoy en Google, por país, para el investigador | `canal.tendencias.google` |
| Guion y gancho | [content-skills](https://github.com/vyralcontent/content-skills) | Reglas de ganchos y Reels virales | `produccion.habilidades_guion` |
| Verificación | método de [Loki](https://github.com/Libr-AI/OpenFactVerification) | Revisa el guion afirmación por afirmación, en 5 etapas | (siempre) |
| Tiempos | [stable-ts](https://github.com/jianfch/stable-ts) | Pega el guion exacto a la voz, palabra por palabra | `produccion.alineacion` |
| Estudio (Remotion) | [remotion-dev/skills](https://github.com/remotion-dev/skills) | Reglas oficiales de Remotion; solo con `motor: "3d"` | `produccion.skills_remotion` |
| Control | [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) + FFmpeg | Tramos sin cambio de imagen, pantallas negras e imagen congelada | `produccion.control_ritmo` |
| Volumen | [ffmpeg-normalize](https://github.com/slhck/ffmpeg-normalize) | -14 LUFS en dos pasadas | `produccion.volumen_dos_pasadas` |
| Aprendizaje | [MABWiser](https://github.com/fidelity/mabwiser) | Thompson Sampling para elegir gancho, estructura y subtema | `produccion.bandido` |
| Animación (lienzo) | [GSAP](https://github.com/greensock/GSAP) | Curvas de movimiento, líneas de tiempo y MorphSVG (`lienzo/extras.js`) | `produccion.extras_lienzo` |
| Física (lienzo) | [Rapier](https://github.com/dimforge/rapier.js) | Física 2D determinista: caídas, rebotes, choques (`simular`) | `produccion.extras_lienzo` |
| Efectos 3D (Remotion) | [postprocessing](https://github.com/pmndrs/postprocessing) + [threejs-skills](https://github.com/cloudai-x/threejs-skills) | Bloom y viñeta en el modo 3D | `produccion.skills_remotion` |

En el registro de Actions, cada uno escribe una línea al usarse (por ejemplo «trendspyg: 48 tendencias de
Google») o al fallar («… uso la alineación de siempre»).

## Animación 3D
Con `produccion.motor: "3d"` cada escena es un escenario 3D (React Three Fiber) iluminado por un
reflector, y la cámara viaja entre escenarios en un plano continuo. GitHub no tiene tarjeta
gráfica, así que se dibuja por software (`--gl=swangle`): tarda más. Al empezar, el bot prueba el
3D; si no funciona, hace ese video en 2D y te avisa.

## Uso diario

- Se produce un video cada día a las 7:17 a. m. (hora dominicana). Para cambiar la hora, edita
  el primer `cron` en `.github/workflows/bot.yml` (va en hora UTC, que son 4 horas más).
- Toca un botón en Telegram. El bot revisa tus respuestas cada 20 minutos.
- Para cambiar subtemas, voz, paletas, duración o el modo automático, edita `config.yaml`
  desde github.com (botón del lápiz).
- Para publicar sin aprobación: en `config.yaml` pon `aprobacion: activa: false`.

## Costos

- **GitHub Actions:** gratis e ilimitado si el repo es público. En un repo privado tienes 2.000
  minutos al mes, y este bot usa cerca de eso. Por eso se recomienda un repo público.
- **Claude:** pago por uso. El tope `max_llamadas` de `config.yaml` limita cuánto puede gastar
  cada video.
- **Voz, render, Telegram y Meta:** gratis.

## Si algo falla

- El bot te avisa por Telegram con el error.
- En **Actions** abre la ejecución fallida y descarga el artefacto **trabajo**: incluye el
  guion, los fotogramas revisados y el código de cada escena.
- Si una escena no compila tras 3 intentos, el bot usa una escena de respaldo para no perder el
  video.

## Simulación sin claves

`python pruebas/simulacion.py` recorre todo el proceso (producir, aprobar, publicar y leer
métricas) con Claude, la voz, Remotion, Telegram y Meta simulados. Sirve para comprobar que
un cambio en el código no rompe nada. Solo necesita Python, PyYAML, requests y ffmpeg.

## Estructura

```
config.yaml              ajustes del canal
bot/                     cerebro (Python)
  producir.py            orquesta todo el proceso
  director.py            elige tema y estilo
  guionista.py           guion y verificación de datos
  voz.py                 narración con marcas de tiempo
  estudio.py             Claude dibuja las escenas
  revisor.py             control de calidad visual
  aprobaciones.py        botones de Telegram
  publicador.py, meta.py subida a Facebook
  estadisticas.py        métricas de cada Reel
  diagnostico.py         prueba de claves
  prompts/escena.md      guía de estilo para dibujar
remotion/                animación (React + Remotion)
  src/Video.tsx          cámara continua, audio y efectos
  src/Subtitulos.tsx     subtítulos cortos
  src/lib.tsx            herramientas para las escenas
  src/escenas/Ejemplo.tsx  escena de referencia de calidad
data/                    memoria del canal (se actualiza sola)
pruebas/simulacion.py    prueba completa sin internet
```

## Varias páginas con el mismo bot

El bot maneja cuatro páginas con un solo Claude, un solo Gemini y un solo Telegram. Cada una tiene
su estética (paleta de colores y estilo de animación), su voz y su hora (1 video al día). El
escenario (cielo, exterior, interior, oscuro, estudio) cambia según el tema de cada video, pero
siempre pintado con los colores de la página (`estilo.escenarios` en su archivo):

| Página | Archivo | Paleta y animación | Voz | Hora (RD) | Secretos |
|---|---|---|---|---|---|
| Explicativos | `config.yaml` | neutra con un resalte rojo; dibujo con contorno negro | mujer | 19:00 | `META_PAGE_ID`, `META_PAGE_TOKEN` |
| Historias | `canales/historias.yaml` | tonos de noche y cine, foco cálido; dibujo con contorno | hombre grave | 21:00 | `..._HISTORIAS` |
| Psicología | `canales/psicologia.yaml` | pastel (lavanda, durazno, menta); plastilina sin contorno | mujer cálida | 13:00 | `..._PSICOLOGIA` |
| Casa | `canales/casa.yaml` | cálida de día (crema, madera); maqueta en corte con contorno café | hombre práctico | 09:00 | `..._CASA` |

Producción continua (`produccion.modo_cadena: "continuo"`): el bot hace videos sin parar cada vez
que hay uso de Claude disponible (también de madrugada), siempre para la página con menos videos en
cola, y los deja programados en Facebook para la siguiente hora libre de esa página. Descansa cuando
todas tienen `cola_maxima` (2) videos programados por delante. Una página sin sus dos secretos no
trabaja; las demás siguen igual. Cada aviso de Telegram dice de qué página es.
Para darle 2 videos al día a la página que despegue: agrega otra hora a `publicacion.horarios` en su
archivo. Para otra página: copia uno de `canales/` con otro nombre y crea sus dos secretos.


## Páginas en inglés

El bot hace videos en el idioma de cada página. Para una página en inglés copia
`canales/ingles.yaml.ejemplo` con un nombre terminado en `.yaml` (por ejemplo `canales/everyday.yaml`)
y crea sus dos secretos (`META_PAGE_ID_EVERYDAY` y `META_PAGE_TOKEN_EVERYDAY`). Con
`codigo_idioma: "en"`, la voz, la transcripción, la alineación de las palabras, el guion, los textos en
pantalla, las tendencias (EE. UU., Reino Unido, Canadá, Australia) y los canales de referencia de YouTube
pasan a inglés. Los avisos de Telegram siguen en español.

## Un video, dos idiomas (versión gemela)

Cada video de una página en español puede salir también en una página en inglés: el mismo tema y la
misma animación, con voz, subtítulos y textos en pantalla en inglés. La versión en inglés lleva otro
gancho, otra portada y colores un poco distintos (`gemelo.variar`), para que no sea idéntica.
El orden se alterna: un video sale primero en español y al día siguiente en inglés; el siguiente, al revés.

Para activarlo:
1. Crea la página en inglés como dice «Páginas en inglés», con `solo_gemelo: true` (ya viene así en la plantilla).
2. En el archivo de la página en español (por ejemplo `config.yaml` para C MAMUD) pon:
   `gemelo: activo: true` y `pagina: "everyday"` (el nombre del archivo de la página en inglés).

Cada versión gemela gasta 2 llamadas cortas de Claude (traducir el guion y los textos), no un video nuevo.

## Técnica 2.5D (3D + 2D en el mismo mundo)

Cada figura se hace con la técnica que mejor le queda y todo se ve como un solo dibujo:

- **3D** (`remotion/src/lib25d.tsx` y `lib3d.tsx`): lo que gira, se abre o se ve por dentro.
  Piezas listas: `Inodoro`, `Grifo`, `Tuberia`, `Engranaje`, `Bombillo`, `Enchufe`, `Cajon`.
- **2D** (`remotion/src/dibujos2d.ts`, dibujado con curvas): manos, personas sin cara, agua,
  chorro, gotas, burbujas, vapor, fuego, chispas, ondas, destellos, plantas, nubes de
  pensamiento y la cabeza en corte. Se ponen como recortes dentro del mundo 3D (`Recorte`,
  `Mano`, `Persona2D`, `Agua`, `Efecto`...).
- Mismo contorno, misma paleta de la página y una `Sombra` suave en el suelo para todo. En
  psicología (plastilina) el 2D también va sin contorno.

La escena de referencia que ve Claude es `remotion/src/escenas/Ejemplo25D.tsx`.


## El equipo del estudio y la guía de cada nicho

Cada parte del video la hace un profesional con su oficio (`bot/equipo.py`): investigador de
tendencias, director creativo, guionista (o guionista de historias reales), editor de ganchos,
verificador de datos, director de arte y animación, supervisor de animación, productor de calidad
y analista de audiencia.

- **Temas por potencial viral:** el director creativo propone 6 temas y los puntúa en curiosidad,
  emoción, ganas de compartir, utilidad, alcance, potencial visual y verificabilidad. El bot elige el
  de más puntos con los pesos de cada nicho (`canal.pesos_virales`). Los temas dudosos quedan fuera.
- **Guía del nicho** (`canal.guia` en cada archivo): temas que funcionan, gancho, retención, ritmo,
  qué evitar y el estilo visual según el tipo de tema. Más `guia_general` para todos los Reels.

## Agente de YouTube («What If…?»)

- `bot/gerente.py`: una vez por semana busca qué es viral, mira los resultados y decide la estrategia. Sus límites están en `gerente:` dentro de `canales/whatif.yaml`.
- `bot/youtube.py`: sube y programa los Shorts con la API oficial, y lee sus resultados.
- Claves (secretos de GitHub): `YT_CLIENT_ID`, `YT_CLIENT_SECRET` y `YT_REFRESH_TOKEN_WHATIF`. La última se consigue con Actions → Bot de videos → `conectar_youtube`.
- Las páginas de Facebook están con `en_pausa: true` en su archivo de `canales/`.
- El bot entero sigue apagado mientras `produccion.pausado` sea `true` en `config.yaml`.
- Prueba sin internet: `python pruebas/test_agente_youtube.py`
