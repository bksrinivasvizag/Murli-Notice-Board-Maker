"""Lay out one day on one page, and draw it. The screen and the PDF use the very same drawing.

All sizes here are in points. Text is shaped at UNIT times its size, so that half points stay whole.
"""
import math
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from statistics import median

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QPainterPath, QPen, QRawFont, QTextCharFormat,
                           QTextFormat, QTextLayout, QTextOption)

from murli import HINDI, POINT, SIGNED, TELUGU
from wordfile import SIGN, SIGN_FONT

UNIT = 10
SPARE = ('Nirmala UI', SIGN_FONT)               # for signs the chosen font does not have
ENGLISH_FONT = 'Times New Roman'                # for English words, when the chosen font has no such letters
ENGLISH = re.compile(r"[A-Za-z](?:[\w./:@&'\-]*[A-Za-z0-9])?", re.A)
# English words are made to look as big and as heavy as the letters around them, see _english
SMALL = 'acemnorsuvxz'
BODY = {TELUGU: 'లబజటణఇఅ', HINDI: 'कगचतनपबमरलवस'}       # letters without a sign above them
AS_HIGH = {TELUGU: 1, HINDI: .85}               # the line on top of Hindi letters belongs to their height
SIGN_HIGH = {TELUGU: 1.35, HINDI: 1.05}         # a sign before a point, against the body of the letters beside it
NEARLY = .08                                    # a font with English letters of its own that fit as well as this is left alone
BREAK = '\u2028'                                # a line break inside a paragraph
THICKER = .028                                  # the outline that makes a font bold when it has no bold of its own
HEADINGS = 'main', 'center', 'under', 'section'  # their lines are made about equally long
FULL_ENOUGH = .5                                # a line the person ended is spread over the width from here on
# One or two letters alone on the last line are pulled up, by making the spaces between the words narrower.
FEW, SHORT_WORD = 2, 3                          # letters; a word of three only when it fits easily
NARROWEST = {FEW: 40, SHORT_WORD: 24}           # how many percent of a space may go
LETTER = re.compile('(?<![\u094d\u0c4d])(?<![\u094d\u0c4d][\u200c\u200d])'        # joined letters count as one
                    '[\u0904-\u0939\u0958-\u0961\u0972-\u097f\u0c05-\u0c39\u0c58-\u0c61A-Za-z0-9]')
TIGHTEST, WIDEST = 80, 120                      # percent of its own width that a person can give to words
JOINED = re.compile('(?:\u0c4d[\u0c15-\u0c39])+')      # Telugu letters below another one
LOOSEST = 1.55                                  # how far lines may open up, against the closest spacing
SMALLEST, LARGEST = 6, 72                       # points
# Letters that reach high and low, to see how close the lines of a font can be.
TALL = {TELUGU: 'క్ష్మీ స్తృ జ్ఞానౌ ర్థ్యై ప్రాప్తి హ్మీ', HINDI: 'र्कीँ द्धू कृष्णैं ह्मु ट्ठी प्रौ'}
CLOSEST = {TELUGU: 0.81, HINDI: 0.92}
NUMBER = re.compile(r'\d')                      # before a point: no sign
SCRIPTS = {TELUGU: (QFontDatabase.WritingSystem.Telugu, (b'telu', b'tel2'), 0x0C15),
           HINDI: (QFontDatabase.WritingSystem.Devanagari, (b'deva', b'dev2'), 0x0915)}
FLAGS = (QTextLayout.GlyphRunRetrievalFlag.RetrieveGlyphIndexes
         | QTextLayout.GlyphRunRetrievalFlag.RetrieveGlyphPositions
         | QTextLayout.GlyphRunRetrievalFlag.RetrieveStringIndexes)


STYLES = 'bold', 'italic', 'underline'


@dataclass(frozen=True)
class Look:
    font: str
    size: float
    bold: bool = False
    underline: bool = False
    align: str = 'left'
    italic: bool = False


