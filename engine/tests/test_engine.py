import base64
import io
import unittest
from xml.etree import ElementTree as ET

from docx2moodle import DocxError, Quiz, convert, image_notes, problems, to_moodle_xml
from tests.docx_builder import BR, FRACTION, IMG, MATH, P, R, SQUARE, T, build_docx


def quiz_of(blocks, **kw):
    return convert(io.BytesIO(build_docx(blocks)), **kw)


def xml_of(blocks, **kw):
    quiz = quiz_of(blocks, **kw)
    return quiz, ET.fromstring(to_moodle_xml(quiz).encode('utf-8'))


def correct(q):
    return [c.text for c in q.choices if c.correct]


class AnswerMarkers(unittest.TestCase):
    def test_asterisk_after_or_before(self):
        quiz = quiz_of(['1. Water is', 'a) CO2', 'b) H2O*', 'c) O2', '2. Salt is', '*a) NaCl', 'b) KCl'])
        self.assertEqual(correct(quiz.questions[0]), ['H2O'])
        self.assertEqual(correct(quiz.questions[1]), ['NaCl'])

    def test_bold_option(self):
        quiz = quiz_of(['1. Capital of France?', 'A) Rome', P('B) Paris', b=True), 'C) Oslo'])
        q = quiz.questions[0]
        self.assertEqual(correct(q), ['Paris'])
        self.assertNotIn('<strong>', q.choices[1].html)  # bold was the marker, not formatting
        self.assertEqual(q.answer_numbering, 'ABCD')

    def test_highlight_option(self):
        quiz = quiz_of(['1. 3 x 3?', 'a) 6', P('b) ', R('9', hl=True)), 'c) 12'])
        self.assertEqual(correct(quiz.questions[0]), ['9'])

    def test_ans_line_and_multiple_response(self):
        quiz, root = xml_of(['1. Pick the primes', 'a) 2', 'b) 4', 'c) 5', 'd) 9', 'Ans: A, C'])
        q = quiz.questions[0]
        self.assertEqual(correct(q), ['2', '5'])
        self.assertFalse(q.single)
        fractions = [a.get('fraction') for a in root.find('question').findall('answer')]
        self.assertEqual(fractions, ['50', '-50', '50', '-50'])

    def test_answer_key_at_end(self):
        quiz = quiz_of(['1. One?', 'a) x', 'b) y', '2. Two?', 'a) x', 'b) y',
                        'Answer Key', '1. B', '2. A'])
        self.assertEqual([correct(q) for q in quiz.questions], [['y'], ['x']])

    def test_answer_key_inline_and_table(self):
        inline = quiz_of(['1. One?', 'a) x', 'b) y', '2. Two?', 'a) x', 'b) y', 'Answers', '1-b  2-a'])
        self.assertEqual([correct(q) for q in inline.questions], [['y'], ['x']])
        table = quiz_of(['1. One?', 'a) x', 'b) y', 'Answer Key', T([['1', 'b']])])
        self.assertEqual(correct(table.questions[0]), ['y'])

    def test_no_marker_becomes_essay_with_warning(self):
        quiz, root = xml_of(['1. Discuss', 'a) part one', 'b) part two'])
        q = quiz.questions[0]
        self.assertEqual(q.type, 'essay')
        self.assertIn('part one', q.stem_html)
        self.assertTrue(q.warnings)
        self.assertEqual(root.find('question').get('type'), 'essay')


