"""Voz natural con Google Gemini TTS.

Se narra el guion COMPLETO de una sola vez (así la voz fluye sin cortes entre escenas).
Gemini no da tiempos por palabra, así que se escucha el audio con Whisper y se alinea
con el texto del guion para saber cuándo empieza cada escena y cada palabra.
"""
import base64
import difflib
import hashlib
import shutil
import json
import os
import re
import time
import unicodedata
import wave
import tempfile
import uuid
from contextvars import ContextVar
from pathlib import Path

import requests

from .voz import _ffmpeg, duracion
from .gemini_claves import post, ClavesNoDisponibles, _huella, claves
from . import gemini_claves as _gestor

URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
_WHISPER = None
_SESION_VOZ = ContextVar("sesion_voz_gemini", default=None)


class NarracionClaveFallida(ClavesNoDisponibles):
    """No se puede terminar el guion con la credencial y voz actuales."""


def _normal(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if c.isalnum() and unicodedata.category(c) != "Mn")


from .config import DATOS as _DATOS

VOZ = _DATOS / "voz.json"  # cada página tiene su propia voz

# Voces fijas de Gemini por género (para que la de reserva nunca sea de otro género que la página)
VOCES_HOMBRE = {"Puck", "Charon", "Fenrir", "Orus", "Enceladus", "Iapetus", "Umbriel", "Algieba", "Algenib",
                "Rasalgethi", "Alnilam", "Schedar", "Achird", "Zubenelgenubi", "Sadachbia", "Sadaltager"}
VOCES_MUJER = {"Zephyr", "Kore", "Leda", "Aoede", "Callirrhoe", "Autonoe", "Despina", "Erinome", "Laomedeia",
               "Achernar", "Gacrux", "Pulcherrima", "Vindemiatrix", "Sulafat"}


def _genero(cfg: dict) -> str:
    return str(cfg["produccion"].get("voz_marca", {}).get("genero", "female")).lower()


def voz_de_reserva(cfg: dict) -> str:
    """La voz fija de Gemini si la de marca no está: siempre del mismo género que la página."""
    nombre = cfg["produccion"].get("voz_gemini", "")
    if _genero(cfg) == "male":
        return nombre if nombre in VOCES_HOMBRE else "Charon"
    return nombre if nombre in VOCES_MUJER else "Laomedeia"


def _mismo_genero(guardada: dict, cfg: dict) -> bool:
    """Una voz guardada de otro género (por ejemplo, la que se eligió cuando la página era de
    narradora) ya no vale: se diseña la nueva."""
    g = guardada.get("genero")
    if not g and guardada.get("prebuilt"):
        g = "male" if guardada["prebuilt"] in VOCES_HOMBRE else "female"
    return (g or "female") == _genero(cfg)
URL_VOCES = "https://generativelanguage.googleapis.com/v1beta/voices"
_DISENO_FALLIDO = {}


def cuerpo_diseno(descripcion, d, nombre):
    detalles = [descripcion] + [str(d[k]) for k in ("tono", "acento", "persona", "contexto") if d.get(k)]
    return {"voice": {"model": "gemini-3.8-flash-tts", "type": "prompted",
                      "display_name": nombre[:40], "gender": d.get("genero", "female"),
                      "language_code": d.get("idioma", "es-419"),
                      "prompted": {"input": ". ".join(detalles)}}, "store": True}


def voz_de_marca(cfg: dict) -> str | None:
    """La voz única del canal, diseñada una sola vez con Voice Design de Gemini y reutilizada en
    TODOS los videos (se guarda su id en data/voz.json). Si cambias la descripción en
    config.yaml, se diseña una nueva. Devuelve el id o None si no se pudo."""
    d = cfg["produccion"].get("voz_marca", {})
    if not d.get("activa"):
        return None
    descripcion = d.get("descripcion", "").strip()
    guardada = json.loads(VOZ.read_text(encoding="utf-8")) if VOZ.exists() else {}
    if guardada and not _mismo_genero(guardada, cfg):
        print("La voz guardada es de otro género que la página: diseño la nueva voz de marca")
        guardada = {}
    if guardada.get("elegida"):  # la eligió el dueño escuchando: no se cambia aunque cambie la descripción
        return guardada.get("id")
    if guardada.get("id") and guardada.get("descripcion") == descripcion:
        return guardada["id"]
    marca = (str(VOZ), descripcion)
    if _DISENO_FALLIDO.get(marca, 0) > time.monotonic():
        return None
    cuerpo = cuerpo_diseno(descripcion, d, d.get("nombre", "Voz del canal"))
    try:
        r = post(URL_VOCES, json=cuerpo, timeout=180)
        r.raise_for_status()
        voz = r.json()
        voz_id = voz["id"]
    except Exception as e:  # noqa: BLE001
        _DISENO_FALLIDO[marca] = time.monotonic() + 3600
        print("No se pudo diseñar la voz de marca:", type(e).__name__)
        return None
    VOZ.parent.mkdir(parents=True, exist_ok=True)
    VOZ.write_text(json.dumps({"id": voz_id, "descripcion": descripcion, "genero": _genero(cfg), "por_clave": {r._gemini_huella: voz_id}},
                              ensure_ascii=False, indent=1),
                   encoding="utf-8")
    try:  # que el dueño la escuche
        muestra = (voz.get("sample_audio") or voz.get("sampleAudio") or {}).get("data")
        if muestra:
            ruta = VOZ.parent / "voz_muestra.wav"
            ruta.write_bytes(base64.b64decode(muestra))
            from . import telegram
            telegram.audio(ruta, "Esta es la voz que usarán todos los videos a partir de ahora.")
    except Exception as e:  # noqa: BLE001
        print("No se pudo enviar la muestra de voz:", e)
    return voz_id


