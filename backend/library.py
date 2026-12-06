"""Penyimpanan koleksi dan progres latihan per profil browser."""
import base64
import binascii
import json
import os
import sqlite3
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get('EXAM_FLASHCARD_DB', ROOT / 'data' / 'exam.sqlite3'))


class Conflict(Exception):
    pass


@contextmanager
def connection():
    with closing(sqlite3.connect(DB, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        with db:
            yield db


def initialize():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.executescript("""
            CREATE TABLE IF NOT EXISTS decks (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
                source TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
                total INTEGER NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0,
                revision INTEGER NOT NULL DEFAULT 0,
                progress TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS contents (
                id TEXT PRIMARY KEY REFERENCES decks(id), questions TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS library ON decks(owner, updated DESC);
            CREATE UNIQUE INDEX IF NOT EXISTS sample ON decks(owner) WHERE source='sample';
        """)


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def initial(total):
    return dict(position=0, order=list(range(total)), seen=[], revealed=False, shuffled=False, elapsed=0)


def validate_package(package):
    if not isinstance(package, dict) or package.get('format') not in ('pai-flashcard-v1', 'exam-flashcard-v1'):
        raise ValueError('Format paket JSON tidak dikenal.')
    items = package.get('questions')
    if not isinstance(items, list) or not 1 <= len(items) <= 300:
        raise ValueError('Paket harus berisi 1 sampai 300 soal.')
    numbers, questions = set(), []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Isi soal tidak valid.')
        try:
            number = int(str(item.get('number', '')))
            page = int(str(item.get('page') or 0))
        except (TypeError, ValueError):
            raise ValueError('Nomor soal atau halaman tidak valid.') from None
        key = str(item.get('key') or '').strip().upper()
        image = item.get('image')
        if not 1 <= number <= 999 or number in numbers or not 0 <= page <= 9999 or key not in ('', *'ABCDE'):
            raise ValueError('Nomor atau kunci soal tidak valid.')
        if not isinstance(image, str):
            raise ValueError('Gambar soal tidak valid.')
        header, _, data = image.partition(',')
        if header not in ('data:image/jpeg;base64', 'data:image/png;base64'):
            raise ValueError('Gunakan gambar JPEG atau PNG dalam paket.')
        try:
            decoded = base64.b64decode(data, validate=True)
        except (ValueError, binascii.Error):
            raise ValueError('Data gambar rusak.') from None
        signature = b'\xff\xd8\xff' if 'jpeg' in header else b'\x89PNG\r\n\x1a\n'
        if not decoded.startswith(signature):
            raise ValueError('Isi gambar tidak sesuai format.')
        numbers.add(number)
        questions.append(dict(number=number, page=page, key=key, image=image))
    return questions


def create(owner, title, source, questions):
    deck_id = uuid.uuid4().hex
    stamp = now()
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if source == 'sample':
            found = db.execute("SELECT id FROM decks WHERE owner=? AND source='sample'", (owner,)).fetchone()
            if found:
                return found['id']
        db.execute("""INSERT INTO decks
            (id,owner,title,source,created,updated,total,progress)
            VALUES (?,?,?,?,?,?,?,?)""",
            (deck_id, owner, str(title or 'Paket latihan')[:160], source, stamp, stamp,
             len(questions), json.dumps(initial(len(questions)))))
        db.execute('INSERT INTO contents VALUES (?,?)', (deck_id, json.dumps(questions)))
    return deck_id


def summaries(owner):
    with connection() as db:
        return [dict(row) for row in db.execute(
            'SELECT id,title,source,created,updated,total,reviewed FROM decks WHERE owner=? ORDER BY updated DESC',
            (owner,))]


def get(owner, deck_id):
    with connection() as db:
        row = db.execute('SELECT id,title,source,revision,questions,progress FROM decks JOIN contents USING(id) WHERE id=? AND owner=?',
                         (deck_id, owner)).fetchone()
        if not row:
            raise KeyError
        result = dict(row)
        for field in ('questions', 'progress'):
            result[field] = json.loads(result[field])
        return result


def save(owner, deck_id, payload):
    if not isinstance(payload, dict) or type(payload.get('revision')) is not int:
        raise ValueError('Versi perubahan tidak valid.')
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT total,revision FROM decks WHERE id=? AND owner=?', (deck_id, owner)).fetchone()
        if not row:
            raise KeyError
        if row['revision'] != payload['revision']:
            raise Conflict
        total = row['total']
        p = payload.get('progress')
        if not isinstance(p, dict):
            raise ValueError('Progres tidak valid.')
        for field in ('order', 'seen'):
            values = p.get(field)
            if (not isinstance(values, list) or len(values) > total or
                any(type(i) is not int or not 0 <= i < total for i in values) or len(set(values)) != len(values)):
                raise ValueError('Urutan soal tidak valid.')
        if (len(p['order']) != total or type(p.get('position')) is not int or not 0 <= p['position'] < total
            or type(p.get('elapsed')) is not int or not 0 <= p['elapsed'] <= 2**53-1
            or any(type(p.get(k)) is not bool for k in ('shuffled', 'revealed'))):
            raise ValueError('Posisi atau waktu tidak valid.')
        progress = {k: p[k] for k in initial(0)}
        if 'keys' in payload:
            keys = payload['keys']
            if not isinstance(keys, list) or len(keys) != total or any(k not in ('', *'ABCDE') for k in keys):
                raise ValueError('Kunci jawaban tidak valid.')
            questions = json.loads(db.execute('SELECT questions FROM contents WHERE id=?', (deck_id,)).fetchone()[0])
            for question, key in zip(questions, keys):
                question['key'] = key
            db.execute('UPDATE contents SET questions=? WHERE id=?', (json.dumps(questions), deck_id))
        db.execute('UPDATE decks SET updated=?, reviewed=?, progress=?, revision=revision+1 WHERE id=?',
                   (now(), len(p['seen']), json.dumps(progress), deck_id))
        return {'revision': row['revision'] + 1}