class Layouts(unittest.TestCase):
    def test_options_on_one_line(self):
        quiz = quiz_of(['1. Largest planet?', 'A) Mars B) Jupiter* C) Venus D) Earth'])
        q = quiz.questions[0]
        self.assertEqual([c.text for c in q.choices], ['Mars', 'Jupiter', 'Venus', 'Earth'])
        self.assertEqual(correct(q), ['Jupiter'])

    def test_two_per_line(self):
        quiz = quiz_of(['1. Even number?', 'a) 3   b) 4*', 'c) 5   d) 7'])
        self.assertEqual([c.text for c in quiz.questions[0].choices], ['3', '4', '5', '7'])

    def test_question_and_options_same_line(self):
        quiz = quiz_of(['1. Pick one: A) cat B) dog* C) cow'])
        q = quiz.questions[0]
        self.assertEqual(q.stem_text, 'Pick one:')
        self.assertEqual(correct(q), ['dog'])

    def test_soft_line_breaks_split_options(self):
        quiz = quiz_of([P('1. Pick', BR(), 'a) one', BR(), 'b) two*')])
        self.assertEqual(correct(quiz.questions[0]), ['two'])

    def test_numbered_options_under_dot_questions(self):
        quiz = quiz_of(['1. First?', '1) yes*', '2) no', '2. Second?', '1) up', '2) down*'])
        self.assertEqual([correct(q) for q in quiz.questions], [['yes'], ['down']])
        self.assertEqual(quiz.questions[0].answer_numbering, '123')

    def test_decimal_in_text_is_not_a_question(self):
        quiz = quiz_of(['1. Which is bigger?', '2.5 or 3.1 in the list below', 'a) 2.5', 'b) 3.1*'])
        self.assertEqual(len(quiz.questions), 1)
        self.assertIn('2.5 or 3.1', quiz.questions[0].stem_text)

    def test_word_automatic_numbering(self):
        quiz = quiz_of([P('Capital of Japan?', num=(1, 0)), P('Kyoto', num=(1, 1)), P('Tokyo*', num=(1, 1)),
                        P('Capital of Peru?', num=(1, 0)), P('Lima', num=(1, 1), b=True), P('Cusco', num=(1, 1))])
        self.assertEqual([q.number for q in quiz.questions], [1, 2])
        self.assertEqual([correct(q) for q in quiz.questions], [['Tokyo'], ['Lima']])

    def test_auto_letter_list_as_options(self):
        quiz = quiz_of(['1. Pick', P('red', num=(2, 0)), P('blue*', num=(2, 0))])
        self.assertEqual(correct(quiz.questions[0]), ['blue'])

    def test_bullet_options(self):
        quiz = quiz_of(['1. Pick', P('cat', num=(4, 0)), P('dog', num=(4, 0)), P('cow*', num=(4, 0))])
        self.assertEqual(correct(quiz.questions[0]), ['cow'])

    def test_unlabeled_options_with_bold(self):
        quiz = quiz_of(['1. Which is a mammal?', 'Shark', P('Whale', b=True), 'Trout', 'Eel'])
        q = quiz.questions[0]
        self.assertEqual(q.type, 'multichoice')
        self.assertEqual(correct(q), ['Whale'])

    def test_section_restart_at_one(self):
        quiz = quiz_of(['Part A', '1. a?', 'a) x*', 'b) y', '2. b?', 'a) x*', 'b) y',
                        'Part B', '1. c?', 'a) x*', 'b) y'])
        self.assertEqual([q.number for q in quiz.questions], [1, 2, 1])

    def test_question_prefixes(self):
        quiz = quiz_of(['Q1. One?', 'a) x*', 'b) y', 'Q2. Two?', 'a) x', 'b) y*'])
        self.assertEqual(len(quiz.questions), 2)

    def test_no_numbers_split_on_blank_lines(self):
        quiz = quiz_of(['Sky colour?', 'a) blue*', 'b) red', '', 'Grass colour?', 'a) green*', 'b) pink'])
        self.assertEqual(len(quiz.questions), 2)
        self.assertTrue(quiz.warnings)


