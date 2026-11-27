"""SQLite storage for conversion jobs, their questions and their images."""
import json
import secrets
import sqlite3
import time
from contextlib import closing

SCHEMA = '''
create table if not exists jobs (
    id            text primary key,
    filename      text not null,
    category      text,
    status        text not null check (status in ('processing', 'done', 'failed')),
    error         text,
    quiz_json     text,
    created_at    real not null,
    updated_at    real not null
);
create index if not exists jobs_created on jobs (created_at desc);
create table if not exists images (
    job_id  text not null references jobs (id) on delete cascade,
    name    text not null,
    mime    text not null,
    data    blob not null,
    primary key (job_id, name)
);
'''


def new_id(n=10):
    return secrets.token_urlsafe(n)[:n].replace('-', 'x').replace('_', 'y')


class Store:
    def __init__(self, path):
        self.path = path
        with closing(self._conn()) as db, db:
            db.executescript(SCHEMA)

    def _conn(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('pragma foreign_keys = on')
        return db

    def create_job(self, filename, category=None):
        job_id, now = new_id(), time.time()
        with closing(self._conn()) as db, db:
            db.execute('insert into jobs (id, filename, category, status, created_at, updated_at) '
                       'values (?, ?, ?, ?, ?, ?)', (job_id, filename, category, 'processing', now, now))
        return job_id

    def finish_job(self, job_id, quiz, images):
        with closing(self._conn()) as db, db:
            db.executemany('insert or replace into images (job_id, name, mime, data) values (?, ?, ?, ?)',
                           [(job_id, name, mime, data) for name, (data, mime) in images.items()])
            db.execute('update jobs set status = ?, quiz_json = ?, error = null, updated_at = ? where id = ?',
                       ('done', json.dumps(quiz), time.time(), job_id))

    def fail_job(self, job_id, error):
        with closing(self._conn()) as db, db:
            db.execute('update jobs set status = ?, error = ?, updated_at = ? where id = ?',
                       ('failed', error, time.time(), job_id))

    def list_jobs(self, limit=200):
        with closing(self._conn()) as db:
            rows = db.execute('select * from jobs order by created_at desc limit ?', (limit,)).fetchall()
        return [self._row(r) for r in rows]

    def get_job(self, job_id):
        with closing(self._conn()) as db:
            row = db.execute('select * from jobs where id = ?', (job_id,)).fetchone()
        return self._row(row) if row else None

    def save_quiz(self, job_id, quiz):
        with closing(self._conn()) as db, db:
            db.execute('update jobs set quiz_json = ?, updated_at = ? where id = ?',
                       (json.dumps(quiz), time.time(), job_id))

    def images(self, job_id):
        with closing(self._conn()) as db:
            rows = db.execute('select name, mime, data from images where job_id = ?', (job_id,)).fetchall()
        return {r['name']: (r['data'], r['mime']) for r in rows}

    def add_image(self, job_id, name, mime, data):
        with closing(self._conn()) as db, db:
            db.execute('insert into images (job_id, name, mime, data) values (?, ?, ?, ?)',
                       (job_id, name, mime, data))

    def image(self, job_id, name):
        with closing(self._conn()) as db:
            row = db.execute('select mime, data from images where job_id = ? and name = ?',
                             (job_id, name)).fetchone()
        return (row['data'], row['mime']) if row else None

    def delete_job(self, job_id):
        with closing(self._conn()) as db, db:
            return db.execute('delete from jobs where id = ?', (job_id,)).rowcount > 0

    @staticmethod
    def _row(r):
        d = dict(r)
        d['quiz'] = json.loads(d.pop('quiz_json')) if d.get('quiz_json') else None
        return d
