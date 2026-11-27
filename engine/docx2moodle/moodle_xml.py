"""Writes a Quiz as Moodle XML (https://docs.moodle.org/en/Moodle_XML_format).

Images travel inside the file as base64 <file> elements referenced by
@@PLUGINFILE@@, so the import needs nothing else.
"""
import base64
import re
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from .render import GAP_RE, IMAGE_SRC, gap_answer, gaps

PLUGIN_RE = re.compile(re.escape(IMAGE_SRC) + r'([^"\'\s>]+)')


def to_moodle_xml(quiz):
    root = ET.Element('quiz')
    current = None
    for q in quiz.questions:
        if q.category and q.category != current:
            cat = ET.SubElement(root, 'question', type='category')
            _text(cat, 'category', '$course$/top/' + q.category.strip().strip('/'))
            current = q.category
        _question(root, q, quiz.images)
    ET.indent(root, '  ')
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding='unicode') + '\n'


def _text(parent, tag, value, html=False, images=None, **attrs):
    el = ET.SubElement(parent, tag, **attrs)
    if html:
        el.set('format', 'html')
    ET.SubElement(el, 'text').text = value or ''
    if images is not None and value:
        for ref in dict.fromkeys(PLUGIN_RE.findall(value)):
            name = unquote(ref)
            if name in images:
                f = ET.SubElement(el, 'file', name=name, path='/', encoding='base64')
                f.text = base64.b64encode(images[name][0]).decode('ascii')
    return el


def _value(parent, tag, value):
    ET.SubElement(parent, tag).text = str(value)


def _num(x):
    return f'{x:.7f}'.rstrip('0').rstrip('.') or '0'


def _fraction(n):
    return _num(100 / n) if n else '0'


def _question(root, q, images):
    el = ET.SubElement(root, 'question', type=q.type)
    _text(el, 'name', q.title)
    stem = q.stem_html
    if q.type in ('gapselect', 'ddwtos'):
        stem, q = _numbered_gaps(q)
    _text(el, 'questiontext', stem, html=True, images=images)
    _text(el, 'generalfeedback', q.general_feedback, html=True, images=images)
    if q.type != 'cloze':
        _value(el, 'defaultgrade', _num(q.points))
    penalty = '0' if q.type in ('essay', 'description', 'truefalse') else '0.3333333'
    _value(el, 'penalty', penalty)
    _value(el, 'hidden', 0)
    _value(el, 'idnumber', '')
    getattr(_Types, q.type)(el, q, images)
    if q.tags:
        tags = ET.SubElement(el, 'tags')
        for t in q.tags:
            _text(tags, 'tag', t)


def _combined_feedback(el, q, images):
    _text(el, 'correctfeedback', q.correct_feedback, html=True, images=images)
    _text(el, 'partiallycorrectfeedback', '', html=True)
    _text(el, 'incorrectfeedback', q.incorrect_feedback, html=True, images=images)
    ET.SubElement(el, 'shownumcorrect')


def _words(q):
    """The word bank of a gap question: each gap's answer, then the extra wrong words, no repeats."""
    words = []
    for answer, extras in gaps(q.stem_html):
        if answer not in words:
            words.append(answer)
    for answer, extras in gaps(q.stem_html):
        words += [w for w in extras if w not in words]
    words += [w.strip() for w in q.distractors if w.strip() and w.strip() not in words]
    return words


def _numbered_gaps(q):
    """Moodle writes gaps as [[1]] [[2]], numbers into the word bank; ours hold the answer itself."""
    words = _words(q)
    stem = GAP_RE.sub(lambda m: f'[[{words.index(gap_answer(m.group(1))[0]) + 1}]]', q.stem_html)
    return stem, q