class QuestionTypes(unittest.TestCase):
    def test_true_false_inline(self):
        quiz, root = xml_of(['1. The earth is flat.', 'T F*', '2. Water is wet.', 'True* / False'])
        self.assertEqual([q.true_answer for q in quiz.questions], [False, True])
        answers = root.findall('question')[0].findall('answer')
        self.assertEqual([(a.findtext('text'), a.get('fraction')) for a in answers], [('true', '0'), ('false', '100')])

    def test_true_false_from_options_and_ans(self):
        quiz = quiz_of(['1. Ice floats.', 'a) True', 'b) False', 'Ans: a', '2. Fire is cold.', 'Ans: False'])
        self.assertEqual([(q.type, q.true_answer) for q in quiz.questions], [('truefalse', True), ('truefalse', False)])

    def test_short_answer_numeric_essay(self):
        quiz, root = xml_of(['1. Capital of Italy?', 'Answer: Rome | Roma',
                             '2. g on earth (m/s2)?', 'Ans: 9.81 ± 0.05',
                             '3. Explain photosynthesis.', 'Answer:', 'Plants turn light into sugar.',
                             'They release oxygen.',
                             '4. Describe your weekend.'])
        types = [q.type for q in quiz.questions]
        self.assertEqual(types, ['shortanswer', 'numerical', 'essay', 'essay'])
        self.assertEqual(quiz.questions[0].answers, ['Rome', 'Roma'])
        self.assertEqual(quiz.questions[1].numeric, (9.81, 0.05))
        self.assertIn('release oxygen', quiz.questions[2].grader_info)
        self.assertEqual(root.findall('question')[1].find('answer/tolerance').text, '0.05')

    def test_cloze(self):
        quiz, root = xml_of(['1. The Grand Canyon is in [[*Arizona, Utah]] and is [[deep, very deep]] '
                             'and about [[446 ± 1]] km long.'])
        q = quiz.questions[0]
        self.assertEqual(q.type, 'cloze')
        self.assertIn('{1:MULTICHOICE:=Arizona~Utah}', q.stem_html)
        self.assertIn('{1:SHORTANSWER:=deep~=very deep}', q.stem_html)
        self.assertIn('{1:NUMERICAL:=446:1}', q.stem_html)
        self.assertIsNone(root.find('question/defaultgrade'))

    def test_cloze_underscore_blank_and_escape(self):
        quiz = quiz_of(['1. Water boils at ____ [100] degrees. Arrays use \\[i\\] indexing.'])
        q = quiz.questions[0]
        self.assertIn('{1:NUMERICAL:=100:0}', q.stem_html)
        self.assertIn('[i]', q.stem_html)

    def test_matching(self):
        quiz, root = xml_of(['1. Match the country to its capital.', 'France = Paris', 'Japan = Tokyo',
                             'Peru = Lima'])
        q = quiz.questions[0]
        self.assertEqual(q.type, 'matching')
        self.assertEqual([r for _, r in q.pairs], ['Paris', 'Tokyo', 'Lima'])
        self.assertEqual(len(root.findall('question/subquestion')), 3)

    def test_equation_line_is_not_matching(self):
        quiz = quiz_of(['1. Solve for x.', '2x + 3 = 7', 'Ans: 2'])
        q = quiz.questions[0]
        self.assertEqual(q.type, 'numerical')
        self.assertIn('2x + 3 = 7', q.stem_text)

    def test_passage_after_matching_question(self):
        quiz = quiz_of(['1. Match the pairs.', 'a = 1', 'b = 2', 'c = 3',
                        'Use the table to answer questions 2 to 2.', T([['x', '1']]), '2. Value of x?', 'Ans: 1'])
        self.assertEqual(quiz.questions[0].type, 'matching')
        self.assertIn('<table', quiz.questions[1].stem_html)

    def test_shared_passage(self):
        quiz = quiz_of(['Read the passage and answer questions 1 to 2.', 'Tom has 3 apples.',
                        '1. How many apples?', 'Ans: 3', '2. Who has apples?', 'Ans: Tom',
                        '3. Unrelated?', 'Ans: yes'])
        self.assertIn('Tom has 3 apples', quiz.questions[0].stem_html)
        self.assertIn('Tom has 3 apples', quiz.questions[1].stem_html)
        self.assertNotIn('Tom has 3 apples', quiz.questions[2].stem_html)


ORGANS = [('Paru-paru', 'pertukaran gas'), ('Ginjal', 'menyaring darah'), ('Lambung', 'mencerna makanan')]


