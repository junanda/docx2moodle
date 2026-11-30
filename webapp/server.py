"""Web app: upload a Word quiz, review and fix the questions, download Moodle XML.

    python3 webapp/server.py            # http://127.0.0.1:8000
    python3 webapp/server.py --port 9000 --data ./data
    python3 webapp/server.py --desktop --port 0 --data DIR   # as run by the desktop app

Standard library only. Jobs, questions and images live in one SQLite file.
"""
import argparse
import io
import json
import logging
import os
import re
import sys
import threading
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'engine'))
sys.path.insert(0, str(ROOT))

from docx2moodle import DocxError, Question, Quiz, convert, image_notes, problems, to_cloze, to_moodle_xml  # noqa: E402
from docx2moodle.model import TYPES  # noqa: E402
from docx2moodle.render import html_to_text  # noqa: E402
from sanitize import clean_html  # noqa: E402
from store import Store, new_id  # noqa: E402

log = logging.getLogger('webapp')

MAX_UPLOAD = 25 * 1024 * 1024
MAX_IMAGE = 10 * 1024 * 1024
# Pictures added in the editor: only formats every browser and Moodle can show.
# SVG is left out on purpose, since it can carry script.
IMAGE_MAGIC = [(b'\x89PNG\r\n\x1a\n', 'image/png', '.png'), (b'\xff\xd8\xff', 'image/jpeg', '.jpg'),
               (b'GIF87a', 'image/gif', '.gif'), (b'GIF89a', 'image/gif', '.gif')]
STATIC = ROOT / 'static'
SAMPLE = ROOT.parent / 'engine' / 'examples' / 'sample-quiz.docx'
if getattr(sys, 'frozen', False):
    # Packed by PyInstaller for the desktop app: the files sit flat in the unpacked bundle.
    STATIC = Path(sys._MEIPASS) / 'static'
    SAMPLE = Path(sys._MEIPASS) / 'sample-quiz.docx'
NUMBERINGS = {'abc', 'ABCD', '123', 'none'}
CSP = ("default-src 'self'; script-src 'self'; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
TYPES_STATIC = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
                '.js': 'text/javascript; charset=utf-8', '.svg': 'image/svg+xml',
                '.woff2': 'font/woff2'}


class BadRequest(Exception):
    pass


# ---- conversion ------------------------------------------------------------

def run_conversion(store, job_id, data, category):
    try:
        quiz = convert(io.BytesIO(data), category=category or None)
    except DocxError as e:
        store.fail_job(job_id, f'This file could not be read: {e}.')
        return
    except Exception:
        log.exception('conversion of job %s crashed', job_id)
        store.fail_job(job_id, 'Something went wrong while reading this file. Try removing unusual objects '
                               '(charts, text boxes, grouped shapes) and upload it again.')
        return
    if not quiz.questions:
        store.fail_job(job_id, 'No questions were found. Number each question (1. 2. 3.) and letter its '
                               'options (a) b) c)); the formatting guide shows every layout that works.')
        return
    d = quiz.to_dict()
    mimes = d['images']
    for q in d['questions']:
        q['id'] = new_id(8)
        q['include'] = True
        # Image notes are worked out afresh on every read (see question_view), so they
        # go away once the picture is replaced; keep only the parser's own warnings.
        notes = image_notes(Question.from_dict(q), mimes)
        q['warnings'] = [w for w in q['warnings'] if w not in notes]
    store.finish_job(job_id, d, quiz.images)


# ---- views -----------------------------------------------------------------

# Fields added after a job was stored take their defaults, so older jobs still open.
DEFAULTS = {k: v for k, v in asdict(Question()).items() if k in ('case_sensitive', 'unit', 'distractors', 'items')}


def question_view(qd, mimes):
    q = Question.from_dict(qd)
    return {**DEFAULTS, **qd, 'problems': problems(q), 'image_notes': image_notes(q, mimes)}


def image_type(data):
    """(mime, extension) for a picture the editor may add, or None."""
    for magic, mime, ext in IMAGE_MAGIC:
        if data.startswith(magic):
            return mime, ext
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp', '.webp'
    return None


def job_summary(job):
    out = {k: job[k] for k in ('id', 'filename', 'category', 'status', 'error', 'created_at', 'updated_at')}
    qs = (job.get('quiz') or {}).get('questions', [])
    out['question_count'] = len(qs)
    out['included_count'] = sum(1 for q in qs if q.get('include', True))
    out['problem_count'] = sum(1 for q in qs if q.get('include', True) and problems(Question.from_dict(q)))
    mimes = (job.get('quiz') or {}).get('images', {})
    out['note_count'] = sum(1 for q in qs if q.get('warnings') or image_notes(Question.from_dict(q), mimes))
    return out


