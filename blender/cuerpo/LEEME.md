# Motor «cuerpo»: biblioteca 3D del cuerpo humano (Blender)

La página del cuerpo humano es una página más del bot explicativo: mismos temas virales, lecciones, series, voz,
control de calidad, puntaje viral, horarios y publicación. Solo cambia cómo se hacen las imágenes.

**Video de prueba (a Telegram, sin publicar):** Actions → *Bot de videos* → *Run workflow* → tarea `prueba`, página `cuerpo`.

**Cómo se dibuja:** Claude elige tomas del catálogo al escribir el guion (`bot/cuerpo.py`). El bot lanza solo el
workflow *Render del cuerpo humano*, que las dibuja en varias máquinas sin gastar tokens, y luego monta el video
(`bot/cuerpo_montaje.py`). Si el render falla, el próximo turno sigue sin repetir lo de Claude.

**Ajustes:** `canales/cuerpo.yaml` (temas, canales virales, voz, horarios, máquinas, calidad y pausa de esta página).

**La biblioteca:** `escenas.py` y `escenas2.py` (16 escenas), con sus cámaras en `catalogo.json`.
Para añadir una cámara, agrega una vista al final de la escena y ejecuta `python render.py --catalogo`.
Para mirarla: `python render.py carpeta --prueba corazon.frente`.

**Prueba sin gastar nada:** `python pruebas/test_cuerpo.py`.
