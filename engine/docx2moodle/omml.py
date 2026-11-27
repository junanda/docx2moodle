"""Office Math (OMML) to LaTeX, for Moodle's MathJax filter.

Covers what shows up in school and university tests: fractions, powers and
indices, roots, brackets, sums and integrals, functions, accents, matrices.
Anything unknown falls back to its contents, so text is never lost.
"""
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'

SYMBOLS = {
    '×': r'\times ', '÷': r'\div ', '±': r'\pm ', '∓': r'\mp ', '≤': r'\le ', '≥': r'\ge ',
    '≠': r'\ne ', '≈': r'\approx ', '≡': r'\equiv ', '∞': r'\infty ', '→': r'\to ', '←': r'\leftarrow ',
    '⇒': r'\Rightarrow ', '⇔': r'\Leftrightarrow ', '⋅': r'\cdot ', '·': r'\cdot ', '∈': r'\in ',
    '∉': r'\notin ', '⊂': r'\subset ', '⊆': r'\subseteq ', '∪': r'\cup ', '∩': r'\cap ', '∅': r'\emptyset ',
    '∀': r'\forall ', '∃': r'\exists ', '∂': r'\partial ', '∇': r'\nabla ', '°': r'^{\circ}',
    '…': r'\ldots ', '⋯': r'\cdots ', '−': '-', '∠': r'\angle ', '△': r'\triangle ', '∝': r'\propto ',
    '√': r'\surd ', '∑': r'\sum ', '∏': r'\prod ', '∫': r'\int ', '′': "'",
    'α': r'\alpha ', 'β': r'\beta ', 'γ': r'\gamma ', 'δ': r'\delta ', 'ε': r'\epsilon ', 'ζ': r'\zeta ',
    'η': r'\eta ', 'θ': r'\theta ', 'ι': r'\iota ', 'κ': r'\kappa ', 'λ': r'\lambda ', 'μ': r'\mu ',
    'ν': r'\nu ', 'ξ': r'\xi ', 'π': r'\pi ', 'ρ': r'\rho ', 'σ': r'\sigma ', 'τ': r'\tau ',
    'υ': r'\upsilon ', 'φ': r'\phi ', 'χ': r'\chi ', 'ψ': r'\psi ', 'ω': r'\omega ',
    'Γ': r'\Gamma ', 'Δ': r'\Delta ', 'Θ': r'\Theta ', 'Λ': r'\Lambda ', 'Ξ': r'\Xi ', 'Π': r'\Pi ',
    'Σ': r'\Sigma ', 'Φ': r'\Phi ', 'Ψ': r'\Psi ', 'Ω': r'\Omega ',
}
LATEX_SPECIAL = {'#': r'\#', '$': r'\$', '%': r'\%', '&': r'\&', '_': r'\_', '{': r'\{', '}': r'\}', '\\': r'\backslash '}
FUNCS = {'sin', 'cos', 'tan', 'sec', 'csc', 'cot', 'arcsin', 'arccos', 'arctan', 'sinh', 'cosh', 'tanh',
         'log', 'ln', 'lg', 'exp', 'lim', 'max', 'min', 'det', 'gcd', 'deg'}
NARY = {'∑': r'\sum', '∏': r'\prod', '∐': r'\coprod', '∫': r'\int', '∬': r'\iint', '∭': r'\iiint',
        '∮': r'\oint', '⋃': r'\bigcup', '⋂': r'\bigcap'}
ACCENTS = {'̂': r'\hat', '̃': r'\tilde', '̄': r'\bar', '̅': r'\bar', '⃗': r'\vec',
           '̇': r'\dot', '̈': r'\ddot', '̌': r'\check', '́': r'\acute',
           '̀': r'\grave', '̆': r'\breve'}
DELIMS = {'(': '(', ')': ')', '[': '[', ']': ']', '{': r'\{', '}': r'\}', '|': '|', '‖': r'\|',
          '⟨': r'\langle', '⟩': r'\rangle', '〈': r'\langle', '〉': r'\rangle', '⌊': r'\lfloor',
          '⌋': r'\rfloor', '⌈': r'\lceil', '⌉': r'\rceil', '': '.'}


def m(tag):
    return f'{{{M}}}{tag}'


def omml_to_latex(el):
    return ' '.join(_conv(el).split())


