"""Turn one week of pasted Unicode text into days, and every day into its parts. No window code here."""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import rtf

TELUGU, HINDI = 'telugu', 'hindi'
NAMES = {HINDI: 'Hindi', TELUGU: 'Telugu'}
READS = '.docx', '.rtf', '.txt'      # the files that can be opened
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()

# What a paragraph can be. 'label' and the lines around the text are added when the page is made.
KINDS = {'main': 'Main heading', 'qa': 'Question or answer', 'section': 'Dharna or song', 'point': 'Point', 'sunday': 'Sunday point',
         'center': 'Vardan or slogan', 'under': 'Avyakt heading', 'body': 'Paragraph'}
SIGNED = 'point', 'sunday'          # these have a number or a sign in front

# The words that start each part. "marked" ones count only with a : or - after them.
WORDS = {
    TELUGU: {'qa': ('ప్రశ్న', 'జవాబు', 'సమాధానము', 'సమాధానం'),
             'center': ('వరదానము', 'వరదానం', 'స్లోగన్'),
             'section': ('పాట', 'ధారణ'),
             'section_open': ('ధారణ కొరకు', 'ధారణ కోసం'), 'gist': 'ముఖ్య సార',
             'under_open': ('అవ్యక్త ప్రేరణ', 'అవ్యక్త సూచన', 'అవ్యక్త ఇషార'),
             'title': ('మురళి సారము', 'మురళీ సారము', 'మురళి సారం', 'మురళీ సారం'),
             'site': 'వెబ్'},
    HINDI: {'qa': ('प्रश्न', 'उत्तर'),
            'center': ('वरदान', 'स्लोगन'),
            'section': ('गीत', 'धारणा'),
            'section_open': ('धारणा के लिए', 'धारणा के लिये'), 'gist': 'मुख्य सार',
            'under_open': ('अव्यक्त इशारे', 'अव्यक्त इशारा', 'अव्यक्त प्रेरणा'),
            'title': ('मुरली सार',),
            'site': 'वेबसाइट'},
}
OM_SHANTI = r'(?:ఓం\s?శాంతి|ओम्?\s?शान्ति|ओम्?\s?शांति)'
MARK = r'\s*(?:[:ఃः]\s*)*[-–—]*'            # the ":-" after a label, in all the ways it is typed
QUOTES = '“”"\'‘’„«» '
PAIRS = {'“': '”"', '"': '"”', '‘': '’\'', "'": "'’"}        # an opening quote, and what may close it
LONGEST_HEADING = 400
LINE_END = re.compile(r'\r\n|[\r\n\u2028\u2029\u000b\u000c]')
# Signs nobody sees, which come along with text from web pages and chats
UNSEEN = re.compile('[\u00ad\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]')
ALIKE = .75                         # from here on, two paragraphs are the same one with a correction
DATE = re.compile(r'^\s*(?:(?:తేది|తేదీ|दिनांक|तारीख|date)\s*[:ఃः]?\s*[-–]?\s*)?'
                  r'(\d{1,2})\s?[-./]\s?(\d{1,2})\s?[-./]\s?(\d{4}|\d{2})(?!\d)', re.I)
POINT = re.compile(r'^(\d{1,2}\s?[.)]|[❖•●▪◆♦*➢►✦])\s*(.*)$', re.S)


@dataclass
class Block:
    kind: str
    text: str
    label: str = ''             # "ప్రశ్న:-", "1." or "❖"
    first: int = field(default=0, compare=False)            # the lines of the pasted text it comes from
    last: int = field(default=0, compare=False)


@dataclass
class Day:
    date: date
    info: list                  # the date line, in its separate pieces
    blocks: list = field(default_factory=list)
    line: int = 0               # where its date line is in the pasted text

    @property
    def key(self):
        return self.date.isoformat()

    @property
    def short(self):
        return f'{self.date.day:02} {MONTHS[self.date.month - 1]}'