def _leer_voz():
    try:
        return json.loads(VOZ.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _guardar_voz(datos):
    VOZ.parent.mkdir(parents=True, exist_ok=True)
    tmp = VOZ.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(VOZ)


def _voz_para_clave(cfg, clave):
    """Nunca se prueba un ID personalizado cuya propiedad no se conoce."""
    d = cfg["produccion"].get("voz_marca", {})
    datos = _leer_voz()
    elegida = datos.get("elegida") and _mismo_genero(datos, cfg)
    if elegida and datos.get("prebuilt"):
        return {"prebuiltVoiceConfig": {"voiceName": datos["prebuilt"]}}
    if not d.get("activa"):
        return {"prebuiltVoiceConfig": {"voiceName": voz_de_reserva(cfg)}}
    descripcion = (datos.get("descripcion") if elegida else None) or d.get("descripcion", "").strip()
    if not descripcion:
        raise NarracionClaveFallida("Falta la descripción de la voz de marca")
    h = _huella(clave, "voz")
    # Una voz elegida o diseñada para esta misma descripción puede reutilizarse,
    # pero nunca se hereda el ID principal sin conocer su propietario.
    compatible = _mismo_genero(datos, cfg) and (elegida or datos.get("descripcion") == descripcion)
    mapa = datos.get("por_clave", {}) if compatible else {}
    if mapa.get(h):
        return {"voice": mapa[h]}
    peticion = cuerpo_diseno(descripcion, d, d.get("nombre", "Voz del canal"))
    try:
        r = post(URL_VOCES, json=peticion, timeout=180, solo=clave)
        if r.status_code not in (200, 201):
            raise NarracionClaveFallida(f"Diseño de voz rechazado (HTTP {r.status_code})")
        voz = r.json()["id"]
        if not isinstance(voz, str) or not voz.strip():
            raise ValueError()
    except (ClavesNoDisponibles, requests.RequestException, ValueError, KeyError, TypeError):
        raise NarracionClaveFallida("No se pudo diseñar una voz para esta clave") from None
    if not compatible:
        datos = {"id": voz, "descripcion": descripcion, "genero": _genero(cfg)}
    datos.setdefault("id", voz)
    datos.setdefault("descripcion", descripcion)
    datos.setdefault("genero", _genero(cfg))
    datos["por_clave"] = {**mapa, h: voz}
    _guardar_voz(datos)
    return {"voice": voz}


def _olvidar_voz_invalida(clave, voz, url, modelo):
    ambito = url + "#" + modelo if url.endswith("/interactions") else url
    bloqueo = _gestor._bloqueadas.get((clave, ambito))
    if not bloqueo or bloqueo[1] != "voz no disponible en este proyecto":
        return
    datos = _leer_voz()
    h = _huella(clave, "voz")
    if datos.get("por_clave", {}).get(h) == voz.get("voice"):
        datos["por_clave"].pop(h, None)
        _guardar_voz(datos)


def _gestionar_voz(cfg, original):
    """Vincula cada ID a la credencial que puede usarlo; migra IDs antiguos sin borrarlos."""
    from copy import deepcopy
    d = cfg["produccion"].get("voz_marca", {})
    def poner(cuerpo, voz):
        nuevo = deepcopy(cuerpo)
        nuevo["generation_config"]["speech_config"][0]["voice"] = voz
        return nuevo
    def preparar(clave, cuerpo):
        datos = _leer_voz()
        propia = datos.get("por_clave", {}).get(_huella(clave, "voz"))
        if propia:
            return poner(cuerpo, propia)
        # Incluso en llamadas aisladas, no enviar un ID de otro proyecto.
        nuevo = reparar(clave, cuerpo)
        if nuevo is None:
            raise ClavesNoDisponibles("Falta la descripción de la voz")
        return nuevo
    def reparar(clave, cuerpo):
        datos = _leer_voz()
        descripcion = datos.get("descripcion") or d.get("descripcion", "")
        if not descripcion:
            return None
        peticion = cuerpo_diseno(descripcion, d, d.get("nombre", "Voz del canal"))
        r = post(URL_VOCES, json=peticion, timeout=180, solo=clave)
        if r.status_code != 200 and r.status_code != 201:
            raise ClavesNoDisponibles("Diseño de voz rechazado")
        try:
            voz = r.json()["id"]
            if not isinstance(voz, str) or not voz:
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise ClavesNoDisponibles("Diseño sin identificador válido") from None
        datos.setdefault("por_clave", {})[_huella(clave, "voz")] = voz
        _guardar_voz(datos)
        return poner(cuerpo, voz)
    return preparar, reparar


def _sin_etiquetas(texto: str) -> str:
    return re.sub(r"\s*<[^<>]{1,20}>\s*", " ", texto).strip()


def _ritmo_en_ingles(cfg: dict) -> str:
    r = float(cfg["produccion"].get("palabras_por_segundo", 2.5))
    return ("unhurried, calm pace with clear pauses" if r < 2.4 else
            "natural conversational pace" if r < 2.8 else "lively, agile pace, never rushed")


def direccion_de_voz(cfg: dict, tono: str = "") -> str:
    """La dirección de actuación de una parte (va aparte del texto: el modelo nunca la lee)."""
    base = (cfg["produccion"].get("actuacion_voz") or
            "A real person telling a friend something fascinating, not an announcer. Warm, "
            "with a slight smile, natural micro-pauses, pitch that rises and falls with the meaning, "
            "emphasis on the key word of each sentence, relaxed breathing.").strip()
    return f"{base} {_ritmo_en_ingles(cfg)}." + (f" In this part: {tono.strip()}." if tono and tono.strip() else "")


def _acepta_metadata(modelo: str) -> bool:
    """Los modelos 3.8 en adelante separan la dirección del texto (speech_metadata)."""
    m = re.search(r"gemini-(\d+)\.(\d+)", modelo)
    return bool(m) and (int(m[1]), int(m[2])) >= (3, 8)


def sintetizar(texto: str, cfg: dict, destino: Path, partes: list | None = None) -> Path:
    """Devuelve un WAV con la narración, siempre con la misma voz y el mismo modelo.

    partes: [(texto, dirección)] para que cada escena se actúe con su emoción (en los modelos que
    lo permiten la dirección va aparte y nunca se lee en voz alta)."""
    p = cfg["produccion"]
    # Solo el texto que se lee. El tono ya viene en la voz de marca (diseñada con ese estilo):
    # mandar instrucciones junto al texto hacía que a veces se leyeran en voz alta al principio.
    indicacion = p.get("estilo_voz_gemini", "").strip() if p.get("notas_de_voz") else ""
    sesion = _SESION_VOZ.get()
    if sesion is not None:
        clave, voz, lote = sesion
    else:
        voz_id = voz_de_marca(cfg)
        elegida = json.loads(VOZ.read_text(encoding="utf-8")) if VOZ.exists() else {}
        if elegida.get("elegida") and elegida.get("prebuilt") and _mismo_genero(elegida, cfg):  # la eligió el dueño
            voz = {"prebuiltVoiceConfig": {"voiceName": elegida["prebuilt"]}}
        else:
            voz = ({"voice": voz_id} if voz_id
                   else {"prebuiltVoiceConfig": {"voiceName": voz_de_reserva(cfg)}})
    # Formato recomendado para Gemini TTS: notas de dirección + transcripción. Solo se lee la
    # transcripción (antes, al ir todo junto, a veces leía las instrucciones en voz alta).
    prompt = (f"### NOTAS DEL DIRECTOR (no se leen en voz alta)\n{indicacion}\n\n"
              f"### TRANSCRIPCIÓN (lee solo esto, palabra por palabra, desde la primera)\n{texto}"
              if indicacion else texto)
    cuerpo = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": voz},
        },
    }
    # Caché por petición exacta e intento. Las narraciones completas utilizan
    # caché temporal aislada; las llamadas sueltas conservan la caché de siete días.
    from . import config
    cache = (destino.parent / ".cache_gemini" if sesion is not None
             else config.DATOS / "cache_voz")
    cache.mkdir(parents=True, exist_ok=True)
    for viejo in cache.glob("*.wav"):
        if time.time() - viejo.stat().st_mtime > 7 * 86400:
            viejo.unlink(missing_ok=True)
    errores = []
    modelos = p.get("modelos_voz_gemini", ["gemini-3.8-flash-tts"])
    # Los modelos 3.8 usan el contrato REST de Interactions documentado por Google.
    # Se conserva la voz elegida; no se sustituye por otra al cambiar de modelo.
    for modelo in modelos:
        moderno = _acepta_metadata(modelo)
        if moderno:
            nombre_voz = voz.get("voice") or voz["prebuiltVoiceConfig"]["voiceName"]
            contenido = []
            for t, d in (partes or [(texto, indicacion)]):
                item = {"type": "text", "text": t}
                if d and d.strip():
                    item["annotations"] = [{"type": "speech_metadata", "style": d}]
                contenido.append(item)
            peticion = {"model": modelo, "input": [{"type": "user_input", "content": contenido}],
                        "response_format": {"type": "audio"},
                        "generation_config": {"speech_config": [{"voice": nombre_voz}]},
                        "store": False}
            url = "https://generativelanguage.googleapis.com/v1beta/interactions"
        else:
            if voz.get("voice"):
                continue  # no enviar un identificador personalizado a modelos antiguos
            peticion = {**cuerpo, "contents": [{"parts": [{"text": _sin_etiquetas(prompt) if partes else prompt}]}]}
            url = URL.format(modelo=modelo)
        huella = hashlib.sha256(json.dumps([modelo, peticion, destino.name,
                                            [_huella(clave, "voz"), lote] if sesion else None], sort_keys=True,
                                           ensure_ascii=False).encode()).hexdigest()
        guardado = cache / (huella + ".wav")
        def valido(ruta):
            try:
                with wave.open(str(ruta), "rb") as w:
                    n = w.getnframes()
                    return n > 0 and len(w.readframes(n)) == n * w.getsampwidth() * w.getnchannels()
            except (OSError, EOFError, wave.Error):
                return False
        if guardado.exists():
            if valido(guardado):
                shutil.copyfile(guardado, destino)
                print("Voz recuperada de caché; sin solicitud a Gemini")
                return destino
            guardado.unlink(missing_ok=True)
        try:
            if sesion is not None:
                # Una sola credencial y un solo ID de voz durante todo el guion.
                r = post(url, json=peticion, timeout=300, solo=clave)
            elif moderno and voz.get("voice"):
                preparar, reparar = _gestionar_voz(cfg, voz["voice"])
                r = post(url, json=peticion, timeout=300, preparar=preparar, reparar=reparar)
                if r.status_code == 200:
                    datos = _leer_voz()
                    datos.setdefault("por_clave", {})[r._gemini_huella] = r._gemini_cuerpo["generation_config"]["speech_config"][0]["voice"]
                    _guardar_voz(datos)
            else:
                r = post(url, json=peticion, timeout=300)
        except (ClavesNoDisponibles, requests.RequestException):
            if sesion is not None:
                _olvidar_voz_invalida(clave, voz, url, modelo)
                ambito = url + "#" + modelo if url.endswith("/interactions") else url
                if _gestor.bloqueo_narracion(clave, [ambito]):
                    raise NarracionClaveFallida("Clave bloqueada; se reinicia el guion con otra credencial autorizada") from None
            errores.append(f"{modelo}: no disponible; ver diagnóstico en Actions o Telegram")
            continue
        if r.status_code != 200:
            errores.append(f"{modelo}: HTTP {r.status_code}")
            continue
        try:
            respuesta = r.json()
            if moderno:
                audios = [a for paso in respuesta.get("steps", []) if paso.get("type") == "model_output"
                          for a in paso.get("content", []) if a.get("type") == "audio"]
                dato = audios[-1]
            else:
                respuesta_partes = respuesta["candidates"][0]["content"]["parts"]
                dato = next(x["inlineData"] for x in respuesta_partes if "inlineData" in x)
            mime = dato.get("mime_type", dato.get("mimeType", ""))
            tasa = int((re.search(r"rate=(\d+)", mime) or [0, 24000])[1])
            crudo = base64.b64decode(dato["data"], validate=True)
            temporal = guardado.with_suffix(".tmp")
            if crudo[:4] == b"RIFF":
                temporal.write_bytes(crudo)
            elif not moderno or "l16" in mime.lower():
                if not crudo or len(crudo) % 2:
                    raise ValueError("PCM inválido")
                with wave.open(str(temporal), "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(tasa); w.writeframes(crudo)
            else:
                raise ValueError("Formato de audio inesperado")
            if not valido(temporal):
                raise ValueError("WAV incompleto")
            temporal.replace(guardado)
            shutil.copyfile(guardado, destino)
        except (ValueError, TypeError, KeyError, IndexError, StopIteration, OSError, wave.Error):
            guardado.with_suffix(".tmp").unlink(missing_ok=True)
            errores.append(f"{modelo}: respuesta sin audio WAV válido")
            continue
        print(f"Voz generada con {modelo}")
        return destino

    error = "; ".join(errores)[-800:] or "No hay un modelo compatible con la voz"
    if sesion is not None:
        raise NarracionClaveFallida(error)
    raise RuntimeError(error)


def escuchar_palabras(ruta: Path, cfg: dict, pista: str) -> list:
    """Palabras que dice el audio con su inicio y fin (Whisper en la CPU)."""
    global _WHISPER
    from faster_whisper import WhisperModel
    if _WHISPER is None:
        _WHISPER = WhisperModel(cfg["produccion"].get("whisper_modelo", "base"), device="cpu", compute_type="int8")
    # Se le pasa el audio ya decodificado (16 kHz mono) para no depender de PyAV, cuyas
    # versiones nuevas rompen faster-whisper ("unexpected keyword argument 'metadata_errors'").
    import subprocess
    import numpy as np
    crudo = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(ruta), "-ac", "1", "-ar", "16000",
                            "-f", "f32le", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(crudo, dtype=np.float32).copy()
    from .config import codigo_idioma
    segmentos, _ = _WHISPER.transcribe(audio, language=codigo_idioma(cfg), word_timestamps=True,
                                       initial_prompt=pista[:400], vad_filter=False)
    return [{"w": w.word.strip(), "ini": w.start, "fin": w.end} for s in segmentos for w in (s.words or [])]


_STABLE = {"modelo": None, "fallo": False}


def alinear_forzado(ruta: Path, tokens: list[str], cfg: dict) -> list[tuple[float, float]] | None:
    """Alineación forzada con stable-ts: pega el guion exacto al audio, palabra por palabra.

    Como el bot ya sabe qué dice la voz, esto es más preciso que transcribir y emparejar
    (sobre todo con números y palabras que Whisper escribe distinto). Devuelve None si
    stable-ts no está, está apagado o el resultado no cuadra con el guion."""
    if cfg["produccion"].get("alineacion", "stable-ts") != "stable-ts" or _STABLE["fallo"]:
        return None
    from .config import codigo_idioma
    try:
        import stable_whisper
        if _STABLE["modelo"] is None:
            _STABLE["modelo"] = stable_whisper.load_faster_whisper(
                cfg["produccion"].get("whisper_modelo", "base"), device="cpu", compute_type="int8")
        resultado = _STABLE["modelo"].align(str(ruta), " ".join(tokens), language=codigo_idioma(cfg))
        palabras = [w for w in resultado.all_words() if str(w.word).strip()]
    except Exception as e:  # noqa: BLE001
        print("stable-ts no disponible o falló; uso la alineación de siempre:", e)
        _STABLE["fallo"] = True
        return None
    if len(palabras) != len(tokens):
        print(f"stable-ts devolvió {len(palabras)} palabras para {len(tokens)}; uso la alineación de siempre")
        return None
    tiempos = [(float(w.start), float(w.end)) for w in palabras]
    if any(b < a for a, b in tiempos) or any(tiempos[i + 1][0] + 0.05 < tiempos[i][0] for i in range(len(tiempos) - 1)):
        print("stable-ts devolvió tiempos desordenados; uso la alineación de siempre")
        return None
    return tiempos


def alinear(tokens: list[str], oidas: list[dict]) -> list[tuple[float, float]]:
    """Asigna (inicio, fin) a cada palabra del guion a partir de lo que Whisper oyó."""
    a = [_normal(t) for t in tokens]
    b = [_normal(o["w"]) for o in oidas]
    tiempos: list = [None] * len(tokens)
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                tiempos[i1 + k] = (oidas[j1 + k]["ini"], oidas[j1 + k]["fin"])
        elif op == "replace":  # p. ej. "80%" frente a "ochenta por ciento": se reparte el tramo
            ini, fin = oidas[j1]["ini"], oidas[j2 - 1]["fin"]
            paso = (fin - ini) / (i2 - i1)
            for k in range(i2 - i1):
                tiempos[i1 + k] = (ini + k * paso, ini + (k + 1) * paso)
    # Palabras que no se oyeron: se interpolan entre las vecinas conocidas
    conocidos = [i for i, t in enumerate(tiempos) if t]
    if not conocidos:
        raise RuntimeError("Whisper no reconoció la narración")
    for i, t in enumerate(tiempos):
        if t:
            continue
        antes = max((k for k in conocidos if k < i), default=None)
        despues = min((k for k in conocidos if k > i), default=None)
        if antes is None:
            # Se reparten entre el comienzo del audio y la primera palabra oída (nunca se apilan en 0)
            fin = tiempos[despues][0]
            paso = min(0.3, fin / max(1, despues))
            ini = fin - paso * (despues - i)
            tiempos[i] = (ini, ini + paso * 0.9)
        elif despues is None:
            ini = tiempos[antes][1] + 0.25 * (i - antes - 1)
            tiempos[i] = (ini, ini + 0.22)
        else:
            a0, b0 = tiempos[antes][1], tiempos[despues][0]
            paso = (b0 - a0) / (despues - antes)
            tiempos[i] = (a0 + (i - antes - 1) * paso, a0 + (i - antes) * paso)
    return tiempos


def cobertura(tokens: list[str], oidas: list[dict]) -> float:
    """Qué parte del guion se oyó tal cual (0 a 1)."""
    a = [_normal(t) for t in tokens]
    b = [_normal(o["w"]) for o in oidas]
    iguales = sum(i2 - i1 for op, i1, i2, _, _ in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
                  if op == "equal")
    return iguales / max(1, len(a))


def inicio_del_guion(tokens: list[str], oidas: list[dict]) -> float | None:
    """Segundo en que empieza a oírse el guion (ignora lo que se haya dicho antes).

    Busca la primera palabra del guion seguida, en orden, por las siguientes. Si Whisper no oyó
    la primera palabra pero sí la segunda, empieza un poco antes de la segunda."""
    primeras = [_normal(t) for t in tokens[:5] if _normal(t)]
    oidas_n = [_normal(o["w"]) for o in oidas]
    if len(primeras) < 2:
        return oidas[0]["ini"] if oidas else None
    candidatos = []
    for i in range(min(len(oidas), 80)):
        for desde, ajuste in ((0, 0.0), (1, -0.35)):
            if oidas_n[i] != primeras[desde]:
                continue
            aciertos = 0
            for k, w in enumerate(primeras[desde:]):
                if w in oidas_n[i + k - 1 if k else i: i + k + 2]:
                    aciertos += 1
            if aciertos >= min(3, len(primeras) - desde):
                candidatos.append((i, max(0.0, oidas[i]["ini"] + ajuste)))
    if candidatos:
        return candidatos[0][1]
    return _inicio_tolerante(tokens, oidas)


def _parecidas(a: str, b: str) -> bool:
    return bool(a and b) and (a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.75)


def _inicio_tolerante(tokens: list[str], oidas: list[dict]) -> float | None:
    """Plan B: palabras en inglés, siglas o números («Black Friday», «SSD», «27») que Whisper
    escribe distinto. Busca, en las primeras 15 palabras del guion, el primer tramo de 2 palabras
    seguidas que se oyen parecidas, y calcula hacia atrás dónde empezó el guion."""
    guion = [_normal(t) for t in tokens[:15]]
    oidas_n = [_normal(o["w"]) for o in oidas[:120]]
    for j, w in enumerate(guion[:-1]):
        if not w:
            continue
        for i in range(len(oidas_n) - 1):
            if _parecidas(oidas_n[i], w) and _parecidas(oidas_n[i + 1], guion[j + 1]):
                # Retrocede por las palabras oídas justo antes (habla seguida, sin pausa), que son las
                # del guion que no se reconocieron; una sigla puede oírse como varias («ese ese de»).
                k, pasos = i, 0
                while k > 0 and pasos < j + 2 and oidas[k]["ini"] - oidas[k - 1]["fin"] < 0.45:
                    k -= 1
                    pasos += 1
                return max(0.0, oidas[k]["ini"])
    return None


AIRE_INICIAL = 0.18  # silencio limpio antes de la primera palabra (que no se coma la primera sílaba)


def inicios_seguros(inicios: list[float], total: float, minimo: float = 1.2) -> list[float]:
    """Ninguna escena puede quedar con duración cero o casi cero (pasa cuando no se reconoce el
    principio de la voz o la voz se salta una frase): se separan los comienzos lo justo."""
    n = len(inicios)
    if n == 0:
        return inicios
    minimo = min(minimo, total / n * 0.6)
    r = [0.0] + list(inicios[1:])
    for i in range(1, n):  # hacia delante: cada escena dura al menos el mínimo
        r[i] = max(r[i], r[i - 1] + minimo)
    tope = total - minimo
    for i in range(n - 1, 0, -1):  # hacia atrás: la última también cabe en el audio
        r[i] = min(r[i], tope if i == n - 1 else r[i + 1] - minimo)
    return [round(x, 3) for x in r]


def cobertura_flexible(tokens: list[str], oidas: list[dict]) -> float:
    """Como cobertura(), pero tolera lo que Whisper escribe distinto sin que la voz se haya
    equivocado: palabras parecidas («haz» / «has», «guión» / «guion»), números y porcentajes
    («60%», «sesenta por ciento») y palabras en inglés. Sirve para decidir si la voz dijo el guion."""
    a = [_normal(t) for t in tokens]
    b = [_normal(o["w"]) for o in oidas]
    j = aciertos = total = 0
    for w in a:
        if not w or any(c.isdigit() for c in w):
            continue  # los números se oyen y se escriben de mil formas: no cuentan
        total += 1
        for k in range(j, min(len(b), j + 6)):
            if _parecidas(b[k], w):
                aciertos += 1
                j = k + 1
                break
    return aciertos / max(1, total)


def _cobertura_inicio(tokens: list[str], oidas: list[dict], n: int = 12) -> float:
    """Qué parte de las primeras palabras del guion se oye al principio del audio."""
    primeras = tokens[:n]
    if not primeras:
        return 1.0
    return cobertura_flexible(primeras, oidas[: max(len(primeras) * 3, 20)])



# ---------- Voz por partes ----------
# Gemini con un texto largo de una sola vez a veces se corta a la mitad o mete silencios largos.
# Por eso el guion se graba en partes cortas (3 o 4 escenas, ~55 palabras), se comprueba cada parte
# por separado (se repite solo la que falle) y luego se unen con pausas naturales. Misma voz y mismo
# modelo en todas las partes.
BUENA_COBERTURA = 0.78  # Whisper casi nunca oye el 100 %: más arriba solo se queman intentos
PALABRAS_POR_PARTE = 55  # partes más largas = menos peticiones a Gemini (si una no sale entera, se parte sola)
# Acabado de estudio de radio: quita retumbe grave, comprime suave para que la voz esté siempre
# presente, da un poco de brillo y nivela el volumen como en las plataformas (-16 LUFS).
ACABADO_LOCUTOR = ("highpass=f=75,lowpass=f=15000,"
                   "acompressor=threshold=0.125:ratio=2.5:attack=8:release=120:makeup=1.4,"
                   "equalizer=f=180:t=q:w=1.0:g=1.5,equalizer=f=3200:t=q:w=1.4:g=2,"
                   "loudnorm=I=-16:TP=-1.5:LRA=9")
PAUSA_ENTRE_PARTES = 0.32  # segundos


def _partes(textos: list[str]) -> list[list[int]]:
    """Agrupa escenas seguidas en partes de ~55 palabras, sin partir nunca una escena."""
    grupos, actual, cuenta = [], [], 0
    for i, t in enumerate(textos):
        n = len(t.split())
        if actual and cuenta + n > PALABRAS_POR_PARTE:
            grupos.append(actual)
            actual, cuenta = [], 0
        actual.append(i)
        cuenta += n
    if actual:
        grupos.append(actual)
    return grupos


def _leer_pcm(ruta: Path, tasa: int = 24000):
    import subprocess
    import numpy as np
    crudo = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(ruta), "-ac", "1", "-ar", str(tasa),
                            "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(crudo, dtype=np.float32).copy()


def _escribir_pcm(ruta: Path, datos, tasa: int = 24000):
    import numpy as np
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tasa)
        w.writeframes((np.clip(datos, -1, 1) * 32767).astype(np.int16).tobytes())