@dataclass
class Item:
    """One piece of text on the page, a line or a whole paragraph."""
    part: str
    look: Look
    text: str
    layout: QTextLayout
    x: float
    width: float
    block: int = None           # its place in Day.blocks; None for text the app adds
    spans: tuple = ()           # (start, end, what, value): words with a choice of STYLES or 'letters' of their own
    gap: bool = False           # a new topic, so there is room above it
    extra: float = 0            # more room above it, wanted only here
    beside: bool = False        # stands on the same line as the item before it
    sign: tuple = ()            # (its look, points higher) for a sign before a point
    tight: tuple = ()           # (start, end, points) where the spaces are narrower
    top: float = 0
    step: float = 0             # from one line to the next

    @property
    def lines(self):
        return self.layout.lineCount()

    @property
    def rect(self):
        return QRectF(self.x, self.top, self.width, self.step * self.lines)

    @property
    def short_ends(self):
        """The breaks after lines that are too short to be spread over the width."""
        lines = [self.layout.lineAt(n) for n in range(self.lines)] if self.look.align == 'justify' else []
        return {end for line in lines if line.naturalTextWidth() < self.width * UNIT * FULL_ENOUGH
                and self.text[end := line.textStart() + line.textLength() - 1] == BREAK}

    def pieces(self):
        """The text cut where its letters change: (text, font, size, bold, italic, underline)."""
        look = self.sign[0] if self.sign else self.look
        own = {name: [getattr(look, name)] * len(self.text) for name in STYLES}
        for start, end, what, value in self.spans:
            if what in own:
                own[what][start:end] = [value] * (end - start)
        other = [False] * len(self.text)
        words, english_font, english_size, heavy = english(self.text, look)
        for start, end in words:
            other[start:end] = [True] * (end - start)
            if heavy:
                own['bold'][start:end] = [True] * (end - start)
        letters = list(zip(other, *own.values()))
        found, start = [], 0
        for place in range(1, len(self.text) + 1):
            if place == len(self.text) or letters[place] != letters[start]:
                font, size = (english_font, english_size) if other[start] else (look.font, look.size)
                found.append((self.text[start:place], font, size, *letters[start][1:]))
                start = place
        return found

    def gaps(self):
        """For every letter, how many points Word has to add after it. Less than 0 brings the next one closer."""
        gaps = [0] * len(self.text)
        for start, end, what, percent in self.spans:
            if what == 'letters':
                gaps[start:end] = [_between_letters(self.text, self.look, self.spans, start, end, percent)[1]] * (end - start)
        for start, end, points in self.tight:
            gaps[start:end] = [gap - points * (self.text[n] == ' ') for n, gap in enumerate(gaps[start:end], start)]
        return gaps


@dataclass
class Page:
    day: object
    width: float
    height: float
    margins: dict
    items: list = field(default_factory=list)
    size: float = 0             # of the normal text
    spacing: float = 0          # one line, for each point of the text size
    lines: float = 0            # the same as a percentage of the closest lines
    gap: float = 0              # between two topics
    over: float = 0             # how much is past the bottom margin


# ---------------------------------------------------------------- fonts

@lru_cache(None)
def fonts(language):
    """Installed fonts that can really write this language."""
    system, tags, letter = SCRIPTS[language]
    good = []
    for family in QFontDatabase.families(system):
        if 'Semilight' in family or not QFontDatabase.isSmoothlyScalable(family):
            continue
        raw = QRawFont.fromFont(_font(family, 100, False), system)
        rules = bytes(raw.fontTable('GSUB').data())[:600]
        if raw.supportsCharacter(letter) and any(tag in rules for tag in tags):
            good.append(family)
    return good


def _font(family, pixels, bold, italic=False):
    font = QFont([family, *SPARE])
    font.setPixelSize(pixels)
    font.setBold(bold)
    font.setItalic(italic)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


@lru_cache(None)
def _reach(family, bold, language):
    """How far the letters go above and below the line, for a size of 1."""
    box = QFontMetricsF(_font(family, 500, bold)).tightBoundingRect(TALL[language])
    return -box.top() / 500, box.bottom() / 500


@lru_cache(None)
def is_drawn_bold(family):
    """True for a font without bold letters of its own, which are then drawn thicker."""
    return not any(QFontDatabase.weight(family, style) >= 600 for style in QFontDatabase.styles(family))


