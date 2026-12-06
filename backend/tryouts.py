"""Sesi tryout, batas waktu, penilaian, dan template milik profil browser."""
import json
import time
import uuid

from .library import Conflict, connection


def now_ms():
    return time.time_ns() // 1_000_000


def initialize():
    with connection() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS exam_templates (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE,
                minutes INTEGER, UNIQUE(owner, name)
            );
            CREATE TABLE IF NOT EXISTS exam_attempts (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, deck_id TEXT NOT NULL REFERENCES decks(id),
                started INTEGER NOT NULL, deadline INTEGER, finished INTEGER, reason TEXT,
                template_name TEXT, minutes INTEGER, keys TEXT NOT NULL, answers TEXT NOT NULL,
                position INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 0,
                result TEXT
            );
            CREATE UNIQUE INDEX IF NOT EXISTS active_exam
                ON exam_attempts(owner, deck_id) WHERE finished IS NULL;
            CREATE INDEX IF NOT EXISTS exam_history ON exam_attempts(owner, deck_id, started DESC);
        """)


def duration(data):
    if not isinstance(data, dict) or 'minutes' not in data:
        raise ValueError('Pilih durasi atau opsi tanpa timer.')
    value = data['minutes']
    if value is not None and (type(value) is not int or not 1 <= value <= 1440):
        raise ValueError('Isi durasi antara 1 dan 1.440 menit.')
    return value


def templates(owner):
    with connection() as db:
        return [dict(row) for row in db.execute(
            'SELECT id,name,minutes FROM exam_templates WHERE owner=? ORDER BY name', (owner,))]


def save_template(owner, data):
    minutes = duration(data)
    name = data.get('name')
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError('Isi nama template dengan 1–80 karakter.')
    name = name.strip()
    with connection() as db:
        db.execute("""INSERT INTO exam_templates(id,owner,name,minutes) VALUES (?,?,?,?)
                      ON CONFLICT(owner,name) DO UPDATE SET minutes=excluded.minutes""",
                   (uuid.uuid4().hex, owner, name, minutes))
        row = db.execute('SELECT id,name,minutes FROM exam_templates WHERE owner=? AND name=?',
                         (owner, name)).fetchone()
        return dict(row)


def grade(keys, answers):
    correct = wrong = blank = excluded = 0
    for key, answer in zip(keys, answers):
        if not key:
            excluded += 1
        elif not answer:
            blank += 1
        elif answer == key:
            correct += 1
        else:
            wrong += 1
    graded = correct + wrong + blank
    return dict(correct=correct, wrong=wrong, blank=blank, excluded=excluded, graded=graded,
                score=round(100 * correct / graded, 2) if graded else None)


def finish(db, row, at, reason):
    result = grade(json.loads(row['keys']), json.loads(row['answers']))
    db.execute("""UPDATE exam_attempts SET finished=?, reason=?, result=?, revision=revision+1
                  WHERE id=? AND finished IS NULL""", (at, reason, json.dumps(result), row['id']))


def expire_deck(db, owner, deck_id):
    row = db.execute("""SELECT * FROM exam_attempts WHERE owner=? AND deck_id=?
                        AND finished IS NULL AND deadline<=?""", (owner, deck_id, now_ms())).fetchone()
    if row:
        finish(db, row, row['deadline'], 'expired')


def deck_info(db, owner, deck_id):
    row = db.execute('SELECT id,title,total,reviewed FROM decks WHERE owner=? AND id=?',
                     (owner, deck_id)).fetchone()
    if not row:
        raise KeyError
    return dict(row)


def deck_questions(db, deck_id):
    return json.loads(db.execute('SELECT questions FROM contents WHERE id=?', (deck_id,)).fetchone()[0])


def modes(owner, deck_id, count_keys=False):
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        deck = deck_info(db, owner, deck_id)
        if count_keys:
            deck['gradable'] = sum(bool(q['key']) for q in deck_questions(db, deck_id))
        expire_deck(db, owner, deck_id)
        history = []
        active = None
        for row in db.execute("""SELECT id,started,finished,reason,template_name,minutes,answers,result
                                 FROM exam_attempts WHERE owner=? AND deck_id=? ORDER BY started DESC, rowid DESC""",
                              (owner, deck_id)):
            if row['finished'] is None:
                active = {'id': row['id'], 'answered': sum(bool(a) for a in json.loads(row['answers']))}
            else:
                history.append(dict(id=row['id'], finished=row['finished'], reason=row['reason'],
                                    templateName=row['template_name'], minutes=row['minutes'],
                                    score=json.loads(row['result'])['score']))
        return {**deck, 'active': active, 'history': history}


def start(owner, deck_id, data):
    if not isinstance(data, dict):
        raise ValueError('Pengaturan tryout tidak valid.')
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        deck_info(db, owner, deck_id)
        expire_deck(db, owner, deck_id)
        existing = db.execute('SELECT id FROM exam_attempts WHERE owner=? AND deck_id=? AND finished IS NULL',
                              (owner, deck_id)).fetchone()
        if existing:
            return {'id': existing['id']}
        template_name = None
        if data.get('templateId') is not None:
            if not isinstance(data['templateId'], str):
                raise ValueError('Template tidak valid.')
            tpl = db.execute('SELECT name,minutes FROM exam_templates WHERE id=? AND owner=?',
                             (data['templateId'], owner)).fetchone()
            if not tpl:
                raise ValueError('Template tidak tersedia di profil ini.')
            template_name, minutes = tpl['name'], tpl['minutes']
        else:
            minutes = duration(data)
        keys = [q['key'] for q in deck_questions(db, deck_id)]
        if not any(keys):
            raise ValueError('Paket ini belum memiliki kunci. Isi kunci lewat mode Flashcard sebelum memulai tryout.')
        exam_id, started = uuid.uuid4().hex, now_ms()
        deadline = started + minutes * 60_000 if minutes is not None else None
        db.execute("""INSERT INTO exam_attempts
                      (id,owner,deck_id,started,deadline,template_name,minutes,keys,answers)
                      VALUES (?,?,?,?,?,?,?,?,?)""",
                   (exam_id, owner, deck_id, started, deadline, template_name, minutes,
                    json.dumps(keys), json.dumps([''] * len(keys))))
        return {'id': exam_id}


def attempt_row(db, owner, exam_id):
    row = db.execute("""SELECT a.*, d.title FROM exam_attempts a JOIN decks d ON d.id=a.deck_id
                        WHERE a.id=? AND a.owner=?""", (exam_id, owner)).fetchone()
    if not row:
        raise KeyError
    return row


def live_row(db, owner, exam_id):
    row = attempt_row(db, owner, exam_id)
    if row['finished'] is None and row['deadline'] is not None and now_ms() >= row['deadline']:
        finish(db, row, row['deadline'], 'expired')
        row = attempt_row(db, owner, exam_id)
    return row


def state(row):
    data = dict(id=row['id'], deckId=row['deck_id'], title=row['title'], started=row['started'],
                deadline=row['deadline'], finished=row['finished'], reason=row['reason'],
                templateName=row['template_name'], minutes=row['minutes'], revision=row['revision'],
                position=row['position'], answers=json.loads(row['answers']), serverNow=now_ms())
    if row['finished'] is not None:
        data.update(result=json.loads(row['result']), keys=json.loads(row['keys']))
    return data


def get(owner, exam_id, include_questions=True):
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row = live_row(db, owner, exam_id)
        data = state(row)
        if include_questions:
            questions = deck_questions(db, row['deck_id'])
            for q in questions:
                q.pop('key', None)
            data['questions'] = questions
        return data


def update(owner, exam_id, data, submit=False):
    if not isinstance(data, dict) or type(data.get('revision')) is not int:
        raise ValueError('Versi jawaban tidak valid.')
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row = live_row(db, owner, exam_id)
        if row['finished'] is not None:
            return state(row)
        if submit:
            if row['revision'] != data['revision']:
                raise Conflict
            finish(db, row, now_ms(), 'submitted')
        else:
            saved = json.loads(row['answers'])
            answers, position = data.get('answers'), data.get('position')
            if (not isinstance(answers, list) or len(answers) != len(saved) or
                    any(a not in ('', 'A', 'B', 'C', 'D', 'E') for a in answers) or
                    type(position) is not int or not 0 <= position < len(saved)):
                raise ValueError('Jawaban atau posisi soal tidak valid.')
            if answers == saved and position == row['position']:
                return state(row)
            if row['revision'] != data['revision']:
                raise Conflict
            db.execute('UPDATE exam_attempts SET answers=?,position=?,revision=revision+1 WHERE id=?',
                       (json.dumps(answers), position, exam_id))
        return state(attempt_row(db, owner, exam_id))
