"""Rotación ordenada y diagnóstico sin exponer credenciales ni respuestas crudas."""
import os
import re
import time
import requests
import math
import random
import threading
import hashlib
import json as jsonlib
from zoneinfo import ZoneInfo
from datetime import timedelta
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

class ClavesNoDisponibles(RuntimeError):
    pass


_bloqueadas = {}
_avisados = {}
_ultimo = None
_cerrojo = threading.Lock()
_fallos = {}
INTERVALO = 60
CAMBIO_MIN = 180
CAMBIO_MAX = 300
_ultima_clave = None
_ultimo_fin = None
AVISO_REPETIDO = 1800
MAX_ESPERA = 180
_ultimo_aviso = {}


def claves():
    raw = os.environ.get('GEMINI_API_KEY', '')
    raw = re.sub(r'\\[nrt]', ' ', raw).replace('\ufeff', '').replace('\u200b', '')
    return list(dict.fromkeys(x.strip('"\'[]') for x in re.split(r'[\s,;]+', raw)
                              if x.strip('"\'[]')))


def _motivo(r):
    codigo = r.status_code
    cuerpo = r.text.lower()
    try:
        cuerpo += ' ' + str(r.json().get('error', {}).get('details', [])).lower()
    except (ValueError, AttributeError, TypeError):
        pass
    if any(s in cuerpo for s in ('api_key_invalid', 'api key not valid', 'invalid api key', 'api_key_expired', 'api key expired')):
        return 'credencial inválida o vencida'
    if any(s in cuerpo for s in ('billing_disabled', 'billing_not_enabled', 'billing is not enabled', 'enable billing', 'billing account is disabled')):
        return 'facturación no habilitada'
    if codigo == 429:
        if any(x in cuerpo for x in ('spend cap', 'spending limit', 'prepay', 'insufficient balance', 'billing limit', 'spend rate', 'spend-based', 'spend_cap')):
            return 'límite de gasto o saldo (HTTP 429)'
        if any(x in cuerpo for x in ('perday', 'per_day', 'per day', 'daily limit', 'daily quota', 'requestsperday', 'tokensperday')):
            return 'cuota diaria (HTTP 429)'
        if any(x in cuerpo for x in ('perminute', 'per_minute', 'per minute', 'rpm', 'tpm')):
            return 'cuota por minuto (HTTP 429)'
        return 'límite de solicitudes o cuota no especificada (HTTP 429)' 
    if codigo in (400, 403, 404) and 'voice' in cuerpo and any(x in cuerpo for x in ('not found', 'does not exist', 'not accessible', 'not owned', 'permission')):
        return 'voz no disponible en este proyecto'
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
    # Los segundos restantes cambian en cada intento, pero el diagnóstico es el mismo.
    firma = re.sub(r'\s*\(espera \d+ s\)|; espera \d+ s', '', texto)
    firma = re.sub(r'\s*\(en espera temporal\)', '', firma)
    with _cerrojo:
        if ahora - _avisados.get((url, firma), -math.inf) < AVISO_REPETIDO:
            return
        if ahora - _ultimo_aviso.get(url, -math.inf) < 60:
            return
        try:
            from . import telegram
            telegram.mensaje(texto)
        except Exception:
            print('Gemini: no se pudo enviar el diagnóstico a Telegram', flush=True)
            return
        _avisados[(url, firma)] = ahora
        _ultimo_aviso[url] = ahora


