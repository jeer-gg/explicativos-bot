"""Prueba del motor «cuerpo» dentro del bot explicativo, sin gastar Claude, Gemini, GitHub ni Telegram:
python pruebas/test_cuerpo.py"""
import json, os, random, shutil, subprocess, sys, tempfile, wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
ORIGEN = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp()); REPO = tmp / "repo"
shutil.copytree(ORIGEN, REPO, ignore=shutil.ignore_patterns(".git", "salida", "node_modules", "__pycache__"))
sys.path.insert(0, str(REPO)); os.chdir(REPO)
os.environ.update(ANTHROPIC_API_KEY="x", GEMINI_API_KEY="x", TELEGRAM_BOT_TOKEN="x", TELEGRAM_CHAT_ID="1", MODO_PRUEBA="1", PAGINA_PRUEBA="cuerpo", GITHUB_REF_NAME="main")
import numpy as np, cv2
from bot import config, cuerpo, producir, reanudar, telegram, meta

FRASES = [("Esto pasa dentro de ti cuando te asustas de golpe.", "TE ASUSTAS", [("", "ojo.entrar"), ("cuando", "neurona.red")]),
          ("Primero, tu ojo ve algo raro y manda una señal al cerebro.", "MANDA UNA SEÑAL", [("", "ojo.iris"), ("señal", "neurona.rama"), ("cerebro", "cerebro.lado")]),
          ("Ahí las neuronas se pasan mensajes químicos en milésimas de segundo.", "mensajes químicos", [("", "sinapsis.completa"), ("inexistente", "sinapsis.espacio"), ("segundo", "no.existe")]),
          ("Tu corazón acelera y la sangre corre hacia los músculos.", "ACELERA", [("", "corazon.frente"), ("sangre", "sangre.viaje"), ("músculos", "musculo.haz")])]
GUION = {"titulo": "Cuando te asustas", "descripcion": "d", "pregunta_comentarios": "¿?", "hashtags": ["a", "b", "c"], "portada": "P",
         "escenas": [{"voz": v, "concepto": c, "visual": "", "tomas": [{"desde": d, "toma": t} for d, t in ts]} for v, c, ts in FRASES]}


def tiempos_de(guion, ritmo=.37):
    t, esc = 0., []
    for e in guion["escenas"]:
        ws = e["voz"].split(); esc.append({"inicio": round(t, 3), "duracion": len(ws) * ritmo + .3, "palabras": [{"w": w, "t": i * ritmo, "d": .3} for i, w in enumerate(ws)]})
        t += esc[-1]["duracion"]
    return {"audio": "voz_A.wav", "escenas": esc, "total": round(t, 2)}



# ---- plan de tomas
# Guiones al azar: el plan siempre llena el video exacto, sin tomas largas ni relámpago
cat = cuerpo.catalogo(); cfg = config.cargar_config("cuerpo"); sys.path.insert(0, str(REPO / "blender" / "cuerpo"))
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
class Elige:
    def json(self, system, usuario, **k):
        assert SI[1] in usuario and NO[1] not in usuario
        return {"candidatos": [{"tema": "qué pasa si no duermes", "gancho": "g", "inspirado_en": SI[1], "nicho_origen": "momento-exacto",
                                "puntos": {x: 4 for x in "curiosidad emocion compartir utilidad universal visual verificable probado".split()}}]}
e = director.sortear_estilo(cfg); e["tendencia"] = False
t = director.elegir_tema(Elige(), cfg, e); assert t["inspirado_en"] == SI[1], t
assert SI[1] not in [v["titulo"] for v in ganadores.opciones(cfg)]
from bot import virales
assert "cuerpo" in dict(virales._paginas())
print("Plan, filtro y ranking: OK")

# ---- producir.py de verdad, con todo lo de afuera simulado
LLAMADAS, MENSAJES, VIDEOS, GH, REELS = [], [], [], [], []
class Claude:
    llamadas = 0
    def json(self, system, usuario, **k):
        if "inspirado_en" in usuario and '"puntos"' in usuario: LLAMADAS.append("tema"); return Elige().json(system, usuario) if SI[1] in usuario else {"candidatos": [{"tema": "otro tema", "gancho": "g", "puntos": {}}]}
        if '"elegido"' in usuario: LLAMADAS.append("gancho"); return {"candidatos": [{"voz": FRASES[0][0]}], "elegido": 0}
        if "BIBLIOTECA DE TOMAS 3D" in usuario: LLAMADAS.append("guion"); return json.loads(json.dumps(GUION))
        if "verificacion" in usuario: LLAMADAS.append("verificar"); return json.loads(json.dumps(GUION))
        LLAMADAS.append("otra"); return {}
    def texto(self, *a, **k): LLAMADAS.append("texto"); return ""
