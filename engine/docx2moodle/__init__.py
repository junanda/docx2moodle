"""Convert a Word (.docx) quiz into Moodle XML.

    from docx2moodle import convert, to_moodle_xml
    quiz = convert('test.docx')
    xml = to_moodle_xml(quiz)
"""
from .docx_reader import DocxError, read_docx
from .model import Choice, Question, Quiz
from .moodle_xml import to_moodle_xml
from .parser import parse, to_cloze
from .validate import image_notes, problems

__all__ = ['convert', 'parse', 'read_docx', 'to_moodle_xml', 'DocxError', 'Quiz', 'Question', 'Choice',
           'image_notes', 'problems', 'to_cloze']


def convert(source, category=None):
    """Read a .docx path or file object and return the parsed Quiz."""
    return parse(read_docx(source), category=category)