def _outline(letter, family, bold=False):
    """The shape of a letter that is 500 high, without overlaps."""
    layout = QTextLayout(letter, _font(family, 500, bold))
    layout.beginLayout()
    line = layout.createLine()
    layout.endLayout()
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    for run in line.glyphRuns():
        for glyph, spot in zip(run.glyphIndexes(), run.positions()):
            path.addPath(run.rawFont().pathForGlyph(glyph).translated(spot))
    return path.simplified()


@lru_cache(None)
def _height(letters, family):
    return median(_outline(letter, family).boundingRect().height() for letter in letters) / 500


@lru_cache(None)
def _thickness(letters, family, bold=False):
    """How thick the strokes are: the black area shared out over the length of its edge."""
    found = []
    for letter in letters:
        area = edge = 0
        for shape in _outline(letter, family, bold).toSubpathPolygons():
            points = [(p.x(), p.y()) for p in shape]
            for (a, b), (c, d) in zip(points, points[1:] + points[:1]):
                area += a * d - c * b
                edge += math.hypot(c - a, d - b)
        found.append(abs(area) / max(1, edge) / 500)
    return median(found)


@lru_cache(None)
def _english(family, language):
    """(font, scale, heavy) that makes English words look like the Telugu or Hindi beside them. None when they do already.

    The small letters get as high as the body of the others, and bold when the font is a heavy one.
    """
    raw = QRawFont.fromFont(_font(family, 100, False))
    if raw.familyName() != family:
        return None
    own = raw.supportsCharacter(ord('a'))
    font = family if own else ENGLISH_FONT
    scale = min(2, max(.4, _height(BODY[language], family) * AS_HIGH[language] / _height(SMALL, font)))
    if own:
        return (font, scale, False) if abs(scale - 1) > NEARLY else None
    thick = _thickness(BODY[language], family)
    normal, bold = (abs(_thickness(SMALL, font, heavy) * scale / thick - 1) for heavy in (False, True))
    return font, scale, bold < normal


def _language(text, family):
    if re.search('[\u0900-\u097f]', text):
        return HINDI
    return TELUGU if re.search('[\u0c00-\u0c7f]', text) or family in fonts(TELUGU) else HINDI


@lru_cache(None)
def _box(sign, family):
    """(height, middle) of a sign for a size of 1. The middle is counted from the line it stands on."""
    layout = QTextLayout(sign, _font(family, 500, False))
    layout.beginLayout()
    line = layout.createLine()
    layout.endLayout()
    box = _outline(sign, family).boundingRect()
    return (box.height() / 500, (line.ascent() - box.center().y()) / 500) if not box.isEmpty() else (.7, .35)


def sign_of(sign, look, language, percent):
    """(its look, points higher) for a sign before a point, so that it fits the letters beside it and stands in their middle.

    Signs come from another font, and many Telugu letters are small for their size: ❖ is twice as high as they are.
    Word knows only half points, so the page has them too.
    """
    font, letters = SIGN_FONT if SIGN.fullmatch(sign) else look.font, _height(BODY[language], look.font)
    high, middle = _box(sign, font)
    size = max(2.0, round(look.size * min(1, letters * SIGN_HIGH[language] / high) * percent / 50) / 2)
    return Look(font, size), round((letters / 2 * look.size - middle * size) * 2) / 2


def english(text, look):
    """Where the English words are that need letters of their own, and those letters: ([(start, end)…], font, size, heavy)."""
    words = [found.span() for found in ENGLISH.finditer(text)]
    other = words and _english(look.font, _language(text, look.font))
    if not other:
        return [], look.font, look.size, False
    font, scale, heavy = other
    return words, font, max(4.0, round(look.size * scale * 2) / 2), heavy


# ---------------------------------------------------------------- shaping

