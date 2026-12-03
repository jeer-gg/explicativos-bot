import unittest
from unittest.mock import patch
from bot import gemini_claves as g

class Respuesta:
    def __init__(self, code=200, body='', details=None, headers=None):
        self.status_code=code; self.text=body; self.headers=headers or {}; self.details=details or []
    def json(self): return {'error': {'details': self.details}}

class Gemini(unittest.TestCase):
    def setUp(self):
        self.t=1000.; self.calls=[]
        g._ultimo=None; g._ultima_clave=None; g._ultimo_fin=None; g._bloqueadas.clear(); g._fallos.clear()
        self.ps=[patch.object(g.time,'monotonic',lambda:self.t),patch.object(g.time,'sleep',self.sleep),patch.object(g,'_avisar'),patch.object(g.random,'uniform',return_value=3),patch.object(g.random,'randint',side_effect=[180,270]),patch.dict(g.os.environ,{'GEMINI_API_KEY':'a\n\nb, c; a'})]
        for p in self.ps: p.start(); self.addCleanup(p.stop)
    def sleep(self,n): self.t+=n
    def run_with(self, responses, url='https://example.test/model:generateContent'):
        def send(url,**kw):
            self.calls.append((self.t,kw['headers']['x-goog-api-key'])); return responses.pop(0)
        with patch.object(g.requests,'post',side_effect=send): return g.post(url,json={},timeout=1)
    def test_parse(self): self.assertEqual(g.claves(),['a','b','c'])
    def test_rotate_interval(self):
        self.run_with([Respuesta(429),Respuesta(429),Respuesta()]); self.assertEqual(self.calls,[(1000,'a'),(1180,'b'),(1450,'c')])
    def test_global_across_models(self):
        self.run_with([Respuesta()]); self.run_with([Respuesta()], 'https://example.test/other'); self.assertEqual(self.calls[1][0]-self.calls[0][0],60)
    def test_retry_delay(self):
        self.assertGreaterEqual(g._espera(Respuesta(429,details=[{'retryDelay':'120s'}]),'cuota',1),122)
    def test_backoff(self):
        self.assertGreater(g._espera(Respuesta(429),'cuota',3),g._espera(Respuesta(429),'cuota',1))
    def test_daily(self): self.assertGreater(g._espera(Respuesta(429),'cuota diaria',1),0)
    def test_bad_request_no_rotation(self):
        self.assertEqual(self.run_with([Respuesta(400)]).status_code,400); self.assertEqual(len(self.calls),1)
    def test_short_retry(self):
        with patch.dict(g.os.environ,{'GEMINI_API_KEY':'a'}): self.run_with([Respuesta(429),Respuesta()]); self.assertGreaterEqual(self.calls[1][0]-self.calls[0][0],63)
    def test_long_delay_no_retry(self):
        with patch.dict(g.os.environ,{'GEMINI_API_KEY':'a'}):
            with self.assertRaises(g.ClavesNoDisponibles): self.run_with([Respuesta(429,headers={'Retry-After':'3600'})]);
        self.assertEqual(len(self.calls),1)
    def test_diagnostico_no_repite_contador(self):
        from unittest.mock import Mock
        from bot import telegram
        g._avisados.clear(); g._ultimo_aviso.clear()
        # Desactivar el mock de _avisar instalado en setUp para probar la función real.
        self.ps[2].stop()
        with patch.object(telegram, 'mensaje') as mensaje:
            g._avisar('modelo', 'Clave 1: cuota (espera 120 s).')
            self.t += 120
            g._avisar('modelo', 'Clave 1: cuota; espera 45 s.')
            self.assertEqual(mensaje.call_count, 1)
            g._avisar('modelo', 'Clave 2: conexión exitosa.')
            self.assertEqual(mensaje.call_count, 2)
            self.t += 1800
            g._avisar('modelo', 'Clave 1: cuota (espera 30 s).')
            self.assertEqual(mensaje.call_count, 3)
        g._avisados.clear(); g._ultimo_aviso.clear()
if __name__=='__main__': unittest.main()