@dataclass
class Week:
    days: list
    ignored: str = ''           # text before the first date, which belongs to no page

    def missing(self):
        """Dates between the first and the last day that have no text."""
        have = {day.date for day in self.days}
        if len(have) < 2 or max(have) - min(have) > timedelta(days=31):
            return []
        every = (min(have) + timedelta(days=n) for n in range((max(have) - min(have)).days))
        return [one for one in every if one not in have]

    def span(self):
        if not self.days:
            return ''
        first, last = self.days[0].short, self.days[-1].short
        return first if first == last else f'{first} - {last}'


def line_places(text):
    """[(where it begins, where it ends)] of the lines that read() counts."""
    ends = [(found.start(), found.end()) for found in LINE_END.finditer(text)]
    return list(zip([0, *(end for _, end in ends)], [*(start for start, _ in ends), len(text)]))


def clean(text):
    text = unicodedata.normalize('NFC', text.replace('\r\n', '\n').replace('\r', '\n'))
    text = re.sub(r'[\u00a0\u2000-\u200a\u202f]', ' ', UNSEEN.sub('', text))
    # A double quote is often typed as two single ones.
    text = re.sub(r'‘ ?‘|``', '“', text)
    text = re.sub(r'’ ?’|´´', '”', text)
    text = text.replace("''", '"')
    return re.sub(r'[\u2028\u2029\u000b\u000c]', '\n', text)


NAMED_DATE = re.compile(rf'^\s*(\d{{1,2}})(?:st|nd|rd|th)?[\s.\-/]*({"|".join(MONTHS)})[a-z]*[\s.,\-/]*(\d{{4}}|\d{{2}})(?!\d)', re.I)
YEAR_FIRST = re.compile(r'^\s*(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)')


def _day_of(line):
    """The date at the start of a line, when the line is a date line and not a sentence."""
    line = UNSEEN.sub('', line)
    found = DATE.match(line) or NAMED_DATE.match(line) or YEAR_FIRST.match(line)
    if not found or len(line) > 160:
        return None, ''
    day, month, year = found.groups()
    if found.re is YEAR_FIRST:
        day, year = year, day
    if found.re is NAMED_DATE:
        month = [m.lower() for m in MONTHS].index(month.lower()) + 1
    day, month, year = int(day), int(month), int(year)
    try:
        return date(year + 2000 if year < 100 else year, month, day), line[found.end():].strip(' \t:-–')
    except ValueError:
        return None, ''


def _info(when, rest):
    first = f'{when.day:02}-{when.month:02}-{when.year % 100:02}'
    pieces = [p.strip() for p in re.split(r'\t+|\s{3,}', rest) if p.strip()]
    if len(pieces) < 3:
        found = re.match(rf'^(.*?)\s*({OM_SHANTI})\s*([“"‘\'].*?[”"’\']+)?\s*(.*?)\s*(\S*)$', rest)
        pieces = [p.strip() for p in found.groups() if p and p.strip()] if found else [rest] if rest else []
    whole = []
    for piece in pieces:
        if whole and not re.search(r'\w', piece):       # a quote or a dash alone belongs to the words before it
            whole[-1] += piece
        else:
            whole.append(re.sub(r'\s+', ' ', piece))
    return [first, *whole]


@lru_cache(None)
def _marked(language, kind):
    return re.compile(rf'^((?:{"|".join(WORDS[language][kind])}){MARK})\s*(.*)$', re.S)


def label(language, kind, line):
    """(label, text) of a line that begins with one of these words and a : or - after it, or None."""
    found = _marked(language, kind).match(line)
    return found.groups() if found and re.search(r'[:ఃः\-–—]\s*$', found.group(1)) else None


def is_dharna(language, line):
    """The heading over the points, also when its first word is misspelt."""
    words = WORDS[language]
    return len(line) < 90 and line.startswith(words['section_open']) or len(line) < 50 and words['gist'] in line


