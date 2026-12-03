import unittest, tempfile, sys, os, json
from pathlib import Path
from unittest.mock import patch, Mock
from bot import gemini_claves as g

class VozProyecto(unittest.TestCase):
    def test_reparar_misma_clave_y_reutilizar(self):
        with patch.dict(sys.modules, {'edge_tts': Mock()}):
            from bot import voz_gemini as v
        cfg={'produccion':{'voz_marca':{'descripcion':'voz cálida','genero':'female'}}}
        with tempfile.TemporaryDirectory() as d, patch.object(v,'VOZ',Path(d)/'voz.json'), patch.dict(os.environ,{'GEMINI_API_KEY':'a b'}), patch.object(g,'_archivo_estado',return_value=None), patch.object(g,'_avisar'):
            v._guardar_voz({'id':'original','descripcion':'voz cálida','por_clave':{g._huella('a','voz'):'original'}})
            g._bloqueadas.clear(); g._fallos.clear()
            req={'model':'tts','generation_config':{'speech_config':[{'voice':'original'}]}}
            prep, repair=v._gestionar_voz(cfg,'original')
            calls=[]
            def send(url, cuerpo, timeout, clave):
                calls.append((url,clave,cuerpo))
                if url==v.URL_VOCES:
                    r=Mock(status_code=200); r.json.return_value={'id':'nueva'}; return r
                if clave=='a':
                    r=Mock(status_code=429,text='daily quota',headers={}); r.json.return_value={}; return r
                if cuerpo['generation_config']['speech_config'][0]['voice']=='original':
                    r=Mock(status_code=404,text='voice not found',headers={}); r.json.return_value={}; return r
                return Mock(status_code=200)
            with patch.object(g,'_enviar',side_effect=send):
                r=g.post('https://example/interactions',json=req,timeout=1,preparar=prep,reparar=repair)
                self.assertEqual(r.status_code,200)
                self.assertEqual([x[1] for x in calls],['a','b','b'])
                self.assertEqual(v._leer_voz()['por_clave'][g._huella('b','voz')],'nueva')
                self.assertEqual(v._leer_voz()['id'],'original')
                calls.clear()
                g.post('https://example/interactions',json=req,timeout=1,preparar=prep,reparar=repair)
                self.assertEqual(len(calls),1)
                self.assertEqual(calls[0][2]['generation_config']['speech_config'][0]['voice'],'nueva')
            g._bloqueadas.clear(); g._fallos.clear()
