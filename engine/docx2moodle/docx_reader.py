"""Reads a .docx file into paragraphs and tables of formatted runs.

Only the standard library is used: a .docx is a zip of XML parts. We keep what
the question parser needs (text, bold, italic, underline, highlight, super/
subscript, code font, images, equations, automatic list numbering) and drop the
rest.
"""
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from .omml import omml_to_latex

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
V = 'urn:schemas-microsoft-com:vml'
MC = 'http://schemas.openxmlformats.org/markup-compatibility/2006'
PR = 'http://schemas.openxmlformats.org/package/2006/relationships'

# Stands in for an image or an equation in plain text, so that character
# offsets in the text line up with the runs.
OBJ = '￼'

# Written in place of a picture that the file only links to (Insert → Pictures →
# "Link to File"): its bytes are not in the .docx, so it cannot be carried over.
MISSING_IMAGE = '[picture not saved in the file: {}]'

CODE_FONTS = {'consolas', 'courier new', 'courier', 'lucida console', 'menlo', 'monaco', 'source code pro'}
MIME = {
    '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif',
    '.bmp': 'image/bmp', '.svg': 'image/svg+xml', '.webp': 'image/webp',
    '.emf': 'image/x-emf', '.wmf': 'image/x-wmf', '.tif': 'image/tiff', '.tiff': 'image/tiff',
}


class DocxError(Exception):
    """The file cannot be read as a Word document."""


def w(tag):
    return f'{{{W}}}{tag}'


@dataclass
class Run:
    text: str = ''
    bold: bool = False
    italic: bool = False
    underline: bool = False
    highlight: bool = False
    sup: bool = False
    sub: bool = False
    code: bool = False
    image: str | None = None
    linked: str | None = None   # a picture the file only links to: its file name, shown as MISSING_IMAGE
    math: str | None = None
    math_display: bool = False

    @property
    def plain(self):
        return OBJ if self.is_object else self.text

    @property
    def is_object(self):
        return bool(self.image or self.linked) or self.math is not None


@dataclass
class Paragraph:
    runs: list = field(default_factory=list)
    label: str = ''         # automatic numbering as Word displays it: "1.", "a)", "•"
    label_kind: str = ''    # decimal | letter | roman | bullet
    label_num: int = 0
    level: int = 0
    list_key: tuple | None = None
    style: str = ''

    @property
    def text(self):
        return ''.join(r.plain for r in self.runs)


@dataclass
class Table:
    rows: list  # rows -> cells -> paragraphs


@dataclass
class Document:
    blocks: list
    images: dict  # name -> (bytes, mime)


def read_docx(source):
    """Read a path or file object. Raises DocxError for anything that is not a .docx."""
    try:
        z = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError) as e:
        raise DocxError('not a .docx file. Old .doc files and Word files saved as web pages (MHT) '
                        'must be re-saved as "Word Document (.docx)"') from e
    with z:
        names = set(z.namelist())
        if 'word/document.xml' not in names:
            raise DocxError('no Word content found in this file (word/document.xml is missing)')
        try:
            body = ET.fromstring(z.read('word/document.xml')).find(w('body'))
            rels = _read_rels(z, 'word/_rels/document.xml.rels', names)
            numbering = _Numbering(z.read('word/numbering.xml') if 'word/numbering.xml' in names else None)
            styles = _read_styles(z.read('word/styles.xml') if 'word/styles.xml' in names else None)
        except ET.ParseError as e:
            raise DocxError(f'the document XML is damaged: {e}') from e
        reader = _Reader(z, names, rels, numbering, styles)
        blocks = reader.blocks(body) if body is not None else []
        return Document(blocks=blocks, images=reader.images)


def _val(el, default=None):
    if el is None:
        return default
    return el.get(w('val'), default)


def _on(el):
    """Word toggles: <w:b/> is on, <w:b w:val="0"/> is off."""
    return el is not None and el.get(w('val'), 'true').lower() not in ('0', 'false', 'off', 'none')


def _read_rels(z, path, names):
    if path not in names:
        return {}
    rels = {}
    for rel in ET.fromstring(z.read(path)).findall(f'{{{PR}}}Relationship'):
        target = rel.get('Target', '')
        if rel.get('TargetMode') == 'External':
            rels[rel.get('Id')] = Linked(target)
        else:
            rels[rel.get('Id')] = posixpath.normpath(posixpath.join('word', target))
    return rels


class Linked(str):
    """A relationship target outside the package, such as a linked picture's file path."""

    @property
    def basename(self):
        return unquote(re.split(r'[\\/]', self.rstrip('/\\'))[-1]) or 'picture'


