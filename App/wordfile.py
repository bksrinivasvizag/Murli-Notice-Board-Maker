"""Save pages as an editable Word file, one page for each day.

`describe` turns the pages into plain data, so that a separate, short-lived copy of the app can write
the file and let Microsoft Word count its pages. A Word that hangs can then never freeze the window.
"""
import json
import math
import re
import subprocess
import sys
from itertools import groupby
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

BREAK = '\u2028'                # as in page.py; not imported, so that writing a file needs no window library
SIGN = re.compile('([\u2190-\u2bff\U0001f000-\U0001faff]+)')     # ❖ and the like, which the fonts for the text do not have
SIGN_FONT = 'Segoe UI Symbol'
LONGEST_RUN = 400               # a program that takes 512 characters at a time could cut a syllable
CLOSER = [.99, .98, .97, .955, .94, .925, .91, .895, .88]     # tried one after the other
WITHOUT_WORD = .98              # a little room, when no Word is there to check the pages
CHECKED, NOT_CHECKED, TOO_LONG = 0, 3, 4
ALIGN = {'left': WD_ALIGN_PARAGRAPH.LEFT, 'center': WD_ALIGN_PARAGRAPH.CENTER,
         'right': WD_ALIGN_PARAGRAPH.RIGHT, 'justify': WD_ALIGN_PARAGRAPH.JUSTIFY}
STYLES = {'title': 'Murli Page Title', 'info': 'Murli Date Line', 'main': 'Murli Main Heading',
          'label': 'Murli Question Answer', 'section': 'Murli Dharna', 'point': 'Murli Points',
          'sunday': 'Murli Sunday Points',
          'center': 'Murli Vardan Slogan', 'under': 'Murli Avyakt', 'body': 'Murli Text', 'footer': 'Murli Website'}
BASE = {'h1': 'Heading 1', 'h2': 'Heading 2', 'h3': 'Heading 3', 'text': 'Normal'}


# ---------------------------------------------------------------- pages -> data

def describe(pages, options, language, title):
    days, footer = [], None
    for page in pages:
        rows = []
        for item in page.items:
            look = item.look
            runs, place, short, gaps, higher = [], 0, item.short_ends, item.gaps(), item.sign[1] if item.sign else 0
            for text, *rest in item.pieces():
                for (points, ends), places in groupby(range(place, place + len(text)), key=lambda n: (gaps[n], n in short)):
                    if ends:                            # Word does not spread the words before a tab
                        runs.append(['\t' + BREAK, *rest[:2], False, False, False, 0, 0])
                    else:
                        runs.append([''.join(item.text[n] for n in places), *rest, points, higher])
                place += len(text)
            at = item.x - page.margins['left']
            if item.beside and rows:
                row = rows[-1]
                row['runs'] += [['\t', look.font, look.size, False, False, False, 0, 0], *runs]
                if item.part == 'info':
                    row['stops'].append(round(at, 2))
                else:                                   # the text beside a label or a number
                    row['indent'], row['align'] = round(at, 2), look.align
                row['step'] = max(row['step'], item.step)
                continue
            row = {'part': item.part, 'align': 'left' if item.part == 'info' else look.align, 'indent': 0,
                   'stops': [], 'wide': page.width - page.margins['left'] - page.margins['right'], 'step': item.step,
                   'before': 0 if item.part == 'footer' else (page.gap if item.gap else 0) + item.extra, 'runs': runs,
                   'lines': item.lines}
            if item.part == 'footer':
                footer = footer or row
            else:
                rows.append(row)
        days.append(rows)
    size = pages[0].size if pages else 12
    return {'language': language, 'title': title, 'width': options['width'], 'height': options['height'],
            'margins': options['margins'], 'days': days, 'footer': footer,
            'levels': {name: [level['font'], size + level['plus']] for name, level in options['levels'].items()},
            'parts': {name: part['level'] for name, part in options['parts'].items()}}


# ---------------------------------------------------------------- data -> Word

def _set(parent, tag, **values):
    element = OxmlElement(tag)
    for name, value in values.items():
        element.set(qn(f'w:{name}'), str(value))
    parent.append(element)


