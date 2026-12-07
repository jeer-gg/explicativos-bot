"""Contador de uso de Claude: cuánto gasta cada paso del bot y cuántos videos salen por semana.

Cada llamada a Claude se anota (paso, modelo, tokens de entrada y de salida) en data/uso_claude.json.
Una vez por semana llega a Telegram el resumen: videos publicados por página, gasto por paso y cuántas
veces se llegó al límite. Sirve para saber, con datos, dónde recortar sin tocar la calidad.
"""
from __future__ import annotations

import inspect
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import DATOS_PRINCIPAL

ARCHIVO = DATOS_PRINCIPAL / "uso_claude.json"
DIAS_GUARDADOS = 35

# módulo.función → nombre del paso en el resumen
PASOS = {
    "guionista.escribir_guion": "guion", "guionista.pulir_gancho": "pulir y verificar",
    "guionista.verificar_guion": "pulir y verificar", "guionista.pulir_y_verificar": "pulir y verificar",
    "lienzo.escribir": "escenas", "lienzo.corregir": "corrección de escenas",
    "calidad_visual": "revisión de calidad", "director.jurado": "jurado de ganchos",
    "director.elegir_tema": "elegir tema", "director.banco_de_temas": "banco de temas",
    "director.recuento_del_dia": "tendencias del día", "virales": "análisis de virales",
    "manual_estilo": "manual de estilo", "formulas": "fórmulas ganadoras", "aprendizaje": "aprendizaje",
    "autocontrol": "reglas aprendidas", "revisor": "revisor", "estudio": "estudio", "gemelo": "gemelo",
    "blender_video": "blender", "prueba_escena": "prueba de escena", "condensado": "resumen de instrucciones",
}


def _leer() -> dict:
    try:
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"dias": {}}


def _guardar(datos: dict):
    hoy = datetime.now(timezone.utc).date()
    datos["dias"] = {d: v for d, v in datos.get("dias", {}).items()
                     if (hoy - datetime.fromisoformat(d).date()).days <= DIAS_GUARDADOS}
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVO.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


def _paso() -> str:
    """El paso del bot que pidió la llamada (la primera función fuera de claude.py y de este archivo)."""
    for marco in inspect.stack()[2:]:
        modulo = Path(marco.filename).stem
        if modulo in ("claude", "uso_claude"):
            continue
        clave = f"{modulo}.{marco.function}"
        return PASOS.get(clave) or PASOS.get(modulo) or clave
    return "otro"


def anotar(modelo: str, uso: dict, rondas=None):
    entrada = int(uso.get("input_tokens", 0) or 0) + int(uso.get("cache_creation_input_tokens", 0) or 0) \
        + int(uso.get("cache_read_input_tokens", 0) or 0)
    salida = int(uso.get("output_tokens", 0) or 0)
    datos = _leer()
    dia = datos.setdefault("dias", {}).setdefault(datetime.now(timezone.utc).date().isoformat(), {})
    paso = dia.setdefault(_paso(), {"llamadas": 0, "entrada": 0, "salida": 0, "rondas": 0, "modelos": {}})
    paso["llamadas"] += 1
    paso["entrada"] += entrada
    paso["salida"] += salida
    paso["rondas"] += int(rondas or 1)
    corto = "opus" if "opus" in modelo else "sonnet" if "sonnet" in modelo else modelo
    paso["modelos"][corto] = paso["modelos"].get(corto, 0) + 1
    _guardar(datos)


def anotar_limite():
    datos = _leer()
    dia = datos.setdefault("limites", {})
    hoy = datetime.now(timezone.utc).date().isoformat()
    dia[hoy] = dia.get(hoy, 0) + 1
    _guardar(datos)


def _videos_semana(desde) -> dict:
    from . import config
    salida = {}
    for c in config.canales():
        try:
            items = json.loads((config.ruta_datos(c) / "memoria.json").read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        n = sum(1 for v in items if str(v.get("fecha", "")) >= desde.isoformat())
        if n:
            salida[(config.cargar_config(c).get("canal") or {}).get("nombre", c)] = n
    return salida


def _k(n: int) -> str:
    return f"{n / 1000:.0f}k" if n >= 1000 else str(n)


def resumen(dias: int = 7) -> str:
    datos = _leer()
    desde = datetime.now(timezone.utc).date() - timedelta(days=dias - 1)
    total: dict = {}
    for d, pasos in datos.get("dias", {}).items():
        if datetime.fromisoformat(d).date() < desde:
            continue
        for nombre, p in pasos.items():
            t = total.setdefault(nombre, {"llamadas": 0, "entrada": 0, "salida": 0})
            for k in t:
                t[k] += p.get(k, 0)
    limites = sum(n for d, n in (datos.get("limites") or {}).items() if datetime.fromisoformat(d).date() >= desde)
    videos = _videos_semana(desde)
    suma_sal = sum(t["salida"] for t in total.values()) or 1
    lineas = [f"Uso de Claude, últimos {dias} días",
              "Videos publicados: " + (", ".join(f"{k} {v}" for k, v in videos.items()) or "ninguno")
              + f" (total {sum(videos.values())})",
              f"Veces que se llegó al límite: {limites}", "", "Gasto por paso (llamadas · entrada · salida):"]
    for nombre, t in sorted(total.items(), key=lambda kv: -(kv[1]["salida"] * 5 + kv[1]["entrada"])):
        lineas.append(f"- {nombre}: {t['llamadas']} · {_k(t['entrada'])} · {_k(t['salida'])} "
                      f"({100 * t['salida'] / suma_sal:.0f}% de la salida)")
    hechos = sum(videos.values())
    if hechos:
        e = sum(t["entrada"] for t in total.values()) // hechos
        s = sum(t["salida"] for t in total.values()) // hechos
        lineas.append(f"\nPor video publicado: {_k(e)} de entrada y {_k(s)} de salida")
    return "\n".join(lineas)


def reporte_semanal():
    """Manda el resumen a Telegram una vez cada 7 días."""
    datos = _leer()
    ahora = datetime.now(timezone.utc)
    ultimo = datos.get("ultimo_reporte")
    if ultimo and ahora - datetime.fromisoformat(ultimo) < timedelta(days=7):
        return
    if not datos.get("dias"):
        return
    primero = min(datos["dias"])
    if not ultimo and (ahora.date() - datetime.fromisoformat(primero).date()).days < 6:
        return  # la primera semana completa todavía no ha pasado
    from . import telegram
    telegram.mensaje(resumen(7))
    datos["ultimo_reporte"] = ahora.isoformat()
    _guardar(datos)


if __name__ == "__main__":
    print(resumen(7))