class Matching(unittest.TestCase):
    """The layouts Indonesian tests use for "menjodohkan", plus the English ones."""

    def assert_organs(self, q, extra=()):
        self.assertEqual(q.type, 'matching', q.warnings)
        prompts = [p for p in q.pairs if p[0]]
        used = {right for _, right in prompts}
        self.assertEqual(prompts, ORGANS)
        self.assertEqual([r for left, r in q.pairs if not left and r not in used], list(extra))
        self.assertEqual(problems(q), [])

    def test_indonesian_words_with_equals_lines_and_a_distractor(self):
        for word in ('Jodohkan', 'Pasangkanlah', 'Cocokkan', 'Hubungkan'):
            q = quiz_of([f'1. {word} organ dengan fungsinya.', 'Paru-paru = pertukaran gas',
                         'Ginjal = menyaring darah', 'Lambung = mencerna makanan', '= memompa darah']).questions[0]
            self.assert_organs(q, ['memompa darah'])
            self.assertEqual(q.stem_text, f'{word} organ dengan fungsinya.')

    def test_two_lists_with_key_under_the_question(self):
        quiz = quiz_of(['1. Jodohkanlah kolom A dengan kolom B!', 'Kolom A', '1) Paru-paru', '2) Ginjal',
                        '3) Lambung', 'Kolom B', 'a. mencerna makanan', 'b. pertukaran gas', 'c. menyaring darah',
                        'd. memompa darah', 'Kunci: 1-b, 2-c, 3-a', '2. Next?', 'a) x*', 'b) y'])
        q1, q2 = quiz.questions
        self.assert_organs(q1, ['memompa darah'])
        self.assertEqual(q1.warnings, [])
        # The answers keep their a. b. c. order for the review screen.
        self.assertEqual([r for left, r in q1.pairs if not left],
                         ['mencerna makanan', 'pertukaran gas', 'menyaring darah', 'memompa darah'])
        root = ET.fromstring(to_moodle_xml(quiz))
        self.assertEqual([s.findtext('answer/text') for s in root.find('question[@type="matching"]').findall('subquestion')],
                         ['pertukaran gas', 'menyaring darah', 'mencerna makanan', 'memompa darah'])
        self.assertEqual(q2.type, 'multichoice')

    def test_prompts_numbered_like_questions(self):
        quiz = quiz_of(['1. Pasangkan istilah berikut.', '1. Paru-paru', '2. Ginjal', '3. Lambung',
                        'a. mencerna makanan', 'b. pertukaran gas', 'c. menyaring darah', 'Ans: 1b 2c 3a',
                        '2. Next?', 'a) x*', 'b) y'])
        self.assertEqual([q.number for q in quiz.questions], [1, 2])
        self.assert_organs(quiz.questions[0])

    def test_side_by_side_with_letter_key(self):
        q = quiz_of(['1. Jodohkan!', '1) Paru-paru\ta. mencerna makanan', '2) Ginjal\tb. pertukaran gas',
                     '3) Lambung\tc. menyaring darah', '\td. memompa darah', 'Jawaban: BCA']).questions[0]
        self.assert_organs(q, ['memompa darah'])

    def test_key_in_answer_key_section(self):
        quiz = quiz_of(['1. Jodohkan!', '1) Paru-paru', '2) Ginjal', '3) Lambung', 'a. mencerna makanan',
                        'b. pertukaran gas', 'c. menyaring darah', '2. Ibukota Jepang?', 'a. Tokyo', 'b. Osaka',
                        'Kunci Jawaban', '1. 1-b, 2-c, 3-a', '2. A'])
        self.assert_organs(quiz.questions[0])
        self.assertTrue(quiz.questions[1].choices[0].correct)

    def test_table_one_pair_per_row(self):
        q = quiz_of(['1. Cocokkan organ dengan fungsinya.',
                     T([[R('Organ', b=True), R('Fungsi', b=True)], *ORGANS, ['', 'memompa darah']])]).questions[0]
        self.assert_organs(q, ['memompa darah'])
        self.assertNotIn('<table', q.stem_html)

    def test_table_with_label_columns_and_key(self):
        q = quiz_of(['1. Jodohkan pernyataan di kolom A dengan jawaban di kolom B!',
                     T([['No', 'Kolom A', '', 'Kolom B'], ['1', 'Paru-paru', 'a', 'mencerna makanan'],
                        ['2', 'Ginjal', 'b', 'pertukaran gas'], ['3', 'Lambung', 'c', 'menyaring darah']]),
                     'Ans: 1-b, 2-c, 3-a']).questions[0]
        self.assert_organs(q)

    def test_no_key_leaves_answers_to_choose(self):
        q = quiz_of(['1. Jodohkan!', '1) Paru-paru', '2) Ginjal', '3) Lambung', 'a. mencerna makanan',
                     'b. pertukaran gas', 'c. menyaring darah']).questions[0]
        self.assertEqual(q.type, 'matching')
        self.assertEqual(q.pairs[:3], [('Paru-paru', ''), ('Ginjal', ''), ('Lambung', '')])
        self.assertIn('no answer key', q.warnings[0])
        self.assertIn('a prompt has no matching answer', problems(q))
        # Once answers are chosen, the distractor rows that repeat them are not written twice.
        q.pairs[:3] = ORGANS
        self.assertEqual(problems(q), [])
        root = ET.fromstring(to_moodle_xml(Quiz(questions=[q])))
        self.assertEqual(len(root.findall('question/subquestion')), 3)

    def test_multiple_choice_about_pairs_stays_multiple_choice(self):
        q = quiz_of(['1. Jodohkan kolom A dan B. Pasangan yang tepat adalah', '1) Paru-paru', '2) Ginjal',
                     'a. 1-x, 2-y', 'b. 1-y, 2-x', 'c. 1-x, 2-x', 'Ans: B']).questions[0]
        self.assertEqual(q.type, 'multichoice')
        self.assertEqual([c.correct for c in q.choices], [False, True, False])
        self.assertIn('1) Paru-paru', q.stem_text)

    def test_link_essay_is_not_matching(self):
        q = quiz_of(['1. Hubungkan fotosintesis dengan respirasi. Jelaskan.']).questions[0]
        self.assertEqual(q.type, 'essay')


