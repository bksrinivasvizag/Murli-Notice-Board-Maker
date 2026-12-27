"""Save the text as a simple Word file for WhatsApp, which shows *words between stars* in bold.

It is made to be copied and pasted, so every paragraph is one line and a gap is a real empty line.
"""
import re

from docx import Document
from docx.shared import Pt

import wordfile
from murli import TELUGU
from page import BREAK

FONT, SIZE = 'Nirmala UI', 14           # on every Windows PC, with Telugu, Hindi, English and *
LINK = re.compile(r'(?:https?://|www\.)\S+')        # a star touching a link could break it


def rows(page, options):
    """The lines of one day: each a list of (text, bold). An empty list is an empty line."""
    made = []
    for item in page.items:
        text = item.text.replace(BREAK, ' ')
        heading = item.look.bold or options['parts'][item.part]['level'] != 'text'
        bold = [heading] * len(text)
        for start, end, what, value in item.spans:
            if what == 'bold':
                bold[start:end] = [value] * (end - start)
        for link in LINK.finditer(text):
            bold[link.start():link.end()] = [False] * len(link.group())
        pieces, start = [], 0
        for place in range(1, len(text) + 1):
            if place == len(text) or bold[place] != bold[start]:
                pieces.append((text[start:place], bold[start]))
                start = place
        if item.beside and made:
            made[-1] += [('  ' if item.part == 'info' else ' ', False), *pieces]
        else:
            if made and (item.gap or item.part == 'footer'):
                made.append([])
            made.append(pieces)
    return [_starred_line(row) for row in made]


def _starred_line(row):
    """One pair of stars for bold pieces with only a space between them, as in the date line."""
    joined = []
    for text, bold in row:
        if bold and len(joined) > 1 and not joined[-1][0].strip() and joined[-2][1]:
            space = joined.pop()[0]
            joined[-1] = joined[-1][0] + space + text, True
        else:
            joined.append((text, bold))
    return [piece for text, bold in joined for piece in _starred(text, bold)]


def _starred(text, bold):
    """The stars must touch the words, or WhatsApp shows them as they are."""
    words = text.replace('*', '').strip() if bold else ''
    if not words:
        return [(text, False)]
    before, after = text[:len(text) - len(text.lstrip())], text[len(text.rstrip()):]
    return [piece for piece in ((before, False), (f'*{words}*', True), (after, False)) if piece[0]]


def build(pages, options, language, title, path):
    code = 'te-IN' if language == TELUGU else 'hi-IN'
    document = Document()
    document.core_properties.title = title
    document.core_properties.author = document.core_properties.comments = ''
    normal = document.styles['Normal']
    wordfile._letters(normal.element.get_or_add_rPr(), FONT, SIZE, False, False, False, code)
    normal.paragraph_format.space_before = normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.0
    section = document.sections[0]
    section.page_width, section.page_height = Pt(options['width']), Pt(options['height'])
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Pt(36)
    for number, page in enumerate(pages):
        for place, row in enumerate(rows(page, options)):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.page_break_before = number > 0 and place == 0
            for text, bold in row:
                for piece in wordfile._pieces(text):
                    run = paragraph.add_run(piece)
                    if bold:
                        wordfile._letters(run._r.get_or_add_rPr(), FONT, SIZE, True, False, False, code)
    document.save(path)
