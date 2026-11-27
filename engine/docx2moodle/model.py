"""The converted quiz: what the review screen edits and the Moodle writer reads."""
from collections import Counter
from dataclasses import asdict, dataclass, field, fields

# Question types, named as Moodle names them.
TYPES = ('multichoice', 'truefalse', 'shortanswer', 'numerical', 'essay', 'matching', 'cloze', 'gapselect', 'ddwtos',
         'ordering', 'description')
# Gap types keep their gaps in the text as [[answer]], like cloze before it is saved.
GAP_TYPES = ('gapselect', 'ddwtos')


def _known(cls, d):
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in d.items() if k in names}


@dataclass
class Choice:
    html: str
    text: str
    correct: bool = False
    feedback: str = ''

    @classmethod
    def from_dict(cls, d):
        return cls(**_known(cls, d))


@dataclass
class Question:
    number: int | None = None
    type: str = 'essay'
    title: str = ''
    stem_html: str = ''
    stem_text: str = ''
    choices: list = field(default_factory=list)       # multichoice
    single: bool = True                               # multichoice: one answer or many
    answer_numbering: str = 'abc'                     # abc | ABCD | 123 | none
    shuffle: bool = True
    true_answer: bool | None = None                   # truefalse
    answers: list = field(default_factory=list)       # shortanswer: accepted answers
    case_sensitive: bool = False                      # shortanswer: "Paris" is not "paris"
    numeric: tuple | None = None                      # numerical: (value, tolerance)
    unit: str = ''                                    # numerical: optional unit, e.g. "cm"
    distractors: list = field(default_factory=list)   # gapselect, ddwtos: extra wrong words
    items: list = field(default_factory=list)         # ordering: the items in the right order
    pairs: list = field(default_factory=list)         # matching: (prompt html, answer text)
    grader_info: str = ''                             # essay: model answer for the marker
    points: float = 1.0
    category: str | None = None
    tags: list = field(default_factory=list)
    general_feedback: str = ''
    correct_feedback: str = ''
    incorrect_feedback: str = ''
    warnings: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, d):
        """Rebuild a question from its to_dict() form; unknown keys are ignored."""
        data = _known(cls, d)
        data['choices'] = [Choice.from_dict(c) for c in d.get('choices') or []]
        data['pairs'] = [tuple(p) for p in d.get('pairs') or []]
        if data.get('numeric') is not None:
            data['numeric'] = tuple(data['numeric'])
        return cls(**data)


@dataclass
class Quiz:
    questions: list = field(default_factory=list)
    images: dict = field(default_factory=dict)        # name -> (bytes, mime)
    warnings: list = field(default_factory=list)

    def summary(self):
        return Counter(q.type for q in self.questions)

    def to_dict(self):
        """JSON-ready form (image bytes left out) for a review UI."""
        return {
            'questions': [asdict(q) for q in self.questions],
            'images': {name: mime for name, (_, mime) in self.images.items()},
            'warnings': list(self.warnings),
        }
