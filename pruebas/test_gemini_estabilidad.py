import base64
import io
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch, Mock
from bot import gemini_claves as g

class Estabilidad(unittest.TestCase):
    def setUp(self):
        g._bloqueadas.clear(); g._fallos.clear(); g._ultimo = None
        self.addCleanup(g._bloqueadas.clear)
        self.addCleanup(g._fallos.clear)

    def test_recupera_bloqueo_entre_ejecuciones(self):
        with tempfile.TemporaryDirectory() as d, patch.object(g, '_archivo_estado', return_value=Path(d)/'cuotas.json'):
            g._persistir('clave-de-prueba', 'modelo', 3600, 'cuota diaria', 2)
            self.assertNotIn('clave-de-prueba', (Path(d)/'cuotas.json').read_text())
            g._restaurar(['clave-de-prueba'], 'modelo')
            self.assertGreater(g._bloqueadas[('clave-de-prueba','modelo')][0] - g.time.monotonic(), 3500)
            self.assertNotIn(('clave-de-prueba','otro'), g._bloqueadas)
            g._persistir('clave-de-prueba', 'modelo')
            self.assertEqual((Path(d)/'cuotas.json').read_text(), '{}')

    def test_modelos_interactions_independientes(self):
        url = 'https://generativelanguage.googleapis.com/v1beta/interactions'
        r = Mock(status_code=429, text='quota'); r.json.return_value={}; r.headers={'Retry-After':'3600'}
        ok = Mock(status_code=200)
        with patch.dict(os.environ, {'GEMINI_API_KEY':'a'}), patch.object(g,'_enviar',side_effect=[r,ok]), patch.object(g,'_avisar'), patch.object(g,'_archivo_estado',return_value=None):
            with self.assertRaises(g.ClavesNoDisponibles): g.post(url,json={'model':'flash'},timeout=1)
            self.assertIs(g.post(url,json={'model':'lite'},timeout=1),ok)

    def test_voz_proyecto(self):
        r = Mock(status_code=400,text='Voice not found'); r.json.return_value={}
        self.assertEqual(g._motivo(r),'voz no disponible en este proyecto')

    def test_audio_y_cache(self):
        # edge_tts no está instalado en el entorno de pruebas; no se utiliza para Gemini.
        with patch.dict(sys.modules, {'edge_tts': Mock()}):
            from bot import voz_gemini as v, config
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); f=io.BytesIO()
            with wave.open(f,'wb') as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b'\0\0'*100)
            r=Mock(status_code=200); r.json.return_value={'steps':[{'type':'model_output','content':[{'type':'audio','data':base64.b64encode(f.getvalue()).decode()}]}]}
            cfg={'produccion':{'modelos_voz_gemini':['gemini-3.8-flash-tts'],'voz_gemini':'Charon','voz_marca':{'genero':'male'}}}
            with patch.object(v,'VOZ',root/'voz.json'), patch.object(config,'DATOS',root), patch.object(v,'post',return_value=r) as post:
                dst=root/'audio.wav'; v.sintetizar('Hola',cfg,dst,partes=[('Hola','warm')]); self.assertEqual(dst.read_bytes(),f.getvalue())
                req=post.call_args.kwargs['json']; self.assertEqual(req['generation_config']['speech_config'],[{'voice':'Charon'}]); self.assertEqual(req['input'][0]['content'][0]['annotations'][0]['style'],'warm')
                dst.unlink(); v.sintetizar('Hola',cfg,dst,partes=[('Hola','warm')]); self.assertEqual(post.call_count,1)
