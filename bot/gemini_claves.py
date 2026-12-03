"""Credenciales Gemini ordenadas; nunca registrar cabeceras ni respuestas crudas."""
import os
import re
import time
import requests

_bloqueadas = {}


def claves():
    raw = os.environ.get('GEMINI_API_KEY', '')
    raw = re.sub(r'\\[nrt]', ' ', raw)
    return list(dict.fromkeys(x.strip('"\'[]') for x in re.split(r'[\s,;]+', raw)
                              if x.strip('"\'[]')))


def post(url, *, json, timeout):
    lista = claves()
    if not lista:
        raise RuntimeError('Falta el secreto GEMINI_API_KEY')
    ultimo = None
    for i, clave in enumerate(lista, 1):
        if _bloqueadas.get((clave, url), 0) > time.monotonic():
            continue
        try:
            r = requests.post(url, json=json, timeout=timeout, headers={'x-goog-api-key': clave})
        except requests.RequestException as exc:
            # InvalidHeader puede incluir todas las credenciales en su mensaje.
            if isinstance(exc, requests.exceptions.InvalidHeader):
                _bloqueadas[(clave, url)] = time.monotonic() + 300
                print(f'Gemini: clave {i} con formato inválido; pruebo la siguiente')
                continue
            raise requests.RequestException('Error de conexión con Gemini') from None
        if r.status_code in (401, 403, 429) or (r.status_code == 400 and any(
                s in r.text.lower() for s in ('api_key_invalid', 'api key not valid', 'invalid api key', 'api_key_expired'))):
            _bloqueadas[(clave, url)] = time.monotonic() + 300
            ultimo = r
            print(f'Gemini: clave {i} no disponible (HTTP {r.status_code}); pruebo la siguiente')
            continue
        return r
    if ultimo is not None:
        return ultimo
    raise RuntimeError('No hay claves de Gemini disponibles; se volverá a intentar más tarde')