def _recortar_bordes(origen: Path, destino: Path):
    """Quita el silencio del principio y del final, y acorta los silencios de más de 0,8 s."""
    filtro = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04,"
              "silenceremove=stop_periods=-1:stop_duration=0.8:stop_threshold=-45dB,"
              "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.06,areverse")
    _ffmpeg("-i", str(origen), "-af", filtro, "-ar", "24000", "-ac", "1", str(destino))


def _grabar_parte(texto: str, cfg: dict, carpeta: Path, etiqueta: str, intentos: int = 3,
                  partes: list | None = None):
    """Graba una parte hasta que diga su texto. Devuelve (ruta, palabras_oidas, cobertura)."""
    tokens = texto.split()
    mejor = None
    for intento in range(intentos):
        crudo = sintetizar(texto, cfg, carpeta / f"parte_{etiqueta}_{intento}.wav", partes=partes)
        limpio = carpeta / f"parte_{etiqueta}_{intento}_limpia.wav"
        _recortar_bordes(crudo, limpio)
        oidas = escuchar_palabras(limpio, cfg, texto)
        # Si se oyó algo antes del texto (una instrucción leída), se corta desde donde empieza
        inicio = inicio_del_guion(tokens, oidas)
        if inicio and inicio > 0.5:
            cortado = carpeta / f"parte_{etiqueta}_{intento}_cortada.wav"
            _ffmpeg("-i", str(limpio), "-ss", f"{max(0.0, inicio - 0.08):.3f}", "-ar", "24000", "-ac", "1", str(cortado))
            limpio = cortado
            oidas = escuchar_palabras(limpio, cfg, texto)
        cob = cobertura_flexible(tokens, oidas)
        ini = _cobertura_inicio(tokens, oidas, n=min(8, len(tokens)))
        print(f"Voz parte {etiqueta}, intento {intento + 1}: {round(cob * 100)} % (comienzo {round(ini * 100)} %)")
        if ini >= 0.5 and (mejor is None or cob > mejor[2]):
            mejor = (limpio, oidas, cob)
        if mejor and mejor[2] >= BUENA_COBERTURA:  # ya se oye bien: no gastar otra petición
            break
    if mejor is None or mejor[2] < 0.65:
        hecho = f" (la parte dijo el {round(mejor[2] * 100)} %)" if mejor else ""
        raise RuntimeError(f"La voz no dijo la parte {etiqueta} del guion" + hecho)
    return mejor


