"""Minimal in-memory stand-in for Cloud Firestore, used only by tests.

Supports exactly what CampusLoop uses: collection/document get-set-update,
add(), stream(), single-field where("==", ...), transactions and batches,
plus the SERVER_TIMESTAMP and DELETE_FIELD sentinels.
"""

import copy
import itertools
import sys
import types
from datetime import datetime, timezone

from google.cloud import firestore as google_firestore

SERVER_TIMESTAMP = google_firestore.SERVER_TIMESTAMP
DELETE_FIELD = google_firestore.DELETE_FIELD
_ids = itertools.count(1)


def _resolve(data, existing=None):
    out = dict(existing or {})
    for key, value in data.items():
        if value is SERVER_TIMESTAMP:
            out[key] = datetime.now(timezone.utc)
        elif value is DELETE_FIELD:
            out.pop(key, None)
        else:
            out[key] = copy.deepcopy(value)
    return out


class Snapshot:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self.exists = data is not None
        self._data = data

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class DocRef:
    def __init__(self, db, collection, doc_id):
        self.db, self.collection, self.id = db, collection, doc_id

    def _store(self):
        return self.db.data.setdefault(self.collection, {})

    def get(self, transaction=None):
        return Snapshot(self.id, self._store().get(self.id))

    def set(self, data):
        self._store()[self.id] = _resolve(data)

    def update(self, data):
        store = self._store()
        if self.id not in store:
            raise KeyError(f"No document to update: {self.collection}/{self.id}")
        store[self.id] = _resolve(data, store[self.id])


class Query:
    def __init__(self, db, collection, filters=()):
        self.db, self.collection, self.filters = db, collection, list(filters)

    def where(self, field, op, value):
        assert op == "==", "fake supports == only"
        return Query(self.db, self.collection, self.filters + [(field, value)])

    def document(self, doc_id):
        return DocRef(self.db, self.collection, doc_id)

    def add(self, data):
        doc_id = f"auto{next(_ids)}"
        DocRef(self.db, self.collection, doc_id).set(data)
        return None, DocRef(self.db, self.collection, doc_id)

    def stream(self):
        for doc_id, data in list(self.db.data.get(self.collection, {}).items()):
            if all(data.get(f) == v for f, v in self.filters):
                yield Snapshot(doc_id, data)


class Transaction:
    def update(self, ref, data):
        ref.update(data)

    def set(self, ref, data):
        ref.set(data)


class Batch:
    def __init__(self):
        self.ops = []

    def update(self, ref, data):
        self.ops.append((ref, data))

    def commit(self):
        for ref, data in self.ops:
            ref.update(data)


class FakeDB:
    def __init__(self):
        self.data = {}

    def collection(self, name):
        return Query(self, name)

    def transaction(self):
        return Transaction()

    def batch(self):
        return Batch()

    def seed(self, collection, doc_id, data):
        self.data.setdefault(collection, {})[doc_id] = _resolve(data)

    def reset(self):
        self.data.clear()


_SINGLETON = None


def install():
    """Install the fake as config.firebase_config.db and patch transactional.

    Application modules bind ``db`` at import time, so the same FakeDB
    instance must be reused (and reset) across tests.
    """
    global _SINGLETON
    import firebase_admin.firestore as admin_firestore

    if _SINGLETON is None:
        _SINGLETON = FakeDB()
        module = types.ModuleType("config.firebase_config")
        module.db = _SINGLETON
        module.initialize_firebase = lambda: _SINGLETON
        sys.modules["config.firebase_config"] = module

        passthrough = lambda fn: (lambda transaction: fn(transaction))
        admin_firestore.transactional = passthrough
        google_firestore.transactional = passthrough

    _SINGLETON.reset()
    return _SINGLETON