def narrar(guion, cfg, carpeta, publico):
    r = tiempos_de(guion); publico.mkdir(parents=True, exist_ok=True); n = int(r["total"] * 48000); t = np.arange(n) / 48000
    x = (np.sin(2 * np.pi * 180 * t) * (.3 + .1 * np.sin(t * 20)) * 32767).astype(np.int16)
    with wave.open(str(publico / "voz_A.wav"), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(x.tobytes())
    return {"A": r}
FALLA = {"primera": True, "siempre": False}
def gh(*a, intentos=4):
    GH.append(a)
    if a[:2] == ("workflow", "run"):
        f = dict(x.split("=", 1) for x in a if "=" in x); gh.f = f; gh.estado = "failure" if FALLA["primera"] else "success"
    if a[:2] == ("run", "rerun"): gh.estado = "success"
    if a[:2] == ("run", "list"): return json.dumps([{"databaseId": 7, "displayTitle": gh.f["nombre"], "status": "completed", "conclusion": gh.estado}] if getattr(gh, "f", None) else [])
    if a[:2] == ("run", "download"):
        if FALLA["siempre"]: raise RuntimeError("GitHub caído")
        plan = json.loads(gh.f["plan"]); d = Path(a[a.index("-D") + 1])
        for p in json.loads(gh.f["partes"]):
            (d / f"cuadros-{p}").mkdir(parents=True)
            for esc, k, i in tramos(plan, p, int(gh.f["n"])):
                im = np.zeros((960, 540, 3), np.uint8); im[:] = (40 + k * 37 % 200, 60 + k * 71 % 180, 90 + k * 53 % 160); cv2.circle(im, (100 + i * 8, 400), 80, (255, 255, 255), -1)
                cv2.imwrite(str(d / f"cuadros-{p}" / f"t{k:03d}_{i:03d}.png"), im)
    return ""
cuerpo._gh = gh; cuerpo.time.sleep = lambda s: None; cuerpo.dibujar.__defaults__ = (None, lambda s: None)
producir.Claude = Claude; producir.narrar_guion = narrar
telegram.aviso_seguro = lambda t: MENSAJES.append(t); telegram.mensaje = lambda t, b=None: MENSAJES.append(t)
telegram.video = lambda r, t, *a, **k: (VIDEOS.append((shutil.copy(r, tmp / f"v{len(VIDEOS)}.mp4"), t)), True)[1]
GUION["escenas"] = GUION["escenas"][:2]
shutil.rmtree(config.ruta_datos("cuerpo"), ignore_errors=True); referencias._INTENTADO.clear()

print("== Prueba (no publica)")
producir.ejecutar()
print("Claude:", LLAMADAS); print("\n".join(m[:160] for m in MENSAJES))
assert [x for x in LLAMADAS if x in ("tema", "guion", "gancho", "verificar")] == ["tema", "guion", "gancho", "verificar"]
assert len(VIDEOS) == 1 and "VIDEO DE PRUEBA" in VIDEOS[0][1] and not REELS
assert any(a[:2] == ("run", "rerun") for a in GH), "debe repetir las máquinas que fallan"
info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,duration", "-of", "csv", str(VIDEOS[0][0])], capture_output=True, text=True).stdout
print(info); assert "1080,1920" in info and "aac" in info and not reanudar.EN_CURSO.exists()

print("== GitHub falla: el siguiente intento no vuelve a gastar Claude")
LLAMADAS.clear(); FALLA["siempre"] = True
try: producir.ejecutar(); raise SystemExit("debía fallar")
except RuntimeError as e: print("  falló como se esperaba:", e)
assert reanudar.EN_CURSO.exists(); antes = list(LLAMADAS); FALLA.update(siempre=False, primera=False)
producir.ejecutar(); assert not [x for x in LLAMADAS[len(antes):] if x in ("tema", "guion", "gancho", "verificar")], LLAMADAS
assert len(VIDEOS) == 2 and not reanudar.EN_CURSO.exists()

print("== Turnos: la página sin crear no estorba, y puede trabajar con las demás en pausa")
producir.MODO_PRUEBA = False
otras = [c for c in config.canales() if c != "cuerpo"]
os.environ["FB_PAGINAS"] = json.dumps([{"id": config._IDS_FACEBOOK[c], "token": f"tok{c}"} for c in otras])
assert not config.canal_listo("cuerpo") and config.sin_pagina("cuerpo") and all(config.pausada(c) for c in config.canales())
n = len(LLAMADAS); producir.ejecutar(); assert len(LLAMADAS) == n, "en pausa no gasta"
config._IDS_FACEBOOK["cuerpo"] = "999"; config._leer_paginas.cache_clear()
os.environ["FB_PAGINAS"] = json.dumps([{"id": config._IDS_FACEBOOK[c], "token": f"tok{c}"} for c in config.canales()])
p = REPO / "canales" / "cuerpo.yaml"; p.write_text(p.read_text().replace("pausado: true", "pausado: false").replace("sin_pagina: true", "sin_pagina: false"))
def reel(ruta, descripcion, titulo="", programar=None, **k): REELS.append((titulo, programar, config.CANAL)); meta.ULTIMA["programado"] = bool(programar); return f"fb{len(REELS)}"
meta.publicar_reel = reel; producir._relanzar_produccion = lambda: True; producir._guardar_avance_en_repo = lambda *a: True; producir._atender_botones = lambda: None
os.environ["MINUTOS_TAREA"] = "175"; from bot import publicador; publicador.borrar_pendiente = lambda i: None
MENSAJES.clear(); producir.ejecutar(esperar=lambda s: None)
print("Reels:", REELS); print("\n".join(m[:300] for m in MENSAJES[-2:]))
assert REELS and all(r[2] == "cuerpo" and r[1] for r in REELS)
m = json.loads((config.ruta_datos("cuerpo") / "memoria.json").read_text()); assert m[-1]["programado"] and m[-1]["viralidad"]
print("TODO OK")