class WordBankAndOrdering(unittest.TestCase):
    def test_select_missing_words(self):
        quiz, root = xml_of(['1. The capital of Japan is [[Tokyo]] and of Peru is [[Lima]].',
                             'Type: select missing words', 'Distractors: Osaka, Cusco'])
        q = quiz.questions[0]
        self.assertEqual((q.type, q.distractors), ('gapselect', ['Osaka', 'Cusco']))
        el = root.find('question')
        self.assertEqual(el.get('type'), 'gapselect')
        self.assertIn('[[1]] and of Peru is [[2]]', el.findtext('questiontext/text'))
        self.assertEqual([o.findtext('text') for o in el.findall('selectoption')], ['Tokyo', 'Lima', 'Osaka', 'Cusco'])
        self.assertEqual({o.findtext('group') for o in el.findall('selectoption')}, {'1'})

    def test_drag_and_drop_reuses_a_word(self):
        quiz, root = xml_of(['1. [[on]] and [[on]] and [[off]]', 'Tipe: drag and drop', 'Pengecoh: up'])
        el = root.find('question')
        self.assertEqual(el.get('type'), 'ddwtos')
        self.assertIn('[[1]] and [[1]] and [[2]]', el.findtext('questiontext/text'))
        boxes = el.findall('dragbox')
        self.assertEqual([b.findtext('text') for b in boxes], ['on', 'off', 'up'])
        self.assertIsNotNone(boxes[0].find('infinite'))
        self.assertIsNone(boxes[1].find('infinite'))

    def test_starred_gap_brings_its_own_wrong_words(self):
        quiz, root = xml_of(['1. Big is the opposite of [[*small, tall]].', 'Type: dropdown'])
        el = root.find('question')
        self.assertEqual([o.findtext('text') for o in el.findall('selectoption')], ['small', 'tall'])

    def test_word_bank_without_gaps_is_essay(self):
        q = quiz_of(['1. No gaps here', 'Type: drag and drop']).questions[0]
        self.assertEqual(q.type, 'essay')
        self.assertTrue(q.warnings)

    def test_ordering_from_order_words(self):
        quiz, root = xml_of(['1. Urutkan tahapan metamorfosis kupu-kupu.', 'a. Telur', 'b. Ulat', 'c. Kepompong'])
        self.assertEqual(quiz.questions[0].items, ['Telur', 'Ulat', 'Kepompong'])
        el = root.find('question')
        self.assertEqual(el.get('type'), 'ordering')
        self.assertEqual([a.get('fraction') for a in el.findall('answer')], ['1.0000000', '2.0000000', '3.0000000'])

    def test_ordering_with_a_key_and_plain_lines(self):
        keyed = quiz_of(['1. Put the planets in order from the Sun.', 'a. Earth', 'b. Mercury', 'c. Venus',
                         'Ans: b, c, a']).questions[0]
        self.assertEqual(keyed.items, ['Mercury', 'Venus', 'Earth'])
        plain = quiz_of(['1. Steps', 'Type: ordering', 'Boil water', 'Add tea', 'Pour']).questions[0]
        self.assertEqual((plain.type, plain.items), ('ordering', ['Boil water', 'Add tea', 'Pour']))

    def test_marked_answer_about_order_stays_multiple_choice(self):
        q = quiz_of(['1. Urutan yang benar adalah?', 'a. 1-2-3*', 'b. 3-2-1']).questions[0]
        self.assertEqual(q.type, 'multichoice')

    def test_numeric_unit_and_case_sensitive(self):
        quiz, root = xml_of(['1. How long is the table?', 'Ans: 120 cm', '2. Capital of France?', 'Ans: Paris',
                             'Case sensitive: yes'])
        num, short = root.findall('question')
        self.assertEqual(quiz.questions[0].unit, 'cm')
        self.assertEqual(num.findtext('units/unit/unit_name'), 'cm')
        self.assertEqual(num.findtext('showunits'), '0')
        self.assertEqual(short.findtext('usecase'), '1')