def _pausa_tras(texto: str) -> float:
    """Pausa humana entre partes: más larga tras una pregunta o un suspenso que tras un punto."""
    t = texto.strip()
    if t.endswith(("?", "…", "...")):
        return 0.55
    if t.endswith("!"):
        return 0.38
    return PAUSA_ENTRE_PARTES


def _frases(texto: str) -> list[str]:
    """Parte un texto en frases (sin perder ninguna palabra)."""
    trozos = [t.strip() for t in re.split(r"(?<=[.!?…])\s+", texto.strip()) if t.strip()]
    return trozos or [texto.strip()]


def _grabar_flexible(trozos: list[tuple[str, str]], cfg: dict, carpeta: Path, etiqueta: str) -> list:
    """Graba un grupo de escenas. Si la voz no logra decir el grupo entero, lo graba escena por
    escena y, si una escena tampoco sale, frase por frase: los trozos cortos casi siempre salen.
    Devuelve [(ruta, palabras_oidas, cobertura, texto)] en orden."""
    texto = " ".join(t for t, _ in trozos)
    try:
        ruta, oidas, cob = _grabar_parte(texto, cfg, carpeta, etiqueta, partes=trozos)
        return [(ruta, oidas, cob, texto)]
    except RuntimeError as e:
        if "no dijo" not in str(e):
            raise
        if len(trozos) > 1:
            print(f"La parte {etiqueta} no salió entera: la grabo escena por escena")
            salida = []
            for k, trozo in enumerate(trozos):
                salida += _grabar_flexible([trozo], cfg, carpeta, f"{etiqueta}e{k + 1}")
            return salida
        frases = _frases(texto)
        if len(frases) > 1:
            print(f"La escena {etiqueta} no salió entera: la grabo frase por frase")
            direccion = trozos[0][1]
            salida = []
            for k, frase in enumerate(frases):
                salida += _grabar_flexible([(frase, direccion)], cfg, carpeta, f"{etiqueta}f{k + 1}")
            return salida
        raise