def read(text, language, kinds=None, title=''):
    """`kinds` holds the parts the person corrected: {'2026-12-28|3': [text, kind]}."""
    words, kinds = WORDS[language], kinds or {}
    titles = {t.strip(QUOTES) for t in (*words['title'], title)} - {''}
    days, ignored, day = [], [], None
    waiting = None              # a block whose text goes on in the next line
    after_under = gap = False   # `gap`: there was an empty line

    for number, line in enumerate(clean(text).split('\n')):
        when, rest = _day_of(line)
        typed = line
        line = re.sub(r'\s+', ' ', line).strip()
        if when:
            day = Day(when, _info(when, rest), line=number)
            days.append(day)
            waiting, after_under = None, False
            continue
        if not line or line.strip(QUOTES) in titles:
            gap = gap or not line
            continue
        if len(line) < 110 and (re.search(r'www\.|madhubanmurli', line, re.I) or
                                (words['site'] in line and len(line) < 60)):
            continue                                        # the app adds its own website line
        if day is None:
            ignored.append(line)
            continue
        if len(day.info) == 1 and not day.blocks and len(line) < 160 and re.search(OM_SHANTI, line):
            day.info = _info(day.date, typed)               # the rest of the date line, on a line of its own
            continue
        def has(kind):
            return label(language, kind, line)

        apart, gap = gap, False
        joined = f'{waiting.text} {line}'.strip() if waiting else ''
        if waiting and waiting.kind == 'main' and (             # its closing quote was forgotten, and this is not its next line
                has('qa') or has('center') or has('section') or is_dharna(language, line) or line.startswith(words['under_open'])
                or POINT.match(line) or len(joined) > LONGEST_HEADING or apart and not _closed(joined)):
            waiting = None
        if waiting:
            waiting.text, waiting.last = joined, number
            if waiting.kind != 'main' or _closed(waiting.text):
                waiting = None
            continue

        waiting = None
        point, question = POINT.match(line), has('qa')
        block = Block('body', line)
        if question:
            block = Block('qa', question[1], question[0].strip())
        elif point and day.blocks:
            block = Block('point', point.group(2), point.group(1).replace(' ', ''))
        elif has('center'):
            block.kind = 'center'
        elif has('section') and len(line) < 160 or is_dharna(language, line):
            block.kind = 'section'
        elif line.startswith(words['under_open']) and len(line) < 90:
            block.kind = 'under'
        elif after_under and len(line) < 130:
            block.kind = 'under'
        elif not day.blocks:
            block.kind = 'main'
        # “अव्यक्त इशारे” is followed by a second heading, unless both are typed on one line.
        after_under = block.kind == 'under' and not after_under and not re.search(r'[:\-–—]\s*\S', line)
        block.first = block.last = number
        day.blocks.append(block)

        if block.kind in ('qa', 'point') and not block.text:
            waiting = block                                 # the label stood alone on its line
        elif block.kind == 'center' and not has('center')[1]:
            waiting = block
        elif block.kind == 'main' and not _closed(block.text):
            waiting = block                                 # a heading typed over several lines

    for day in days:
        asked, corrected = any(block.kind == 'qa' for block in day.blocks), set()
        for index, block in enumerate(day.blocks):
            source, kind = kinds.get(f'{day.key}|{index}', ('', ''))
            if source == block.text and kind in KINDS:
                block.kind = kind
                corrected.add(index)
        if day.date.weekday() == 6:
            _sunday(day, asked, corrected)
    return Week(days, ' '.join(ignored))


@lru_cache(2000)
def _alike(old, new):
    match = SequenceMatcher(None, old, new, autojunk=False)
    return match.ratio() if match.real_quick_ratio() >= ALIKE and match.quick_ratio() >= ALIKE else 0


def _moved(value, old, new):
    """The changed words, or the places of the line breaks, in the corrected text. Always whole words."""
    if not isinstance(value, list) or old == new:
        return value
    steps = SequenceMatcher(None, old, new, autojunk=False).get_opcodes()

    def place(at, end=False):
        for what, a, b, c, d in steps:
            if a <= at < b or end and a < at <= b:
                return c + at - a if what == 'equal' else d if end else c
        return len(new)
    if value and isinstance(value[0], list):
        spans = []
        for a, b, *what in value:
            a, b = place(a), place(b, True)
            while 0 < a < len(new) and new[a - 1] != ' ':
                a -= 1
            while b < len(new) and new[b] != ' ':
                b += 1
            if new[a:b].strip():
                spans.append([a, b, *what])
        return spans
    places = {place(at) for at in value}
    return sorted(at for at in places if 0 < at < len(new) and new[at - 1] == ' ')


