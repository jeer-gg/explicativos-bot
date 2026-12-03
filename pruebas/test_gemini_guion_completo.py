import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from bot import gemini_claves as g

with patch.dict(sys.modules, {'edge_tts': Mock()}):
    from bot import voz_gemini as v


class GuionCompleto(unittest.TestCase):
    def setUp(self):
        g._bloqueadas.clear(); g._fallos.clear()
        self.addCleanup(g._bloqueadas.clear)
        self.addCleanup(g._fallos.clear)
        self.cfg = {'produccion': {'voz_marca': {'activa': True, 'genero': 'female', 'descripcion': 'voz cálida'}, 'ab_gancho': True}}
        self.guion = {'escenas': [{'voz':'primera'}, {'voz':'segunda'}], 'gancho_b': {'voz':'otro comienzo'}}

    def test_reinicio_entero_y_no_mezcla_si_falla_variante_b(self):
        with tempfile.TemporaryDirectory() as d, patch.object(v, 'VOZ', Path(d)/'voz.json'), patch.dict(os.environ, {'GEMINI_API_KEY':'a b'}), patch.object(g, '_archivo_estado', return_value=None):
            root=Path(d)
            v._guardar_voz({'id':'original','descripcion':'voz cálida','genero':'female','por_clave':{g._huella('a','voz'):'original'}})
            llamadas=[]
            def design(url, **kw):
                self.assertEqual(url, v.URL_VOCES)
                self.assertEqual(kw['solo'], 'b')
                r=Mock(status_code=200); r.json.return_value={'id':'propia-b'}; return r
            def narrar(textos, cfg, carpeta, publico, nombre, tonos):
                clave, voz, lote=v._SESION_VOZ.get()
                llamadas.append((clave, voz['voice'], nombre, tuple(textos), lote))
                if clave=='a' and nombre=='B':
                    raise v.NarracionClaveFallida('429')
                (publico/f'voz_{nombre}.wav').write_text(clave)
                return {'audio':f'voz_{nombre}.wav'}
            with patch.object(v,'post',side_effect=design) as api, patch.object(v,'narrar_variante',side_effect=narrar):
                result=v.narrar_guion_gemini(self.guion,self.cfg,root/'trabajo',root/'publico')
            self.assertEqual([(x[0],x[1],x[2]) for x in llamadas], [('a','original','A'),('a','original','B'),('b','propia-b','A'),('b','propia-b','B')])
            self.assertEqual(llamadas[2][3], ('primera','segunda'))
            self.assertNotEqual(llamadas[0][4], llamadas[2][4])
            self.assertEqual((root/'publico'/'voz_A.wav').read_text(),'b')
            self.assertEqual((root/'publico'/'voz_B.wav').read_text(),'b')
            self.assertEqual(api.call_count,1)
            self.assertEqual(v._leer_voz()['por_clave'][g._huella('b','voz')],'propia-b')
            self.assertIsNone(v._SESION_VOZ.get())
            self.assertFalse(list((root/'trabajo').glob('intento_voz_*')))

    def test_clave_sin_propietario_no_prueba_id_antiguo(self):
        with tempfile.TemporaryDirectory() as d, patch.object(v,'VOZ',Path(d)/'voz.json'):
            v._guardar_voz({'id':'sin-propietario','descripcion':'voz cálida','genero':'female'})
            r=Mock(status_code=200); r.json.return_value={'id':'nueva'}
            with patch.object(v,'post',return_value=r) as api:
                self.assertEqual(v._voz_para_clave(self.cfg,'b'),{'voice':'nueva'})
                self.assertEqual(v._voz_para_clave(self.cfg,'b'),{'voice':'nueva'})
                self.assertEqual(api.call_count,1)
                self.assertEqual(api.call_args.kwargs['solo'],'b')

    def test_sintesis_no_rota_ni_repara_dentro_del_guion(self):
        with tempfile.TemporaryDirectory() as d:
            token=v._SESION_VOZ.set(('b',{'voice':'propia-b'},'lote'))
            try:
                with patch.object(v,'post',side_effect=g.ClavesNoDisponibles('429')) as api, patch.object(v,'voz_de_marca') as marca:
                    with self.assertRaises(v.NarracionClaveFallida):
                        v.sintetizar('primera',self.cfg,Path(d)/'audio.wav')
                marca.assert_not_called()
                self.assertEqual(api.call_args.kwargs['solo'],'b')
                self.assertEqual(api.call_args.kwargs['json']['generation_config']['speech_config'][0]['voice'],'propia-b')
                self.assertNotIn('reparar',api.call_args.kwargs)
            finally:
                v._SESION_VOZ.reset(token)

    def test_fallo_total_no_publica_audio_parcial(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'GEMINI_API_KEY':'a b'}), patch.object(g,'_archivo_estado',return_value=None), patch.object(v,'_voz_para_clave',return_value={'voice':'propia'}):
            root=Path(d)
            def narrar(textos,cfg,carpeta,publico,nombre,tonos):
                if nombre=='B': raise v.NarracionClaveFallida('429')
                (publico/'voz_A.wav').write_text('parcial'); return {'audio':'voz_A.wav'}
            with patch.object(v,'narrar_variante',side_effect=narrar):
                with self.assertRaises(v.NarracionClaveFallida):
                    v.narrar_guion_gemini(self.guion,self.cfg,root/'trabajo',root/'publico')
            self.assertFalse(list((root/'publico').iterdir()))
            self.assertFalse((root/'trabajo'/'tiempos.json').exists())
