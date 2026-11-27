"""Run helpers: slicing runs by text offset, and turning runs into HTML or text."""
import html
import re
from dataclasses import replace
from urllib.parse import quote

from .docx_reader import MISSING_IMAGE, OBJ, Paragraph, Table

IMAGE_SRC = '@@PLUGINFILE@@/'


def plain(runs):
    return ''.join(r.plain for r in runs)


def slice_runs(runs, start, end=None):
    """The runs covering characters [start, end) of plain(runs)."""
    out, pos = [], 0
    for r in runs:
        a, b = pos, pos + len(r.plain)
        pos = b
        if end is not None and a >= end:
            break
        if b <= start:
            continue
        if r.is_object:
            out.append(r)
            continue
        lo = max(start, a) - a
        hi = (min(end, b) if end is not None else b) - a
        if hi > lo:
            out.append(replace(r, text=r.text[lo:hi]))
    return out


def trim_runs(runs):
    runs = list(runs)
    while runs and not runs[0].is_object and not runs[0].text.strip():
        runs.pop(0)
    while runs and not runs[-1].is_object and not runs[-1].text.strip():
        runs.pop()
    if runs and not runs[0].is_object:
        runs[0] = replace(runs[0], text=runs[0].text.lstrip())
    if runs and not runs[-1].is_object:
        runs[-1] = replace(runs[-1], text=runs[-1].text.rstrip())
    return runs


def _fmt(r):
    return (r.bold, r.italic, r.underline, r.sup, r.sub, r.code)


def _merge(runs):
    out = []
    for r in runs:
        if out and not r.is_object and not out[-1].is_object and _fmt(r) == _fmt(out[-1]):
            out[-1] = replace(out[-1], text=out[-1].text + r.text)
        else:
            out.append(r)
    return out


def runs_to_html(runs, drop_bold=False):
    parts = []
    for r in _merge(trim_runs(runs)):
        if r.image:
            parts.append(f'<img src="{IMAGE_SRC}{quote(r.image)}" alt="">')
            continue
        if r.linked:
            parts.append(html.escape(MISSING_IMAGE.format(r.linked), quote=False))
            continue
        if r.math is not None:
            tex = f'$${r.math}$$' if r.math_display else f'\\({r.math}\\)'
            parts.append(html.escape(tex, quote=False))
            continue
        s = html.escape(r.text.replace('\t', ' '), quote=False)
        if not s:
            continue
        if r.code:
            s = f'<code>{s}</code>'
        if r.sup:
            s = f'<sup>{s}</sup>'
        if r.sub:
            s = f'<sub>{s}</sub>'
        if r.underline:
            s = f'<u>{s}</u>'
        if r.italic:
            s = f'<em>{s}</em>'
        if r.bold and not drop_bold:
            s = f'<strong>{s}</strong>'
        parts.append(s)
    return ''.join(parts)


def runs_to_text(runs):
    out = []
    for r in runs:
        if r.image:
            continue
        if r.linked:
            out.append(MISSING_IMAGE.format(r.linked))
            continue
        out.append(r.math if r.math is not None else r.text)
    return ' '.join(''.join(out).split())


def para_html(p):
    body = runs_to_html(p.runs)
    if p.label:
        body = f'{html.escape(p.label)} {body}'
    return body


def table_to_html(t):
    rows = []
    for row in t.rows:
        cells = ''.join('<td>' + '<br>'.join(para_html(p) for p in cell) + '</td>' for cell in row)
        rows.append(f'<tr>{cells}</tr>')
    return '<table border="1" cellpadding="4"><tbody>' + ''.join(rows) + '</tbody></table>'


def blocks_to_html(blocks):
    parts = []
    for b in blocks:
        if isinstance(b, Table):
            parts.append(table_to_html(b))
        else:
            h = para_html(b)
            if h:
                parts.append(f'<p>{h}</p>')
    return ''.join(parts)


def block_text(b):
    if isinstance(b, Table):
        return ' '.join(runs_to_text(p.runs) for row in b.rows for cell in row for p in cell)
    return ((b.label + ' ') if b.label else '') + runs_to_text(b.runs)


def blocks_to_text(blocks):
    return ' '.join(t for t in (block_text(b) for b in blocks) if t).strip()


def html_to_text(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', s)).split())


def only_objects(p):
    """True for a paragraph that holds only images or equations."""
    t = p.text.strip()
    return bool(t) and set(t) == {OBJ}


def is_paragraph(b):
    return isinstance(b, Paragraph)


GAP_RE = re.compile(r'\[\[(.+?)\]\]', re.S)


def gap_answer(inner):
    """(answer, extra wrong words) for the inside of one [[...]] gap.

    [[Jakarta]] is a gap whose answer is Jakarta. [[*Jakarta, Bandung]], the cloze
    drop-down form, also works: the starred word is the answer, the rest are extras.
    """
    text = html.unescape(re.sub(r'<[^>]+>', '', inner)).strip()
    opts = [o.strip() for o in (text.split('|||') if '|||' in text else text.split(','))]
    starred = [o for o in opts if o.startswith('*') or o.endswith('*')]
    if not starred:
        return text, []
    return starred[0].strip('*').strip(), [o.strip('*').strip() for o in opts if o not in starred[:1] and o.strip('*').strip()]


def gaps(stem_html):
    """Every gap in a gap-type question's text, in order, as (answer, extras)."""
    return [gap_answer(m.group(1)) for m in GAP_RE.finditer(stem_html or '')]
