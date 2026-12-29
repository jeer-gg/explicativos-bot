"""Nichos hermanos: familias de temas parecidas a la de la página que ya están funcionando.

La página mantiene su identidad (su formato y su estilo), pero los temas pueden venir de varios
nichos que van de la mano. Por ejemplo, «¿Qué Pasaría Si?» también toma temas de «¿qué le pasa a tu
cuerpo si…?», «¿podrías sobrevivir…?» o historia alternativa, siempre convertidos a «¿qué pasaría
si…?» en segunda persona.

- Las búsquedas de cada nicho hermano se suman a la investigación de referencias (videos que ya
  funcionaron), cada video marcado con su nicho.
- En cada video se sortea de qué nicho sale el tema; el aprendizaje mide cuál rinde más en la
  página (campo "nicho_origen") y ese sale cada vez más, sin dejar de probar los otros.

Se configura en canal.nichos_hermanos de cada página:
  - id: "cuerpo-extremo"
    nombre: "¿Qué le pasa a tu cuerpo si…?"
    busquedas: ["what happens to your body if shorts", ...]
    adaptar: "cómo se convierte un tema de ese nicho al formato de la página"
"""
from __future__ import annotations

import random

PRINCIPAL = "principal"


def lista(cfg: dict) -> list[dict]:
    canal = cfg.get("canal") or {}
    salida = []
    for h in canal.get("nichos_hermanos") or []:
        if isinstance(h, dict) and h.get("id") and h.get("activo", True):
            salida.append(h)
    return salida


def nombre_principal(cfg: dict) -> str:
    canal = cfg.get("canal") or {}
    return canal.get("nicho_id") or PRINCIPAL


def opciones(cfg: dict) -> list[str]:
    return [nombre_principal(cfg)] + [h["id"] for h in lista(cfg)]


def del_turno(cfg: dict) -> str:
    """El nicho del que sale el tema de este video. El de la página pesa un poco más; el
    aprendizaje sube los que rinden y no repite el mismo nicho hermano dos veces seguidas."""
    ops = opciones(cfg)
    if len(ops) == 1:
        return ops[0]
    try:
        from .memoria import memoria
        ultimo = (memoria()[-1:] or [{}])[0].get("nicho_origen", "")
    except Exception:  # noqa: BLE001
        ultimo = ""
    principal = nombre_principal(cfg)
    candidatos = [o for o in ops if o == principal or o != ultimo] or ops
    try:
        from . import aprendizaje
        pesos = aprendizaje.pesos(candidatos, "nicho_origen")
    except Exception:  # noqa: BLE001
        pesos = [1.0] * len(candidatos)
    extra = float((cfg.get("canal") or {}).get("peso_nicho_principal", 1.5))
    pesos = [p * (extra if o == principal else 1.0) for o, p in zip(candidatos, pesos)]
    from . import gerente
    decididos = gerente.pesos_nichos(cfg)
    pesos = [p * decididos.get(o, 1.0) for o, p in zip(candidatos, pesos)]
    return random.choices(candidatos, weights=pesos)[0]


def busquedas(cfg: dict) -> list[tuple[str, str]]:
    """(búsqueda, nicho) de todos los nichos hermanos."""
    return [(q, h["id"]) for h in lista(cfg) for q in (h.get("busquedas") or [])]


def bloque(cfg: dict, preferido: str | None = None) -> str:
    """Texto para Claude: la familia de nichos, cómo adaptar cada uno y el nicho de este video."""
    hs = lista(cfg)
    if not hs:
        return ""
    canal = cfg["canal"]
    principal = nombre_principal(cfg)
    lineas = [f"- {principal} (el nicho de la página): {canal.get('nicho', canal.get('nombre', ''))}"]
    for h in hs:
        lineas.append(f"- {h['id']}: {h.get('nombre', h['id'])}. Cómo adaptarlo: {h.get('adaptar', '')}")
    texto = ("NICHOS HERMANOS (temas de nichos parecidos que ya funcionan; la página NO cambia de identidad: "
             f"todo tema, venga del nicho que venga, se cuenta en el formato y el estilo de «{canal.get('nombre', '')}»):\n"
             + "\n".join(lineas) + "\n")
    if preferido:
        texto += (f"Nicho de este video: {preferido}. Al menos 5 de los candidatos deben venir de ese nicho "
                  "(el resto, de los otros). En cada candidato indica en \"nicho_origen\" el id del nicho de donde sale.\n")
    return texto + "\n"
