"""Writes examples/sample-quiz.docx: one of each question type and answer style.

    python3 examples/make_sample.py && python3 -m docx2moodle examples/sample-quiz.docx
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.docx_builder import FRACTION, IMG, MATH, P, R, T, build_docx  # noqa: E402

blocks = [
    P('Year 9 Science: end of term test', b=True),
    'Category: Year 9/Science',
    '1. Which gas do plants take in for photosynthesis?',
    'A) Oxygen', 'B) Carbon dioxide*', 'C) Nitrogen', 'D) Helium',
    'Points: 2',
    '2. Which of these are planets? (choose two)',
    'a) Mars', 'b) The Moon', 'c) Venus', 'd) The Sun',
    'Ans: a, c',
    '3. What is the chemical symbol for sodium?',
    'A) So   B) Na*   C) Sd   D) S',
    'Feedback: It comes from the Latin name, natrium.',
    P('4. What is ', MATH(FRACTION), ' as a decimal?'),
    'a) 0.2', P('b) ', R('0.5', hl=True)), 'c) 0.12', 'd) 2.0',
    '5. Sound travels faster than light.',
    'T  F*',
    '6. Name the force that pulls objects towards the Earth.',
    'Answer: gravity | gravitation',
    '7. Water boils at what temperature in °C at sea level?',
    'Ans: 100 ± 1',
    '8. Explain why the sky looks blue.',
    'Answer:',
    'Sunlight is scattered by air molecules; shorter blue wavelengths scatter the most.',
    'Points: 5',
    '9. The heart has [[*four, two, three]] chambers and pumps [[blood]] around the body.',
    '10. Match each organ to its job.',
    'Lungs = gas exchange', 'Kidneys = filter blood', 'Stomach = digest food',
    'Use the table to answer questions 11 to 12.',
    T([['Metal', 'Melting point (°C)'], ['Iron', '1538'], ['Copper', '1085']]),
    '11. Which metal melts at the higher temperature?',
    'a) Iron', 'b) Copper',
    '12. What is the melting point of copper in °C?',
    P('13. What colour is the dot? ', IMG('dot.png')),
    'a) Red', 'b) Blue', 'c) Green',
    '14. Match each country to its capital.',
    '1) Japan', '2) Kenya', '3) Peru',
    'a. Lima', 'b. Tokyo', 'c. Nairobi', 'd. Cairo',
    '15. Match each instrument to what it measures.',
    T([[R('Instrument', b=True), R('Measures', b=True)], ['Thermometer', 'temperature'], ['Barometer', 'air pressure'],
       ['Anemometer', 'wind speed'], ['', 'humidity']]),
    '16. The capital of Japan is [[Tokyo]] and the capital of Peru is [[Lima]].',
    'Type: select missing words',
    'Distractors: Osaka, Cusco',
    '17. Water freezes at [[0]] °C and boils at [[100]] °C.',
    'Type: drag and drop',
    'Distractors: 50, 10',
    '18. Put the stages of a butterfly’s life in order.',
    'a) Egg', 'b) Caterpillar', 'c) Pupa', 'd) Butterfly',
    'Type: ordering',
    '19. How long is a standard school ruler?',
    'Ans: 30 cm',
    '20. What is the chemical symbol for sodium? (capitals matter)',
    'Ans: Na',
    'Case sensitive: yes',
    'Answer Key',
    '11. A',
    '12. 1085',
    '13. A',
    '14. 1-b, 2-c, 3-a',
]

out = Path(__file__).with_name('sample-quiz.docx')
out.write_bytes(build_docx(blocks))
print(out)
