# docx2moodle web app

Upload a Word quiz, review and fix the questions, download Moodle XML. It uses the Python standard library only (3.10+) and needs no install or build step.

```
python3 webapp/server.py                 # http://127.0.0.1:8000
python3 webapp/server.py --port 9000 --data /path/to/data
cd webapp && python3 -m unittest discover -s tests
```

| file | job |
| --- | --- |
| `server.py` | HTTP routes, the background conversion thread, cleaning question edits, the export gate |
| `store.py` | SQLite: `jobs` (one row per upload, with the questions stored as JSON) and `images` |
| `sanitize.py` | an allow-list for edited HTML (scripts, handlers and outside images are removed) |
| `static/` | the single-page UI (`app.js`), styles, the formatting guide, MathJax (bundled, with its config) and the font files |

## API

| method | path | notes |
| --- | --- | --- |
| GET | `/api/jobs` | list with question and problem counts |
| POST | `/api/jobs` | the request body is the .docx itself. Headers: `X-Filename` (required, URL-encoded) and `X-Category`. Returns 202; the job then goes processing → done or failed. |
| GET | `/api/jobs/{id}` | the job with its questions; each question carries `problems` (what Moodle would reject) and `image_notes` (pictures students would not see: EMF/WMF/TIFF, linked-only or missing) |
| DELETE | `/api/jobs/{id}` | also removes its images |
| PUT | `/api/jobs/{id}/questions/{qid}` | a partial edit. HTML is sanitized, and `[[...]]` blanks become cloze codes. |
| POST | `/api/jobs/{id}/questions/{qid}/duplicate` | |
| DELETE | `/api/jobs/{id}/questions/{qid}` | |
| GET | `/api/jobs/{id}/export.xml` | 422 with a list of problems if any included question would be rejected by Moodle |
| POST | `/api/jobs/{id}/images` | adds a picture for the editor. The body is the image (PNG, JPG, GIF or WebP, up to 10 MB); `X-Filename` names it. Returns its `src` to put in an `<img>`. |
| GET | `/api/jobs/{id}/images/{name}` | |

## Not built yet

There are no accounts, quotas or payments. Anyone who can reach the server can see every job, so run it on localhost or behind your own login until `/replica-backend` adds auth.