def follow(days, *stores):
    """When the text was corrected, or a paragraph was added, what the person changed goes along with its paragraph.

    Each store is {'2026-12-28|3': [text, value]}. What belongs to a paragraph that is gone stays as it is, so that
    it is there again when the paragraph comes back. True when something was moved.
    """
    texts, twice, moved = {}, set(), False
    for day in days:
        twice |= {day.key} & set(texts)
        texts[day.key] = [block.text for block in day.blocks]
    for store in stores:
        lost = {}                                   # by day: [(place, text, value)]
        for key, (source, value) in store.items():
            day, _, place = key.partition('|')
            if day in texts and day not in twice and place.isdigit():
                place, now = int(place), texts[day]
                if place >= len(now) or now[place] != source:
                    lost.setdefault(day, []).append((place, source, value))
        for day, entries in lost.items():
            now, taken = texts[day], set()
            for place, source, _ in entries:
                taken |= {n for n, text in enumerate(now) if f'{day}|{n}' in store and store[f'{day}|{n}'][0] == text}
            found = []
            for place, source, value in entries:
                free = [n for n in range(len(now)) if n not in taken]
                best = max(free, key=lambda n: (_alike(source, now[n]) if source != now[n] else 2, -abs(n - place)), default=None)
                if best is not None and (source == now[best] or _alike(source, now[best])):
                    taken.add(best)
                    found.append((place, best, [now[best], _moved(value, source, now[best])]))
            for place, _, _ in found:
                store.pop(f'{day}|{place}')
            for _, best, entry in found:
                if entry[1] or entry[1] == 0:
                    store[f'{day}|{best}'] = entry
                moved = True
    return moved


def _sunday(day, asked, corrected):
    """Points on a Sunday get a sign of their own. They may also be typed without a number or a sign.
    What the person `corrected` stays as it is."""
    free = [(n, block) for n, block in enumerate(day.blocks) if n not in corrected]
    points = [block for _, block in free if block.kind == 'point']
    if not points and not asked:
        end = next((n for n, block in enumerate(day.blocks) if block.kind in ('center', 'under')), len(day.blocks))
        points = [block for n, block in free if n < end and block.kind == 'body']
    for block in points:
        block.kind = 'sunday'


def _closed(text):
    """False while a heading that opened with a quote has not reached the closing one."""
    return (text[:1] not in PAIRS or len(text) > LONGEST_HEADING or text[-1] in '”"’\'' and len(text) > 1
            or any(q in text[1:] for q in PAIRS[text[0]]))


def is_heading(text):
    """True when nothing of it is missing, and it is not too long for one."""
    return len(text) <= LONGEST_HEADING and _closed(text)


def cut_heading(text, rest):
    """A heading that ends earlier than before keeps its closing quote."""
    if text and not _closed(text):
        ends = PAIRS[text[0]]
        text += ends[0]
        if rest[-1:] in tuple(ends) and not any(quote in rest[:-1] for quote in PAIRS):
            rest = rest[:-1].rstrip()
    return text, rest


# ---------------------------------------------------------------- files

def open_text(path):
    """The text of a Word, RTF or plain text file, in the form the app reads."""
    return '\n'.join(text for text, _, _ in open_lines(path)).strip('\n')