def _layout(text, look, width, spans, tight=()):
    layout = QTextLayout(text, _font(look.font, round(look.size * UNIT), look.bold, look.italic))
    option = QTextOption({'left': Qt.AlignmentFlag.AlignLeft, 'center': Qt.AlignmentFlag.AlignHCenter,
                          'right': Qt.AlignmentFlag.AlignRight, 'justify': Qt.AlignmentFlag.AlignJustify}[look.align])
    option.setUseDesignMetrics(True)
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout.setTextOption(option)
    formats = []
    for start, end, what, value in spans:
        shape = QTextCharFormat()
        if what == 'bold':
            shape.setFontWeight(QFont.Weight.Bold if value else QFont.Weight.Normal)
        elif what == 'italic':
            shape.setFontItalic(value)
        elif what == 'letters':
            shape.setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)
            shape.setFontLetterSpacing(_between_letters(text, look, spans, start, end, value)[0] * UNIT)
        piece = QTextLayout.FormatRange()
        piece.start, piece.length, piece.format = start, end - start, shape
        formats.append(piece)
    words, font, size, heavy = english(text, look)
    for start, end in words:
        shape = QTextCharFormat()
        shape.setFontFamilies([font])
        shape.setProperty(QTextFormat.Property.FontPixelSize, round(size * UNIT))
        if heavy:
            shape.setFontWeight(QFont.Weight.Bold)
        piece = QTextLayout.FormatRange()
        piece.start, piece.length, piece.format = start, end - start, shape
        formats.append(piece)
    for start, end, points in tight:
        shape = QTextCharFormat()
        shape.setFontWordSpacing(-points * UNIT)
        piece = QTextLayout.FormatRange()
        piece.start, piece.length, piece.format = start, end - start, shape
        formats.append(piece)
    _lines(layout, formats, width)
    if look.align == 'justify' and BREAK in text:
        wider = _spread(layout, text, width, tight)
        if wider:
            count = layout.lineCount()
            _lines(layout, formats + wider, width)
            if layout.lineCount() != count:     # never at the cost of another line
                _lines(layout, formats, width)
    return layout


@lru_cache(4000)
def _between_letters(text, look, spans, start, end, percent):
    """What to add after every letter, so that these words take this much of their width: points on the page, and in Word.

    Word moves no letter closer that ends in a sign without a width of its own, so there the others have to give more.
    """
    whole = _layout(text.replace(BREAK, ' '), _plain(look), 100000,
                    tuple(span for span in spans if span[2] != 'letters'))
    line = whole.lineAt(0)
    letters = moving = 0
    for run in line.glyphRuns(start, end - start, FLAGS):
        widths = run.rawFont().advancesForGlyphIndexes(run.glyphIndexes(), QRawFont.LayoutFlag.UseDesignMetrics)
        last = {place: width.x() for place, width in zip(run.stringIndexes(), widths)}
        letters += len(last)
        moving += sum(width > .01 for width in last.values())
    change = (line.cursorToX(end)[0] - line.cursorToX(start)[0]) / UNIT * (percent - 100) / 100
    moving = max(1, letters / 2, min(moving, letters - len(JOINED.findall(text, start, end)))) if percent < 100 else letters
    return change / max(1, letters), change / max(1, moving)


def _lines(layout, formats, width):
    layout.setFormats(formats)
    layout.beginLayout()
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width * UNIT)
        line.setPosition(QPointF(0, 0))         # the height of a line is decided later
    layout.endLayout()


def _spread(layout, text, width, tight):
    """Qt does not justify a line that ends with a break, so make the spaces of such a line wider."""
    formats = []
    for number in range(layout.lineCount()):
        line = layout.lineAt(number)
        start = line.textStart()
        words = text[start:start + line.textLength()]
        natural = line.naturalTextWidth()
        spaces = len(re.findall(r'\S +(?=\S)', words))
        if not words.endswith(BREAK) or not spaces or natural < width * UNIT * FULL_ENOUGH:
            continue
        now = -sum(points * UNIT for a, b, points in tight if a <= start < b)
        shape = QTextCharFormat()
        shape.setFontWordSpacing(max(now, now + math.floor((width * UNIT - natural) / spaces * 64 - 1) / 64))
        piece = QTextLayout.FormatRange()
        piece.start, piece.length, piece.format = start, len(words.rstrip()), shape
        formats.append(piece)
    return formats


@lru_cache(4000)
def shape(text, look, width, spans=(), even=False):
    """Break the text into lines. `even` makes the lines of a heading about equally long."""
    layout = _layout(text, look, width, spans)
    if even and layout.lineCount() > 1:
        better = _even_pieces(text, look, width, spans)
        if better != text:
            again = _layout(better, look, width, spans)
            if again.lineCount() <= layout.lineCount():
                return better, again
    return text, layout


