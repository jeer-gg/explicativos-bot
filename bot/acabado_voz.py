"""Acabado de estudio para la voz (pedalboard, de Spotify).

La voz sale de Gemini (o del respaldo) y pasa por la misma cadena que usa un locutor:
1. Filtro de graves: quita retumbe y ruido grave que no aporta.
2. Ecualización: un poco de cuerpo, menos sonido "de caja" y más claridad y aire.
3. Compresión: la voz queda pareja y con presencia, sin subidas ni bajadas bruscas.
4. Sala muy leve (opcional): quita el sonido seco de voz artificial.
5. Limitador: ningún pico se satura.

No cambia la duración ni el momento de ninguna palabra, así que los tiempos y subtítulos siguen
siendo exactos. Si pedalboard no está instalado o falla, la voz queda como estaba.
"""
from pathlib import Path

# Valores por defecto (se pueden cambiar en config.yaml, produccion.acabado_voz)
POR_DEFECTO = {
    "activo": True,
    "graves_hz": 85,          # filtro de graves
    "cuerpo_db": 1.5,         # realce suave alrededor de 200 Hz
    "caja_db": -2.0,          # recorte alrededor de 350 Hz (quita el sonido "de caja")
    "claridad_db": 2.5,       # realce alrededor de 3,5 kHz (se entienden mejor las palabras)
    "aire_db": 2.0,           # brillo por encima de 9 kHz
    "compresion_umbral_db": -20,
    "compresion_ratio": 3.0,
    "sala": 0.05,             # 0 = sin sala; 0,05 = apenas se nota
    "techo_db": -1.5,         # pico máximo de la voz (dBFS)
}


def _cadena(a: dict):
    from pedalboard import (Compressor, Gain, HighpassFilter, HighShelfFilter, Limiter, LowShelfFilter,
                            Pedalboard, PeakFilter, Reverb)
    efectos = [
        HighpassFilter(cutoff_frequency_hz=float(a["graves_hz"])),
        LowShelfFilter(cutoff_frequency_hz=200, gain_db=float(a["cuerpo_db"])),
        PeakFilter(cutoff_frequency_hz=350, gain_db=float(a["caja_db"]), q=1.0),
        PeakFilter(cutoff_frequency_hz=3500, gain_db=float(a["claridad_db"]), q=0.9),
        HighShelfFilter(cutoff_frequency_hz=9000, gain_db=float(a["aire_db"])),
        Compressor(threshold_db=float(a["compresion_umbral_db"]), ratio=float(a["compresion_ratio"]),
                   attack_ms=5, release_ms=80),
    ]
    if float(a["sala"]) > 0:
        efectos.append(Reverb(room_size=0.12, damping=0.7, wet_level=float(a["sala"]), dry_level=1.0, width=0.6))
    # El limitador de pedalboard sube el volumen hasta 0 dB; después se baja al techo para que
    # ningún pico llegue a saturar.
    efectos.append(Limiter(threshold_db=-3.0, release_ms=60))
    efectos.append(Gain(gain_db=float(a["techo_db"])))
    return Pedalboard(efectos)


def pulir(ruta: Path, cfg: dict | None = None) -> bool:
    """Aplica el acabado al archivo de voz (lo reemplaza). Devuelve True si se aplicó."""
    a = {**POR_DEFECTO, **(((cfg or {}).get("produccion") or {}).get("acabado_voz") or {})}
    if not a.get("activo", True):
        return False
    try:
        from pedalboard.io import AudioFile
        with AudioFile(str(ruta)) as f:
            audio, sr = f.read(f.frames), f.samplerate
        salida = _cadena(a)(audio, sr)
        tmp = ruta.with_name(ruta.stem + "_pulida" + ruta.suffix)
        with AudioFile(str(tmp), "w", sr, salida.shape[0]) as f:
            f.write(salida)
        tmp.replace(ruta)
        return True
    except Exception as e:  # noqa: BLE001
        print("Acabado de voz no disponible o falló; la voz queda como estaba:", e)
        return False