def _narrar_por_partes(textos: list[str], tokens: list[str], escena_de: list[int], cfg: dict,
                       carpeta: Path, nombre: str, tonos: list[str] | None = None):
    """Graba el guion por partes y las une. Devuelve (wav, tiempos de cada palabra, cobertura)."""
    import numpy as np
    tasa = 24000
    audio = [np.zeros(int(AIRE_INICIAL * tasa), dtype=np.float32)]
    t0 = AIRE_INICIAL
    tiempos: list = []
    coberturas = []
    tonos = tonos or []
    segmentos = []
    for n, grupo in enumerate(_partes(textos)):
        trozos = [(textos[i].strip(), direccion_de_voz(cfg, tonos[i] if i < len(tonos) else "")) for i in grupo]
        segmentos += _grabar_flexible(trozos, cfg, carpeta, f"{nombre}{n + 1}")
    for ruta, oidas, cob, texto in segmentos:
        coberturas.append(cob)
        pcm = _leer_pcm(ruta, tasa)
        locales = alinear_forzado(ruta, texto.split(), cfg) or alinear(texto.split(), oidas)
        largo = len(pcm) / tasa
        tiempos += [(t0 + max(0.0, min(a, largo)), t0 + max(0.0, min(b, largo))) for a, b in locales]
        audio.append(pcm)
        t0 += largo
        pausa = _pausa_tras(texto)
        audio.append(np.zeros(int(pausa * tasa), dtype=np.float32))
        t0 += pausa
    unido = carpeta / f"unido_{nombre}.wav"
    _escribir_pcm(unido, np.concatenate(audio), tasa)
    # La primera palabra nunca empieza después de lo que de verdad se oyó
    tiempos[0] = (min(tiempos[0][0], AIRE_INICIAL + 0.05), tiempos[0][1])
    if len(tiempos) != len(tokens):  # por seguridad (no debería pasar)
        raise RuntimeError("No cuadran las palabras de las partes con el guion")
    return unido, tiempos, sum(coberturas) / len(coberturas)

