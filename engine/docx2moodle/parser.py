"""Turns the paragraphs of a Word document into quiz questions.

The rules follow how teachers already write tests in Word:

- a question starts with a number: "1." "1)" "Q1." "Question 1:" or Word's own
  automatic numbering. Numbers must go up; a restart at 1 starts a new section.
- options are lettered "a)" "A." "(a)", numbered with the other delimiter
  ("1)" under "1." questions), bulleted, or put several to a line.
- the right option is marked with an asterisk ("*c. H2O" or "H2O*"), bold,
  highlight, an "Ans:" / "Answer:" line, or an answer key at the end.
- "Key: value" lines under a question set points, category, feedback, tags,
  title and type.
- [[...]] in the text makes a cloze question, or, with "Type: select missing words"
  or "Type: drag and drop", a question that fills its gaps from a word bank.
- a question that asks to put things in order ("urutkan", "put in order") or says
  "Type: ordering" lists its items in the right order. A question that asks to match
  ("match", "jodohkan", "pasangkan", "cocokkan", "hubungkan") is a matching one,
  written as "Term = Match" lines, as two lists (1) 2) 3) and a. b. c.) with a
  key such as "Ans: 1-c, 2-a", or as a two-column table.
"""
import html
import re
from dataclasses import dataclass, field, replace

from . import render as R
from .docx_reader import Paragraph, Table
from .model import GAP_TYPES, Choice, Question, Quiz
from .validate import image_notes

Q_RE = re.compile(r'^\s*(?:(?:q|question)\s*)?(\d{1,3})\s*([.):])(?:\s+|$)', re.I)
LABEL_RE = re.compile(r'(?:(?<=\s)|^)(\*?)\s*\(?([A-Ha-h])(?:\)|[.:](?=\s))\s*')
NUM_CHOICE_RE = re.compile(r'^\s*(\*?)\s*(\()?(\d{1,2})\s*([.)])\s*(?=\S)')
ANS_RE = re.compile(
    r'^\s*(?:ans|answers?|correct\s+answers?|jawaban|kunci(?:\s+jawaban)?)\s*[:：]\s*(.*?)\s*$', re.I)
KEY_HEADING_RE = re.compile(
    r'^\s*(?:answer\s*(?:key|scheme|sheet)s?|answers|marking\s+scheme|kunci\s+jawaban)\s*:?\s*$', re.I)
# A matching question's line in an answer key: "3. 1-c, 2-a, 3-b".
KEY_PAIRS_RE = re.compile(r'^\s*(?:q\s*)?(\d{1,3})\s*[.):]\s+((?:\d{1,2}\s*[-–=:>→]\s*[A-Za-z]\b[\s,;]*){2,})$', re.I)
KEY_ITEM_RE = re.compile(r'^\s*(?:q\s*)?(\d{1,3})\s*[.):\-–]?\s+(.+?)\s*$', re.I)
KEY_INLINE_RE = re.compile(
    r'(?:^|(?<=[\s,;]))(?:q\s*)?(\d{1,3})\s*[.):\-–]?\s*([A-Ha-h](?:\s*,\s*[A-Ha-h])*|true|false|T|F)(?=[\s,;]|$)', re.I)
TF_RE = re.compile(r'^\s*(\*?)\s*(t|true)\s*(\*?)\s*[/,|]?\s*(\*?)\s*(f|false)\s*(\*?)\s*$', re.I)
MATCH_RE = re.compile(r'^\s*(.+?)\s+(?:=|->|→)\s+(.+?)\s*$')
DISTRACTOR_RE = re.compile(r'^\s*(?:=|->|→)\s*(.+?)\s*$')
MATCH_WORD_RE = re.compile(
    r'\b(?:match(?:ing|es)?|(?:men)?jodohkan|(?:me)?masangkan|pasangkan|(?:men)?cocokkan|hubungkan)(?:lah)?\b', re.I)
# Matching laid out as two lists: prompts numbered 1) 2) 3), answers lettered a. b. c.
LEFT_RE = re.compile(r'^\s*\(?(\d{1,2})\s*[.)]\s*(?=\S)')
SIDE_RE = re.compile(r'(?:\t|\s{2,})\s*(?=\(?[A-Za-z](?:\)|[.:]\s))')  # where the answer column starts
LIST_HEADER_RE = re.compile(
    r'^\s*(?:kolom|lajur|column|list|daftar|pernyataan|premis|soal|jawaban|pilihan|respons?|bagian)\b[^\t]{0,30}'
    r'(?:\s+(?:kolom|lajur|column|list|daftar|jawaban|pilihan|respons?|bagian)\b.{0,30})?$', re.I)
CELL_LABEL_RE = re.compile(r'^\(?([0-9]{1,2}|[A-Za-z])[.)]?\)?$')
PAIR_KEY_RE = re.compile(r'(\d{1,2})\s*[-–=:.)>→]*\s*([A-Za-z])(?![A-Za-z])')
STIM_RANGE_RE = re.compile(r'\bquestions?\s+(\d{1,3})\s*(?:to|-|–|—|through|and)\s*(\d{1,3})\b', re.I)
STIM_NEXT_RE = re.compile(
    r'\b(?:next|following)\s+(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten)\s+questions\b', re.I)
NUMBER_RE = re.compile(
    r'^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(?:(?:±|\+/-|\+-)\s*(\d+\.?\d*|\.\d+))?\s*'
    r'([A-Za-zµΩ%°/²³]*)\s*$')
ORDER_WORD_RE = re.compile(
    r'\b(?:urutkan(?:lah)?|susun(?:lah)?\b.{0,40}\burutan|put\b.{0,40}\bin(?:\s+the)?\s+(?:right|correct)?\s*order|'
    r'arrange\b.{0,40}\border|in\s+(?:the\s+)?(?:right|correct)\s+(?:order|sequence))\b', re.I)