@lru_cache(4000)
def shape_closely(text, look, width, spans=()):
    """(look, layout, tight) with no letter or two alone on a last line, if that can be done without anybody noticing."""
    layout, tight = _pull_up(text, look, width, spans)
    if any(count <= FEW for _, _, count in _alone(layout, text)) and look.size > SMALLEST:
        smaller = replace(look, size=look.size - .5)
        better, closer = _pull_up(text, smaller, width, spans)
        if better.lineCount() < layout.lineCount():
            return smaller, better, closer
    return look, layout, tight


def _alone(layout, text):
    """The parts of the text, between the breaks the person made, with very little on their last line: (start, end, letters)."""
    found, start, first = [], 0, 0
    for number in range(layout.lineCount()):
        line = layout.lineAt(number)
        end = line.textStart() + line.textLength()
        if number == layout.lineCount() - 1 or text[end - 1] == BREAK:
            count = len(LETTER.findall(text, line.textStart(), end))
            if number > first and count <= SHORT_WORD:
                found.append((start, end, count))
            start, first = end, number + 1
    return found


def _pull_up(text, look, width, spans):
    layout, tight = _layout(text, look, width, spans), ()
    for start, end, count in _alone(layout, text):
        space = QFontMetricsF(_font(look.font, round(look.size * UNIT), look.bold)).horizontalAdvance(' ') / UNIT
        for percent in range(4, NARROWEST[max(FEW, count)] + 1, 4):
            closer = *tight, (start, end, space * percent / 100)
            better = _layout(text, look, width, spans, closer)
            if better.lineCount() < layout.lineCount():
                layout, tight = better, closer
                break
    return layout, tight


def _even_pieces(text, look, width, spans):
    """Between the breaks the person chose, a piece that is still too long gets even lines of its own."""
    pieces, start = [], 0
    for piece in text.split(BREAK):
        own = tuple((max(a - start, 0), min(b - start, len(piece)), *what) for a, b, *what in spans
                    if a < start + len(piece) and b > start)
        count = _layout(piece, look, width, own).lineCount()
        pieces.append(_even_lines(piece, look, width, own, count) if 1 < count <= 5 else piece)
        start += len(piece) + 1
    return BREAK.join(pieces)


def _even_lines(text, look, width, spans, count):
    """The best places for `count` lines: equal lengths, and rather after a comma than inside a phrase."""
    words = [m.span() for m in re.finditer(r'\S+', text)]
    if len(words) > 70:
        return text
    whole = _layout(text, _plain(look), 100000, spans)     # a line needs it alive
    line = whole.lineAt(0)
    place = [(line.cursorToX(a)[0] / UNIT, line.cursorToX(b)[0] / UNIT) for a, b in words]
    ideal = (place[-1][1] - place[0][0]) / count
    limit = width * .995

    def cost(first, last):
        length = place[last][1] - place[first][0]
        if length > limit:
            return math.inf
        value = ((length - ideal) / width) ** 2
        if last < len(words) - 1:
            end = text[words[last][1] - 1]
            value += 0 if end in ',;।.!?' else .03 if end in '-–—' or text[words[last][0]:words[last][1]] in '-–—' else .045
        return value

    best = {0: (0, [])}                         # words used so far: (cost, breaks)
    for row in range(count):
        following = {}
        for start, (spent, breaks) in best.items():
            for last in range(start, len(words)):
                price = cost(start, last)
                if price == math.inf:
                    break
                if (last == len(words) - 1) != (row == count - 1):
                    continue
                total = spent + price
                if last + 1 not in following or total < following[last + 1][0]:
                    following[last + 1] = total, [*breaks, last]
        best = following
    if len(words) not in best:
        return text
    letters = list(text)
    for last in best[len(words)][1][:-1]:
        letters[words[last][1]] = BREAK         # takes the place of the space
    return ''.join(letters)


# ---------------------------------------------------------------- one page

def look_of(options, part, size):
    own = options['parts'][part]
    level = options['levels'][own['level']]
    real = max(4.0, round((size + level['plus'] + own['adjust']) * 2) / 2)
    return Look(level['font'], real, own['bold'], own['underline'], own['align'], own['italic'])


def _plain(look):
    """To measure with: only what makes a text wider or narrower."""
    return replace(look, underline=False, align='left')