def job_detail(job):
    out = job_summary(job)
    quiz = job.get('quiz') or {'questions': [], 'images': {}, 'warnings': []}
    out['quiz'] = {**quiz, 'questions': [question_view(q, quiz['images']) for q in quiz['questions']]}
    return out


def _float(value, field):
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise BadRequest(f'{field} must be a number')


def _text(value, limit=2000):
    return str(value or '').strip()[:limit]


def clean_question(payload, existing):
    """Merge an edit from the review screen into a stored question, cleaning every field."""
    if not isinstance(payload, dict):
        raise BadRequest('expected a JSON object')
    d = dict(existing)
    qtype = payload.get('type', d.get('type'))
    if qtype not in TYPES:
        raise BadRequest(f'unknown question type "{qtype}"')
    d['type'] = qtype
    if 'stem_html' in payload:
        d['stem_html'] = clean_html(payload['stem_html'])
    if d['type'] == 'cloze':
        d['stem_html'] = to_cloze(d.get('stem_html', ''))[0]
    d['stem_text'] = html_to_text(d.get('stem_html', ''))
    if 'title' in payload:
        d['title'] = _text(payload['title'], 255)
    if not d.get('title'):
        d['title'] = (f"Q{d.get('number') or ''} " + ' '.join(d['stem_text'].split()[:10])).strip()[:255]
    if 'points' in payload:
        d['points'] = _float(payload['points'], 'points')
    for key in ('single', 'shuffle', 'include', 'case_sensitive'):
        if key in payload:
            d[key] = bool(payload[key])
    if 'answer_numbering' in payload:
        if payload['answer_numbering'] not in NUMBERINGS:
            raise BadRequest('answer numbering must be one of abc, ABCD, 123, none')
        d['answer_numbering'] = payload['answer_numbering']
    if 'choices' in payload:
        choices = payload['choices'] or []
        if not isinstance(choices, list) or len(choices) > 26:
            raise BadRequest('choices must be a list of at most 26 options')
        d['choices'] = []
        for c in choices:
            c = c if isinstance(c, dict) else {}
            h = clean_html(c.get('html'))
            d['choices'].append({'html': h, 'text': html_to_text(h), 'correct': bool(c.get('correct')),
                                 'feedback': clean_html(c.get('feedback'))})
    if 'true_answer' in payload:
        v = payload['true_answer']
        d['true_answer'] = None if v is None else bool(v)
    if 'answers' in payload:
        d['answers'] = [_text(a, 255) for a in (payload['answers'] or []) if _text(a)]
    for key in ('distractors', 'items'):
        if key in payload:
            values = payload[key] or []
            if not isinstance(values, list) or len(values) > 100:
                raise BadRequest(f'{key} must be a list of at most 100 entries')
            d[key] = [_text(v, 500) for v in values if _text(v)]
    if 'unit' in payload:
        d['unit'] = _text(payload['unit'], 30)
    if 'numeric' in payload:
        n = payload['numeric']
        if n is None:
            d['numeric'] = None
        elif isinstance(n, (list, tuple)) and len(n) == 2:
            d['numeric'] = [_float(n[0], 'answer'), _float(n[1], 'tolerance') or 0.0]
        else:
            raise BadRequest('numeric must be [answer, tolerance]')
    if 'pairs' in payload:
        pairs = payload['pairs'] or []
        if not isinstance(pairs, list):
            raise BadRequest('pairs must be a list')
        d['pairs'] = [[clean_html(p[0]), _text(p[1], 500)] for p in pairs
                      if isinstance(p, (list, tuple)) and len(p) == 2]
    for key in ('grader_info', 'general_feedback', 'correct_feedback', 'incorrect_feedback'):
        if key in payload:
            d[key] = clean_html(payload[key])
    if 'category' in payload:
        d['category'] = _text(payload['category'], 255) or None
    if 'tags' in payload:
        d['tags'] = [_text(t, 100) for t in (payload['tags'] or []) if _text(t)][:30]
    if 'warnings' in payload:
        d['warnings'] = [_text(w, 500) for w in (payload['warnings'] or [])]
    return d


