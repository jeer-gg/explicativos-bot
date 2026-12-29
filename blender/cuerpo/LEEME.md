# Bot del cuerpo humano (Blender)

Videos de cerca de 1 minuto sobre cómo funciona el cuerpo por dentro, en 3D realista.

**Cómo hacer un video:** GitHub → Actions → *Cuerpo humano (Blender)* → *Run workflow*. Puedes escribir un
tema o dejarlo vacío. Llega a Telegram. No se publica en Facebook.

**Qué hace cada parte**

1. `bot/cuerpo.py preparar`: busca los virales del nicho y elige tema, guion, gancho y verificación (Claude), voz (Gemini) y plan de tomas (sin Claude).
2. `blender/cuerpo/render.py`: varias máquinas dibujan los cuadros a la vez. No gasta tokens.
3. `bot/cuerpo.py unir`: limpia y amplía la imagen, pone textos, sonido y voz, y lo manda a Telegram.

**Cambiar cosas:** temas, duración, voz y textos en `canales/cuerpo.yaml`.

**Temas virales:** canales, búsquedas y filtros en `referencias` de ese mismo archivo. Los enlaces que mandes al bot de
Telegram y asignes a "Cuerpo humano por dentro" van primero.

**La biblioteca:** `escenas.py` y `escenas2.py` (16 escenas), con sus cámaras en `catalogo.json`.
Para añadir una cámara, agrega una vista al final de la escena y ejecuta `python render.py --catalogo`.
Para mirarla: `python render.py carpeta --prueba corazon.frente`.

**Prueba sin gastar nada:** `python pruebas/test_cuerpo.py`.