YES_RE = re.compile(r'^\s*(?:y|yes|ya|true|on|1|benar)\s*$', re.I)
CLOZE_RE = re.compile(r'\[\[(.+?)\]\]', re.S)
BLANK_RE = re.compile(r'_{4,}\s*\[(?!\[)([^\]]+)\]')
STIM_VERB_RE = re.compile(r'\b(answer|refer|use|read|based|study|look at)\b', re.I)
WORDS = {'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10}

META_KEYS = {
    'points': 'points', 'point': 'points', 'pts': 'points', 'marks': 'points', 'mark': 'points',
    'score': 'points', 'item weight': 'points', 'weight': 'points',
    'category': 'category',
    'topic': 'tag', 'subject': 'tag', 'section': 'tag', 'bloom': 'tag', 'difficulty': 'tag',
    'lo': 'tag', 'source': 'tag', 'tags': 'tags', 'tag': 'tags',
    'feedback': 'general_feedback', 'general feedback': 'general_feedback',
    'correct feedback': 'correct_feedback', 'incorrect feedback': 'incorrect_feedback',
    'choice feedback': 'choice_feedback',
    'title': 'title', 'name': 'title', 'type': 'type', 'tipe': 'type', 'jenis': 'type',
    'distractors': 'distractors', 'distractor': 'distractors', 'wrong words': 'distractors',
    'extra words': 'distractors', 'pengecoh': 'distractors', 'kata pengecoh': 'distractors',
    'case sensitive': 'case_sensitive', 'case-sensitive': 'case_sensitive', 'huruf besar kecil': 'case_sensitive',
    'unit': 'unit', 'units': 'unit', 'satuan': 'unit',
}
META_RE = re.compile(
    r'^\s*(' + '|'.join(re.escape(k) for k in sorted(META_KEYS, key=len, reverse=True)) + r')\s*[:：]\s*(.*?)\s*$',
    re.I)
TYPE_ALIASES = {
    'mcq': 'multichoice', 'multiple choice': 'multichoice', 'multichoice': 'multichoice', 'mc': 'multichoice',
    'mrq': 'multiresponse', 'multiple response': 'multiresponse', 'multiple answer': 'multiresponse',
    'multiple answers': 'multiresponse', 'checkbox': 'multiresponse',
    'tf': 'truefalse', 'true/false': 'truefalse', 'true-false': 'truefalse', 'truefalse': 'truefalse',
    'true false': 'truefalse',
    'short answer': 'shortanswer', 'shortanswer': 'shortanswer', 'short': 'shortanswer', 'fill': 'shortanswer',
    'fill in the blank': 'shortanswer',
    'essay': 'essay', 'open': 'essay', 'open-ended': 'essay', 'open ended': 'essay', 'long answer': 'essay',
    'structured': 'essay', 'free response': 'essay',
    'numeric': 'numerical', 'numerical': 'numerical', 'number': 'numerical',
    'matching': 'matching', 'match': 'matching',
    'cloze': 'cloze', 'description': 'description', 'text': 'description', 'info': 'description',
    'select missing words': 'gapselect', 'missing words': 'gapselect', 'gapselect': 'gapselect',
    'gap select': 'gapselect', 'dropdown': 'gapselect', 'drop-down': 'gapselect', 'pilih kata': 'gapselect',
    'drag and drop': 'ddwtos', 'drag and drop into text': 'ddwtos', 'drag words': 'ddwtos', 'ddwtos': 'ddwtos',
    'drag': 'ddwtos', 'seret kata': 'ddwtos', 'seret': 'ddwtos',
    'ordering': 'ordering', 'order': 'ordering', 'sequence': 'ordering', 'urutan': 'ordering',
    'urutkan': 'ordering',
}
NO_SHUFFLE_RE = re.compile(r'\b(all|none|both|neither) of (the )?(above|these)\b|\b[a-d] and [a-d]\b', re.I)


@dataclass
class _Option:
    runs: list
    mark_runs: list       # label + text, to read bold / highlight from
    label: str = ''
    star: bool = False
    feedback: str = ''


@dataclass
class _Draft:
    number: int
    stem: list = field(default_factory=list)
    options: list = field(default_factory=list)
    label_style: str = ''
    ans: str | None = None
    ans_lines: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    tags: list = field(default_factory=list)
    feedback: dict = field(default_factory=dict)
    choice_feedback: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    lines: list = field(default_factory=list)   # every body line and table, for matching layouts
    matching: bool = False                      # the question text asks to match
    sub_last: int = 0                           # last "N." prompt kept inside a matching question


def parse(doc, category=None):
    quiz = _Parser(doc, category, fallback=False).run()
    if not quiz.questions:
        # No numbered questions anywhere: split on blank lines instead.
        quiz = _Parser(doc, category, fallback=True).run()
        if quiz.questions:
            quiz.warnings.append('no question numbers found; questions were split on blank lines')
    if not quiz.questions:
        quiz.warnings.append('no questions found in this document')
    return quiz


def _lines(doc):
    """Paragraphs split at manual line breaks, so each line is its own item."""
    for b in doc.blocks:
        if isinstance(b, Table):
            yield b
            continue
        current = []
        first = True
        for r in b.runs:
            if r.is_object or '\n' not in r.text:
                current.append(r)
                continue
            for i, part in enumerate(r.text.split('\n')):
                if i:
                    yield _with_runs(b, current, first)
                    first, current = False, []
                if part:
                    current.append(replace(r, text=part))
        yield _with_runs(b, current, first)


def _with_runs(p, runs, first):
    if first:
        return Paragraph(runs=runs, label=p.label, label_kind=p.label_kind, label_num=p.label_num,
                         level=p.level, list_key=p.list_key, style=p.style)
    return Paragraph(runs=runs, style=p.style)


def _strip_star(runs):
    t = R.plain(runs)
    star = False
    s = t.lstrip()
    if s.startswith('*'):
        runs = R.slice_runs(runs, len(t) - len(s) + 1)
        star = True
    t = R.plain(runs)
    s = t.rstrip()
    if s.endswith('*') and not s.endswith('**'):
        runs = R.slice_runs(runs, 0, len(s) - 1)
        star = True
    return R.trim_runs(runs), star


def _next_letter(prev, cur):
    return prev.isupper() == cur.isupper() and ord(cur.lower()) == ord(prev.lower()) + 1


def _label_sequence(text, first):
    """first plus the labels after it that continue a, b, c... on the same line."""
    seq = [first]
    for m in LABEL_RE.finditer(text, first.end()):
        prev = seq[-1]
        if _next_letter(prev.group(2), m.group(2)) and text[prev.end():m.start()].strip():
            seq.append(m)
    return seq


class _Parser:
    def __init__(self, doc, category, fallback):
        self.doc = doc
        self.default_category = category
        self.fallback = fallback
        self.drafts = []
        self.cur = None
        self.mode = None
        self.fb_key = None
        self.qdelim = None
        self.qlist = None
        self.last_number = 0
        self.key = {}
        self.stims = []
        self.stim = None
        self.prev_blank = True

    # ---- scanning ---------------------------------------------------------

    def run(self):
        for blk in _lines(self.doc):
            if isinstance(blk, Table):
                self._table(blk)
                self.prev_blank = False
                continue
            text = blk.text
            if not text.strip():
                self.prev_blank = True
                continue
            self._line(blk, text)
            self.prev_blank = False
        self._close()
        return self._build()

    def _close(self):
        if self.cur:
            self.drafts.append(self.cur)
        self.cur = None
        if self.mode != 'key':
            self.mode = None

    def _table(self, t):
        if self.mode == 'key':
            self._key_table(t)
        elif self.cur:
            self.cur.stem.append(t)
            self.cur.lines.append(t)
        elif self.stim is not None:
            self.stim['blocks'].append(t)

    def _line(self, p, text):
        if self.mode == 'key':
            self._key_line(f'{p.label} {text}' if p.label else text)
            return
        if not p.label and KEY_HEADING_RE.match(text):
            self._close()
            self.stim = None
            self.mode = 'key'
            return
        start = self._question_start(p, text)
        if start:
            self._close()
            self.stim = None
            number, runs = start
            self.cur = _Draft(number=number, matching=bool(MATCH_WORD_RE.search(R.plain(runs))))
            self.last_number = number
            self._question_text(p, runs)
            return
        cur = self.cur
        if cur is None:
            self._outside(p, text)
            return
        m = ANS_RE.match(text)
        if m and not p.label:
            cur.ans = m.group(1) or ''
            self.mode = None if m.group(1) else 'answer'
            return
        m = META_RE.match(text)
        if m and not p.label:
            self._meta(p, m)
            return
        if self._stimulus(p, text):
            return
        if self.mode == 'feedback':
            cur.feedback.setdefault(self.fb_key, []).append(p)
            return
        if self.mode == 'choice_feedback':
            cur.choice_feedback.append(R.runs_to_html(p.runs))
            return
        if self.mode == 'answer':
            cur.ans_lines.append(R.runs_to_text(p.runs))
            return
        cur.lines.append(p)
        if self._tf_line(p, text) or self._option_line(p, text):
            return
        if cur.options and R.only_objects(p):
            last = cur.options[-1]
            last.runs = last.runs + [r for r in p.runs if r.is_object]
            return
        if cur.options and not cur.matching:
            cur.warnings.append('text after the options was added to the question text')
        cur.stem.append(p)

    def _outside(self, p, text):
        """A line before the first question or between a shared passage and its questions."""
        m = META_RE.match(text)
        if m and META_KEYS[m.group(1).lower()] == 'category' and m.group(2):
            self.default_category = m.group(2)
            return
        if self._stimulus(p, text):
            return
        if self.stim is not None:
            self.stim['blocks'].append(p)

    def _question_start(self, p, text):
        if p.label_kind == 'decimal' and p.level == 0:
            if self.qlist is None or p.list_key == self.qlist:
                self.qlist = p.list_key
                return p.label_num, p.runs
            return None
        if p.label_kind:
            return None
        m = Q_RE.match(text)
        if m and self.qlist is None:
            num, delim = int(m.group(1)), m.group(2)
            cur = self.cur
            if (cur and cur.matching and not cur.options and cur.ans is None and delim == self.qdelim
                    and num == cur.sub_last + 1):
                # "1. Lungs  2. Kidneys" under "Jodohkan…": the prompts of a matching
                # question numbered like questions. The answers (a. b. c.) end the run.
                cur.sub_last = num
                return None
            if self.qdelim is None and not (cur and cur.options):
                self.qdelim = delim
                return num, R.slice_runs(p.runs, m.end())
            restart = num == 1 and cur is not None and (cur.options or cur.ans is not None)
            if delim == self.qdelim and (num > self.last_number or restart):
                return num, R.slice_runs(p.runs, m.end())
        if self.fallback and self.prev_blank and not self._looks_like_item(text):
            return self.last_number + 1, p.runs
        return None

    def _looks_like_item(self, text):
        return bool(ANS_RE.match(text) or META_RE.match(text) or TF_RE.match(text)
                    or LABEL_RE.match(text.lstrip()) or KEY_HEADING_RE.match(text))

    def _question_text(self, p, runs):
        """The question line itself; options may follow on the same line."""
        text = R.plain(runs)
        for m in LABEL_RE.finditer(text):
            if m.group(2) not in 'aA' or not text[:m.start()].strip():
                continue
            seq = _label_sequence(text, m)
            if len(seq) >= 3:
                self.cur.stem.append(Paragraph(runs=R.trim_runs(R.slice_runs(runs, 0, m.start()))))
                self._add_sequence(runs, text, seq)
                return
        self.cur.stem.append(Paragraph(runs=R.trim_runs(runs)))

    def _add_sequence(self, runs, text, seq):
        for i, m in enumerate(seq):
            end = seq[i + 1].start() if i + 1 < len(seq) else len(text)
            content = R.slice_runs(runs, m.end(), end)
            content, star = _strip_star(content)
            self.cur.options.append(_Option(
                runs=content, mark_runs=R.slice_runs(runs, m.start(), end),
                label=m.group(2), star=star or m.group(1) == '*'))
        if not self.cur.label_style:
            self.cur.label_style = 'ABCD' if seq[0].group(2).isupper() else 'abc'

    def _option_line(self, p, text):
        cur = self.cur
        if cur.label_style == '123' and cur.options and self._starts_letters(p, text):
            # "1) Lungs 2) Kidneys" then "a. … b. …": the numbered lines were a list
            # in the question (the items to pair up), and the letters are the options.
            cur.stem += [Paragraph(runs=o.mark_runs) for o in cur.options]
            cur.options, cur.label_style = [], ''
        if p.label_kind in ('letter', 'decimal', 'bullet'):
            if p.label_kind == 'bullet' and cur.options and cur.label_style != 'abc':
                return False
            runs, star = _strip_star(p.runs)
            label = p.label.strip('.)(: ') if p.label_kind != 'bullet' else ''
            cur.options.append(_Option(runs=runs, mark_runs=p.runs, label=label, star=star))
            if not cur.label_style:
                if p.label_kind == 'decimal':
                    cur.label_style = '123'
                elif p.label_kind == 'letter':
                    cur.label_style = 'ABCD' if label.isupper() else 'abc'
                else:
                    cur.label_style = 'abc'
            return True
        if p.label_kind:
            return False
        offset = len(text) - len(text.lstrip())
        m = LABEL_RE.match(text, offset)
        expected = len(cur.options)
        if m and ord(m.group(2).lower()) - ord('a') == expected:
            first = cur.options[0].label if cur.options else None
            if first is None or first.isupper() == m.group(2).isupper():
                self._add_sequence(p.runs, text, _label_sequence(text, m))
                return True
        m = NUM_CHOICE_RE.match(text)
        if m and int(m.group(3)) == expected + 1 and (m.group(2) or m.group(4) != self.qdelim or self.qlist):
            runs, star = _strip_star(R.slice_runs(p.runs, m.end()))
            cur.options.append(_Option(runs=runs, mark_runs=p.runs, label=m.group(3),
                                       star=star or m.group(1) == '*'))
            cur.label_style = cur.label_style or '123'
            return True
        return False

    @staticmethod
    def _starts_letters(p, text):
        if p.label_kind == 'letter':
            return p.label.strip('.)(: ').lower() == 'a'
        m = LABEL_RE.match(text, len(text) - len(text.lstrip()))
        return bool(m) and m.group(2).lower() == 'a' and not p.label_kind

    def _tf_line(self, p, text):
        m = TF_RE.match(text)
        if not m or self.cur.options or p.label_kind:
            return False
        for word, stars in ((2, (1, 3)), (5, (4, 6))):
            runs = R.slice_runs(p.runs, m.start(word), m.end(word))
            self.cur.options.append(_Option(
                runs=runs, mark_runs=runs, label='', star=any(m.group(s) for s in stars)))
        self.cur.label_style = 'none'
        return True

    def _meta(self, p, m):
        cur = self.cur
        key = m.group(1).lower()
        kind = META_KEYS[key]
        value = m.group(2)
        self.mode = None
        if kind == 'points':
            try:
                cur.meta['points'] = float(value.replace(',', '.'))
            except ValueError:
                cur.warnings.append(f'points value "{value}" is not a number')
        elif kind in ('category', 'title'):
            cur.meta[kind] = value
        elif kind == 'type':
            cur.meta['type'] = value.lower()
        elif kind == 'distractors':
            sep = '|||' if '|||' in value else (';' if ';' in value else ',')
            cur.meta.setdefault('distractors', []).extend(w.strip() for w in value.split(sep) if w.strip())
        elif kind == 'case_sensitive':
            cur.meta['case_sensitive'] = bool(YES_RE.match(value))
        elif kind == 'unit':
            cur.meta['unit'] = value.strip()
        elif kind == 'tag':
            if value:
                cur.tags.append(value if key in ('topic', 'subject', 'section') else f'{key}:{value}')
        elif kind == 'tags':
            cur.tags.extend(t.strip() for t in re.split(r'[,;]', value) if t.strip())
        elif kind == 'choice_feedback':
            if value:
                cur.choice_feedback.append(R.runs_to_html(R.slice_runs(p.runs, m.start(2))))
            self.mode = 'choice_feedback'
        else:
            if value:
                cur.feedback.setdefault(kind, []).append(Paragraph(runs=R.slice_runs(p.runs, m.start(2))))
            self.mode, self.fb_key = 'feedback', kind

    def _stimulus(self, p, text):
        """A passage shared by several questions: "Use the table to answer questions 3 to 5"."""
        if len(text) > 300 or not STIM_VERB_RE.search(text):
            return False
        m = STIM_RANGE_RE.search(text)
        n = STIM_NEXT_RE.search(text)
        if not (m or n):
            return False
        self._close()
        if m:
            first, last = int(m.group(1)), int(m.group(2))
        else:
            count = WORDS.get(n.group(1).lower()) or int(n.group(1))
            first, last = self.last_number + 1, self.last_number + count
        self.stim = {'range': (first, last), 'blocks': [p]}
        self.stims.append(self.stim)
        return True

    def _key_line(self, text):
        m = KEY_PAIRS_RE.match(text)
        if m:
            self.key.setdefault(int(m.group(1)), []).append(m.group(2).strip())
            return
        items = KEY_INLINE_RE.findall(text)
        if len(items) >= 2:
            for num, value in items:
                self.key.setdefault(int(num), []).append(value)
            return
        m = KEY_ITEM_RE.match(text)
        if m:
            self.key.setdefault(int(m.group(1)), []).append(m.group(2))

    def _key_table(self, t):
        rows = [[' '.join(R.runs_to_text(p.runs) for p in cell).strip() for cell in row] for row in t.rows]
        if len(rows) >= 2 and rows[0] and all(c.isdigit() for c in rows[0] if c):
            rows = [list(col) for col in zip(*rows[:2])]
        for row in rows:
            if len(row) >= 2 and row[0].rstrip('.)').isdigit() and row[1]:
                self.key.setdefault(int(row[0].rstrip('.)')), []).append(row[1])

    # ---- building questions ----------------------------------------------

    def _build(self):
        quiz = Quiz(images=self.doc.images)
        mimes = {name: mime for name, (_, mime) in self.doc.images.items()}
        for d in self.drafts:
            if self.fallback and not (d.options or d.ans is not None):
                continue  # a heading or a paragraph of instructions, not a question
            if d.ans is None and self.key.get(d.number):
                d.ans = self.key[d.number].pop(0)
            q = self._finalize(d)
            q.warnings += image_notes(q, mimes)
            quiz.questions.append(q)
        return quiz

    def _finalize(self, d):
        q = Question(number=d.number)
        qtype = TYPE_ALIASES.get(d.meta.get('type', '').strip())
        if d.meta.get('type') and not qtype:
            d.warnings.append(f'unknown type "{d.meta["type"]}" was ignored')
        stem, options, pairs = list(d.stem), list(d.options), []
        ans = d.ans
        if d.ans_lines:
            ans = '\n'.join([ans or ''] + d.ans_lines).strip()
        lead = R.blocks_to_text(stem[:3])
        if qtype == 'matching' or (qtype is None and (d.matching or MATCH_WORD_RE.search(lead))):
            found = _matching(d, ans)
            if found and qtype is None and NO_KEY in ' '.join(found[2]) and _answers_options(options, ans):
                found = None  # "Pasangan yang tepat… a. 1-b, 2-c": multiple choice about pairs
            if found:
                stem, pairs, notes = found
                options = []
                d.warnings = [w for w in d.warnings if not w.startswith('text after the options')] + notes
        if not options and not pairs and qtype in (None, 'multichoice', 'multiresponse', 'truefalse'):
            stem, options = _unlabeled_options(stem, d.ans)
        if not options and not pairs and qtype == 'ordering':
            stem, options = _plain_items(stem)
        ordering = qtype == 'ordering' or (
            qtype is None and options and not pairs and ORDER_WORD_RE.search(lead)
            and (not _answers_options(options, ans) or _order_key(ans, options) is not None))

        shared = [s for s in self.stims if s['range'][0] <= d.number <= s['range'][1]]
        q.stem_html = ''.join(R.blocks_to_html(s['blocks']) for s in shared) + R.blocks_to_html(stem)
        q.stem_text = R.blocks_to_text(stem)
        q.points = d.meta.get('points', 1.0)
        q.category = d.meta.get('category') or self.default_category
        q.tags = d.tags
        q.general_feedback = R.blocks_to_html(d.feedback.get('general_feedback', []))
        q.correct_feedback = R.blocks_to_html(d.feedback.get('correct_feedback', []))
        q.incorrect_feedback = R.blocks_to_html(d.feedback.get('incorrect_feedback', []))
        q.warnings = d.warnings

        q.case_sensitive = d.meta.get('case_sensitive', False)
        distractors = d.meta.get('distractors', [])
        gap_type = qtype in GAP_TYPES or (qtype is None and distractors and CLOZE_RE.search(q.stem_html))
        if gap_type and (CLOZE_RE.search(q.stem_html) or BLANK_RE.search(q.stem_html)):
            q.type = qtype or 'gapselect'
            q.stem_html = BLANK_RE.sub(lambda m: f'[[{m.group(1)}]]', q.stem_html)
            q.distractors = distractors
        elif gap_type:
            q.type = 'essay'
            q.warnings.append('no [[...]] gaps found for the word bank; imported as essay')
        elif ordering and options:
            _ordering(q, options, ans)
        elif ordering:
            q.type = 'essay'
            q.warnings.append('no items to put in order were found; imported as essay')
        elif qtype == 'cloze' or CLOZE_RE.search(q.stem_html) or BLANK_RE.search(q.stem_html):
            q.type = 'cloze'
            q.stem_html, blanks = to_cloze(q.stem_html)
            if not blanks:
                q.type = 'essay'
                q.warnings.append('marked as cloze but no [[...]] blanks were found; imported as essay')
        elif options:
            self._options_question(q, d, options, ans, qtype)
        elif pairs:
            q.type = 'matching'
            q.pairs = pairs
            if len({right for _, right in pairs if right}) < 3:
                q.warnings.append('Moodle needs at least 3 answers for matching; add another pair')
        else:
            _open_question(q, ans, qtype)
            if q.type == 'numerical' and d.meta.get('unit'):
                q.unit = d.meta['unit']
        if distractors and q.type not in GAP_TYPES:
            q.warnings.append('"Distractors" only work for select missing words and drag and drop questions')

        if not q.stem_text and q.type != 'cloze' and not q.stem_html:
            q.warnings.append('question text is empty')
        q.title = d.meta.get('title') or _title(d.number, q)
        return q

    def _options_question(self, q, d, options, ans, qtype):
        correct, how = _correct_set(options, ans, q)
        texts = [R.runs_to_text(o.runs).lower().strip(' .') for o in options]
        drop_bold = how == 'bold'
        for i, o in enumerate(options):
            fb = o.feedback or (d.choice_feedback[i] if i < len(d.choice_feedback) else '')
            q.choices.append(Choice(html=R.runs_to_html(o.runs, drop_bold=drop_bold),
                                    text=R.runs_to_text(o.runs), correct=i in correct, feedback=fb))
        if d.choice_feedback and len(d.choice_feedback) != len(options):
            q.warnings.append(f'{len(d.choice_feedback)} choice feedback lines for {len(options)} options')
        if not correct:
            # Moodle rejects a multiple choice question with no right answer, so
            # keep it as an essay with the options listed, and say so.
            items = ''.join(f'<li>{c.html}</li>' for c in q.choices)
            q.stem_html += f'<ol type="a">{items}</ol>'
            q.choices = []
            q.type = 'essay'
            q.warnings.append('no correct option marked; imported as essay. Mark the answer with *, bold, '
                              'highlight or an "Ans:" line to make it multiple choice')
            return
        is_tf = len(options) == 2 and set(texts) in ({'true', 'false'}, {'t', 'f'})
        if is_tf and len(correct) == 1 and qtype != 'multichoice':
            q.type = 'truefalse'
            q.true_answer = texts[next(iter(correct))].startswith('t')
            q.choices = []
            return
        q.type = 'multichoice'
        q.single = len(correct) == 1 and qtype != 'multiresponse'
        q.answer_numbering = d.label_style if d.label_style in ('abc', 'ABCD', '123') else 'abc'
        q.shuffle = not any(NO_SHUFFLE_RE.search(t) for t in texts)
        if len(options) < 2:
            q.warnings.append('only one option found')


def _correct_set(options, ans, q):
    if ans:
        found = _match_answer(ans, options)
        if found:
            return found, 'answer'
        q.warnings.append(f'answer "{ans}" does not match any option')
    stars = {i for i, o in enumerate(options) if o.star}
    if stars:
        return stars, 'star'
    marked = {i for i, o in enumerate(options) if any(r.highlight for r in o.mark_runs if r.plain.strip())}
    if marked and len(marked) < len(options):
        return marked, 'highlight'
    bold = set()
    for i, o in enumerate(options):
        text_runs = [r for r in o.runs if r.plain.strip() and not r.is_object]
        if text_runs and all(r.bold for r in text_runs):
            bold.add(i)
    if bold and len(bold) < len(options):
        return bold, 'bold'
    return set(), ''


def _match_answer(ans, options):
    v = ans.strip().strip('.').strip()
    labels = [o.label.lower() if o.label else '' for o in options]
    positional = [chr(ord('a') + i) for i in range(len(options))]
    tokens = [t.strip('()[].:').lower() for t in re.split(r'[\s,;/&+]+|\band\b', v) if t.strip('()[].:')]
    for names in (labels, positional):
        if tokens and all(t in names for t in tokens):
            return {names.index(t) for t in tokens}
    if re.fullmatch(r'[A-H]{2,8}', v) and all(ch.lower() in positional for ch in v):
        return {positional.index(ch.lower()) for ch in v}
    m = re.match(r'^\(?([A-Ha-h1-9])[.)]\s*\S', v)
    if m:
        t = m.group(1).lower()
        for names in (labels, positional):
            if t in names:
                return {names.index(t)}
    norm = ' '.join(v.lower().split())
    for i, o in enumerate(options):
        if ' '.join(R.runs_to_text(o.runs).lower().split()) == norm:
            return {i}
    return set()


def _open_question(q, ans, qtype):
    low = (ans or '').strip().lower().rstrip('.')
    if qtype == 'description':
        q.type = 'description'
    elif low in ('t', 'true', 'f', 'false') and qtype in (None, 'truefalse'):
        q.type = 'truefalse'
        q.true_answer = low.startswith('t')
    elif qtype == 'truefalse':
        q.type = 'essay'
        q.warnings.append('true/false question without an answer; imported as essay')
    elif ans and qtype in (None, 'numerical') and NUMBER_RE.match(ans):
        m = NUMBER_RE.match(ans)
        q.type = 'numerical'
        q.numeric = (float(m.group(1)), float(m.group(2) or 0))
        q.unit = m.group(3) or ''
    elif ans and qtype != 'essay' and (qtype == 'shortanswer' or _is_short(ans)):
        q.type = 'shortanswer'
        q.answers = [a.strip() for a in re.split(r'\s*(?:\||;|/)\s*', ans) if a.strip()]
    else:
        q.type = 'essay'
        if ans:
            q.grader_info = ''.join(f'<p>{html.escape(line)}</p>' for line in ans.splitlines() if line.strip())
        elif qtype is None:
            q.warnings.append('no options or answer found; imported as essay')
        if qtype == 'numerical':
            q.warnings.append(f'numerical answer "{ans}" is not a number; imported as essay')


def _order_key(ans, options):
    """Option indexes in the order an "Ans: c, a, b" line gives, or None when it is not such a list."""
    if not ans:
        return None
    tokens = [t.strip('()[].:').lower() for t in re.split(r'[\s,;/>\-–→]+', ans.strip()) if t.strip('()[].:')]
    if len(tokens) == 1 and re.fullmatch(r'[a-h]{2,8}', tokens[0]):
        tokens = list(tokens[0])
    if len(tokens) != len(options) or len(set(tokens)) != len(tokens):
        return None
    labels = [o.label.lower() if o.label else '' for o in options]
    for names in (labels, [chr(ord('a') + i) for i in range(len(options))], [str(i + 1) for i in range(len(options))]):
        if all(t in names for t in tokens):
            return [names.index(t) for t in tokens]
    return None


def _ordering(q, options, ans):
    q.type = 'ordering'
    texts = [R.runs_to_text(o.runs).strip() for o in options]
    order = _order_key(ans, options)
    if order is not None:
        texts = [texts[i] for i in order]
    elif ans:
        q.warnings.append(f'answer "{ans}" does not list every item once; the items were kept in the order written')
    q.items = [t for t in texts if t]
    if any(r.image for o in options for r in o.runs):
        q.warnings.append('a picture in an item was left out; ordering items are text only')


def _plain_items(stem):
    """Unlabeled lines under an ordering question, one item per line."""
    k = len(stem)
    while (k > 1 and isinstance(stem[k - 1], Paragraph) and not stem[k - 1].label
           and len(stem[k - 1].text.strip()) <= 150):
        k -= 1
    if len(stem) - k < 2:
        return stem, []
    return stem[:k], [_Option(runs=_strip_star(p.runs)[0], mark_runs=p.runs) for p in stem[k:]]


def _is_short(ans):
    return '\n' not in ans and len(ans) <= 60 and len(ans.split()) <= 5


def _matching(d, ans):
    """(stem, pairs, notes) for a matching question in any of its layouts, or None.

    pairs are (prompt html, answer text). A pair with an empty prompt is an answer on
    its own: a wrong one (a distractor) when no prompt uses it, otherwise just a place
    in the answer list, which keeps the a. b. c. order of the Word file for the review
    screen. Duplicates are left out when the XML is written.
    """
    for blk in d.lines:
        if isinstance(blk, Table):
            got = _table_lists(blk)
            if got:
                left, right, by_row = got
                intro = [b for b in d.lines[:d.lines.index(blk)] if not _is_list_header(b)]
                return _pair_up(d.stem[:1] + intro, left, right, by_row, ans)
    got = _equals_pairs(d.lines)
    if got:
        intro, pairs = got
        return d.stem[:1] + intro, pairs, []
    got = _line_lists(d.lines)
    if got:
        intro, left, right = got
        return _pair_up(d.stem[:1] + intro, left, right, False, ans)
    return None


def _is_list_header(blk):
    return isinstance(blk, Paragraph) and not blk.label and bool(LIST_HEADER_RE.match(blk.text))


def _equals_pairs(lines):
    """Trailing "Term = Match" lines; "= Extra" adds a wrong answer."""
    k = len(lines)
    while k > 0 and isinstance(lines[k - 1], Paragraph) and (
            MATCH_RE.match(lines[k - 1].text) or DISTRACTOR_RE.match(lines[k - 1].text)):
        k -= 1
    body = lines[k:]
    if sum(1 for p in body if MATCH_RE.match(p.text)) < 2:
        return None
    pairs = []
    for p in body:
        m = MATCH_RE.match(p.text)
        if m:
            left = R.runs_to_html(R.trim_runs(R.slice_runs(p.runs, m.start(1), m.end(1))))
            pairs.append((left, R.runs_to_text(R.slice_runs(p.runs, m.start(2), m.end(2)))))
        else:
            pairs.append(('', DISTRACTOR_RE.match(p.text).group(1)))
    return [b for b in lines[:k] if not _is_list_header(b)], pairs


def _line_lists(lines):
    """Prompts numbered 1) 2) 3) and answers lettered a. b. c.: in two blocks, or side by side
    on one line ("1) Lungs <tab> a. filter blood")."""
    intro, left, right = [], [], []
    for p in lines:
        if not isinstance(p, Paragraph):
            continue
        text = p.text
        if _is_list_header(p):
            continue
        if p.label_kind == 'decimal' or (not p.label_kind and LEFT_RE.match(text)):
            if p.label_kind:
                num, runs = p.label_num, p.runs
            else:
                m = LEFT_RE.match(text)
                num, runs = int(m.group(1)), R.slice_runs(p.runs, m.end())
            body = R.plain(runs)
            side = SIDE_RE.search(body)
            if side:
                right += _letter_items(R.slice_runs(runs, side.end()))
                runs = R.slice_runs(runs, 0, side.start())
            left.append((num, R.runs_to_html(R.trim_runs(runs))))
            continue
        if p.label_kind == 'letter':
            right.append((p.label.strip('.)(: ').lower(), R.runs_to_text(p.runs)))
            continue
        items = [] if p.label_kind else _letter_items(p.runs)
        if items:
            right += items
        elif not left and not right:
            intro.append(p)
    if len(left) < 2 or len(right) < 2:
        return None
    return intro, left, right


def _letter_items(runs):
    """"a. x  b. y" -> [('a', 'x'), ('b', 'y')], or [] when the text does not start with a letter label."""
    text = R.plain(runs)
    m = LABEL_RE.match(text, len(text) - len(text.lstrip()))
    if not m:
        return []
    seq = _label_sequence(text, m)
    out = []
    for i, lm in enumerate(seq):
        end = seq[i + 1].start() if i + 1 < len(seq) else len(text)
        out.append((lm.group(2).lower(), R.runs_to_text(R.slice_runs(runs, lm.end(), end))))
    return out


def _table_lists(t):
    """A two-column table of prompts and answers, maybe with columns of labels (No., a/b/c).

    Returns (left, right, by_row): by_row means each row is a pair, which is the case
    when the answer column has no letters to refer to.
    """
    rows = [[_cell_runs(cell) for cell in row] for row in t.rows]
    if rows and _header_row(rows[0]):
        rows = rows[1:]
    width = max((len(r) for r in rows), default=0)
    if len(rows) < 2 or width < 2:
        return None
    cols = [[R.plain(r[i]).strip() if i < len(r) else '' for r in rows] for i in range(width)]
    used = [i for i, c in enumerate(cols) if any(c)]
    labels = [i for i in used if all(not v or CELL_LABEL_RE.match(v) for v in cols[i])]
    content = [i for i in used if i not in labels]
    if len(content) != 2:
        return None
    a, b = content
    left_label = max((i for i in labels if i < a), default=None)
    right_label = max((i for i in labels if a < i < b), default=None)
    left, right = [], []
    for n, row in enumerate(rows):
        cell = lambda i: row[i] if i is not None and i < len(row) else []  # noqa: E731
        lruns, rruns = cell(a), cell(b)
        lnum = n + 1
        if left_label is not None and CELL_LABEL_RE.match(R.plain(cell(left_label)).strip()):
            lnum = _label_number(R.plain(cell(left_label)).strip())
        elif LEFT_RE.match(R.plain(lruns)):
            m = LEFT_RE.match(R.plain(lruns))
            lnum, lruns = int(m.group(1)), R.slice_runs(lruns, m.end())
        if R.plain(lruns).strip():
            left.append((lnum, R.runs_to_html(R.trim_runs(lruns))))
        else:
            left.append((None, ''))
        rlabel = None
        if right_label is not None and R.plain(cell(right_label)).strip():
            rlabel = R.plain(cell(right_label)).strip().strip('().').lower()
        else:
            items = _letter_items(rruns)
            if len(items) == 1:
                rlabel, text = items[0]
                right.append((rlabel, text))
                continue
        if R.plain(rruns).strip():
            right.append((rlabel, R.runs_to_text(rruns)))
        else:
            right.append((None, ''))
    by_row = all(label is None for label, text in right if text)
    if by_row:
        return left, right, True
    return [x for x in left if x[1]], [x for x in right if x[1]], False


def _header_row(cells):
    """Column titles: "Kolom A | Kolom B", "No. | Pernyataan", or a row in bold."""
    filled = [c for c in cells if R.plain(c).strip()]
    if not filled:
        return True
    if all(LIST_HEADER_RE.match(R.plain(c)) or R.plain(c).strip().rstrip('.').lower() == 'no' for c in filled):
        return True
    return all(r.bold for c in filled for r in c if r.plain.strip())


def _answers_options(options, ans):
    """Whether the options have a marked answer, as a multiple choice question."""
    return bool(options) and bool(_correct_set(options, ans, Question())[0])


def _cell_runs(cell):
    runs = []
    for p in cell:
        if runs:
            runs.append(replace(runs[-1], text=' ', image=None, linked=None, math=None))
        runs += p.runs
    return runs


def _label_number(v):
    v = v.strip('().')
    return int(v) if v.isdigit() else ord(v.lower()) - ord('a') + 1


def _pair_key(ans, count):
    """"1-c, 2-a" / "1c 2a" / "CA" -> {1: 'c', 2: 'a'}."""
    if not ans:
        return {}
    v = ans.strip()
    if re.fullmatch(r'[A-Za-z]{2,26}', v) and len(v) == count:
        return {i + 1: ch.lower() for i, ch in enumerate(v)}
    return {int(n): ch.lower() for n, ch in PAIR_KEY_RE.findall(v)}


NO_KEY = 'no answer key found for this matching question'


def _pair_up(stem, left, right, by_row, ans):
    """Join prompts to answers through the key, by row for a plain table. The lettered
    answers follow as prompt-less rows in their order, so the unused ones are distractors."""
    notes = []
    if by_row:
        pairs = [(lh, rt) for (_, lh), (_, rt) in zip(left, right) if lh or rt]
        return stem, pairs, notes
    key = _pair_key(ans, len(left))
    by_label = {}
    for label, text in right:
        if label and label not in by_label:
            by_label[label] = text
    pairs = []
    for num, lh in left:
        letter = key.get(num)
        text = by_label.get(letter, '') if letter else ''
        if letter and not text:
            notes.append(f'answer key says {num}-{letter}, but there is no answer "{letter}"')
        pairs.append((lh, text))
    pairs += [('', text) for label, text in right if text]
    if not key:
        notes.append(NO_KEY + '; choose the answer for each item, or write the key under it, like '
                     '"Ans: 1-c, 2-a, 3-b"')
    elif any(not text for lh, text in pairs if lh):
        notes.append('the answer key does not cover every item; choose the missing answers')
    return stem, pairs, notes


def _unlabeled_options(stem, ans):
    """Options written as plain lines under the question, one of them marked."""
    k = len(stem)
    while (k > 1 and isinstance(stem[k - 1], Paragraph) and not stem[k - 1].label
           and len(stem[k - 1].text.strip()) <= 150):
        k -= 1
    # A trailing line that is itself a question ("Which one is right?") belongs to the stem.
    while k < len(stem) and stem[k].text.rstrip().endswith(('?', ':')):
        k += 1
    lines = stem[k:]
    texts = [R.runs_to_text(p.runs).lower().strip(' .*') for p in lines]
    tf = len(lines) == 2 and set(texts) in ({'true', 'false'}, {'t', 'f'})
    if not (3 <= len(lines) <= 8 or tf):
        return stem, []
    options = []
    for p in lines:
        runs, star = _strip_star(p.runs)
        options.append(_Option(runs=runs, mark_runs=p.runs, star=star))
    probe = Question()
    if _correct_set(options, ans, probe)[0]:
        return stem[:k], options
    return stem, []


def _cloze_escape(s):
    return re.sub(r'([\\}#~/"])', r'\\\1', s)


def to_cloze(stem_html):
    count = 0

    def code(inner):
        nonlocal count
        count += 1
        text = html.unescape(re.sub(r'<[^>]+>', '', inner)).replace('\x00', '[').replace('\x01', ']')
        opts = text.split('|||') if '|||' in text else text.split(',')
        opts = [o.strip() for o in opts if o.strip()]
        starred = [o for o in opts if o.startswith('*') or o.endswith('*')]
        if starred:
            parts = [('=' if o in starred else '') + _cloze_escape(o.strip('*').strip()) for o in opts]
            body = '{1:MULTICHOICE:' + '~'.join(parts) + '}'
        elif len(opts) == 1 and NUMBER_RE.match(opts[0]):
            m = NUMBER_RE.match(opts[0])
            body = '{1:NUMERICAL:=' + m.group(1) + ':' + (m.group(2) or '0') + '}'
        else:
            body = '{1:SHORTANSWER:' + '~'.join('=' + _cloze_escape(o) for o in opts) + '}'
        return html.escape(body, quote=False)

    s = stem_html.replace('\\[', '\x00').replace('\\]', '\x01')
    s = CLOZE_RE.sub(lambda m: code(m.group(1)), s)
    s = BLANK_RE.sub(lambda m: code(m.group(1)), s)
    return s.replace('\x00', '[').replace('\x01', ']'), count


def _title(number, q):
    words = q.stem_text.split()
    if q.type in ('cloze',) + GAP_TYPES:
        words = re.sub(r'\[\[.*?\]\]', '___', q.stem_text).split()
    snippet = ' '.join(words[:10])
    if len(words) > 10:
        snippet += '…'
    prefix = f'Q{number:02d}' if number is not None else 'Q'
    return f'{prefix} {snippet}'.strip()