def _prop(el, prop_parent, prop, default=None):
    pr = el.find(m(prop_parent))
    if pr is None:
        return default
    node = pr.find(m(prop))
    if node is None:
        return default
    return node.get(m('val'), default if default is not None else 'on')


def _part(el, name):
    child = el.find(m(name))
    return _conv(child) if child is not None else ''


def _children(el):
    return ''.join(_conv(c) for c in el if not c.tag.endswith('Pr'))


def _text(s):
    return ''.join(SYMBOLS.get(ch) or LATEX_SPECIAL.get(ch) or ch for ch in s)


def _conv(el):
    tag = el.tag.rsplit('}', 1)[-1]
    if tag.endswith('Pr'):
        return ''
    if tag == 'r':
        return _text(''.join(t.text or '' for t in el.iter(m('t'))))
    if tag == 'f':
        num, den = _part(el, 'num'), _part(el, 'den')
        kind = _prop(el, 'fPr', 'type', 'bar')
        if kind == 'lin':
            return f'{num}/{den}'
        if kind == 'noBar':
            return rf'\genfrac{{}}{{}}{{0pt}}{{}}{{{num}}}{{{den}}}'
        return rf'\frac{{{num}}}{{{den}}}'
    if tag == 'sSup':
        return f'{{{_part(el, "e")}}}^{{{_part(el, "sup")}}}'
    if tag == 'sSub':
        return f'{{{_part(el, "e")}}}_{{{_part(el, "sub")}}}'
    if tag == 'sSubSup':
        return f'{{{_part(el, "e")}}}_{{{_part(el, "sub")}}}^{{{_part(el, "sup")}}}'
    if tag == 'sPre':
        return f'{{}}_{{{_part(el, "sub")}}}^{{{_part(el, "sup")}}}{{{_part(el, "e")}}}'
    if tag == 'rad':
        deg = _part(el, 'deg').strip()
        hide = _prop(el, 'radPr', 'degHide', 'off') not in ('off', '0', 'false')
        if deg and not hide:
            return rf'\sqrt[{deg}]{{{_part(el, "e")}}}'
        return rf'\sqrt{{{_part(el, "e")}}}'
    if tag == 'd':
        beg = _prop(el, 'dPr', 'begChr', '(')
        end = _prop(el, 'dPr', 'endChr', ')')
        sep = _prop(el, 'dPr', 'sepChr', '|')
        items = [_conv(e) for e in el.findall(m('e'))]
        sep_tex = DELIMS.get(sep, sep)
        return rf'\left{DELIMS.get(beg, beg)} {sep_tex.join(items)} \right{DELIMS.get(end, end)}'
    if tag == 'nary':
        op = _prop(el, 'naryPr', 'chr', '∫')
        out = NARY.get(op, op)
        sub, sup = _part(el, 'sub').strip(), _part(el, 'sup').strip()
        if sub:
            out += f'_{{{sub}}}'
        if sup:
            out += f'^{{{sup}}}'
        return f'{out} {{{_part(el, "e")}}}'
    if tag == 'func':
        name = _part(el, 'fName').strip()
        if name in FUNCS:
            name = '\\' + name
        return f'{name} {{{_part(el, "e")}}}'
    if tag == 'acc':
        cmd = ACCENTS.get(_prop(el, 'accPr', 'chr', '\u0302'), r'\hat')
        return cmd + '{' + _part(el, 'e') + '}'
    if tag == 'bar':
        pos = _prop(el, 'barPr', 'pos', 'bot')
        cmd = r'\overline' if pos == 'top' else r'\underline'
        return cmd + '{' + _part(el, 'e') + '}'
    if tag == 'groupChr':
        pos = _prop(el, 'groupChrPr', 'pos', 'bot')
        cmd = r'\underbrace' if pos == 'bot' else r'\overbrace'
        return cmd + '{' + _part(el, 'e') + '}'
    if tag == 'limLow':
        return f'{_part(el, "e")}_{{{_part(el, "lim")}}}'
    if tag == 'limUpp':
        return f'{_part(el, "e")}^{{{_part(el, "lim")}}}'
    if tag == 'm':
        rows = [' & '.join(_conv(e) for e in mr.findall(m('e'))) for mr in el.findall(m('mr'))]
        return r'\begin{matrix}' + r' \\ '.join(rows) + r'\end{matrix}'
    if tag == 'eqArr':
        return r'\begin{aligned}' + r' \\ '.join(_conv(e) for e in el.findall(m('e'))) + r'\end{aligned}'
    return _children(el)