def narrar_variante(textos: list[str], cfg: dict, carpeta: Path, publico: Path, nombre: str,
                    tonos: list[str] | None = None) -> dict:
    carpeta.mkdir(parents=True, exist_ok=True)
    tokens, escena_de = [], []
    for i, t in enumerate(textos):
        for w in t.split():
            tokens.append(w)
            escena_de.append(i)
    # Cada escena en su propio párrafo: la voz hace una pausa natural entre una idea y la otra
    texto = "\n\n".join(t.strip() for t in textos)

    if cfg["produccion"].get("voz_por_partes", True):
        limpio, tiempos, cob_final = _narrar_por_partes(textos, tokens, escena_de, cfg, carpeta, nombre, tonos)
        from .autocontrol import ESTADO_VIDEO
        ESTADO_VIDEO["cobertura_voz"] = cob_final
        return _armar_tiempos(textos, tokens, escena_de, tiempos, limpio, cfg, publico, nombre)

    # Se intenta hasta 3 veces conseguir una narración que diga el guion completo desde el principio
    mejor = None
    respaldo = None  # el mejor intento aunque no pase el control del comienzo
    for intento in range(3):
        crudo = sintetizar(texto, cfg, carpeta / f"gemini_{nombre}_{intento}.wav")
        oidas = escuchar_palabras(crudo, cfg, texto)
        inicio = inicio_del_guion(tokens, oidas)
        if inicio is None:
            # Último recurso: si el audio sí dice casi todo el guion, se usa desde la primera palabra
            if oidas and cobertura(tokens, oidas) >= 0.6:
                inicio = oidas[0]["ini"]
                print("No se reconoció el comienzo exacto, pero el audio dice el guion; se usa.")
            else:
                print("No se encontró el comienzo del guion en el audio; se repite la voz.")
                continue
        # Recorta lo que haya antes del guion (instrucciones leídas, silencio) con margen
        limpio = carpeta / f"limpio_{nombre}_{intento}.wav"
        corte = max(0.0, inicio - 0.12)
        _ffmpeg("-i", str(crudo), "-ss", f"{corte:.3f}", "-af",
                f"adelay={int(AIRE_INICIAL * 1000)}:all=1", "-ar", "24000", "-ac", "1", str(limpio))
        oidas = escuchar_palabras(limpio, cfg, texto)  # se vuelve a escuchar el audio ya recortado
        cob = cobertura_flexible(tokens, oidas)
        cob_ini = _cobertura_inicio(tokens, oidas)
        print(f"Voz intento {intento + 1}: se oye el {round(cob * 100)} % del guion "
              f"(comienzo: {round(cob_ini * 100)} %)")
        if respaldo is None or cob > respaldo[0]:
            respaldo = (cob, limpio, oidas, cob, cob_ini)
        # El audio tiene que empezar con las primeras palabras del guion. Si no (se leyó otra
        # cosa al principio o el corte quedó tarde), este intento no sirve y se repite.
        if cob_ini < 0.5:
            print("El audio no empieza con el guion; se repite la voz.")
            continue
        if mejor is None or cob > mejor[0]:
            mejor = (cob, limpio, oidas, cob)
        if cob >= 0.8:
            break
    if mejor is None and respaldo and respaldo[0] >= 0.7 and respaldo[4] >= 0.35:
        # Ningún intento pasó el control estricto, pero uno dice casi todo el guion y su comienzo
        # se parece: es mejor que la voz de respaldo (lo más probable es que Whisper oyera mal).
        print(f"Se usa el mejor intento ({round(respaldo[0] * 100)} % del guion).")
        mejor = respaldo[:4]
    if mejor is None:
        detalle = f" (el mejor intento dijo el {round(respaldo[0] * 100)} % del guion)" if respaldo else ""
        raise RuntimeError("La voz no dijo el guion en ninguno de los intentos" + detalle)
    _, limpio, oidas, cob_final = mejor
    from .autocontrol import ESTADO_VIDEO
    ESTADO_VIDEO["cobertura_voz"] = cob_final
    tiempos = alinear_forzado(limpio, tokens, cfg) or alinear(tokens, oidas)
    # La primera palabra nunca empieza después de lo que de verdad se oyó
    tiempos[0] = (min(tiempos[0][0], AIRE_INICIAL + 0.05), tiempos[0][1])
    return _armar_tiempos(textos, tokens, escena_de, tiempos, limpio, cfg, publico, nombre)