class _Types:
    @staticmethod
    def multichoice(el, q, images):
        _value(el, 'single', 'true' if q.single else 'false')
        _value(el, 'shuffleanswers', 'true' if q.shuffle else 'false')
        _value(el, 'answernumbering', q.answer_numbering)
        _value(el, 'showstandardinstruction', 0)
        _combined_feedback(el, q, images)
        right = sum(c.correct for c in q.choices)
        wrong = len(q.choices) - right
        for c in q.choices:
            if c.correct:
                fraction = _fraction(right)
            elif q.single:
                fraction = '0'
            else:
                # Ticking everything should score zero on a multiple response question.
                fraction = '-' + _fraction(wrong) if wrong else '0'
            ans = _text(el, 'answer', c.html, html=True, images=images, fraction=fraction)
            _text(ans, 'feedback', c.feedback, html=True)

    @staticmethod
    def truefalse(el, q, images):
        for value in (True, False):
            ans = _text(el, 'answer', 'true' if value else 'false', fraction='100' if q.true_answer == value else '0')
            ans.set('format', 'moodle_auto_format')
            _text(ans, 'feedback', '', html=True)

    @staticmethod
    def shortanswer(el, q, images):
        _value(el, 'usecase', 1 if q.case_sensitive else 0)
        for a in q.answers:
            ans = _text(el, 'answer', a, fraction='100')
            ans.set('format', 'moodle_auto_format')
            _text(ans, 'feedback', '', html=True)

    @staticmethod
    def numerical(el, q, images):
        value, tolerance = q.numeric
        tolerance = tolerance or 0
        ans = _text(el, 'answer', _num(value), fraction='100')
        ans.set('format', 'moodle_auto_format')
        _value(ans, 'tolerance', _num(tolerance))
        _text(ans, 'feedback', '', html=True)
        units = ET.SubElement(el, 'units')
        if q.unit.strip():
            # One unit, optional for the student: "12" and "12 cm" both score.
            unit = ET.SubElement(units, 'unit')
            _value(unit, 'multiplier', 1)
            _value(unit, 'unit_name', q.unit.strip())
        _value(el, 'unitgradingtype', 0)
        _value(el, 'unitpenalty', '0.1')
        _value(el, 'showunits', 0 if q.unit.strip() else 3)
        _value(el, 'unitsleft', 0)

    @staticmethod
    def essay(el, q, images):
        _value(el, 'responseformat', 'editor')
        _value(el, 'responserequired', 1)
        _value(el, 'responsefieldlines', 10)
        _value(el, 'minwordlimit', '')
        _value(el, 'maxwordlimit', '')
        _value(el, 'attachments', 0)
        _value(el, 'attachmentsrequired', 0)
        _value(el, 'maxbytes', 0)
        _value(el, 'filetypeslist', '')
        _text(el, 'graderinfo', q.grader_info, html=True)
        _text(el, 'responsetemplate', '', html=True)

    @staticmethod
    def matching(el, q, images):
        _value(el, 'shuffleanswers', 'true')
        _combined_feedback(el, q, images)
        answers = {right.strip() for left, right in q.pairs if left}
        for left, right in q.pairs:
            if not left and (not right.strip() or right.strip() in answers):
                continue  # an empty row, or an extra wrong answer that is already some prompt's answer
            sub = _text(el, 'subquestion', left, html=True, images=images)
            ans = ET.SubElement(sub, 'answer')
            ET.SubElement(ans, 'text').text = right

    @staticmethod
    def cloze(el, q, images):
        pass

    @staticmethod
    def gapselect(el, q, images, tag='selectoption'):
        _value(el, 'shuffleanswers', 1)
        _combined_feedback(el, q, images)
        used = [answer for answer, _ in gaps(q.stem_html)]
        for word in _words(q):
            box = ET.SubElement(el, tag)
            ET.SubElement(box, 'text').text = word
            _value(box, 'group', 1)
            if tag == 'dragbox' and used.count(word) > 1:
                ET.SubElement(box, 'infinite')  # the same word fills several gaps

    @staticmethod
    def ddwtos(el, q, images):
        _Types.gapselect(el, q, images, tag='dragbox')

    @staticmethod
    def ordering(el, q, images):
        _value(el, 'layouttype', 'VERTICAL')
        _value(el, 'selecttype', 'ALL')
        _value(el, 'selectcount', 0)
        _value(el, 'gradingtype', 'ABSOLUTE_POSITION')
        _value(el, 'showgrading', 'SHOW')
        _value(el, 'numberingstyle', 'none')
        _combined_feedback(el, q, images)
        # The ordering type keeps each item's place in the right order as its fraction.
        for i, item in enumerate([x for x in q.items if str(x).strip()], 1):
            ans = _text(el, 'answer', item, fraction=f'{i}.0000000')
            ans.set('format', 'moodle_auto_format')
            _text(ans, 'feedback', '', html=True)

    @staticmethod
    def description(el, q, images):
        pass
