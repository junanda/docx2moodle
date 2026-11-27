"""Command line: python -m docx2moodle quiz.docx [-o quiz.xml]"""
import argparse
import json
import sys
from pathlib import Path

from . import DocxError, convert, to_moodle_xml


def main(argv=None):
    ap = argparse.ArgumentParser(prog='docx2moodle', description='Convert a Word (.docx) quiz into Moodle XML.')
    ap.add_argument('input', help='the .docx file')
    ap.add_argument('-o', '--output', help='where to write the XML (default: next to the input)')
    ap.add_argument('--category', help='Moodle question bank category for questions that do not set one')
    ap.add_argument('--json', metavar='PATH', help='also write the parsed questions as JSON')
    ap.add_argument('-q', '--quiet', action='store_true', help='print nothing but errors')
    args = ap.parse_args(argv)

    try:
        quiz = convert(args.input, category=args.category)
    except FileNotFoundError:
        print(f'error: {args.input} not found', file=sys.stderr)
        return 2
    except DocxError as e:
        print(f'error: {e}', file=sys.stderr)
        return 2

    out = Path(args.output) if args.output else Path(args.input).with_suffix('.xml')
    out.write_text(to_moodle_xml(quiz), encoding='utf-8')
    if args.json:
        Path(args.json).write_text(json.dumps(quiz.to_dict(), indent=2, ensure_ascii=False), encoding='utf-8')

    if not args.quiet:
        counts = ', '.join(f'{n} {t}' for t, n in quiz.summary().most_common())
        print(f'{len(quiz.questions)} questions ({counts or "none"}) -> {out}')
        for w in quiz.warnings:
            print(f'  ! {w}')
        for q in quiz.questions:
            for w in q.warnings:
                print(f'  ! Q{q.number}: {w}')
    return 0 if quiz.questions else 1


if __name__ == '__main__':
    sys.exit(main())