class Metadata(unittest.TestCase):
    def test_points_category_feedback_tags(self):
        quiz, root = xml_of(['Category: Biology/Cells',
                             '1. Powerhouse of the cell?', 'a) Nucleus', 'b) Mitochondria*',
                             'Points: 2', 'Difficulty: easy', 'Topic: organelles',
                             'Choice Feedback:', 'No, that holds DNA.', 'Yes.',
                             'Feedback: It makes ATP.', 'Mitochondria have their own DNA.',
                             '2. Second', 'a) x*', 'b) y', 'Category: Chemistry'])
        q1, q2 = quiz.questions
        self.assertEqual(q1.points, 2)
        self.assertEqual(q1.category, 'Biology/Cells')
        self.assertEqual(q1.tags, ['difficulty:easy', 'organelles'])
        self.assertIn('own DNA', q1.general_feedback)
        self.assertEqual([c.feedback for c in q1.choices], ['No, that holds DNA.', 'Yes.'])
        self.assertEqual(q2.category, 'Chemistry')
        cats = [c.findtext('category/text') for c in root.findall("question[@type='category']")]
        self.assertEqual(cats, ['$course$/top/Biology/Cells', '$course$/top/Chemistry'])
        self.assertEqual(root.findall('question')[1].findtext('defaultgrade'), '2')

    def test_type_override(self):
        quiz = quiz_of(['1. Name a colour.', 'Answer: red', 'Type: essay'])
        self.assertEqual(quiz.questions[0].type, 'essay')

    def test_default_category_argument(self):
        quiz = quiz_of(['1. x?', 'a) y*', 'b) z'], category='Week 1')
        self.assertEqual(quiz.questions[0].category, 'Week 1')


