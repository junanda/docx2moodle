"""Builds small but valid .docx files for tests and samples.

    build_docx([P('1. What is 2 + 2?'), P('A) 3'), P('B) 4', b=True)])
"""
import io
import struct
import zipfile
import zlib
from urllib.parse import quote
from xml.sax.saxutils import escape

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')


def R(text, b=False, i=False, u=False, hl=False, sup=False, sub=False, font=None):
    return ('r', text, dict(b=b, i=i, u=u, hl=hl, sup=sup, sub=sub, font=font))


def IMG(name='image1.png', linked=False):
    """A picture. linked=True only points at a file on the author's disk, as "Link to File" does."""
    return ('img', name, linked)


def MATH(omml, display=False):
    return ('math', omml, display)


def BR():
    return ('br',)


def P(*runs, num=None, **fmt):
    """A paragraph. Plain strings become runs; keyword formatting applies to them."""
    return {'p': [R(x, **fmt) if isinstance(x, str) else x for x in runs], 'num': num}


def T(rows):
    return {'tbl': rows}


def png(w=2, h=2, rgb=(200, 30, 30)):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


NUMBERING = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering {NS}>
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>
    <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="upperLetter"/><w:lvlText w:val="%2)"/></w:lvl>
  </w:abstractNum>
  <w:abstractNum w:abstractNumId="1">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="%1)"/></w:lvl>
  </w:abstractNum>
  <w:abstractNum w:abstractNumId="2">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/></w:lvl>
  </w:abstractNum>
  <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
  <w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>
  <w:num w:numId="3"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>
  <w:num w:numId="4"><w:abstractNumId w:val="2"/></w:num>
</w:numbering>'''


class _Doc:
    def __init__(self):
        self.images = {}
        self.linked = {}

    def run(self, spec):
        kind = spec[0]
        if kind == 'br':
            return '<w:r><w:br/></w:r>'
        if kind == 'math':
            xml = f'<m:oMath>{spec[1]}</m:oMath>'
            return f'<m:oMathPara>{xml}</m:oMathPara>' if spec[2] else xml
        if kind == 'img':
            _, name, linked = spec
            table = self.linked if linked else self.images
            rid = table.setdefault(name, f'rIdImg{len(self.images) + len(self.linked) + 1}')
            n = len(self.images) + len(self.linked)
            return (f'<w:r><w:drawing><wp:inline><wp:extent cx="190500" cy="190500"/>'
                    f'<wp:docPr id="{n}" name="Picture {n}"/><a:graphic>'
                    f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
                    f'<pic:nvPicPr><pic:cNvPr id="{n}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr>'
                    f'<pic:blipFill><a:blip r:{'link' if linked else 'embed'}="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                    f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="190500" cy="190500"/></a:xfrm>'
                    f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData>'
                    f'</a:graphic></wp:inline></w:drawing></w:r>')
        _, text, f = spec
        rpr = ''
        if f['font']:
            rpr += f'<w:rFonts w:ascii="{f["font"]}" w:hAnsi="{f["font"]}"/>'
        if f['b']:
            rpr += '<w:b/>'
        if f['i']:
            rpr += '<w:i/>'
        if f['hl']:
            rpr += '<w:highlight w:val="yellow"/>'
        if f['u']:
            rpr += '<w:u w:val="single"/>'
        if f['sup'] or f['sub']:
            rpr += f'<w:vertAlign w:val="{"superscript" if f["sup"] else "subscript"}"/>'
        rpr = f'<w:rPr>{rpr}</w:rPr>' if rpr else ''
        return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'

    def block(self, spec):
        if 'tbl' in spec:
            rows = ''.join(
                '<w:tr>' + ''.join(f'<w:tc><w:p>{self.run(c if isinstance(c, tuple) else R(str(c)))}</w:p></w:tc>'
                                  for c in row) + '</w:tr>'
                for row in spec['tbl'])
            return f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr>{rows}</w:tbl>'
        ppr = ''
        if spec['num']:
            num_id, ilvl = spec['num']
            ppr = f'<w:pPr><w:numPr><w:ilvl w:val="{ilvl}"/><w:numId w:val="{num_id}"/></w:numPr></w:pPr>'
        return f'<w:p>{ppr}{"".join(self.run(r) for r in spec["p"])}</w:p>'


def build_docx(blocks, numbering=None, images=None):
    """Return .docx bytes. images maps image names to bytes (default: a tiny PNG)."""
    doc = _Doc()
    body = ''.join(doc.block(b if isinstance(b, dict) else P(b)) for b in blocks)
    if numbering is None:
        numbering = any(isinstance(b, dict) and b.get('num') for b in blocks)
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {NS}><w:body>{body}'
                f'<w:sectPr/></w:body></w:document>')
    rels = ''.join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                   f'relationships/image" Target="media/{name}"/>' for name, rid in doc.images.items())
    rels += ''.join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                    f'relationships/image" Target="file:///C:/Users/teacher/Pictures/{quote(name)}" '
                    'TargetMode="External"/>' for name, rid in doc.linked.items())
    if numbering:
        rels += ('<Relationship Id="rIdNum" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                 'relationships/numbering" Target="numbering.xml"/>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Default Extension="png" ContentType="image/png"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
                   'officedocument.wordprocessingml.document.main+xml"/>'
                   + ('<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-'
                      'officedocument.wordprocessingml.numbering+xml"/>' if numbering else '')
                   + '</Types>')
        z.writestr('_rels/.rels',
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                   'relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr('word/_rels/document.xml.rels',
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}'
                   '</Relationships>')
        z.writestr('word/document.xml', document)
        if numbering:
            z.writestr('word/numbering.xml', NUMBERING)
        for name in doc.images:
            z.writestr(f'word/media/{name}', (images or {}).get(name, png()))
    return buf.getvalue()


FRACTION = '<m:f><m:num><m:r><m:t>1</m:t></m:r></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f>'
SQUARE = ('<m:sSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup>'
          '<m:r><m:t>+</m:t></m:r><m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/>'
          '<m:e><m:r><m:t>y</m:t></m:r></m:e></m:rad>')
