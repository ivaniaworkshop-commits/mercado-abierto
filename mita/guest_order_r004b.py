"""Isolated synthetic SQLite laboratory. Never connect to production data."""
import hashlib
import json
import re
import secrets
import sqlite3

MAX_MINOR = 100_000_000
MAX_QTY = 1_000_000_000
ID = re.compile(r'[0-9a-f]{32}\Z')
SCHEMA = '''
CREATE TABLE guest(id TEXT PRIMARY KEY, proof_hash TEXT NOT NULL UNIQUE);
CREATE TABLE stock(id TEXT PRIMARY KEY, available INTEGER NOT NULL CHECK(available >= 0), price INTEGER NOT NULL CHECK(price > 0), unit TEXT NOT NULL, published INTEGER NOT NULL CHECK(published IN (0,1)));
CREATE TABLE orders(id TEXT PRIMARY KEY, guest_id TEXT NOT NULL REFERENCES guest(id), request_key TEXT NOT NULL, digest TEXT NOT NULL, subtotal INTEGER NOT NULL, status TEXT NOT NULL CHECK(status='LAB_RESERVED'), UNIQUE(guest_id,request_key));
CREATE TABLE lines(order_id TEXT NOT NULL REFERENCES orders(id), product_id TEXT NOT NULL REFERENCES stock(id), quantity INTEGER NOT NULL CHECK(quantity > 0), price INTEGER NOT NULL, subtotal INTEGER NOT NULL, PRIMARY KEY(order_id,product_id));
'''


def initialize(path):
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)


def connect(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.execute('PRAGMA foreign_keys=ON')
    return db


def guest_session(db):
    ident, proof = secrets.token_hex(16), secrets.token_hex(32)
    db.execute('INSERT INTO guest VALUES (?,?)', (ident, hashlib.sha256(proof.encode()).hexdigest()))
    return proof


def reserve(db, proof, key, items, expected_subtotal):
    if not isinstance(proof, str) or not re.fullmatch(r'[0-9a-f]{64}', proof):
        raise ValueError('GUEST')
    if not isinstance(key, str) or not ID.fullmatch(key):
        raise ValueError('KEY')
    if type(expected_subtotal) is not int or not 1 <= expected_subtotal <= MAX_MINOR:
        raise ValueError('AMOUNT')
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise ValueError('CART')
    normalized = []
    seen = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {'id', 'quantity_milli'}:
            raise ValueError('CART')
        ident, qty = item['id'], item['quantity_milli']
        if not isinstance(ident, str) or not ID.fullmatch(ident) or ident in seen:
            raise ValueError('PRODUCT')
        if type(qty) is not int or not 1 <= qty <= MAX_QTY:
            raise ValueError('QUANTITY')
        seen.add(ident)
        normalized.append((ident, qty))
    normalized.sort()
    digest = hashlib.sha256(json.dumps([normalized, expected_subtotal], separators=(',', ':')).encode()).hexdigest()
    db.execute('BEGIN IMMEDIATE')
    try:
        guest = db.execute('SELECT id FROM guest WHERE proof_hash=?', (hashlib.sha256(proof.encode()).hexdigest(),)).fetchone()
        if not guest:
            raise ValueError('GUEST')
        old = db.execute('SELECT id,digest,subtotal FROM orders WHERE guest_id=? AND request_key=?', (guest[0], key)).fetchone()
        if old:
            if old[1] != digest:
                raise ValueError('IDEMPOTENCY_CONFLICT')
            db.commit()
            return {'id': old[0], 'subtotal_minor': old[2], 'replayed': True, 'status': 'LAB_RESERVED'}
        order_id = secrets.token_hex(16)
        subtotal, lines = 0, []
        for ident, qty in normalized:
            row = db.execute('SELECT available,price,unit,published FROM stock WHERE id=?', (ident,)).fetchone()
            if not row or not row[3]:
                raise ValueError('UNAVAILABLE')
            available, price, unit, _ = row
            if unit not in ('piece','service','kg','meter') or (unit in ('piece','service') and qty % 1000):
                raise ValueError('UNIT')
            if qty > available:
                raise ValueError('STOCK')
            value = (price * qty + 500) // 1000
            if value < 1 or subtotal + value > MAX_MINOR:
                raise ValueError('AMOUNT')
            subtotal += value
            lines.append((order_id, ident, qty, price, value))
            changed = db.execute('UPDATE stock SET available=available-? WHERE id=? AND available>=? AND published=1', (qty, ident, qty)).rowcount
            if changed != 1:
                raise ValueError('STOCK')
        if subtotal != expected_subtotal:
            raise ValueError('PRICE_CHANGED')
        db.execute('INSERT INTO orders VALUES (?,?,?,?,?,?)', (order_id, guest[0], key, digest, subtotal, 'LAB_RESERVED'))
        db.executemany('INSERT INTO lines VALUES (?,?,?,?,?)', lines)
        db.commit()
        return {'id': order_id, 'subtotal_minor': subtotal, 'replayed': False, 'status': 'LAB_RESERVED'}
    except BaseException:
        db.rollback()
        raise