def _read_styles(data):
    """styleId -> (numId, ilvl) for paragraph styles that carry list numbering."""
    if not data:
        return {}
    raw = {}
    for st in ET.fromstring(data).findall(w('style')):
        sid = st.get(w('styleId'))
        num = st.find(f'{w("pPr")}/{w("numPr")}')
        raw[sid] = (
            _val(st.find(w('basedOn'))),
            _val(num.find(w('numId'))) if num is not None else None,
            _val(num.find(w('ilvl'))) if num is not None else None,
        )
    out = {}
    for sid in raw:
        seen, cur = set(), sid
        while cur in raw and cur not in seen:
            seen.add(cur)
            based, num_id, ilvl = raw[cur]
            if num_id:
                out[sid] = (num_id, int(ilvl or 0))
                break
            cur = based
    return out


def _letters(n, upper):
    s = chr(ord('a') + (n - 1) % 26) * ((n - 1) // 26 + 1)
    return s.upper() if upper else s


def _roman(n, upper):
    vals = [(1000, 'm'), (900, 'cm'), (500, 'd'), (400, 'cd'), (100, 'c'), (90, 'xc'),
            (50, 'l'), (40, 'xl'), (10, 'x'), (9, 'ix'), (5, 'v'), (4, 'iv'), (1, 'i')]
    out = ''
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out.upper() if upper else out


def _format_number(n, fmt):
    if fmt == 'decimalZero':
        return f'{n:02d}'
    if fmt in ('lowerLetter', 'upperLetter'):
        return _letters(n, fmt == 'upperLetter')
    if fmt in ('lowerRoman', 'upperRoman'):
        return _roman(n, fmt == 'upperRoman')
    return str(n)


class _Numbering:
    """Replays Word's list counters so auto-numbered paragraphs get their visible label."""

    def __init__(self, data):
        self.abstract = {}
        self.nums = {}
        self.counters = {}
        if not data:
            return
        root = ET.fromstring(data)
        for an in root.findall(w('abstractNum')):
            levels = {}
            for lvl in an.findall(w('lvl')):
                levels[int(lvl.get(w('ilvl'), '0'))] = (
                    _val(lvl.find(w('numFmt')), 'decimal'),
                    _val(lvl.find(w('lvlText')), ''),
                    int(_val(lvl.find(w('start')), '1')),
                )
            self.abstract[an.get(w('abstractNumId'))] = levels
        for num in root.findall(w('num')):
            overrides = {}
            for o in num.findall(w('lvlOverride')):
                so = o.find(w('startOverride'))
                if so is not None:
                    overrides[int(o.get(w('ilvl'), '0'))] = int(_val(so, '1'))
            self.nums[num.get(w('numId'))] = (_val(num.find(w('abstractNumId'))), overrides)

    def next(self, num_id, ilvl):
        if num_id not in self.nums:
            return None
        abs_id, overrides = self.nums[num_id]
        levels = self.abstract.get(abs_id, {})
        if ilvl not in levels:
            return None
        # Lists that share an abstract definition continue each other's numbering
        # unless one of them restarts it with a start override.
        key = ('num', num_id) if overrides else ('abs', abs_id)
        counters = self.counters.setdefault(key, {})
        fmt, text, start = levels[ilvl]
        counters[ilvl] = counters.get(ilvl, overrides.get(ilvl, start) - 1) + 1
        for deeper in [k for k in counters if k > ilvl]:
            del counters[deeper]
        if fmt == 'none':
            return None
        if fmt == 'bullet':
            return '•', 'bullet', key, counters[ilvl]

        def sub(m):
            k = int(m.group(1)) - 1
            f, _, s = levels.get(k, ('decimal', '', 1))
            return _format_number(counters.get(k, overrides.get(k, s)), f)

        label = re.sub(r'%(\d)', sub, text)
        if 'Letter' in fmt:
            kind = 'letter'
        elif 'Roman' in fmt:
            kind = 'roman'
        else:
            kind = 'decimal'
        return label, kind, key, counters[ilvl]


class _Reader:
    def __init__(self, z, names, rels, numbering, styles):
        self.z = z
        self.names = names
        self.rels = rels
        self.numbering = numbering
        self.styles = styles
        self.images = {}

    def blocks(self, parent):
        out = []
        for child in parent:
            if child.tag == w('p'):
                out.append(self.paragraph(child))
            elif child.tag == w('tbl'):
                out.append(self.table(child))
            elif child.tag == w('sdt'):
                content = child.find(w('sdtContent'))
                if content is not None:
                    out.extend(self.blocks(content))
        return out

    def table(self, tbl):
        rows = []
        for tr in tbl.findall(w('tr')):
            cells = []
            for tc in tr.findall(w('tc')):
                cells.append([b for b in self.blocks(tc) if isinstance(b, Paragraph)])
            rows.append(cells)
        return Table(rows=rows)

    def paragraph(self, p):
        para = Paragraph()
        ppr = p.find(w('pPr'))
        num_id, ilvl = None, 0
        if ppr is not None:
            para.style = _val(ppr.find(w('pStyle')), '')
            num = ppr.find(w('numPr'))
            if num is not None:
                num_id = _val(num.find(w('numId')))
                ilvl = int(_val(num.find(w('ilvl')), '0'))
        if num_id is None and para.style in self.styles:
            num_id, ilvl = self.styles[para.style]
        if num_id and num_id != '0':
            got = self.numbering.next(num_id, ilvl)
            if got:
                para.label, para.label_kind, para.list_key, para.label_num = got
                para.level = ilvl
        self._inline(p, para.runs)
        return para

    def _inline(self, el, out):
        for child in el:
            tag = child.tag
            if tag == w('r'):
                self._run(child, out)
            elif tag in (w('hyperlink'), w('ins'), w('smartTag'), w('fldSimple'), w('customXml'), w('moveTo')):
                self._inline(child, out)
            elif tag == w('sdt'):
                content = child.find(w('sdtContent'))
                if content is not None:
                    self._inline(content, out)
            elif tag == f'{{{M}}}oMath':
                out.append(Run(math=omml_to_latex(child)))
            elif tag == f'{{{M}}}oMathPara':
                for om in child.iter(f'{{{M}}}oMath'):
                    out.append(Run(math=omml_to_latex(om), math_display=True))

    def _run(self, r, out):
        fmt = {}
        rpr = r.find(w('rPr'))
        if rpr is not None:
            fmt['bold'] = _on(rpr.find(w('b')))
            fmt['italic'] = _on(rpr.find(w('i')))
            fmt['underline'] = _on(rpr.find(w('u')))
            shd = rpr.find(w('shd'))
            fill = (shd.get(w('fill')) or '').lower() if shd is not None else ''
            fmt['highlight'] = _on(rpr.find(w('highlight'))) or fill not in ('', 'auto', 'ffffff')
            va = _val(rpr.find(w('vertAlign')), '')
            fmt['sup'] = va == 'superscript'
            fmt['sub'] = va == 'subscript'
            fonts = rpr.find(w('rFonts'))
            if fonts is not None:
                face = (fonts.get(w('ascii')) or fonts.get(w('hAnsi')) or '').lower()
                fmt['code'] = face in CODE_FONTS
        text = []

        def flush():
            if text:
                out.append(Run(text=''.join(text), **fmt))
                text.clear()

        for child in r:
            tag = child.tag
            if tag == w('t'):
                text.append(child.text or '')
            elif tag == w('tab'):
                text.append('\t')
            elif tag in (w('br'), w('cr')):
                text.append('\n')
            elif tag == w('noBreakHyphen'):
                text.append('-')
            elif tag == w('sym'):
                code = int(child.get(w('char'), '0'), 16)
                if 0x20 <= code < 0xF000:
                    text.append(chr(code))
            elif tag in (w('drawing'), w('pict'), w('object'), f'{{{MC}}}AlternateContent'):
                for name in self._images_in(child):
                    flush()
                    if isinstance(name, Linked):
                        out.append(Run(linked=name.basename))
                    else:
                        out.append(Run(image=name, **fmt))
        flush()

    def _images_in(self, el):
        if el.tag == f'{{{MC}}}AlternateContent':
            # Choice and Fallback show the same picture; take one of them.
            for branch in list(el.findall(f'{{{MC}}}Choice')) + list(el.findall(f'{{{MC}}}Fallback')):
                found = self._images_in(branch)
                if found:
                    return found
            return []
        # "Insert and Link" pictures carry both r:embed and r:link; the embedded copy wins.
        ids = [b.get(f'{{{R}}}embed') or b.get(f'{{{R}}}link') for b in el.iter(f'{{{A}}}blip')]
        ids += [d.get(f'{{{R}}}id') for d in el.iter(f'{{{V}}}imagedata')]
        names = []
        for rid in dict.fromkeys(i for i in ids if i):
            name = self._load_image(rid)
            if name:
                names.append(name)
        return names

    def _load_image(self, rid):
        """The image's name once loaded, a Linked target for a picture kept outside the file, or None."""
        path = self.rels.get(rid)
        if isinstance(path, Linked):
            return path
        if not path or path not in self.names:
            return None
        name = posixpath.basename(path)
        if name not in self.images:
            ext = posixpath.splitext(name)[1].lower()
            self.images[name] = (self.z.read(path), MIME.get(ext, 'application/octet-stream'))
        return name
