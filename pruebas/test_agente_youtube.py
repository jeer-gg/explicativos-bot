"""Prueba del agente de YouTube sin internet ni claves: python pruebas/test_agente_youtube.py"""
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ORIGEN = Path(__file__).resolve().parent.parent
REPO = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(ORIGEN, REPO, ignore=shutil.ignore_patterns(".git", "node_modules", "salida", "__pycache__"))
sys.path.insert(0, str(REPO))
for k in list(os.environ):
    if k.startswith(("META_", "YT_", "FB_")):
        del os.environ[k]
from bot import aprendizaje, config, estadisticas, gerente, hermanos, memoria, plataforma, producir, publicador, telegram, youtube  # noqa: E402

avisos = []
telegram.mensaje = lambda t, b=None: avisos.append(t)
time_falso = type("T", (), {"sleep": staticmethod(lambda s: None), "time": staticmethod(__import__("time").time)})
youtube.time = time_falso

# 1) Páginas de Facebook en pausa; YouTube solo trabaja con sus tres claves
assert not any(config.canal_listo(c) for c in config.canales())
hechos = []
real_cargar = producir.cargar_config
def sin_pausa(c=None):
    cfg = real_cargar(c); cfg["produccion"]["pausado"] = False; return cfg
producir.cargar_config = sin_pausa
producir.producir = lambda: hechos.append(1)
producir.ejecutar(esperar=lambda s: None)
assert not hechos, "sin páginas listas no se produce nada (ni en la principal)"
os.environ.update(YT_CLIENT_ID="cid", YT_CLIENT_SECRET="sec", YT_REFRESH_TOKEN_WHATIF="ref")
assert [c for c in config.canales() if config.canal_listo(c)] == ["whatif"]
assert config.cargar_config("principal" if False else "explicativos")["produccion"]["pausado"] is True, "el bot sigue apagado"
config.usar_canal("whatif")
assert plataforma.actual() is youtube


# 2) Subida: se corta a la mitad, sigue desde donde quedó y no se duplica
class R:
    def __init__(s, code, js=None, h=None):
        s.status_code, s.ok, s._j, s.headers = code, code < 400, js or {}, h or {}
    def json(s):
        return s._j
inicios, trozos = [], []
def post(url, **k):
    if url == youtube.TOKEN:
        return R(200, {"access_token": "acc", "expires_in": 3600})
    inicios.append(k["json"]); return R(200, h={"Location": "https://subida"})
def put(url, data=None, headers=None, timeout=0):
    if data is None:
        return R(308, h={"Range": "bytes=0-3"})
    trozos.append(data)
    if len(trozos) == 1:
        raise youtube.requests.ConnectionError()
    return R(200, {"id": "yt1", "status": {"privacyStatus": "private"}})
youtube.requests.post, youtube.requests.put = post, put
video = REPO / "v.mp4"; video.write_bytes(b"0123456789")
publicador.borrar_pendiente = lambda i: None
memoria.guardar_memoria([]) 
base = {"titulo": "What if <b> " + "x" * 200, "descripcion": "d", "hashtags": ["#a"], "tema": "t", "subtema": "s",
        "estructura": "e", "paleta": "p", "tipo_gancho": "g", "ganchos": {"A": "h"}, "duracion": 50}
memoria.guardar_estado({"pendientes": {"v1": base}})
cuando = datetime.now(timezone.utc) + timedelta(hours=5)
assert publicador.publicar("v1", "A", video, cuando) == "yt1"
assert len(inicios) == 1 and trozos == [b"0123456789", b"456789"]
s = inicios[0]
assert s["status"]["privacyStatus"] == "private" and s["status"]["publishAt"].endswith("Z")
assert len(s["snippet"]["title"]) <= 100 and "<" not in s["snippet"]["title"] and s["snippet"]["defaultLanguage"] == "en"
it = memoria.memoria()[-1]
assert it["plataforma"] == "youtube" and it["programado"] and it["video_fb"] == "yt1"

# 3) Métricas: llegan al aprendizaje y no se mezclan con las viejas de Facebook
def get(url, params=None, **k):
    if url == youtube.ANALITICA:
        return R(200, {"rows": [[25.0, 50.0, 3, 2]]}) if "filters" in params else R(200, {"rows": [[1234]]})
    if url.endswith("/channels"):
        return R(200, {"items": [{"snippet": {"title": "What If"}, "statistics": {"subscriberCount": "7", "viewCount": "9000"}}]})
    return R(200, {"items": [{"status": {"privacyStatus": privacidad}, "statistics": {"viewCount": "900", "likeCount": "5"}}]})
youtube.requests.get = get
hace = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
it["publicado_en"] = hace
memoria.guardar_memoria([{**it, "video_fb": "fb", "plataforma": "facebook", "metricas": {"fb_reels_total_plays": 5}}, it])
privacidad = "public"
estadisticas.actualizar()
d = aprendizaje.con_datos()
assert len(d) == 1 and aprendizaje.vistas(d[0]) == 900 and aprendizaje.retencion(d[0]) == 0.5
privacidad = "private"
assert youtube.metricas("yt1") == {} and any("privado" in a for a in avisos)

# 4) El gerente decide, pero nunca fuera de sus límites
pedidos = []
class C:
    def json(s, system, usuario, **k):
        pedidos.append((usuario, k))
        return {"horarios": ["03:00", "21:00", "12:00", "18:00"], "pesos_nichos": {"escalas": 99, "inventado": 3, "sobrevivirias": True},
                "enfoque": ["Arranca con cifra"] * 9, "evitar": "texto", "experimento": "x" * 900, "por_que": "datos",
                "pausado": False, "prohibidos": [], "produccion": {"pausado": False}}
antes = config.cargar_config()
assert gerente.revisar(C(), config.cargar_config()) and pedidos[0][1]["web"] is True
assert not gerente.revisar(C(), config.cargar_config()) and len(pedidos) == 1, "una sola vez por semana"
cfg = config.cargar_config()
assert cfg["publicacion"]["horarios"] == ["21:00", "12:00"], cfg["publicacion"]["horarios"]
assert cfg["canal"] == antes["canal"] and cfg["produccion"] == antes["produccion"]
assert gerente.pesos_nichos(cfg) == {"escalas": 3.0}
assert aprendizaje.texto_lecciones().count("Arranca con cifra") == 5
assert hermanos.del_turno(cfg) in hermanos.opciones(cfg)
assert any("Plan de la semana" in a and "7 de 500" in a for a in avisos)
# aunque alguien edite el archivo a mano, los límites se aplican al leerlo
f = REPO / "data/whatif/estrategia.json"; j = json.loads(f.read_text()); j["plan"]["horarios"] = ["04:00"]; f.write_text(json.dumps(j))
assert config.cargar_config()["publicacion"]["horarios"] == ["20:00"]
f.write_text("roto"); assert config.cargar_config()["publicacion"]["horarios"] == ["20:00"]
assert config.cargar_config("curiosidades")["publicacion"]["horarios"] == ["15:00", "22:30"]

# 5) La cola: con hueco produce YouTube; nunca una página en pausa
memoria.guardar_memoria([])
assert producir._esperar_trabajo(lambda s: None, 0, 340, 170, cfg)[0] == "whatif"
print("AGENTE DE YOUTUBE: TODO CORRECTO")
