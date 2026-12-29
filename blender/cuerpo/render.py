"""Dibuja cuadros del plan. Uso:
  python render.py plan.json salida/ --parte 0 --partes 15      (en GitHub: el tramo de esta máquina)
  python render.py --prueba corazon.frente,ojo.iris salida/     (una imagen de cada vista, para mirar)
  python render.py --catalogo                                   (reescribe catalogo.json)"""
import argparse, json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
FPS = 24


def tramos(plan, parte, partes):
    """Reparte los cuadros entre máquinas, juntando los de la misma escena para construirla menos veces."""
    cuadros = [(t["escena"], k, i) for k, t in enumerate(plan["tomas"]) for i in range(t["cuadros"])]
    cuadros.sort(key=lambda c: c[0])
    n = len(cuadros)
    return cuadros[n * parte // partes: n * (parte + 1) // partes]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan", nargs="?"); ap.add_argument("salida", nargs="?")
    ap.add_argument("--parte", type=int, default=0); ap.add_argument("--partes", type=int, default=1)
    ap.add_argument("--ancho", type=int, default=540); ap.add_argument("--muestras", type=int, default=6)
    ap.add_argument("--prueba"); ap.add_argument("--momento", type=float, default=.5); ap.add_argument("--rapido", action="store_true")
    ap.add_argument("--catalogo", action="store_true")
    a = ap.parse_args()
    import bpy
    import escenas, escenas2
    from lib import cam, look, V
    todas = {**escenas.TODAS, **escenas2.TODAS}
    for m in (escenas, escenas2):
        m.R = dict(w=a.ancho, h=a.ancho * 16 // 9, spp=a.muestras); m.Q = int(a.rapido)
    if a.catalogo:
        cat = {}
        for n, f in todas.items():
            _, vistas = f()
            for k, v in vistas.items():
                cat[f"{n}.{k}"] = v[0]
        (Path(__file__).parent / "catalogo.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(cat), "tomas"); return
    if a.prueba:
        a.salida = a.plan
        tomas = [dict(escena=x.split(".")[0], vista=x.split(".")[1], cuadros=36) for x in a.prueba.split(",")]
        trabajo = [(t["escena"], k, int(35 * a.momento)) for k, t in enumerate(tomas)]
        trabajo.sort()
    else:
        plan = json.loads(Path(a.plan).read_text(encoding="utf-8")); tomas = plan["tomas"]
        trabajo = tramos(plan, a.parte, a.partes)
    salida = Path(a.salida); salida.mkdir(parents=True, exist_ok=True)
    actual, mover, vistas, K = None, None, None, None
    for escena, k, i in trabajo:
        t = tomas[k]
        destino = salida / (f"{escena}.{t['vista']}.png" if a.prueba else f"t{k:03d}_{i:03d}.png")
        if destino.exists():
            continue
        if escena != actual:
            t0 = time.time(); mover, vistas = todas[escena](); K = cam(50, 2); actual = escena
            print(f"[{escena}] construida en {time.time() - t0:.0f} s", flush=True)
        _, p0, m0, p1, m1, f0, f1, lente, f = vistas[t["vista"]]
        u = i / max(1, t["cuadros"] - 1)
        if t.get("inversa"):  # la misma toma con la cámara al revés: se ve distinta
            w = 1 - u
        else:
            w = u

        mover(t.get("desfase", 0) + i / FPS, u)
        K.data.lens = lente; K.data.dof.aperture_fstop = f
        look(K, V(*p0) * (1 - w) + V(*p1) * w, V(*m0) * (1 - w) + V(*m1) * w, focus=f0 * (1 - w) + f1 * w)
        s = bpy.context.scene; tmp = str(salida / f"_tmp{a.parte}.png"); s.render.filepath = tmp
        t0 = time.time(); bpy.ops.render.render(write_still=True); os.replace(tmp, destino)
        print(f"{destino.name} {time.time() - t0:.1f} s", flush=True)


if __name__ == "__main__":
    main()
