"""Cache em memória, com validade curta, do resultado bruto de cada fonte.

Erros não são guardados: a próxima consulta tenta de novo.
"""

import os
import threading
import time

TTL_SECONDS = int(os.environ.get("CACHE_TTL_SECONDS", "180"))

_lock = threading.Lock()
_store = {}


def get_or_load(key, loader, ttl=None):
    ttl = TTL_SECONDS if ttl is None else ttl
    with _lock:
        hit = _store.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
    return put(key, loader())


def put(key, value):
    with _lock:
        _store[key] = (time.monotonic(), value)
    return value


def invalidate(source_id=None):
    with _lock:
        if source_id is None:
            _store.clear()
            return
        for key in [k for k in _store if k[0] == source_id]:
            del _store[key]
