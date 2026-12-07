import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from bot import gemini_claves as g

URL = 'https://generativelanguage.googleapis.com/v1beta/interactions'
MODELO = 'gemini-3.8-flash-tts'
LITE = 'gemini-3.8-flash-lite-tts'


def respuesta(code, text=''):
    r = Mock(status_code=code, text=text, headers={})
    r.json.return_value = {}
    return r


class RotacionDiaria(unittest.TestCase):
    def setUp(self):
        g._bloqueadas.clear(); g._fallos.clear()
        self.addCleanup(g._bloqueadas.clear)
        self.addCleanup(g._fallos.clear)
        for p in (patch.dict(os.environ, {'GEMINI_API_KEY':'a b c d'}), patch.object(g,'_avisar')):
            p.start(); self.addCleanup(p.stop)

    def test_diaria_persiste_y_siguiente_solicitud_omite_a(self):
        with tempfile.TemporaryDirectory() as d, patch.object(g,'_archivo_estado',return_value=Path(d)/'cuotas.json'), patch.object(g,'_enviar',side_effect=[respuesta(429,'daily quota'),respuesta(200),respuesta(200)]) as envio:
            with self.assertRaises(g.ClavesNoDisponibles):
                g.post(URL,json={'model':MODELO},timeout=1,solo='a')
            self.assertTrue(g.bloqueo_narracion('a',[URL+'#'+MODELO]))
            g._bloqueadas.clear(); g._fallos.clear() # proceso nuevo
            g.post(URL,json={'model':LITE},timeout=1)
            g.post(URL,json={'model':MODELO},timeout=1)
            self.assertEqual([x.args[3] for x in envio.call_args_list],['a','b','b'])
            self.assertNotIn('ninguna clave',g._avisar.call_args_list[0].args[1].lower())

    def test_vuelve_a_priorizar_al_vencer(self):
        with patch.object(g,'_archivo_estado',return_value=None), patch.object(g,'_enviar',return_value=respuesta(200)) as envio:
            g._bloqueadas[('a',g._AMBITO_VOZ)] = (g.time.monotonic()-1,'cuota diaria')
            g.post(URL,json={'model':MODELO},timeout=1)
            self.assertEqual(envio.call_args.args[3],'a')

    def test_migra_bloqueo_anterior(self):
        with tempfile.TemporaryDirectory() as d, patch.object(g,'_archivo_estado',return_value=Path(d)/'cuotas.json'):
            g._persistir('a',URL+'#'+MODELO,3600,'cuota diaria (HTTP 429)',1)
            self.assertTrue(g.bloqueo_narracion('a',[URL+'#'+MODELO, URL+'#'+LITE]))
            self.assertTrue(g.bloqueo('a',URL+'#'+LITE))
            self.assertFalse(g.bloqueo_narracion('b',[URL+'#'+MODELO]))

    def test_429_generico_no_es_diario(self):
        with patch.object(g,'_archivo_estado',return_value=None), patch.object(g,'_enviar',return_value=respuesta(429,'resource exhausted')), patch.object(g,'MAX_ESPERA',0):
            with self.assertRaises(g.ClavesNoDisponibles):
                g.post(URL,json={'model':MODELO},timeout=1,solo='a')
            self.assertFalse(g.bloqueo_narracion('a',[URL+'#'+MODELO]))
            self.assertIsNone(g.bloqueo('a',URL+'#'+LITE))

    def test_autenticacion_persiste_entre_modelos(self):
        with tempfile.TemporaryDirectory() as d, patch.object(g,'_archivo_estado',return_value=Path(d)/'cuotas.json'), patch.object(g,'_enviar',side_effect=[respuesta(401),respuesta(200)]) as envio:
            with self.assertRaises(g.ClavesNoDisponibles):
                g.post(URL,json={'model':MODELO},timeout=1,solo='a')
            g._bloqueadas.clear()
            g.post(URL,json={'model':LITE},timeout=1)
            self.assertEqual([x.args[3] for x in envio.call_args_list],['a','b'])

if __name__=='__main__': unittest.main()