def open_lines(path):
    """The same as (text, how much of it is bold: 0 to 1, indent in points) for every paragraph."""
    path = Path(path)
    with open(path, 'rb') as file:
        start = file.read(64)
        data = b'' if start[:2] == b'PK' else start + file.read()       # Word files are packed
    if rtf.is_rtf(start):                       # also when the name says .docx or .txt
        return _rtf_lines(data)
    if start[:2] == b'PK' or path.suffix.lower() == '.docx':
        return _word_lines(path)
    if path.suffix.lower() == '.rtf':
        raise ValueError('This is not an RTF file that can be read.')
    for coding in ('utf-8-sig', 'utf-16') if data[:2] not in (b'\xff\xfe', b'\xfe\xff') else ('utf-16',):
        try:
            return [(line, 0, 0) for line in re.split(r'\r\n|\r|\n', data.decode(coding))]
        except UnicodeDecodeError:
            continue
    raise ValueError('This file is not Unicode text.')


def _with_dates(sections):
    """The lines of all sections. Where a day has its date only in the page header, it is put above its text."""
    lines = []
    for heads, own in sections:
        top = [text for text in heads if _day_of(text)[0]]
        if top and not any(_day_of(text)[0] for text, _, _ in own[:3]):
            lines += [('', 0, 0), (top[0], 0, 0)]
        lines += own
    return lines


def _rtf_lines(data):
    try:
        return _with_dates(rtf.sections(data))
    except Exception as error:
        raise ValueError('This is not an RTF file that can be read.') from error


def _word_lines(path):
    """Word keeps numbers, bullets and page headers apart from the text. Put them back in their place."""
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Pt
    from docx.table import Table
    try:
        document = Document(path)
    except PermissionError:
        raise
    except Exception as error:
        raise ValueError('This is not a Word file that can be read.') from error

    formats, counts = {}, {}
    try:
        root = document.part.numbering_part.element
    except (KeyError, NotImplementedError):
        root = None
    if root is not None:
        levels = {}
        for abstract in root.findall(qn('w:abstractNum')):
            shape = abstract.find(f'{qn("w:lvl")}/{qn("w:lvlText")}')
            levels[abstract.get(qn('w:abstractNumId'))] = shape.get(qn('w:val')) if shape is not None else ''
        for num in root.findall(qn('w:num')):
            formats[num.get(qn('w:numId'))] = levels.get(num.find(qn('w:abstractNumId')).get(qn('w:val')), '')

    def marker(paragraph):
        found, style = paragraph._p.find(f'{qn("w:pPr")}/{qn("w:numPr")}/{qn("w:numId")}'), paragraph.style
        while found is None and style is not None:
            found, style = style.element.find(f'{qn("w:pPr")}/{qn("w:numPr")}/{qn("w:numId")}'), style.base_style
        number = found.get(qn('w:val')) if found is not None else ''
        shape = formats.get(number, '')
        if not shape:
            return ''
        if '%1' not in shape:
            return '❖ '
        counts[number] = counts.get(number, 0) + 1
        return shape.replace('%1', str(counts[number])) + ' '

    def bold(paragraph):
        runs = [(len(run.text.strip()), run.bold if run.bold is not None else bool(paragraph.style.font.bold))
                for run in paragraph.runs]
        return sum(size for size, heavy in runs if heavy) / max(1, sum(size for size, _ in runs))

    def paragraphs(items):
        for item in items:
            if isinstance(item, Table):
                for row in item.rows:
                    yield '\t'.join(cell.text.strip() for cell in row.cells), 0, 0
            else:
                yield marker(item) + item.text, bold(item), (item.paragraph_format.left_indent or Pt(0)).pt

    sections = []
    for section in document.sections:
        heads = [section.header] + [section.first_page_header] * bool(section.different_first_page_header_footer)
        sections.append(([p.text for head in heads if not head.is_linked_to_previous for p in head.paragraphs],
                         list(paragraphs(section.iter_inner_content()))))
    return _with_dates(sections)


def likely_language(text):
    telugu = len(re.findall('[\u0c00-\u0c7f]', text))
    hindi = len(re.findall('[\u0900-\u097f]', text))
    return TELUGU if telugu > hindi else HINDI if hindi else ''


def is_old_font(text):
    """Text copied from a page typed in an old font: many letters, but none of them Telugu or Hindi."""
    letters = re.findall(r'\w', text)
    return len(letters) > 200 and len(re.findall('[\u0900-\u097f\u0c00-\u0c7f]', text)) < len(letters) * .2