def _letters(properties, font, size, bold, italic, underline, language):
    """Telugu and Hindi use Word's separate “complex script” settings, so set both kinds."""
    for child in list(properties):
        properties.remove(child)
    _set(properties, 'w:rFonts', ascii=font, hAnsi=font, eastAsia=font, cs=font)
    for tag, value in (('w:b', bold), ('w:bCs', bold), ('w:i', italic), ('w:iCs', italic)):
        _set(properties, tag, val=int(value))
    _set(properties, 'w:color', val='000000')
    for tag in ('w:sz', 'w:szCs'):
        _set(properties, tag, val=round(size * 2))
    _set(properties, 'w:u', val='single' if underline else 'none')
    _set(properties, 'w:lang', val=language, eastAsia='en-US', bidi=language)


def _before_size(properties, tag, value):
    element = OxmlElement(tag)
    element.set(qn('w:val'), str(value))
    size = properties.find(qn('w:sz'))          # Word wants its settings in a fixed order
    if size is None:
        properties.append(element)
    else:
        size.addprevious(element)


def _most_common(rows, default):
    """The look of most letters. A sign before every point must not count as much as the point."""
    letters = {}
    for run in (run for row in rows for run in row['runs']):
        look = tuple(run[1:6])
        letters[look] = letters.get(look, 0) + len(run[0].strip())
    return max(letters, key=letters.get) if any(letters.values()) else default


def _styles(document, data, language):
    rows = [row for day in data['days'] for row in day] + ([data['footer']] if data['footer'] else [])
    looks = {}
    for level, name in BASE.items():
        font, size = data['levels'][level]
        looks[name] = (font, size, level != 'text', False, False)
    for part, name in STYLES.items():
        own = [row for row in rows if row['part'] == part]
        base = BASE['text' if part in ('label', 'point', 'sunday') else data['parts'][part]]
        looks[name] = _most_common(own, looks[base])
        if name not in [s.name for s in document.styles]:
            document.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH).base_style = document.styles[base]
    for name, look in looks.items():
        style = document.styles[name]
        style.quick_style, style.hidden = True, False
        _letters(style.element.get_or_add_rPr(), *look, language)
        shape = style.paragraph_format
        shape.space_before = shape.space_after = Pt(0)
        shape.line_spacing = 1.0
        shape.keep_with_next = shape.keep_together = shape.widow_control = False
    return looks


def _pieces(text):
    while len(text) > LONGEST_RUN:
        cut = text.rfind(' ', 0, LONGEST_RUN) + 1 or text.find(' ') + 1 or len(text)
        yield text[:cut]
        text = text[cut:]
    if text:
        yield text


def _write(paragraph, row, looks, language, tighter):
    style = STYLES[row['part']]
    paragraph.style = style
    shape = paragraph.paragraph_format
    shape.alignment = ALIGN[row['align']]
    shape.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    shape.line_spacing = Pt(int(row['step'] * tighter * 20) / 20)
    shape.space_before = Pt(int(row['before'] * tighter * 20) / 20)
    if row['indent']:
        shape.left_indent, shape.first_line_indent = Pt(row['indent']), Pt(-row['indent'])
        shape.tab_stops.add_tab_stop(Pt(row['indent']))
    for stop in row['stops'][:-1]:
        shape.tab_stops.add_tab_stop(Pt(stop), WD_TAB_ALIGNMENT.LEFT)
    if row['stops']:                                    # the last piece ends at the margin
        shape.tab_stops.add_tab_stop(Pt(int(row['wide'] * 20) / 20), WD_TAB_ALIGNMENT.RIGHT)
    for text, *look, points, higher in row['runs']:
        for piece in (part for piece in _pieces(text) for part in SIGN.split(piece) if part):
            run = paragraph.add_run()
            for number, part in enumerate(piece.split(BREAK)):
                if number:
                    run.add_break()
                run.add_text(part)
            if tuple(look) != tuple(looks[style]) and text != '\t':
                _letters(run._r.get_or_add_rPr(), *look, language)
            if points:                                  # after every letter; rounded so that no line gets longer than in the preview
                _before_size(run._r.get_or_add_rPr(), 'w:spacing', math.floor(points * 20))
            if higher:                                  # a sign stands in the middle of the letters beside it
                _before_size(run._r.get_or_add_rPr(), 'w:position', round(higher * 2))
            if SIGN.match(piece):
                fonts = run._r.get_or_add_rPr().get_or_add_rFonts()
                for name in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
                    fonts.set(qn(f'w:{name}'), SIGN_FONT)