def _measure(text, look):
    return shape(text, _plain(look), 100000)[1].lineAt(0).naturalTextWidth() / UNIT


def compose(day, options, marks, size, breaks, spaces):
    """Every item of the page at this text size, without its height yet."""
    left, wide = options['margins']['left'], max(40, options['width'] - options['margins']['left'] - options['margins']['right'])
    items = []

    def add(part, text, x=0, width=None, block=None, spans=(), **more):
        look = look_of(options, part, size)
        width = wide - x if width is None else width
        even = look.align == 'center' and part in HEADINGS
        if block is not None and text == day.blocks[block].text:
            for place in _breaks(day, block, breaks):
                text = text[:place - 1] + BREAK + text[place:]          # in place of the space
        tight = ()
        if even:
            text, layout = shape(text, look, width, spans, True)
        else:
            look, layout, tight = shape_closely(text, look, width, spans)
        items.append(Item(part, look, text, layout, left + x, width, block, spans, tight=tight, **more))

    if options['title'].strip():
        add('title', options['title'].strip())
    if day.info:
        _date_line(day.info, options, size, left, wide, items)

    spans = [_spans(day, i, marks) for i in range(len(day.blocks))]
    labels = labels_of(day, options)

    def sign(kind, label):
        """How a sign stands before this kind of point. Nothing for a number, which is as big as the text."""
        if kind not in SIGNED or NUMBER.match(label):
            return ()
        look = _number_look(options, kind, size)
        text = ' '.join(block.text for block in day.blocks if block.kind == kind)
        return sign_of(label, look, _language(text, look.font), options['sign_sizes'][kind])

    def room(kind, look):
        """The widest label and the space after it, so that all texts begin at one place."""
        widths = [_measure(label, (sign(kind, label) or (look,))[0])
                  for b, label in zip(day.blocks, labels) if b.kind == kind and label]
        return min(wide * .6, max(widths, default=0) + options['gaps']['label' if kind == 'qa' else kind])

    label_room = room('qa', look_of(options, 'label', size))
    point_rooms = {kind: room(kind, _number_look(options, kind, size)) for kind in SIGNED}
    before = ''
    for i, block in enumerate(day.blocks):
        kind, label, extra = block.kind, labels[i], _extra(f'{day.key}|{i}', block.text, spaces)
        if kind == 'qa' and label:
            add('label', label, 0, label_room, gap=before != 'qa', extra=extra)
            add('body', block.text, label_room, None, i, spans[i], beside=True)
        elif kind in SIGNED and label:
            add(kind, label, 0, point_rooms[kind], gap=before == 'main', extra=extra)
            item = items[-1]
            item.look = _number_look(options, kind, size)
            item.sign = sign(kind, label)
            item.text, item.layout = shape(item.text, (item.sign or (item.look,))[0], item.width)
            add(kind, block.text, point_rooms[kind], None, i, spans[i], beside=True)
        else:
            part = 'body' if kind == 'qa' or kind in SIGNED else kind
            text = f'{label} {block.text}'.strip() if label else block.text
            add(part, text, 0, None, i, () if label else spans[i],
                gap=kind not in ('body', 'qa', *SIGNED) and not (kind == 'under' and before == 'under'), extra=extra)
        before = kind
    if options['footer'].strip():
        text = options['footer'].strip()
        add('footer', text, gap=True, extra=_extra(f'{day.key}|footer', text, spaces))
    return items


def labels_of(day, options):
    """What stands before each block: the label it was typed with, or the sign chosen for its kind of point."""
    labels, count, before = [], 0, ''
    for block in day.blocks:
        label, sign = block.label, options['parts'][block.kind]['sign'] if block.kind in SIGNED else ''
        count = count + 1 if block.kind == before else 1
        if sign and (not label or POINT.match(label)):
            label = f'{count}.' if sign == '1.' else sign
        labels.append(label)
        before = block.kind
    return labels


def _number_look(options, part, size):
    """The number of a point is never bold, slanted or spread out."""
    look = look_of(options, part, size)
    return Look(look.font, look.size)


