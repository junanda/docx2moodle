import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / 'engine'))

import server  # noqa: E402
from sanitize import clean_html  # noqa: E402
from tests.docx_builder import IMG, P, build_docx, png  # noqa: E402  (engine/tests)


class Client:
    def __init__(self, base):
        self.base = base

    def call(self, method, path, body=None, headers=None, raw=False):
        data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        if data is not None and not isinstance(body, bytes):
            req.add_header('Content-Type', 'application/json')
        try:
            with urllib.request.urlopen(req) as res:
                payload = res.read()
                return res.status, (payload if raw else json.loads(payload or b'null')), res.headers
        except urllib.error.HTTPError as e:
            payload = e.read()
            try:
                return e.code, json.loads(payload), e.headers
            except ValueError:
                return e.code, payload, e.headers

    def upload(self, data, filename='quiz.docx', category=''):
        return self.call('POST', '/api/jobs', data, {'X-Filename': quote(filename), 'X-Category': quote(category)})

    def wait(self, job_id):
        for _ in range(100):
            status, job, _ = self.call('GET', f'/api/jobs/{job_id}')
            if job['status'] != 'processing':
                return job
            time.sleep(0.05)
        raise AssertionError('job never finished')


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.httpd = server.make_server('127.0.0.1', 0, cls.tmp.name)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.c = Client(f'http://127.0.0.1:{cls.httpd.server_port}')

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def convert(self, blocks, **kw):
        status, job, _ = self.c.upload(build_docx(blocks), **kw)
        self.assertEqual(status, 202)
        self.assertEqual(job['status'], 'processing')
        return self.c.wait(job['id'])

    def test_upload_review_edit_export(self):
        job = self.convert([P('1. Colour of this dot? ', IMG('dot.png')), 'a) red*', 'b) blue',
                            '2. Discuss', 'a) part one', 'b) part two'], filename='Ujian Akhir.docx',
                           category='Week 1')
        self.assertEqual(job['status'], 'done')
        self.assertEqual(job['category'], 'Week 1')
        q1, q2 = job['quiz']['questions']
        self.assertEqual(q1['type'], 'multichoice')
        self.assertEqual(q1['problems'], [])
        self.assertTrue(q2['warnings'])  # kept as essay because nothing was marked
        self.assertEqual(q1['category'], 'Week 1')

        status, body, headers = self.c.call('GET', f"/api/jobs/{job['id']}/images/dot.png", raw=True)
        self.assertEqual(status, 200)
        self.assertEqual(headers['Content-Type'], 'image/png')
        self.assertTrue(body.startswith(b'\x89PNG'))

        # Turn question 2 into multiple choice with no answer: Moodle would refuse it.
        edit = {'type': 'multichoice', 'choices': [{'html': 'part one'}, {'html': 'part two'}]}
        status, saved, _ = self.c.call('PUT', f"/api/jobs/{job['id']}/questions/{q2['id']}", edit)
        self.assertEqual(status, 200)
        self.assertIn('no option is marked correct', saved['problems'])
        status, err, _ = self.c.call('GET', f"/api/jobs/{job['id']}/export.xml")
        self.assertEqual(status, 422)
        self.assertEqual(err['problems'][0]['id'], q2['id'])

        edit['choices'][1]['correct'] = True
        status, saved, _ = self.c.call('PUT', f"/api/jobs/{job['id']}/questions/{q2['id']}", edit)
        self.assertEqual(saved['problems'], [])

        status, xml, headers = self.c.call('GET', f"/api/jobs/{job['id']}/export.xml", raw=True)
        self.assertEqual(status, 200)
        self.assertIn("filename*=UTF-8''Ujian%20Akhir.xml", headers['Content-Disposition'])
        root = ET.fromstring(xml)
        self.assertEqual([q.get('type') for q in root.findall('question')], ['category', 'multichoice', 'multichoice'])
        self.assertEqual(root.find('question/category/text').text, '$course$/top/Week 1')
        self.assertIsNotNone(root.find('question/questiontext/file'))

        status, listing, _ = self.c.call('GET', '/api/jobs')
        self.assertIn(job['id'], [j['id'] for j in listing['jobs']])

    def test_edit_is_sanitized_and_cloze_converted(self):
        job = self.convert(['1. Capital of Peru?', 'Answer: Lima'])
        qid = job['quiz']['questions'][0]['id']
        status, saved, _ = self.c.call('PUT', f"/api/jobs/{job['id']}/questions/{qid}", {
            'type': 'cloze',
            'stem_html': '<div onclick="x()">The capital is <b>[[*Lima, Cusco]]</b></div><script>alert(1)</script>'
                         '<img src="https://evil.example/x.png">',
        })
        self.assertEqual(status, 200)
        self.assertEqual(saved['stem_html'], '<p>The capital is <strong>{1:MULTICHOICE:=Lima~Cusco}</strong></p>')
        self.assertEqual(saved['problems'], [])

    def test_edit_word_bank_and_ordering(self):
        job = self.convert(['1. Name it', 'Ans: x'])
        qid = job['quiz']['questions'][0]['id']
        path = f"/api/jobs/{job['id']}/questions/{qid}"
        status, q, _ = self.c.call('PUT', path, {'type': 'ddwtos', 'stem_html': '<p>[[on]] or [[off]]</p>',
                                                'distractors': ['up', '', 'down']})
        self.assertEqual(status, 200)
        self.assertEqual((q['problems'], q['distractors']), ([], ['up', 'down']))
        self.assertIn('[[on]]', q['stem_html'])  # gaps keep their words until export
        status, q, _ = self.c.call('PUT', path, {'type': 'ordering', 'items': ['first']})
        self.assertEqual(q['problems'], ['ordering needs at least 2 items'])
        status, q, _ = self.c.call('PUT', path, {'items': ['first', 'second'], 'stem_html': '<p>Order</p>'})
        self.assertEqual(q['problems'], [])
        status, xml, _ = self.c.call('GET', f"/api/jobs/{job['id']}/export.xml", raw=True)
        self.assertEqual(ET.fromstring(xml).find('question').get('type'), 'ordering')

    def test_exclude_question_from_export(self):
        job = self.convert(['1. a?', 'a) x*', 'b) y', '2. b?', 'a) x', 'b) y'])
        q2 = job['quiz']['questions'][1]
        self.c.call('PUT', f"/api/jobs/{job['id']}/questions/{q2['id']}",
                    {'type': 'multichoice', 'choices': [{'html': 'x'}, {'html': 'y'}]})
        self.assertEqual(self.c.call('GET', f"/api/jobs/{job['id']}/export.xml")[0], 422)
        self.c.call('PUT', f"/api/jobs/{job['id']}/questions/{q2['id']}", {'include': False})
        status, xml, _ = self.c.call('GET', f"/api/jobs/{job['id']}/export.xml", raw=True)
        self.assertEqual(status, 200)
        self.assertEqual(len(ET.fromstring(xml).findall('question')), 1)

    def test_duplicate_and_delete_question(self):
        job = self.convert(['1. a?', 'T* F'])
        jid, qid = job['id'], job['quiz']['questions'][0]['id']
        status, copy, _ = self.c.call('POST', f'/api/jobs/{jid}/questions/{qid}/duplicate')
        self.assertEqual(status, 201)
        self.assertNotEqual(copy['id'], qid)
        self.c.call('DELETE', f'/api/jobs/{jid}/questions/{qid}')
        _, after, _ = self.c.call('GET', f'/api/jobs/{jid}')
        self.assertEqual([q['id'] for q in after['quiz']['questions']], [copy['id']])

    def test_bad_inputs(self):
        status, err, _ = self.c.upload(b'hello', filename='notes.doc')
        self.assertEqual(status, 400)
        self.assertIn('.docx', err['error'])

        status, job, _ = self.c.upload(b'MIME-Version: 1.0 not a zip', filename='saved-as-web.docx')
        job = self.c.wait(job['id'])
        self.assertEqual(job['status'], 'failed')
        self.assertIn('not a .docx', job['error'])

        job = self.convert(['Just a title, no questions here'])
        self.assertEqual(job['status'], 'failed')
        self.assertIn('No questions', job['error'])

        status, _, _ = self.c.call('PUT', f"/api/jobs/{job['id']}/questions/nope", {'type': 'essay'})
        self.assertEqual(status, 409)
        ok = self.convert(['1. a?', 'T* F'])
        qid = ok['quiz']['questions'][0]['id']
        status, err, _ = self.c.call('PUT', f"/api/jobs/{ok['id']}/questions/{qid}", {'type': 'banana'})
        self.assertEqual(status, 400)
        status, err, _ = self.c.call('PUT', f"/api/jobs/{ok['id']}/questions/{qid}", {'points': 'lots'})
        self.assertEqual(status, 400)
        self.assertEqual(self.c.call('GET', '/api/jobs/missing')[0], 404)
        self.assertEqual(self.c.call('GET', '/..%2Fserver.py', raw=True)[0], 404)
        self.assertEqual(self.c.call('DELETE', '/api/jobs')[0], 405)

    def test_replace_unshowable_picture(self):
        job = self.convert([P('1. Solve ', IMG('eq.wmf')), 'a) 1*', 'b) 2', '3. Name it',
                            'a)', P(IMG('cat.png', linked=True)), 'b) dog*'])
        q1, q2 = job['quiz']['questions']
        self.assertEqual(len(q1['image_notes']), 1)
        self.assertIn('WMF', q1['image_notes'][0])
        self.assertEqual(q1['warnings'], [])  # the note is not stored twice
        self.assertIn('only linked', q2['image_notes'][0])
        self.assertEqual(self.c.call('GET', '/api/jobs')[1]['jobs'][0]['note_count'], 2)

        status, err, _ = self.c.call('POST', f"/api/jobs/{job['id']}/images", b'<svg onload="x()"/>',
                                     {'X-Filename': 'x.svg'})
        self.assertEqual(status, 400)
        self.assertIn('PNG', err['error'])

        status, img, _ = self.c.call('POST', f"/api/jobs/{job['id']}/images", png(),
                                     {'X-Filename': quote('Persamaan 1.png')})
        self.assertEqual(status, 201)
        self.assertRegex(img['name'], r'^Persamaan-1-\w{6}\.png$')
        status, body, headers = self.c.call('GET', f"/api/jobs/{job['id']}/images/{img['name']}", raw=True)
        self.assertEqual((status, headers['Content-Type']), (200, 'image/png'))

        status, saved, _ = self.c.call('PUT', f"/api/jobs/{job['id']}/questions/{q1['id']}",
                                       {'stem_html': f'<p>Solve <img src="{img["src"]}"></p>'})
        self.assertEqual(saved['image_notes'], [])
        _, xml, _ = self.c.call('GET', f"/api/jobs/{job['id']}/export.xml", raw=True)
        files = [f.get('name') for f in ET.fromstring(xml).iter('file')]
        self.assertIn(img['name'], files)
        self.assertNotIn('eq.wmf', files)  # only pictures still in use are written

        self.assertEqual(self.c.call('POST', '/api/jobs/missing/images', png())[0], 404)

    def test_delete_job_removes_images(self):
        job = self.convert([P('1. x ', IMG('a.png')), 'a) y*', 'b) z'])
        self.assertEqual(self.c.call('DELETE', f"/api/jobs/{job['id']}")[0], 200)
        self.assertEqual(self.c.call('GET', f"/api/jobs/{job['id']}/images/a.png")[0], 404)

    def test_static_pages(self):
        status, body, headers = self.c.call('GET', '/', raw=True)
        self.assertEqual(status, 200)
        self.assertIn(b'app.js', body)
        self.assertIn("script-src 'self'", headers['Content-Security-Policy'])
        for page in ('/app.js', '/app.css', '/guide.html', '/question-types.html', '/mathjax-config.js'):
            self.assertEqual(self.c.call('GET', page, raw=True)[0], 200, page)