def build(data, path, tighter=None):
    """`tighter` holds one number for each day: 1 is as in the preview, less moves the lines closer."""
    tighter = tighter or [1] * len(data['days'])
    language = 'te-IN' if data['language'] == 'telugu' else 'hi-IN'
    document = Document()
    document.core_properties.title = data['title']
    document.core_properties.author = ''
    document.core_properties.comments = ''
    document.core_properties.language = language
    looks = _styles(document, data, language)

    section, margins = document.sections[0], data['margins']
    section.page_width, section.page_height = Pt(data['width']), Pt(data['height'])
    if data['width'] > data['height']:
        from docx.enum.section import WD_ORIENT
        section.orientation = WD_ORIENT.LANDSCAPE
    section.top_margin, section.left_margin, section.right_margin = (Pt(margins[n]) for n in ('top', 'left', 'right'))
    section.header_distance, section.footer_distance = Pt(0), Pt(margins['bottom'])
    footer = data['footer']
    section.bottom_margin = Pt(margins['bottom'] + (footer['step'] * footer['lines'] if footer else 0))
    if footer:
        _write(section.footer.paragraphs[0], footer, looks, language, 1)

    for rows, close in zip(data['days'], tighter):
        for number, row in enumerate(rows):
            paragraph = document.add_paragraph()
            _write(paragraph, row, looks, language, close)
            paragraph.paragraph_format.page_break_before = number == 0
    if document.paragraphs:
        document.paragraphs[0].paragraph_format.page_break_before = False
    document.save(path)


# ---------------------------------------------------------------- let Word count the pages

def fit(jobs):
    """Write the files, and move the lines of a day closer when Word needs a second page for it."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    word = win32com.client.DispatchEx('Word.Application')
    try:
        word.Visible = False
        word.DisplayAlerts = 0
        word.AutomationSecurity = 3                     # never run macros
        return max([_fit_one(word, data, path) for data, path in jobs])
    finally:
        # Windows may have opened one of the person's own files in this Word meanwhile.
        if word.Documents.Count:
            word.DisplayAlerts = -1
            word.Visible = True
        else:
            word.Quit(SaveChanges=0)
        del word
        pythoncom.CoUninitialize()


def _fit_one(word, data, path):
    starts, count = [], 1
    for rows in data['days']:
        starts.append(count)
        count += len(rows)
    tried = [0] * len(starts)
    while True:
        build(data, path, [CLOSER[n] for n in tried])
        document = word.Documents.Open(str(path), ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False)
        try:
            document.Repaginate()
            last = document.ComputeStatistics(2)        # pages
            if last <= len(starts):
                return CHECKED
            first = [document.Paragraphs(n).Range.Information(3) for n in starts]
        finally:
            document.Close(SaveChanges=0)
        for day, (a, b) in enumerate(zip(first, [*first[1:], last + 1])):
            if b - a > 1:
                tried[day] += 1
        if max(tried) == len(CLOSER):
            return TOO_LONG


def word_is_installed():
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r'Word.Application\CurVer'))
        return True
    except OSError:
        return False


def start(jobs, folder, check=True):
    """Begin writing [(data, path)…] in a separate copy of the app. Returns the process."""
    source = Path(folder) / 'jobs.json'
    source.write_text(json.dumps([[data, str(path)] for data, path in jobs], ensure_ascii=False), 'utf-8')
    program = [sys.executable]
    if not getattr(sys, 'frozen', False):
        program.append(str(Path(__file__).with_name('main.py')))
    return subprocess.Popen([*program, '--word', 'check' if check else 'plain', str(source)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW)


def run(mode, source):
    """What the separate copy does. Returns the exit code."""
    jobs = [(data, Path(path).resolve()) for data, path in json.loads(Path(source).read_text('utf-8'))]
    if mode == 'check':
        try:
            return fit(jobs)
        except Exception:
            pass                                        # Word is there but cannot be used
    try:
        for data, path in jobs:
            build(data, path, [WITHOUT_WORD] * len(data['days']))
        return NOT_CHECKED
    except Exception:
        return 1