def _armar_tiempos(textos, tokens, escena_de, tiempos, limpio, cfg, publico, nombre) -> dict:
    """Del audio y el tiempo de cada palabra, saca el archivo final y el plan de escenas."""
    total = tiempos[-1][1] + 0.3
    # Ritmo natural: si la voz salió atropellada (más de 2,8 palabras por segundo), se frena un
    # poco (hasta un 10 %), sin pasar de los 88 s que acepta Facebook.
    habla = max(1.0, tiempos[-1][1] - tiempos[0][0])
    por_segundo = len(tokens) / habla
    factor = 1.0
    # Cada página tiene su ritmo (psicología más pausada, explicativos más ágil)
    ritmo = float(cfg["produccion"].get("palabras_por_segundo", 2.5))
    if por_segundo > ritmo + 0.3:
        # Solo un toque: estirar mucho el audio lo vuelve robótico (el ritmo ya va en la dirección)
        factor = max(0.95, (ritmo + 0.1) / por_segundo)
        print(f"La voz va a {por_segundo:.1f} palabras por segundo: se frena a {factor:.2f}")
    if total / factor > 88:  # Facebook acepta hasta 90 s: se acelera un poco si hace falta
        factor = min(1.25, total / 86)
    archivo = f"voz_{nombre}.wav"
    filtros = ([f"atempo={factor:.4f}"] if factor != 1 else []) + (
        [ACABADO_LOCUTOR] if cfg["produccion"].get("acabado_locutor", True) else [])
    _ffmpeg("-i", str(limpio), "-t", f"{total:.3f}",
            "-af", ",".join(filtros) or "anull",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(publico / archivo))
    total = duracion(publico / archivo)
    if total > 89.5:
        raise ValueError(f"La narración dura {total:.0f}s y Facebook acepta hasta 90s.")
    t_abs = [(a / factor, b / factor) for a, b in tiempos]
    if t_abs[-1][1] > total - 0.05:  # por seguridad: ninguna palabra fuera del audio
        k = (total - 0.1) / t_abs[-1][1]
        t_abs = [(a * k, b * k) for a, b in t_abs]

    inicios = []
    for i in range(len(textos)):
        primera = escena_de.index(i)
        inicios.append(0.0 if i == 0 else max(0.0, t_abs[primera][0] - 0.03))
    inicios = inicios_seguros(inicios, total)
    escenas = []
    for i, ini in enumerate(inicios):
        fin = inicios[i + 1] if i + 1 < len(inicios) else total
        palabras = [{"w": tokens[k], "t": round(max(0.0, t_abs[k][0] - ini), 3),
                     "d": round(max(0.05, t_abs[k][1] - t_abs[k][0]), 3)}
                    for k in range(len(tokens)) if escena_de[k] == i]
        escenas.append({"inicio": round(ini, 3), "duracion": round(fin - ini, 3), "palabras": palabras})
    return {"audio": archivo, "escenas": escenas, "total": round(total, 2)}


