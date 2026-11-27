"""Keeps edited question HTML to the small set of tags Moodle questions need.

Everything a browser's contenteditable can produce goes through here before it
is stored: scripts, styles, event handlers and foreign images are dropped.
"""
import html
from html.parser import HTMLParser

from docx2moodle.render import IMAGE_SRC

ALLOWED = {'p', 'br', 'strong', 'em', 'u', 'sub', 'sup', 'code', 'pre', 'img', 'table', 'thead', 'tbody',
           'tr', 'td', 'th', 'ol', 'ul', 'li'}
RENAME = {'b': 'strong', 'i': 'em', 'div': 'p'}
ATTRS = {'img': {'src', 'alt'}, 'td': {'colspan', 'rowspan'}, 'th': {'colspan', 'rowspan'},
         'ol': {'type'}, 'table': {'border', 'cellpadding'}}
VOID = {'br', 'img'}
DROP_CONTENT = {'script', 'style', 'template', 'iframe', 'object', 'svg', 'math', 'head', 'title'}


class _Cleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.stack = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in DROP_CONTENT:
            self.skip += 1
            return
        if self.skip:
            return
        tag = RENAME.get(tag, tag)
        if tag not in ALLOWED:
            return
        kept = []
        for name, value in attrs:
            if name not in ATTRS.get(tag, ()) or value is None:
                continue
            if tag == 'img' and name == 'src' and not value.startswith(IMAGE_SRC):
                return  # only images that travel inside the file
            kept.append(f' {name}="{html.escape(value)}"')
        if tag == 'img' and not any(k.startswith(' src=') for k in kept):
            return
        self.out.append(f'<{tag}{"".join(kept)}>')
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        tag = RENAME.get(tag, tag)
        if tag not in VOID and self.stack and self.stack[-1] == tag:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in DROP_CONTENT:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        tag = RENAME.get(tag, tag)
        if tag not in self.stack:
            return
        while self.stack:
            top = self.stack.pop()
            self.out.append(f'</{top}>')
            if top == tag:
                break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))

    def result(self):
        while self.stack:
            self.out.append(f'</{self.stack.pop()}>')
        return ''.join(self.out)


def clean_html(value):
    if not value:
        return ''
    c = _Cleaner()
    c.feed(str(value))
    c.close()
    s = c.result().strip()
    # An editor left empty often holds <p><br></p>.
    return '' if s in ('<p></p>', '<p><br></p>', '<br>') else s
