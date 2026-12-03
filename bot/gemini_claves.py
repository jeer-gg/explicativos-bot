"""Rotación ordenada y diagnóstico sin exponer credenciales ni respuestas crudas."""
import os
import re
import time
import requests

class ClavesNoDisponibles(RuntimeError):
    pass


_bloqueadas = {}
_avisados = {}


def claves():
    raw = os.environ.get('GEMINI_API_KEY', '')
    raw = re.sub(r'\\[nrt]', ' ', raw).replace('\ufeff', '').replace('\u200b', '')
    return list(dict.fromkeys(x.strip('"\'[]') for x in re.split(r'[\s,;]+', raw)
                              if x.strip('"\'[]')))


def _motivo(r):
    codigo = r.status_code
    cuerpo = r.text.lower()
    if any(s in cuerpo for s in ('api_key_invalid', 'api key not valid', 'invalid api key', 'api_key_expired', 'api key expired')):
        return 'credencial inválida o vencida'
    if any(s in cuerpo for s in ('billing_disabled', 'billing_not_enabled', 'billing is not enabled', 'enable billing', 'billing account is disabled')):
        return 'facturación no habilitada'
    if codigo == 429:
        return 'límite de solicitudes o cuota (HTTP 429)'
    if codigo == 401:
        return 'autenticación rechazada (HTTP 401)'
    if codigo == 403:
        return 'acceso denegado (HTTP 403)'
    if codigo == 404:
        return 'modelo o recurso no disponible (HTTP 404)'
    if codigo >= 500:
        return f'fallo del servicio (HTTP {codigo})'
    return f'solicitud rechazada (HTTP {codigo})'


def _avisar(url, texto):
    print(texto, flush=True)
    ahora = time.monotonic()
    if _avisados.get((url, texto), -1000) + 300 > ahora:
        return
    _avisados[(url, texto)] = ahora
    try:
        from . import telegram
        telegram.mensaje(texto)
    except Exception:
        print('Gemini: no se pudo enviar el diagnóstico a Telegram', flush=True)


def post(url, *, json, timeout):
    lista = claves()
    modelo = url.rsplit('/', 1)[-1].split(':')[0]
    encabezado = f'Gemini ({modelo}): {len(lista)} claves detectadas.'
    if not lista:
        _avisar(url, encabezado + '\nFalta el secreto GEMINI_API_KEY o está vacío.')
        raise RuntimeError('Falta el secreto GEMINI_API_KEY')
    estados = []
    for i, clave in enumerate(lista, 1):
        bloqueo = _bloqueadas.get((clave, url))
        if bloqueo and bloqueo[0] > time.monotonic():
            estados.append(f'Clave {i}: {bloqueo[1]} (en espera temporal).')
            continue
        try:
            r = requests.post(url, json=json, timeout=timeout, headers={'x-goog-api-key': clave})
        except requests.RequestException as exc:
            motivo = ('formato inválido' if isinstance(exc, requests.exceptions.InvalidHeader)
                      else 'error de conexión o tiempo de espera')
        else:
            if r.ok:
                _bloqueadas.pop((clave, url), None)
                if estados:
                    _avisar(url, encabezado + '\n' + '\n'.join(estados) +
                            f'\nClave {i}: conexión exitosa. Continuando.')
                return r
            motivo = _motivo(r)
            # Un error de solicitud común no se resuelve rotando credenciales.
            if r.status_code == 400 and motivo.startswith('solicitud rechazada'):
                estados.append(f'Clave {i}: {motivo}.')
                _avisar(url, encabezado + '\n' + '\n'.join(estados) + '\nRevisar parámetros de la solicitud.')
                return r
        estados.append(f'Clave {i}: {motivo}.')
        _bloqueadas[(clave, url)] = (time.monotonic() + 300, motivo)
    _avisar(url, encabezado + '\n' + '\n'.join(estados) + '\nNinguna clave disponible para esta operación.')
    raise ClavesNoDisponibles('Gemini: ninguna clave disponible; diagnóstico individual registrado en Actions.')