def _espera(r, motivo, fallos=1):
    segundos = []
    valor = getattr(r, 'headers', {}).get('Retry-After')
    if valor:
        try:
            segundos.append(float(valor))
        except ValueError:
            try:
                segundos.append((parsedate_to_datetime(valor) - datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError):
                pass
    try:
        for d in r.json().get('error', {}).get('details', []):
            v = d.get('retryDelay', '')
            if isinstance(v, str) and re.fullmatch(r'\d+(?:\.\d+)?s', v):
                segundos.append(float(v[:-1]))
    except (ValueError, AttributeError, TypeError):
        pass
    segundos = [v for v in segundos if math.isfinite(v) and v >= 0]
    minimo = max(segundos, default=0) + 2
    if 'diaria' in motivo:
        ahora = datetime.now(ZoneInfo('America/Los_Angeles'))
        manana = (ahora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return max(minimo, (manana.astimezone(timezone.utc) - ahora.astimezone(timezone.utc)).total_seconds() + 5)
    if 'gasto' in motivo:
        return max(minimo, 600)
    if r.status_code in (400, 401, 402, 403, 404):
        return max(minimo, 3600)
    return max(minimo, min(900, 60 * 2 ** min(fallos - 1, 4))) + random.uniform(2, 8)


def _enviar(url, cuerpo, timeout, clave):
    # 60 s entre solicitudes; al cambiar de clave, 3–5 min desde el fin anterior.
    global _ultimo, _ultima_clave, _ultimo_fin
    with _cerrojo:
        if _ultimo is not None:
            objetivo = _ultimo + INTERVALO
            if _ultima_clave is not None and clave != _ultima_clave:
                objetivo = max(objetivo, (_ultimo_fin if _ultimo_fin is not None else _ultimo)
                               + random.randint(CAMBIO_MIN, CAMBIO_MAX))
            demora = objetivo - time.monotonic()
            if demora > 0:
                time.sleep(demora)
        _ultimo = time.monotonic()
        _ultima_clave = clave
        try:
            return requests.post(url, json=cuerpo, timeout=timeout, headers={'x-goog-api-key': clave}, allow_redirects=False)
        finally:
            _ultimo_fin = time.monotonic()


def _archivo_estado():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        return None
    from .config import DATOS_PRINCIPAL
    return DATOS_PRINCIPAL / 'gemini_cuotas.json'


def _huella(clave, ambito):
    return hashlib.sha256((clave + '\0' + ambito).encode()).hexdigest()


def _restaurar(lista, ambito):
    archivo = _archivo_estado()
    if archivo is None:
        return
    try:
        datos = jsonlib.loads(archivo.read_text())
        for clave in lista:
            v = datos.get(_huella(clave, ambito), {})
            espera = float(v.get('hasta', 0)) - time.time()
            if espera > 0 and (clave, ambito) not in _bloqueadas:
                _bloqueadas[(clave, ambito)] = (time.monotonic() + espera, v['motivo'])
                _fallos[(clave, ambito)] = int(v.get('fallos', 1))
    except (OSError, ValueError, TypeError, KeyError):
        pass


def _persistir(clave, ambito, espera=0, motivo='', fallos=0):
    archivo = _archivo_estado()
    if archivo is None:
        return
    try:
        try:
            datos = jsonlib.loads(archivo.read_text())
        except (OSError, ValueError):
            datos = {}
        datos = {k: v for k, v in datos.items() if v.get('hasta', 0) > time.time()}
        h = _huella(clave, ambito)
        if espera:
            datos[h] = {'hasta': time.time() + espera, 'motivo': motivo, 'fallos': fallos}
        else:
            datos.pop(h, None)
        archivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = archivo.with_suffix('.tmp')
        tmp.write_text(jsonlib.dumps(datos))
        tmp.replace(archivo)
    except (OSError, ValueError, TypeError):
        print('Gemini: no se pudo conservar el estado de cuotas', flush=True)


def post(url, *, json, timeout, solo=None, preparar=None, reparar=None):
    # Si todos están temporalmente limitados, espera una vez cuando la renovación es próxima.
    return _post(url, json=json, timeout=timeout, reintentar=2, solo=solo, preparar=preparar, reparar=reparar)


def _post(url, *, json, timeout, reintentar, solo=None, preparar=None, reparar=None):
    todas = claves()
    lista = todas if solo is None else [k for k in todas if k == solo]
    modelo = json.get('model') or url.rsplit('/', 1)[-1].split(':')[0]
    ambito = url + '#' + modelo if url.endswith('/interactions') else url
    encabezado = f'Gemini ({modelo}): {len(todas)} claves detectadas.'
    if solo is not None and lista:
        encabezado += f' Clave {todas.index(solo) + 1} seleccionada para esta operación.'
    if not lista:
        _avisar(ambito, encabezado + '\nFalta el secreto GEMINI_API_KEY o está vacío.')
        raise RuntimeError('Falta el secreto GEMINI_API_KEY')
    _restaurar(lista, ambito)
    estados = []
    esperas = []
    for clave in lista:
        i = todas.index(clave) + 1
        bloqueo = _bloqueadas.get((clave, ambito))
        if bloqueo and bloqueo[0] > time.monotonic():
            esperas.append(bloqueo[0] - time.monotonic())
            estados.append(f'Clave {i}: {bloqueo[1]} (espera {max(1, int(esperas[-1]))} s).')
            continue
        identificador = (clave, ambito)
        fallos = _fallos.get(identificador, 0) + 1
        espera = min(900, 60 * 2 ** min(fallos - 1, 4)) + random.uniform(2, 8)
        try:
            nuevo = None
            cuerpo = preparar(clave, json) if preparar else json
            r = _enviar(url, cuerpo, timeout, clave)
            if reparar and r.status_code in (400, 403, 404) and _motivo(r) == "voz no disponible en este proyecto":
                nuevo = reparar(clave, cuerpo)
                if nuevo is not None:
                    r = _enviar(url, nuevo, timeout, clave)
        except ClavesNoDisponibles:
            estados.append(f"Clave {i}: diseño de voz no disponible; ver diagnóstico de voices.")
            continue
        except requests.RequestException as exc:
            motivo = ('formato inválido' if isinstance(exc, requests.exceptions.InvalidHeader)
                      else 'error de conexión o tiempo de espera')
        else:
            if 200 <= r.status_code < 300:
                _bloqueadas.pop((clave, ambito), None)
                _fallos.pop(identificador, None)
                _persistir(clave, ambito)
                if estados:
                    _avisar(ambito, encabezado + '\n' + '\n'.join(estados) +
                            f'\nClave {i}: conexión exitosa. Continuando.')
                r._gemini_huella = _huella(clave, "voz")
                r._gemini_cuerpo = nuevo if nuevo is not None else cuerpo
                return r
            motivo = _motivo(r)
            espera = _espera(r, motivo, fallos)
            # Un error de solicitud común no se resuelve rotando credenciales.
            if r.status_code == 400 and motivo.startswith('solicitud rechazada'):
                estados.append(f'Clave {i}: {motivo}.')
                _avisar(ambito, encabezado + '\n' + '\n'.join(estados) + '\nRevisar parámetros de la solicitud.')
                return r
        _fallos[identificador] = fallos
        estados.append(f'Clave {i}: {motivo}; espera {int(espera)} s.')
        _bloqueadas[(clave, ambito)] = (time.monotonic() + espera, motivo)
        _persistir(clave, ambito, espera, motivo, fallos)
        esperas.append(espera)
    # Recalcular al final: durante la rotación ya pudieron vencer algunos bloqueos.
    restantes = [max(0, _bloqueadas[(k, ambito)][0] - time.monotonic())
                 for k in lista if (k, ambito) in _bloqueadas]
    if reintentar and restantes and min(restantes) <= MAX_ESPERA:
        time.sleep(max(1, min(restantes)) + 1)
        return _post(url, json=json, timeout=timeout, reintentar=reintentar - 1, solo=solo, preparar=preparar, reparar=reparar)
    _avisar(ambito, encabezado + '\n' + '\n'.join(estados) + '\nNinguna clave disponible para esta operación.')
    raise ClavesNoDisponibles('Gemini: ninguna clave disponible; diagnóstico individual registrado en Actions.')
