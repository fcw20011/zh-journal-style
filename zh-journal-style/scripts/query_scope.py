"""Per-request reuse only. Search filters, rankings and user text are never persisted here."""
from contextlib import contextmanager
from contextvars import ContextVar

import vectors

_current = ContextVar("journal_query", default=None)


@contextmanager
def request():
    # Nested tasks in a single call can see the same request. Independent calls
    # always get a fresh mapping, even if the same Collection is kept alive.
    cache = {}
    token = _current.set(cache)
    try:
        yield
    finally:
        cache.clear()
        _current.reset(token)


def query_vector(encoder, text):
    cache = _current.get()
    if cache is None:
        return encoder.query(text)
    key = (encoder, vectors.SCHEMA, vectors.PROMPT, text)
    if key not in cache:
        # Do not cache failures. Another branch can still use lexical search.
        cache[key] = encoder.query(text)
    return cache[key].copy()
