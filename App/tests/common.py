import os
import sys
import tempfile
import textwrap
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
os.environ['QT_QPA_PLATFORM'] = 'windows:fontengine=freetype'

import murli                                    # noqa: E402

FILES = {murli.TELUGU: HERE / 'telugu.txt', murli.HINDI: HERE / 'hindi.txt'}


def text(language):
    return FILES[language].read_text('utf-8')


def squeeze(value):
    return ''.join(value.replace('\u200c', '').replace('\u2028', '').split())


LONG = {murli.TELUGU: ('ఓంశాంతి. ', 'మధురాతి-మధురమైన పిల్లలకు మాతా-పితల ప్రియస్మృతులు మరియు గుడ్ మార్నింగ్. నమస్తే.', ''),
        murli.HINDI: ('ओम् शान्ति। ', 'मीठे-मीठे सिकीलधे बच्चों प्रति मात-पिता बापदादा का याद-प्यार और गुडमॉर्निंग। नमस्ते।', 'ये ')}


def full_murli(path, language, day, broken, note='', into=None):
    """Make the Word file of a whole Murli out of one day of the printed text: a paragraph for each part,
    or, when `broken`, one for each printed line, with the date and a number on every page.
    `into` is a Word file with more days: this one gets a section of its own, with its date in the page header."""
    from docx import Document
    from docx.shared import Pt
    sunday = day.date.weekday() == 6            # it has no question and no Dharna, and the points are in the long text
    document = into or Document()
    opening, greeting, before_under = LONG[language]
    date, words = '\t'.join(day.info), [block.text for block in day.blocks if block.kind == 'body'][0]
    count = 0

    def add(text, bold=False, inside=0):
        nonlocal count
        lines = textwrap.wrap(text, 85, break_on_hyphens=False) if broken and text != date else [text]
        for number, line in enumerate(lines):
            if broken and count and count % 40 == 0:
                document.add_paragraph(f'{count // 40}/4')
                document.add_paragraph(date)
            count += 1
            paragraph = document.add_paragraph()
            paragraph.add_run(line).bold = bold
            paragraph.paragraph_format.left_indent = Pt(28 + (inside if number else 0))

    if into:
        header = (document.add_section() if document.paragraphs else document.sections[0]).header
        header.is_linked_to_previous = False
        header.paragraphs[0].text = date
    else:
        add(date)
    blocks, long, n = day.blocks, False, 0
    while n < len(blocks):
        block = blocks[n]
        text = f'{block.label} {block.text}'.strip()
        if block.kind == 'sunday':
            n += 1
            continue
        if not long and (murli.is_dharna(language, block.text) or sunday and block.kind == 'center'):
            long = True
            asked = blocks[1]
            for part in range(9):               # the long text may ask something as well
                add((opening if part == 0 else '') + f'{words} ' * 2)
                add(f'{asked.label} {asked.text}')
            add(greeting)
        if block.kind == 'under':               # its two headings stand on one line
            if note:
                add(note)
            add(before_under + f'{text} - {blocks[n + 1].text}', True)
            n += 1
        else:
            add(text, block.kind in ('main', 'center', 'section') and 'స్లోగన్' not in text and 'स्लोगन' not in text,
                58 if block.kind != 'body' else 0)
        n += 1
    if note:
        add(note)
    if not into:
        document.save(path)
    return path


def month(path, language, days):
    """One Word file with many days, as it comes for a whole month."""
    from docx import Document
    document = Document()
    for day in days:
        full_murli(None, language, day, False, into=document)
    document.save(path)
    return path


def as_rtf(path):
    """The same text as an RTF file, written the way Word does it."""
    from docx import Document
    from docx.shared import Pt

    def signs(text):
        units = memoryview(text.encode('utf-16-le')).cast('h')
        return ''.join('\\tab ' if unit == 9 else (f'\\{chr(unit)}' if chr(unit) in '{}\\' else chr(unit)) if 0 <= unit < 128
                       else f"\\u{unit}\\'3f" for unit in units)
    made = ['{\\rtf1\\ansi\\ansicpg1252\\uc1\\deff0{\\fonttbl{\\f0\\froman\\fcharset0 Times New Roman;}}{\\stylesheet{\\s0 Normal;}}\n']
    for number, section in enumerate(Document(path).sections):
        made.append('\\sect ' if number else '')
        if not section.header.is_linked_to_previous:
            made.append(f'{{\\header \\pard\\plain {{{signs(section.header.paragraphs[0].text)}}}\\par }}\n')
        for paragraph in section.iter_inner_content():
            made.append(f'\\pard\\plain \\li{int((paragraph.paragraph_format.left_indent or Pt(0)).pt * 20)}\\f0\\fs28 ')
            made += [f'{{{chr(92)}b {signs(run.text)}}}' if run.bold else f'{{{signs(run.text)}}}' for run in paragraph.runs]
            made.append('\\par\n')
    path = Path(path).with_suffix('.rtf')
    path.write_text(''.join(made) + '}', 'ascii')
    return path


def folder(test):
    own = tempfile.TemporaryDirectory()
    test.addCleanup(own.cleanup)
    return Path(own.name)