def narrar_guion_gemini(guion: dict, cfg: dict, carpeta_trabajo: Path, publico: Path) -> dict:
    """Unidad de rotación: el guion completo, nunca un fragmento de audio.

    Se conserva el texto y el trabajo de Claude. Cada intento usa exclusivamente
    una clave y su propia voz. Una nueva clave comienza desde la escena 1, incluso
    si falló la variante B; nada parcial se publica ni se mezcla con otro intento.
    """
    textos = [e["voz"] for e in guion["escenas"]]
    tonos = [str(e.get("tono_voz") or "") for e in guion["escenas"]]
    lista = claves()
    if not lista:
        raise NarracionClaveFallida("Falta el secreto GEMINI_API_KEY")
    carpeta_trabajo.mkdir(parents=True, exist_ok=True)
    publico.mkdir(parents=True, exist_ok=True)
    modelos = cfg["produccion"].get("modelos_voz_gemini", ["gemini-3.8-flash-tts"])
    for numero, clave in enumerate(lista, 1):
        # No gastar diseño en un proyecto cuyos modelos ya están bloqueados.
        ambitos = [("https://generativelanguage.googleapis.com/v1beta/interactions#" + m)
                   if _acepta_metadata(m) else URL.format(modelo=m) for m in modelos]
        for ambito in ambitos:
            _gestor._restaurar([clave], ambito)
        if _gestor.bloqueo_narracion(clave, ambitos + [URL_VOCES]) or (ambitos and all(
                _gestor.bloqueo(clave, a) for a in ambitos)):
            print(f"Gemini: clave {numero} en espera para todos los modelos de voz", flush=True)
            continue
        try:
            voz = _voz_para_clave(cfg, clave)
            # Nueva caché por intento: no se recupera ningún fragmento de otra clave
            # ni de otro intento abandonado. El identificador de voz sí se conserva.
            token = _SESION_VOZ.set((clave, voz, uuid.uuid4().hex))
            try:
                with tempfile.TemporaryDirectory(prefix="intento_voz_", dir=carpeta_trabajo) as tmp:
                    raiz = Path(tmp)
                    etapa = raiz / "publico"
                    etapa.mkdir()
                    resultado = {"A": narrar_variante(textos, cfg, raiz / "voz", etapa, "A", tonos)}
                    if cfg["produccion"].get("ab_gancho") and guion.get("gancho_b", {}).get("voz"):
                        resultado["B"] = narrar_variante([guion["gancho_b"]["voz"]] + textos[1:], cfg,
                            raiz / "voz", etapa, "B", [str(guion["gancho_b"].get("tono_voz") or "")] + tonos[1:])
                    for variante in resultado.values():
                        shutil.copyfile(etapa / variante["audio"], publico / variante["audio"])
                    tiempos = carpeta_trabajo / "tiempos.json"
                    temporal = tiempos.with_suffix(".tmp")
                    temporal.write_text(json.dumps(resultado, ensure_ascii=False, indent=1))
                    temporal.replace(tiempos)
                    print(f"Gemini: guion completo terminado con clave {numero}", flush=True)
                    return resultado
            finally:
                _SESION_VOZ.reset(token)
        except ClavesNoDisponibles:
            print(f"Gemini: clave {numero} no pudo terminar; se descarta el intento completo", flush=True)
            # El administrador común conserva la pausa aleatoria al enviar con otra clave.
            continue
    _gestor._avisar("narracion:resumen", f"Gemini: ninguna de las {len(lista)} claves pudo completar el guion o estaba disponible. Se conserva el trabajo.")
    raise NarracionClaveFallida("Gemini: ninguna clave pudo completar la narración; se conserva el guion para reintentar.")