def _date_line(info, options, size, left, wide, items):
    look = look_of(options, 'info', size)
    plain = replace(look, align='left')
    widths = [_measure(piece, plain) for piece in info]
    room = wide - (len(info) - 1) * plain.size * .5
    if sum(widths) > room:                      # a long date line, as on Sundays
        plain = replace(plain, size=max(4.0, math.floor(plain.size * room / sum(widths) * 2) / 2))
        widths = [_measure(piece, plain) for piece in info]
    space = max(0, wide - sum(widths)) / max(1, len(info) - 1)
    x = left
    for n, piece in enumerate(info):
        items.append(Item('info', plain, piece, shape(piece, plain, widths[n] + 2)[1], x, widths[n] + 2, beside=n > 0))
        x += widths[n] + space


def _breaks(day, index, breaks):
    """Where the person wants a new line to begin: the places of the first letters."""
    source, places = breaks.get(f'{day.key}|{index}', ('', ()))
    text = day.blocks[index].text
    return [p for p in places if 0 < p < len(text) and text[p - 1] == ' '] if source == text else []


def _extra(key, text, spaces):
    """The points of extra room the person wants above this text."""
    source, points = spaces.get(key, ('', 0))
    return max(0, points) if source == text else 0


def _spans(day, index, marks):
    """What the person changed in some of the words."""
    source, spans = marks.get(f'{day.key}|{index}', ('', ()))
    text = day.blocks[index].text
    return tuple((a, b, what, max(TIGHTEST, min(WIDEST, value)) if what == 'letters' else bool(value))
                 for a, b, what, value in spans if source == text and 0 <= a < b <= len(text))


def _closest(options, language):
    """The closest line spacing at which no letter touches the next line. This is what the person sees as 100%."""
    used = {(options['levels'][p['level']]['font'], p['bold']) for p in options['parts'].values()}
    return max(sum(_reach(font, bold, language)) for font, bold in used) * CLOSEST[language]


class _Heights:
    """The height of a set of items is a simple sum, so spacing needs no trial and error."""

    def __init__(self, items, options):
        rows = [i for i in items if i.part != 'footer']
        self.per_line, own = 0, 0
        for item in rows:                       # things side by side count once
            tall = item.lines * item.look.size
            if item.beside:
                own = max(own, tall)
            else:
                self.per_line += own
                own = tall
        self.per_line += own
        self.per_line += sum(i.lines * i.look.size for i in items if i.part == 'footer')
        self.gaps = sum(i.gap for i in items)
        self.room = (options['height'] - options['margins']['top'] - options['margins']['bottom']
                     - sum(i.extra for i in items))

    def left(self, spacing, gap):
        return self.room - self.per_line * spacing - self.gaps * gap


def _first_gap(size, options):
    return size * .22 if options['auto_topics'] else options['topics']


def make(days, options, marks, language, breaks=None, spaces=None):
    """One Page for every day."""
    full = _closest(options, language)
    closest = full * options['spacing' if options['auto_lines'] else 'lines'] / 100

    @lru_cache(None)
    def at(index, size):
        items = compose(days[index], options, marks, size, breaks or {}, spaces or {})
        return items, _Heights(items, options)

    def biggest(index):
        low, high = SMALLEST * 2, LARGEST * 2
        while low < high:
            middle = (low + high + 1) // 2
            if at(index, middle / 2)[1].left(closest, _first_gap(middle / 2, options)) >= 0:
                low = middle
            else:
                high = middle - 1
        return low / 2

    if options['fill']:
        sizes = [biggest(i) for i in range(len(days))]
        if options['same'] and sizes:
            sizes = [min(sizes)] * len(sizes)
    else:
        sizes = [options['size']] * len(days)

    pages = []
    for index, size in enumerate(sizes):
        items, heights = at(index, size)
        gap, spacing = _first_gap(size, options), closest
        over = -heights.left(spacing, gap)
        if over <= .01:
            over = 0
            if options['auto_lines']:
                spacing = min(closest * LOOSEST, (heights.room - heights.gaps * gap) / max(1, heights.per_line))
            if heights.gaps and options['auto_topics']:
                gap += min(size * 1.1, max(0, heights.left(spacing, gap)) / heights.gaps)
        page = Page(days[index], options['width'], options['height'], dict(options['margins']), items, size, spacing,
                    spacing / full * 100, gap, over)
        _place(page)
        pages.append(page)
    return pages


