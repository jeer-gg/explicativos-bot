"""Prueba del bot del cuerpo sin gastar Claude, Gemini ni Telegram: python pruebas/test_cuerpo.py"""
import json, os, random, sys, tempfile, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["TEMA_CUERPO"] = "qué pasa dentro de ti cuando te asustas"
os.environ["ANTHROPIC_API_KEY"] = "x"
from bot import config, claude, cuerpo, telegram, voz

tmp = Path(tempfile.mkdtemp())
config.DATOS_PRINCIPAL = tmp / "data"; config.SALIDA = tmp / "salida"; config.PUBLICO = tmp / "publico"; cuerpo.TRABAJO = tmp / "salida" / "cuerpo"
FRASES = [("Esto pasa dentro de ti cuando te asustas de golpe.", "TE ASUSTAS", [("", "ojo.entrar"), ("cuando", "neurona.red")]),
          ("Primero, tu ojo ve algo raro y manda una señal al cerebro.", "MANDA UNA SEÑAL", [("", "ojo.iris"), ("señal", "neurona.rama"), ("cerebro", "cerebro.lado")]),
          ("Ahí las neuronas se pasan mensajes químicos en milésimas de segundo.", "mensajes químicos", [("", "sinapsis.completa"), ("inexistente", "sinapsis.espacio"), ("segundo", "no.existe")]),
          ("Tu corazón acelera y la sangre corre hacia los músculos.", "ACELERA", [("", "corazon.frente"), ("sangre", "sangre.viaje"), ("músculos", "musculo.haz")])]
GUION = {"titulo": "Cuando te asustas", "descripcion": "d", "pregunta_comentarios": "¿?", "hashtags": ["a", "b", "c"], "portada": "P",
         "escenas": [{"voz": v, "concepto": c, "visual": "", "tomas": [{"desde": d, "toma": t} for d, t in ts]} for v, c, ts in FRASES]}


class Falso:
    llamadas = 3
    def json(self, system, usuario, **k):
        if '"candidatos"' in usuario: return {"candidatos": [{"voz": FRASES[0][0]}], "elegido": 0}
        return json.loads(json.dumps(GUION))


def tiempos_de(guion, ritmo=.37):
    t, esc = 0., []
    for e in guion["escenas"]:
        ws = e["voz"].split(); esc.append({"inicio": round(t, 3), "duracion": len(ws) * ritmo + .3, "palabras": [{"w": w, "t": i * ritmo, "d": .3} for i, w in enumerate(ws)]})
        t += esc[-1]["duracion"]
    return {"audio": "voz_A.wav", "escenas": esc, "total": round(t, 2)}


