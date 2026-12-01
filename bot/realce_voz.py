"""Realce de la voz con resemble-enhance (Resemble AI): de 24 kHz a 44,1 kHz.

Gemini entrega la voz a 24 kHz, así que no tiene nada por encima de 12 kHz: le falta el brillo y
el "aire" de una voz grabada en estudio. El realzador de resemble-enhance, entrenado con voz de
estudio a 44,1 kHz, reconstruye esas frecuencias y corrige distorsiones.

El paquete pide versiones viejas de PyTorch, NumPy y DeepSpeed que romperían el resto del bot, así
que se instala sin dependencias (ver el workflow) y aquí se le da un sustituto vacío de DeepSpeed,
que solo usa para entrenar. El modelo lo descarga el workflow en vendor/resemble-model.

Nunca cambia la duración: el resultado se recorta o rellena al largo exacto del original, para que
los tiempos de cada palabra sigan siendo exactos. Si algo falla, la voz queda como estaba.
"""
from __future__ import annotations

import sys
import time
import types
from pathlib import Path

from .config import RAIZ

MODELO = RAIZ / "vendor" / "resemble-model" / "enhancer_stage2"
_ESTADO = {"fallo": False}


class _Nada:
    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return _Nada()

    def __getattr__(self, n):
        return _Nada()


class _Modulo(types.ModuleType):
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return _Nada


def _sustituto_deepspeed():
    """DeepSpeed solo se usa para entrenar; para mejorar audio basta con que exista el nombre."""
    if "deepspeed" in sys.modules and not isinstance(sys.modules["deepspeed"], _Modulo):
        return
    for nombre in ("deepspeed", "deepspeed.accelerator", "deepspeed.runtime", "deepspeed.runtime.engine",
                   "deepspeed.runtime.utils", "deepspeed.utils", "deepspeed.comm"):
        m = _Modulo(nombre)
        m.__path__ = []
        sys.modules[nombre] = m


def disponible() -> bool:
    return MODELO.exists() and not _ESTADO["fallo"]


def realzar(ruta: Path, cfg: dict | None = None) -> bool:
    """Reemplaza el archivo por su versión realzada a 44,1 kHz. Devuelve True si se aplicó."""
    a = ((((cfg or {}).get("produccion") or {}).get("acabado_voz") or {}).get("realce") or {})
    if not a.get("activo", True):
        return False
    if not disponible():
        if not MODELO.exists():
            print("Realce de voz: el modelo no está descargado; sigo sin él")
        return False
    try:
        _sustituto_deepspeed()
        import numpy as np
        import soundfile as sf
        import torch
        from resemble_enhance.enhancer import inference as ri
        original, sr = sf.read(str(ruta), dtype="float32", always_2d=False)
        if original.ndim > 1:
            original = original.mean(axis=1)
        carga = torch.load
        # Modelo oficial de Resemble AI: se carga completo (las versiones nuevas de PyTorch solo
        # cargan pesos por defecto y este archivo guarda más cosas).
        torch.load = lambda *x, **k: carga(*x, **{**k, "weights_only": False})
        try:
            inicio = time.monotonic()
            salida, sr2 = ri.enhance(torch.from_numpy(original), sr, "cpu",
                                     nfe=int(a.get("pasos", 32)), solver="midpoint",
                                     lambd=float(a.get("limpieza", 0.1)), tau=float(a.get("temperatura", 0.5)),
                                     run_dir=MODELO)
        finally:
            torch.load = carga
        salida = salida.detach().cpu().numpy().astype("float32")
        largo = int(round(len(original) / sr * sr2))
        salida = salida[:largo] if len(salida) >= largo else np.pad(salida, (0, largo - len(salida)))
        pico = float(np.abs(salida).max() or 1.0)
        if pico > 0.98:
            salida = salida * (0.98 / pico)
        tmp = ruta.with_name(ruta.stem + "_realce.wav")
        sf.write(str(tmp), salida, sr2, subtype="PCM_16")
        tmp.replace(ruta)
        print(f"Realce de voz a {sr2} Hz en {time.monotonic() - inicio:.0f} s")
        return True
    except Exception as e:  # noqa: BLE001
        _ESTADO["fallo"] = True
        print("Realce de voz no disponible o falló; la voz queda como estaba:", str(e)[:300])
        return False