def _place(page):
    y = own = page.margins['top']
    for item in page.items:
        item.step = item.look.size * page.spacing
        if item.part == 'footer':
            item.top = page.height - page.margins['bottom'] - item.step * item.lines
            continue
        if item.beside:
            item.top = own
            y = max(y, own + item.step * item.lines)
        else:
            own = item.top = y + (page.gap if item.gap else 0) + item.extra
            y = own + item.step * item.lines


# ---------------------------------------------------------------- drawing

def baseline(item, language, line=0):
    """Where the letters of a line stand: their full height is in the middle of the line."""
    above, below = _reach(item.look.font, item.look.bold, language)
    size = item.look.size
    return item.top + item.step * line + (item.step - (above + below) * size) / 2 + above * size


def draw(painter, page, language, words=None):
    """Draw in points. `words` collects the text of every piece drawn, for the PDF."""
    painter.save()
    painter.scale(1 / UNIT, 1 / UNIT)
    painter.setPen(QColor('black'))
    for item in page.items:
        for number in range(item.lines):
            line = item.layout.lineAt(number)
            start, length = line.textStart(), line.textLength()
            higher = item.sign[1] if item.sign else 0
            at = QPointF(item.x * UNIT, (baseline(item, language, number) - higher) * UNIT - line.ascent())
            if words is None:
                _draw_on_screen(painter, item, line, at)
            else:
                _draw_words(painter, item, line, at, words)
            size = item.look.size * UNIT
            for first, end in _underlined(item, start, start + len(item.text[start:start + length].rstrip())):
                left, right = line.cursorToX(first)[0], line.cursorToX(end)[0]
                painter.fillRect(QRectF(at.x() + left, at.y() + line.ascent() + size * .2, right - left, size * .045),
                                 QColor('black'))
    painter.restore()


def _underlined(item, start, stop):
    """The stretches with a line below them, in this part of the text."""
    found, place = [], 0
    for text, *_, underline in item.pieces():
        first, end = max(place, start), min(place + len(text), stop)
        place += len(text)
        if underline and first < end:
            if found and found[-1][1] == first:
                first = found.pop()[0]
            found.append((first, end))
    return found


def _draw_on_screen(painter, item, line, at):
    """Qt forgets to thicken a font without its own bold letters when the page is scaled, so do that here."""
    if not is_drawn_bold(item.look.font) or not (item.look.bold or any(what == 'bold' and value for _, _, what, value in item.spans)):
        for run in line.glyphRuns():
            painter.drawGlyphRun(at, run)
        return
    place = 0
    for text, font, size, bold, *_ in item.pieces():
        first, end = max(place, line.textStart()), min(place + len(text), line.textStart() + line.textLength())
        place += len(text)
        for run in line.glyphRuns(first, end - first, FLAGS) if first < end else ():
            if not bold or font != item.look.font or run.rawFont().familyName() != font:
                painter.drawGlyphRun(at, run)
                continue
            shapes, raw = QPainterPath(), run.rawFont()
            shapes.setFillRule(Qt.FillRule.WindingFill)
            for glyph, spot in zip(run.glyphIndexes(), run.positions()):
                shapes.addPath(raw.pathForGlyph(glyph).translated(at + spot))
            painter.fillPath(shapes, QColor('black'))
            painter.strokePath(shapes, QPen(QColor('black'), size * UNIT * THICKER))


def _draw_words(painter, item, line, at, words):
    """Word by word, so that the PDF can say which letters each word is made of."""
    start = line.textStart()
    text = item.text[start:start + line.textLength()]
    for found in re.finditer(r'\S+', text):
        first, end = start + found.start(), start + found.end()
        runs = [run for run in line.glyphRuns(first, end - first, FLAGS) if run.glyphIndexes()]
        begins = sorted((min(run.stringIndexes(), default=first), n) for n, run in enumerate(runs))
        for place, (begin, n) in enumerate(begins):
            begin = first if place == 0 else max(first, begin)
            stop = begins[place + 1][0] if place + 1 < len(begins) else end
            painter.drawGlyphRun(at, runs[n])
            words.append(item.text[begin:stop] + (' ' if stop == end else ''))