def narrar(guion, cfg, carpeta, publico):
    r = tiempos_de(guion)
    with wave.open(str(publico / "voz_A.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\0\0" * int(r["total"] * 48000))
    return {"A": r}


claude.Claude = Falso; voz.narrar_guion = narrar; telegram.aviso_seguro = lambda t: print("TELEGRAM:", t)
cuerpo.preparar()
plan = json.loads((cuerpo.TRABAJO / "plan.json").read_text())
cat = cuerpo.catalogo()
for t in plan["tomas"]:
    assert f"{t['escena']}.{t['vista']}" in cat
assert all(a["_id"] != b["_id"] for a, b in zip(plan["tomas"], plan["tomas"][1:]))
assert any(t["_id"] == "corazon.frente" for t in plan["tomas"]), "se perdió la toma que abre la escena"
print([(t["_id"], round(t["cuadros"] / 24, 2)) for t in plan["tomas"]]); print(plan["textos"])

# Guiones al azar: el plan siempre llena el video exacto, sin tomas largas ni relámpago
cfg = config.cargar_config("cuerpo"); sys.path.insert(0, str(config.RAIZ / "blender" / "cuerpo"))
from render import tramos
for s in range(300):
    r = random.Random(s); g = {"escenas": []}
    for _ in range(r.randint(1, 13)):
        ws = [r.choice("ojo sangre la un corazón luz de que hueso".split()) for _ in range(r.randint(2, 22))]
        g["escenas"].append({"voz": " ".join(ws), "concepto": " ".join(ws[:2]), "tomas": [{"desde": r.choice(ws + [""]), "toma": r.choice(list(cat) + ["x.y", ""])} for _ in range(r.randint(0, 6))]})
    ti = tiempos_de(g, r.uniform(.25, .5)); p = cuerpo.planear(g, ti, cfg, cat)
    ds = [t["cuadros"] / 24 for t in p["tomas"]]
    assert max(ds) <= 2.13 and min(ds) >= .5, (s, min(ds), max(ds))
    n = r.randint(1, 15); juntos = [c for k in range(n) for c in tramos(p, k, n)]
    assert len(juntos) == len(set(juntos)) == p["cuadros"]
    tx = cuerpo.textos(g, ti, cfg); assert all(a["t1"] <= b["t0"] + 1e-6 for a, b in zip(tx, tx[1:]))
# Filtro de virales: solo temas del cuerpo, nada de salud; las demás páginas no cambian
from bot import referencias
SI = ["Tus Órganos Cuando Caminas 10,000 Pasos al Día", "What would happen if you didn’t sleep?", "¿Por qué te da hipo?", "Why do we get goosebumps?"]
NO = ["This shark can't stop swimming", "Los 5 síntomas del cáncer", "What happens when you die?", "Heart disease explained", "World's biggest earthquake", "How ships float"]
assert all(referencias.del_nicho(x, cfg) for x in SI), [x for x in SI if not referencias.del_nicho(x, cfg)]
assert not any(referencias.del_nicho(x, cfg) for x in NO), [x for x in NO if referencias.del_nicho(x, cfg)]
assert referencias.del_nicho(NO[0], config.cargar_config("explicativos"))

# Recorrido con virales: YouTube simulado -> filtro -> ranking -> Claude elige -> no se repite
from bot import ganadores, director, hermanos
config.usar_canal("cuerpo"); referencias._INTENTADO.clear()
def yt(url, n):
    if url.startswith("http"): return [{"titulo": f"video {i}", "vistas": 1000, "canal": "C", "canal_id": "", "canal_url": "", "url": f"{url}/{i}"} for i in range(20)] + [
        {"titulo": SI[0], "vistas": 90000, "canal": "C", "canal_id": "", "canal_url": "", "url": "u1"}, {"titulo": NO[0], "vistas": 900000, "canal": "C", "canal_id": "", "canal_url": "", "url": "u2"}]
    return [{"titulo": SI[1], "vistas": 15000000, "canal": "T", "canal_id": "", "canal_url": "", "url": "u3"}, {"titulo": NO[1], "vistas": 20000000, "canal": "T", "canal_id": "", "canal_url": "", "url": "u4"}]
referencias._extraer = yt; sys.modules.setdefault("yt_dlp", type(sys)("yt_dlp"))
lista = ganadores.opciones(cfg); print("Ranking:", [(v["titulo"], v["vistas"]) for v in lista])
assert {v["titulo"] for v in lista} == {SI[0], SI[1]}
class Elige(Falso):
    def json(self, system, usuario, **k):
        assert SI[1] in usuario and NO[1] not in usuario
        return {"candidatos": [{"tema": "qué pasa si no duermes", "gancho": "g", "inspirado_en": SI[1], "nicho_origen": "momento-exacto",
                                "puntos": {x: 4 for x in "curiosidad emocion compartir utilidad universal visual verificable probado".split()}}]}
e = director.sortear_estilo(cfg); e["tendencia"] = False
t = director.elegir_tema(Elige(), cfg, e); assert t["inspirado_en"] == SI[1], t
assert SI[1] not in [v["titulo"] for v in ganadores.opciones(cfg)]
from bot import virales
assert "cuerpo" in dict(virales._paginas())
print("OK"); print(tmp)
