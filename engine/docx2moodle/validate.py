"""What Moodle would refuse on import, checked before we write the file.

Moodle stops the whole import at the first bad question, so these problems
block an export. Parser warnings and image notes, by contrast, are notes for a
person to read: the file still imports, but something will look wrong.
"""
import html
import posixpath
import re
from urllib.parse import unquote

from .docx_reader import MISSING_IMAGE
from .model import TYPES
from .render import gaps, html_to_text

CLOZE_CODE_RE = re.compile(
    r'\{\d*:(?:SHORTANSWER|SA|MW|SHORTANSWER_C|SAC|MWC|NUMERICAL|NM|MULTICHOICE|MC|MULTICHOICE_V|MCV|'
    r'MULTICHOICE_H|MCH|MULTIRESPONSE|MR|MULTIRESPONSE_H|MRH|MULTICHOICE_S|MCS|MULTICHOICE_VS|MCVS|'
    r'MULTICHOICE_HS|MCHS|MULTIRESPONSE_S|MRS|MULTIRESPONSE_HS|MRHS):')


def problems(q):
    """Reasons Moodle would reject this question; empty when it imports cleanly."""
    out = []
    if q.type not in TYPES:
        return [f'unknown question type "{q.type}"']
    if not html_to_text(q.stem_html) and '<img' not in q.stem_html:
        out.append('question text is empty')
    if q.type != 'cloze' and (q.points is None or q.points < 0):
        out.append('points must be 0 or more')
    if q.type == 'multichoice':
        if len(q.choices) < 2:
            out.append('needs at least 2 options')
        if any(not html_to_text(c.html) and '<img' not in c.html for c in q.choices):
            out.append('an option is empty')
        right = sum(c.correct for c in q.choices)
        if right == 0:
            out.append('no option is marked correct')
        elif q.single and right > 1:
            out.append(f'{right} options are marked correct but only one answer is allowed')
    elif q.type == 'truefalse':
        if q.true_answer is None:
            out.append('choose True or False as the answer')
    elif q.type == 'shortanswer':
        if not [a for a in q.answers if str(a).strip()]:
            out.append('add at least one accepted answer')
    elif q.type == 'numerical':
        if q.numeric is None or q.numeric[0] is None:
            out.append('add the numeric answer')
        elif q.numeric[1] is not None and q.numeric[1] < 0:
            out.append('tolerance must be 0 or more')
    elif q.type == 'matching':
        prompts = [p for p in q.pairs if html_to_text(p[0]) or '<img' in p[0]]
        answers = {str(p[1]).strip() for p in q.pairs if str(p[1]).strip()}
        if len(prompts) < 2 or len(answers) < 3:
            out.append('matching needs at least 2 prompts and 3 answers')
        if any((html_to_text(p[0]) or '<img' in p[0]) and not str(p[1]).strip() for p in q.pairs):
            out.append('a prompt has no matching answer')
    elif q.type in ('gapselect', 'ddwtos'):
        found = gaps(q.stem_html)
        if not found:
            out.append('no gaps found; write each gap as [[answer]]')
        elif any(not answer for answer, _ in found):
            out.append('a gap is empty')
    elif q.type == 'ordering':
        if len([x for x in q.items if str(x).strip()]) < 2:
            out.append('ordering needs at least 2 items')
    elif q.type == 'cloze':
        if not CLOZE_CODE_RE.search(html_to_text(q.stem_html)):
            out.append('no blanks found; write them as [[answer]] or {1:SHORTANSWER:=answer}')
    return out


# What browsers, and so Moodle, can display. EMF and WMF (old equations, Visio,
# pastes from Excel) and TIFF travel in the file but show as a blank box.
SHOWABLE = {'image/png', 'image/jpeg', 'image/gif', 'image/webp', 'image/bmp', 'image/svg+xml'}
IMG_SRC_RE = re.compile(r'<img[^>]*?\ssrc="@@PLUGINFILE@@/([^"]+)"')
MISSING_RE = re.compile(re.escape(MISSING_IMAGE).replace(r'\{\}', r'([^\]]*)'))


def _html_parts(q):
    yield q.stem_html
    for c in q.choices:
        yield c.html
        yield c.feedback
    for prompt, _ in q.pairs:
        yield prompt
    yield from (q.grader_info, q.general_feedback, q.correct_feedback, q.incorrect_feedback)


def image_notes(q, mimes):
    """Pictures in this question that students would not see. mimes maps image names to MIME types."""
    out = []
    for part in _html_parts(q):
        part = part or ''
        for name in IMG_SRC_RE.findall(part):
            name = unquote(html.unescape(name))
            mime = mimes.get(name)
            if mime is None:
                note = f'picture "{name}" is missing from this conversion; add it again'
            elif mime not in SHOWABLE:
                kind = posixpath.splitext(name)[1].lstrip('.').upper() or mime
                note = (f'picture "{name}" is {kind}, which browsers and Moodle cannot show. Replace it with '
                        'a PNG or JPG (an old equation: retype it with Insert → Equation)')
            else:
                continue
            if note not in out:
                out.append(note)
        for name in MISSING_RE.findall(html.unescape(part)):
            note = (f'picture "{name}" is only linked from the Word file, not saved in it, so it was left '
                    'out. Insert it again in Word (Insert → Pictures) or add it here')
            if note not in out:
                out.append(note)
    return out
