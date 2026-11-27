# docx2moodle engine

Converts a Word (.docx) quiz into Moodle XML. It uses only the Python standard library (3.10+) and has no dependencies.

```
python3 -m docx2moodle quiz.docx                 # writes quiz.xml next to it
python3 -m docx2moodle quiz.docx -o out.xml --category "Week 1" --json quiz.json
python3 -m unittest discover -s tests -t .       # run from engine/
python3 examples/make_sample.py                  # builds examples/sample-quiz.docx
```

```python
from docx2moodle import convert, to_moodle_xml
quiz = convert('quiz.docx')          # Quiz: questions, images, warnings
xml = to_moodle_xml(quiz)
quiz.to_dict()                       # JSON for a review screen
```

## Pipeline

| file | job |
| --- | --- |
| `docx_reader.py` | unzips the .docx and turns it into paragraphs and tables of runs (bold, italic, underline, highlight, sup/sub, code font, images, equations). It replays Word's automatic numbering so "1." and "a)" from list styles are visible to the parser. |
| `omml.py` | converts Word equations (Office Math) to LaTeX, which Moodle's MathJax renders |
| `parser.py` | splits the lines into questions and decides each one's type and correct answer |
| `render.py` | turns runs into HTML and text |
| `model.py` | `Quiz`, `Question`, `Choice`: what a review UI edits |
| `moodle_xml.py` | writes Moodle XML, with images embedded as base64 `@@PLUGINFILE@@` files |
| `validate.py` | `problems(q)`: what Moodle would reject, so an export can be stopped. `image_notes(q, mimes)`: pictures students would not see (EMF/WMF/TIFF, linked-only, missing), added to the question's warnings |

## Writing the Word file

| what | how |
| --- | --- |
| question | `1.` `1)` `Q1.` `Question 1:` or Word numbering. Numbers go up; restarting at 1 starts a new section. With no numbers at all, questions are split on blank lines. |
| options | `a)` `A.` `(a)`, or `1)` under `1.` questions, bullets, several on one line (`A) x B) y`), or plain lines when one of them is marked |
| right answer | `*` before or after the option, bold, highlight, `Ans: B`, `Ans: A, C` (multiple response), or an `Answer Key` section at the end (lines `1. B`, `1-B 2-C`, or a table). Indonesian works too: `Jawaban:`, `Kunci:`, a `Kunci Jawaban` section |
| true/false | `T* F`, `True / False*`, options True/False, or `Ans: True` |
| short answer | `Answer: Rome \| Roma` (5 words or fewer) |
| numeric | `Ans: 9.81 ± 0.05` (also `+-`, `+/-`) |
| essay | `Answer:` followed by the model answer, or no answer at all |
| cloze | `[[*Arizona, Utah]]` dropdown, `[[deep, very deep]]` typed, `[[446 ± 1]]` number, `____ [word]`. Use `\|\|\|` when answers contain commas and `\[` for a literal bracket. |
| matching | a question that asks to match ("match", "jodohkan", "pasangkan", "cocokkan", "hubungkan") or has `Type: matching`, then `Term = Match` lines (`= Extra` for a wrong answer), two lists `1) 2) 3)` and `a. b. c.` (side by side or stacked) with a key such as `Ans: 1-b, 2-c, 3-a` / `1b 2c 3a` / `BCA`, or a two-column table (one pair per row, bold or "Kolom A/B" header skipped) |
| shared passage | "Use the table to answer questions 3 to 5" or "...the next 3 questions", then the passage or table |
| metadata | `Points:` `Category: A/B` `Feedback:` (it may run over several lines) `Correct Feedback:` `Incorrect Feedback:` `Choice Feedback:` (one line per option) `Title:` `Type:` `Tags:` `Topic:` `Difficulty:` `Bloom:`. A `Category:` before the first question becomes the default. |

When a question can't be converted safely, the engine stays within what Moodle accepts and records a warning. For example, a multiple choice question with no marked answer becomes an essay with its options listed, because Moodle rejects the whole import file if a multiple choice question has no 100% answer.