class DesktopModeTest(unittest.TestCase):
    """In the desktop app the server saves downloads itself, into the Downloads folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.downloads = Path(self.tmp.name) / 'Downloads'
        self.downloads.mkdir()
        self.httpd = server.make_server('127.0.0.1', 0, Path(self.tmp.name) / 'data', downloads=self.downloads,
                                        app_version='1.2.3')
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.c = Client(f'http://127.0.0.1:{self.httpd.server_port}')

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def test_saves_xml_and_sample_to_downloads(self):
        self.assertEqual(self.c.call('GET', '/api/info')[1], {'desktop': True, 'version': '1.2.3'})
        status, job, _ = self.c.upload(build_docx(['1. Pick', 'a) yes*', 'b) no']), filename='Kuis 1.docx')
        job = self.c.wait(job['id'])
        for expected in ('Kuis 1.xml', 'Kuis 1 (2).xml'):
            status, saved, _ = self.c.call('POST', f"/api/jobs/{job['id']}/save", {})
            self.assertEqual((status, saved['name']), (200, expected))
        self.assertEqual(ET.parse(self.downloads / 'Kuis 1.xml').getroot().tag, 'quiz')
        if server.SAMPLE.exists():
            status, saved, _ = self.c.call('POST', '/api/sample/save', {})
            self.assertEqual((status, saved['name']), (200, 'sample-quiz.docx'))

    def test_refuses_saves_without_json_or_outside_desktop_mode(self):
        status, _, _ = self.c.call('POST', '/api/sample/save', b'')  # a plain cross-site form post
        self.assertEqual(status, 404)
        httpd = server.make_server('127.0.0.1', 0, Path(self.tmp.name) / 'web')
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            web = Client(f'http://127.0.0.1:{httpd.server_port}')
            self.assertEqual(web.call('GET', '/api/info')[1], {'desktop': False})
            self.assertEqual(web.call('POST', '/api/sample/save', {})[0], 404)
        finally:
            httpd.shutdown()
            httpd.server_close()
        self.assertEqual(list(self.downloads.iterdir()), [])


class SanitizeTest(unittest.TestCase):
    def test_keeps_question_markup(self):
        html = ('<p>H<sub>2</sub>O is <b>water</b> <i>x</i><sup>2</sup> <code>a&lt;b</code></p>'
                '<img src="@@PLUGINFILE@@/a.png" alt="dot" onerror="x()">'
                '<table border="1"><tbody><tr><td colspan="2" style="color:red">1</td></tr></tbody></table>')
        self.assertEqual(clean_html(html),
                         '<p>H<sub>2</sub>O is <strong>water</strong> <em>x</em><sup>2</sup> <code>a&lt;b</code></p>'
                         '<img src="@@PLUGINFILE@@/a.png" alt="dot">'
                         '<table border="1"><tbody><tr><td colspan="2">1</td></tr></tbody></table>')

    def test_drops_dangerous_markup(self):
        self.assertEqual(clean_html('<p>ok<script>bad()</script></p><style>p{}</style><a href="javascript:x">link</a>'),
                         '<p>ok</p>link')
        self.assertEqual(clean_html('<img src="data:image/png;base64,xx">'), '')
        self.assertEqual(clean_html('<p><br></p>'), '')
        self.assertEqual(clean_html('<p>unclosed <strong>bold'), '<p>unclosed <strong>bold</strong></p>')


if __name__ == '__main__':
    unittest.main()