class RichContent(unittest.TestCase):
    def test_formatting_preserved(self):
        quiz = quiz_of([P('1. What is ', R('H', b=False), R('2', sub=True), R('O', i=True), '?'),
                        'a) water*', 'b) air'])
        self.assertIn('H<sub>2</sub><em>O</em>?', quiz.questions[0].stem_html)

    def test_image_embedded_in_xml(self):
        quiz, root = xml_of([P('1. What colour is this? ', IMG('dot.png')), 'a) red*', 'b) blue'])
        qt = root.find('question/questiontext')
        self.assertIn('@@PLUGINFILE@@/dot.png', qt.findtext('text'))
        f = qt.find('file')
        self.assertEqual(f.get('name'), 'dot.png')
        self.assertTrue(base64.b64decode(f.text).startswith(b'\x89PNG'))

    def test_image_only_option(self):
        quiz = quiz_of(['1. Pick the red dot', 'a)', P(IMG('a.png')), 'b) none*'])
        self.assertIn('a.png', quiz.questions[0].choices[0].html)

    def test_unshowable_image_format_is_noted(self):
        quiz = quiz_of([P('1. Solve ', IMG('image1.wmf')), 'a) 1*', 'b) 2', '2. Plain', 'a) x*', 'b) y'])
        q1, q2 = quiz.questions
        self.assertIn('@@PLUGINFILE@@/image1.wmf', q1.stem_html)  # still carried, so it can be replaced
        self.assertTrue(any('"image1.wmf" is WMF' in w for w in q1.warnings), q1.warnings)
        self.assertEqual(q2.warnings, [])

    def test_linked_picture_leaves_a_marker_and_a_note(self):
        quiz = quiz_of(['1. Name this animal', 'a)', P(IMG('My Cat.png', linked=True)), 'b) dog*'])
        q = quiz.questions[0]
        self.assertEqual(q.choices[0].text, '[picture not saved in the file: My Cat.png]')
        self.assertFalse(q.choices[0].correct)
        self.assertEqual(quiz.images, {})
        self.assertTrue(any('"My Cat.png" is only linked' in w for w in q.warnings), q.warnings)

    def test_image_notes_follow_edits(self):
        q = quiz_of([P('1. x ', IMG('a.emf')), 'a) y*', 'b) z']).questions[0]
        mimes = {'a.emf': 'image/x-emf', 'b.png': 'image/png'}
        self.assertEqual(len(image_notes(q, mimes)), 1)
        q.stem_html = '<p>x <img src="@@PLUGINFILE@@/b.png" alt=""></p>'
        self.assertEqual(image_notes(q, mimes), [])
        q.choices[0].html = '<img src="@@PLUGINFILE@@/gone.png">'
        self.assertIn('missing', image_notes(q, mimes)[0])

    def test_equations(self):
        quiz = quiz_of([P('1. Simplify ', MATH(FRACTION), ' and ', MATH(SQUARE)), 'a) yes*', 'b) no'])
        html = quiz.questions[0].stem_html
        self.assertIn(r'\(\frac{1}{2}\)', html)
        self.assertIn(r'{x}^{2}+\sqrt{y}', html)

    def test_code_font(self):
        quiz = quiz_of([P('1. What does ', R('print(1)', font='Consolas'), ' show?'), 'Ans: 1'])
        self.assertIn('<code>print(1)</code>', quiz.questions[0].stem_html)


class Output(unittest.TestCase):
    def test_every_question_has_required_parts(self):
        quiz, root = xml_of(['1. a?', 'a) x*', 'b) y', '2. b?', 'T* F', '3. c?', 'Ans: 4',
                             '4. d?', 'Ans: word', '5. e?', '6. Match the pairs', 'a = 1', 'b = 2', 'c = 3',
                             '7. [[*x, y]] z'])
        types = []
        for q in root.findall('question'):
            types.append(q.get('type'))
            self.assertTrue(q.findtext('name/text'))
            self.assertEqual(q.find('questiontext').get('format'), 'html')
        self.assertEqual(types, ['multichoice', 'truefalse', 'numerical', 'shortanswer', 'essay', 'matching',
                                 'cloze'])

    def test_html_is_escaped_in_xml(self):
        quiz = quiz_of(['1. Is 3 < 5 & 5 > 3?', 'T* F'])
        xml = to_moodle_xml(quiz)
        self.assertIn('3 &amp;lt; 5 &amp;amp; 5 &amp;gt; 3', xml)

    def test_json_form(self):
        quiz = quiz_of([P('1. x ', IMG()), 'a) y*', 'b) z'])
        d = quiz.to_dict()
        self.assertEqual(d['images'], {'image1.png': 'image/png'})
        self.assertEqual(d['questions'][0]['type'], 'multichoice')


class BadInput(unittest.TestCase):
    def test_not_a_docx(self):
        with self.assertRaises(DocxError):
            convert(io.BytesIO(b'MIME-Version: 1.0\r\nContent-Type: multipart/related'))

    def test_zip_without_word_part(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('hello.txt', 'hi')
        with self.assertRaises(DocxError):
            convert(io.BytesIO(buf.getvalue()))

    def test_empty_document(self):
        quiz = quiz_of(['Just a title'])
        self.assertEqual(quiz.questions, [])
        self.assertTrue(quiz.warnings)


if __name__ == '__main__':
    unittest.main()