# ---- HTTP ------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = 'docx2moodle'
    store = None  # set by make_server
    # Edits read a job's questions, change them and write them back; one at a time,
    # so that two quick autosaves cannot undo each other.
    edit_lock = threading.Lock()
    # The desktop app's window cannot download files the way a browser does, so there the
    # page asks the server to save them straight into this folder instead.
    downloads = None  # set by make_server in desktop mode
    app_version = None  # the desktop app's version, shown in the page footer

    routes = [
        ('GET', r'/api/jobs', 'list_jobs'),
        ('POST', r'/api/jobs', 'create_job'),
        ('GET', r'/api/jobs/(\w+)', 'get_job'),
        ('DELETE', r'/api/jobs/(\w+)', 'delete_job'),
        ('PUT', r'/api/jobs/(\w+)/questions/(\w+)', 'update_question'),
        ('POST', r'/api/jobs/(\w+)/questions/(\w+)/duplicate', 'duplicate_question'),
        ('DELETE', r'/api/jobs/(\w+)/questions/(\w+)', 'delete_question'),
        ('GET', r'/api/jobs/(\w+)/export\.xml', 'export'),
        ('POST', r'/api/jobs/(\w+)/save', 'save_xml'),
        ('POST', r'/api/sample/save', 'save_sample'),
        ('GET', r'/api/info', 'info'),
        ('POST', r'/api/jobs/(\w+)/images', 'upload_image'),
        ('GET', r'/api/jobs/(\w+)/images/([^/]+)', 'image'),
        ('GET', r'/sample-quiz\.docx', 'sample'),
        ('GET', r'/(|[\w.-]+\.(?:html|css|js|svg|woff2))', 'static'),
    ]

    def do_GET(self):
        self._dispatch('GET')

    def do_POST(self):
        self._dispatch('POST')

    def do_PUT(self):
        self._dispatch('PUT')

    def do_DELETE(self):
        self._dispatch('DELETE')

    def _dispatch(self, method):
        path = urlsplit(self.path).path
        allowed = False
        for m, pattern, name in self.routes:
            match = re.fullmatch(pattern, path)
            if not match:
                continue
            if m != method:
                allowed = True
                continue
            try:
                getattr(self, name)(*[unquote(g) for g in match.groups()])
            except BadRequest as e:
                self._json({'error': str(e)}, HTTPStatus.BAD_REQUEST)
            except Exception:
                log.exception('%s %s failed', method, path)
                self._json({'error': 'internal error'}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if allowed:
            self._json({'error': 'method not allowed'}, HTTPStatus.METHOD_NOT_ALLOWED)
        else:
            self._json({'error': 'not found'}, HTTPStatus.NOT_FOUND)

    # -- responses

    def _send(self, body, status=HTTPStatus.OK, ctype='application/json', headers=None):
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin')
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _json(self, data, status=HTTPStatus.OK):
        self._send(json.dumps(data).encode('utf-8'), status, 'application/json; charset=utf-8',
                   {'Cache-Control': 'no-store'})

    def _body(self, limit):
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise BadRequest('bad Content-Length')
        if length > limit:
            self.close_connection = True
            raise _TooLarge()
        return self.rfile.read(length) if length else b''

    def _json_body(self):
        try:
            return json.loads(self._body(1024 * 1024) or b'null')
        except json.JSONDecodeError:
            raise BadRequest('body is not valid JSON')

    def _job(self, job_id, need_done=False):
        job = self.store.get_job(job_id)
        if not job:
            self._json({'error': 'job not found'}, HTTPStatus.NOT_FOUND)
            return None
        if need_done and job['status'] != 'done':
            self._json({'error': f'job is {job["status"]}'}, HTTPStatus.CONFLICT)
            return None
        return job

    # -- routes

    def list_jobs(self):
        self._json({'jobs': [job_summary(j) for j in self.store.list_jobs()]})

    def create_job(self):
        filename = unquote(self.headers.get('X-Filename') or '').strip().replace('/', '_').replace('\\', '_')
        if not filename.lower().endswith('.docx'):
            raise BadRequest('Only Word .docx files can be converted. Open .doc files in Word and save them '
                             'as "Word Document (.docx)" first.')
        try:
            data = self._body(MAX_UPLOAD)
        except _TooLarge:
            self._json({'error': f'The file is larger than {MAX_UPLOAD // (1024 * 1024)} MB.'},
                       HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        if not data:
            raise BadRequest('The file is empty.')
        category = unquote(self.headers.get('X-Category') or '').strip()[:255]
        job_id = self.store.create_job(filename[:255], category or None)
        # Describe the job as accepted, before the conversion starts: on a fast machine it
        # can finish before this reply is written, and the reply would then vary.
        accepted = job_summary(self.store.get_job(job_id))
        threading.Thread(target=run_conversion, args=(self.store, job_id, data, category), daemon=True).start()
        self._json(accepted, HTTPStatus.ACCEPTED)

    def get_job(self, job_id):
        job = self._job(job_id)
        if job:
            self._json(job_detail(job))

    def delete_job(self, job_id):
        if self.store.delete_job(job_id):
            self._json({'deleted': job_id})
        else:
            self._json({'error': 'job not found'}, HTTPStatus.NOT_FOUND)

    def _edit_questions(self, job_id, qid, edit):
        with self.edit_lock:
            job = self._job(job_id, need_done=True)
            if not job:
                return
            quiz = job['quiz']
            qs = quiz['questions']
            idx = next((i for i, q in enumerate(qs) if q.get('id') == qid), None)
            if idx is None:
                self._json({'error': 'question not found'}, HTTPStatus.NOT_FOUND)
                return
            result, status = edit(qs, idx, quiz['images'])
            self.store.save_quiz(job_id, quiz)
        self._json(result, status)

    def update_question(self, job_id, qid):
        payload = self._json_body()

        def edit(qs, idx, mimes):
            qs[idx] = clean_question(payload, qs[idx])
            return question_view(qs[idx], mimes), HTTPStatus.OK
        self._edit_questions(job_id, qid, edit)

    def duplicate_question(self, job_id, qid):
        def edit(qs, idx, mimes):
            copy = json.loads(json.dumps(qs[idx]))
            copy['id'] = new_id(8)
            copy['title'] = (copy.get('title') or '') + ' (copy)'
            qs.insert(idx + 1, copy)
            return question_view(copy, mimes), HTTPStatus.CREATED
        self._edit_questions(job_id, qid, edit)

    def delete_question(self, job_id, qid):
        def edit(qs, idx, mimes):
            gone = qs.pop(idx)
            return {'deleted': gone['id']}, HTTPStatus.OK
        self._edit_questions(job_id, qid, edit)

    def _export(self, job_id):
        """(xml bytes, file name), or None after answering with why the export is refused."""
        job = self._job(job_id, need_done=True)
        if not job:
            return None
        chosen = [q for q in job['quiz']['questions'] if q.get('include', True)]
        if not chosen:
            self._json({'error': 'No questions are selected for export.', 'problems': []},
                       HTTPStatus.UNPROCESSABLE_ENTITY)
            return None
        blocked = []
        for q in chosen:
            found = problems(Question.from_dict(q))
            if found:
                blocked.append({'id': q['id'], 'number': q.get('number'), 'title': q.get('title'),
                                'problems': found})
        if blocked:
            self._json({'error': f'{len(blocked)} question(s) would be rejected by Moodle. Fix them or '
                                 'leave them out of the export.', 'problems': blocked},
                       HTTPStatus.UNPROCESSABLE_ENTITY)
            return None
        quiz = Quiz(questions=[Question.from_dict(q) for q in chosen], images=self.store.images(job_id))
        return to_moodle_xml(quiz).encode('utf-8'), Path(job['filename']).stem + '.xml'

    def export(self, job_id):
        found = self._export(job_id)
        if not found:
            return
        data, name = found
        self._send(data, ctype='application/xml; charset=utf-8', headers={
            'Content-Disposition': f"attachment; filename=\"{_ascii(name)}\"; filename*=UTF-8''{quote(name)}",
            'Cache-Control': 'no-store',
        })

    def info(self):
        info = {'desktop': self.downloads is not None}
        if self.app_version:
            info['version'] = self.app_version
        self._json(info)

    def _can_save(self):
        # A JSON body makes the browser ask first (CORS preflight), so a web page
        # elsewhere cannot make this app write files.
        if self.downloads is None or not self.headers.get('Content-Type', '').startswith('application/json'):
            self._json({'error': 'not found'}, HTTPStatus.NOT_FOUND)
            return False
        self._body(1024)
        return True

    def _save(self, data, name):
        path = _free_path(self.downloads, name)
        path.write_bytes(data)
        self._json({'name': path.name, 'path': str(path)})

    def save_xml(self, job_id):
        found = self._can_save() and self._export(job_id)
        if found:
            self._save(*found)

    def save_sample(self):
        if not self._can_save():
            return
        if not SAMPLE.exists():
            self._json({'error': 'sample not built; run engine/examples/make_sample.py'}, HTTPStatus.NOT_FOUND)
            return
        self._save(SAMPLE.read_bytes(), 'sample-quiz.docx')

    def upload_image(self, job_id):
        """Add a picture for the editor. The body is the image itself; X-Filename names it."""
        try:
            data = self._body(MAX_IMAGE)
        except _TooLarge:
            self._json({'error': f'The picture is larger than {MAX_IMAGE // (1024 * 1024)} MB.'},
                       HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        kind = image_type(data)
        if not kind:
            raise BadRequest('Use a PNG, JPG, GIF or WebP picture. For EMF or WMF pictures, save them as PNG '
                             'first (in Word: right-click the picture → Save as Picture).')
        mime, ext = kind
        stem = Path(unquote(self.headers.get('X-Filename') or '')).stem
        stem = re.sub(r'[^A-Za-z0-9_-]+', '-', stem).strip('-')[:40] or 'picture'
        name = f'{stem}-{new_id(6)}{ext}'
        with self.edit_lock:
            job = self._job(job_id, need_done=True)
            if not job:
                return
            self.store.add_image(job_id, name, mime, data)
            job['quiz']['images'][name] = mime
            self.store.save_quiz(job_id, job['quiz'])
        self._json({'name': name, 'mime': mime, 'src': f'@@PLUGINFILE@@/{quote(name)}'}, HTTPStatus.CREATED)

    def image(self, job_id, name):
        found = self.store.image(job_id, name)
        if not found:
            self._json({'error': 'image not found'}, HTTPStatus.NOT_FOUND)
            return
        data, mime = found
        self._send(data, ctype=mime, headers={'Content-Security-Policy': 'sandbox',
                                              'Cache-Control': 'private, max-age=86400'})

    def sample(self):
        if not SAMPLE.exists():
            self._json({'error': 'sample not built; run engine/examples/make_sample.py'}, HTTPStatus.NOT_FOUND)
            return
        self._send(SAMPLE.read_bytes(),
                   ctype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                   headers={'Content-Disposition': 'attachment; filename="sample-quiz.docx"'})

    def static(self, name):
        path = (STATIC / (name or 'index.html')).resolve()
        if path.parent != STATIC.resolve() or not path.is_file():
            self._json({'error': 'not found'}, HTTPStatus.NOT_FOUND)
            return
        headers = {'Cache-Control': 'no-cache'}
        if path.suffix == '.html':
            headers['Content-Security-Policy'] = CSP
            headers['X-Frame-Options'] = 'DENY'
        self._send(path.read_bytes(), ctype=TYPES_STATIC.get(path.suffix, 'application/octet-stream'),
                   headers=headers)

    def log_message(self, fmt, *args):
        log.info('%s %s', self.address_string(), fmt % args)


class _TooLarge(Exception):
    pass


def _ascii(name):
    return re.sub(r'[^A-Za-z0-9._ -]', '_', name)


def _free_path(folder, name):
    """folder/name, or "name (2).xml" and so on when that file already exists."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', name).strip(' .') or 'questions.xml'
    stem, ext = os.path.splitext(name)
    path, n = folder / name, 2
    while path.exists():
        path, n = folder / f'{stem} ({n}){ext}', n + 1
    return path


def downloads_folder():
    folder = Path.home() / 'Downloads'
    return folder if folder.is_dir() else Path.home()


def make_server(host, port, data_dir, downloads=None, app_version=None):
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    handler = type('BoundHandler', (Handler,), {'store': Store(str(data_dir / 'app.db')),
                                                 'downloads': Path(downloads) if downloads else None,
                                                 'app_version': app_version})
    return ThreadingHTTPServer((host, port), handler)


def _exit_when_stdin_closes():
    """The desktop app holds our stdin open; when it quits, or crashes, the pipe closes and we stop."""
    try:
        while sys.stdin.buffer.read(1024):
            pass
    finally:
        os._exit(0)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Word to Moodle XML web app')
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=8000)
    ap.add_argument('--data', default=str(ROOT / 'data'), help='folder for the SQLite database')
    ap.add_argument('--desktop', action='store_true',
                    help='run for the desktop app: save downloads to the Downloads folder, stop when stdin closes')
    ap.add_argument('--app-version', help='version of the desktop app, shown in the page footer')
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    httpd = make_server(args.host, args.port, args.data, downloads_folder() if args.desktop else None,
                        args.app_version)
    if args.desktop:
        threading.Thread(target=_exit_when_stdin_closes, daemon=True).start()
    # The desktop app reads the port from this line, so it must not wait in a buffer.
    print(f'Serving on http://{args.host}:{httpd.server_port}  (Ctrl+C to stop)', flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
