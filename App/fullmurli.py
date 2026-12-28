"""Take the parts for the notice board out of the file of a whole Murli, and leave out the long text.

Telugu files have one paragraph for each part. In Hindi files every printed line is a paragraph of its
own, and the date line comes again at the top of each page; such lines are put together again here.
One file may also hold many days, as the Word file of a whole month does.
The file of a Sunday has no points for the board, so empty lines are left where the person types them.
"""
import os
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from statistics import median

import murli
from murli import HINDI, OM_SHANTI, TELUGU

PARTS = {'main': 'main heading', 'qa': 'question and answer', 'dharna': 'Dharna points', 'vardan': 'Vardan',
         'slogan': 'Slogan', 'under': 'Avyakt part'}
FIRST = {'vardan': {TELUGU: 'వరదాన', HINDI: 'वरदान'}, 'slogan': {TELUGU: 'స్లోగన్', HINDI: 'स्लोगन'},
         'song': {TELUGU: 'పాట', HINDI: 'गीत'}}
BLESSED = {TELUGU: 'భవ', HINDI: 'भव'}           # the last word of nearly every Vardan
PAGE_NUMBER = re.compile(r'^(?:\d{1,2}\s*/\s*\d{1,2}|[-–]?\s*\d{1,2}\s*[-–]?)$')
INSIDE = re.compile(r'(?<=[।.!?])\s*(?=(?:స్లోగన్|स्लोगन|వరదానము|వరదానం|वरदान)\s*[:ఃः]\s*[-–—])')    # typed on in the same line
NOTE = re.compile(r'^(?:विशेष\s+(?:नोट|सूचना)|आज\s+मास\s+का\s+तीसरा\s+रविवार|నోట్|విశేష\s+(?:సూచన|గమనిక|నోట్))')         # comes after the Avyakt text on some days
NUMBER_AT_END = re.compile(r'(?<=[।.!?”"])\s*\d{1,2}\s*/\s*\d{1,2}$')            # the page number, typed after the last word
EMPTY_LINES = ['', '', '']                      # the place for the points of a Sunday
LEVELS = 2                                      # how far below the chosen folder files are looked for
SHORT_NAME = re.compile(r'^[A-Z]{2}[\s_\-]*(\d\d)(\d\d)(\d{1,2})(?!\d)', re.I)       # “SM26126.rtf” and “AM261213.rtf”: year, month, day
MOST_UNNAMED = 40                               # files without a date in their name have to be opened to find it
A_MONTH = re.compile(rf'(?:{"|".join(murli.MONTHS)})[a-z]*[\s.,\-_/]*\d{{4}}', re.I)                  # “January 2027 Murli.docx”
ONE_MORE = re.compile(rf'\d{{1,2}}[\s.\-/]*(?:\d{{1,2}}|{"|".join(murli.MONTHS)})', re.I)           # “01-01-27 to 07-01-27.docx”
NEAR = timedelta(days=31)                       # a date alone on its line begins a new day only when it is as near as this
SHORT = 4000                                    # letters of one day. With less, the file has no long text


@dataclass
class Taken:
    name: str                                   # of the file
    language: str
    date: object
    text: str = ''
    missing: list = field(default_factory=list)     # names of the parts that were not found
    left_out: int = 0                           # how many letters
    points_wanted: bool = False                 # a Sunday whose points are still to be typed

    @property
    def sunday(self):
        return self.date.weekday() == 6


@dataclass
class Line:
    text: str
    bold: float
    indent: float


def _lines(rows):
    return [Line(NUMBER_AT_END.sub('', part.strip(' ')), bold if number == 0 else 0, indent if number == 0 else 0)
            for text, bold, indent in rows for piece in murli.clean(text).split('\n')
            for number, part in enumerate(INSIDE.split(piece)) if part.strip()]


def take(path):
    """The notice board text of each day in one file. ValueError tells what is wrong with a file that cannot be used."""
    lines = _lines(murli.open_lines(path))
    whole = '\n'.join(line.text for line in lines)
    if murli.is_old_font(whole):
        raise ValueError('typed in an old font, not Unicode')
    language = murli.likely_language(whole)
    days = _by_day(lines)
    if not days or not language:
        raise ValueError('no date at the beginning' if language else 'no Telugu or Hindi text')
    return [_take_day(Path(path).name, language, when, head, own) for when, head, own in days]


def _by_day(lines):
    """[(date, date line, the other lines)]. The long text may name a date as well, and that begins no new day."""
    days = []
    for line in lines:
        when, rest = murli._day_of(line.text)
        if when and (not days or when != days[-1][0] and (
                re.search(OM_SHANTI, line.text) or not rest and abs(when - days[-1][0]) <= NEAR)):
            days.append((when, line, []))
        elif days and not (when == days[-1][0] and len(line.text) < 120) and not PAGE_NUMBER.match(line.text):
            days[-1][2].append(line)
    return days


def _take_day(name, language, when, head, lines):
    parts, missing = _parts(lines, language)
    if sum(len(line.text) for line in lines) < SHORT and not _is_broken(lines):
        parts = [line.text for line in lines]   # somebody has already taken the parts out
    text = '\n'.join([head.text, *parts])
    one = Taken(name, language, when, text, missing, sum(len(line.text) for line in lines) - len(text))
    if one.sunday:
        one.missing = [part for part in missing if part not in ('qa', 'dharna')]
        one.points_wanted = not _has_points(murli.read(text, language).days[0])
        if one.points_wanted:
            place = 0 if 'main' in missing else 1
            one.text = '\n'.join([head.text, *parts[:place], *EMPTY_LINES, *parts[place:]])
    return one


def _has_points(day):
    return any(block.kind in murli.SIGNED for block in day.blocks)


def _join(lines):
    """Lines of one paragraph. A word that was cut at its hyphen stays one word."""
    text = ''
    for line in lines:
        text += ('' if not text or re.search(r'\w-$', text) else ' ') + line.text
    return re.sub(r'\s+', ' ', text).strip()


def _is_broken(lines):
    """True when every printed line is a paragraph of its own."""
    return len(lines) > 40 and median(len(line.text) for line in lines) < 130


def _parts(lines, language):
    broken = _is_broken(lines)
    words = murli.WORDS[language]
    end = len(lines)

    def begins(line, part):
        found = murli.label(language, 'section' if part == 'song' else 'center', line.text)
        return bool(found) and found[0].startswith(FIRST[part][language])

    def last(test, before=end):
        return next((n for n in reversed(range(before)) if test(lines[n])), None)

    def after(test, start):
        return next((n for n in range(start, end) if test(lines[n])), None)

    # The parts after the long text are looked for from the end, because the long text may use the same words.
    under_words = re.compile(rf'^(?:ये\s+)?((?:{"|".join(words["under_open"])})[^\s:\-–—]*)\s*(?:[:\-–—]+\s*(.*))?$')
    vardan = last(lambda line: begins(line, 'vardan'))
    slogan = after(lambda line: begins(line, 'slogan'), vardan + 1) if vardan is not None else last(lambda line: begins(line, 'slogan'))
    known = [n for n in (vardan, slogan) if n is not None]
    dharna = last(lambda line: murli.is_dharna(language, line.text) or len(line.text) < 90 and (
                  bool(murli.label(language, 'section', line.text)) and not begins(line, 'song')), min(known, default=end))
    known += [dharna] if dharna is not None else []
    under = after(lambda line: len(line.text) < 160 and under_words.match(line.text), max(known, default=-1) + 1) if known else None
    if under is not None:
        known.append(under)
    tail = min(known, default=end)              # where the parts after the long text begin

    def stop(start):
        return min((n for n in known if n > start), default=end)

    long = next((n for n in range(tail) if len(lines[n].text) > 40 and re.match(rf'{OM_SHANTI}(?!\w)', lines[n].text)), None)
    top = tail if long is None else long
    asked = next((n for n in range(top) if murli.label(language, 'qa', lines[n].text)), None)
    song = next((n for n in range(top) if begins(lines[n], 'song')), None)
    made, missing = [], []

    # Main heading
    limit = min(n for n in (asked, song, top) if n is not None)
    heading = lines[:limit]
    if sum(len(line.text) for line in heading) > 500:
        asked = song = None                     # this question belongs to the long text already
    if asked is None and heading:               # nothing shows where it ends, but it is bold
        size = next((n for n, line in enumerate(heading) if line.bold < .5), len(heading)) if broken else 1
        begin = 0 if broken else next((n for n, line in enumerate(heading[:3])          # on 18 January, a line for the
                                       if line.bold >= .5 and line.text[0] in murli.QUOTES), 0)     # reader comes before it
        heading, size = heading[begin:], size or 1              # it may be typed in several paragraphs, up to its closing quote
        heading = heading[:next((n for n in range(size, min(size + 3, len(heading)) + 1) if murli.is_heading(_join(heading[:n]))), size)]
    if heading:
        made.append(_join(heading))
    else:
        missing.append('main')

    # Question, answer and song
    if asked is None:
        missing.append('qa')
    groups = []
    for n in range(min((n for n in (asked, song) if n is not None), default=top), top):
        line = lines[n]
        if murli.label(language, 'qa', line.text) or begins(line, 'song'):
            groups.append([line])
        elif long is not None or broken and line.indent > groups[-1][0].indent + 10:
            groups[-1].append(line)
        else:
            break                               # no “Om Shanti” here, but this is the long text already
    made += [_join(group) for group in groups]

    # Dharna
    if dharna is None:
        missing.append('dharna')
    else:
        made.append(lines[dharna].text)
        points = []
        for line in lines[dharna + 1:stop(dharna)]:
            if points and line.bold >= .5:
                break                           # on some days another text with its own heading follows
            if broken and points and not murli.POINT.match(line.text):
                points[-1].append(line)
            else:
                points.append([line])
        made += [_join(point) for point in points]

    # Vardan: its heading, then its text
    if vardan is None:
        missing.append('vardan')
    else:
        own = lines[vardan:stop(vardan)]
        size = 1
        if not murli.label(language, 'center', own[0].text)[1]:
            size = 2                            # the label stands alone on its line
        elif broken and own[0].bold >= .5:
            size = next((n for n, line in enumerate(own) if line.bold < .5), len(own))
        elif broken:
            size = next((n + 1 for n, line in enumerate(own[:3]) if re.search(rf'{BLESSED[language]}\W*$', line.text)), 1)
        made.append(_join(own[:size]))
        made += [_join(own[size:])] if broken and own[size:] else [_join([line]) for line in own[size:]]

    # Slogan
    if slogan is None:
        missing.append('slogan')
    else:
        own = lines[slogan:stop(slogan)]
        size = 1
        while size < len(own) and (broken and own[size].indent > own[0].indent + 10 or not murli.label(language, 'center', own[0].text)[1] and size < 2):
            size += 1                           # other notes may follow, and they do not belong to it
        made.append(_join(own[:size]))

    # Avyakt: one or two headings, then the text up to the next heading
    if under is None:
        missing.append('under')
    else:
        own = lines[under:]
        size = next((n for n, line in enumerate(own) if line.bold < .5), len(own)) if broken and own[0].bold >= .5 else 1
        name, more = under_words.match(_join(own[:size])).groups()
        if not more and len(own) > size and len(own[size].text) < 130 and not broken:
            more, size = own[size].text, size + 1
        made += [name, more] if more else [name]
        rest = own[size:]
        rest = rest[:next((n for n, line in enumerate(rest) if line.bold >= .5 or NOTE.match(line.text)), len(rest))]
        made += [_join(rest)] if broken and rest else [_join([line]) for line in rest]
        if not rest:
            missing.append('under')
    return made, missing


# ---------------------------------------------------------------- several files

def is_full(text):
    """True for text that has the long text of a day in it."""
    return any(sum(len(line.text) for line in own) > SHORT for _, _, own in _by_day(_lines([(text, 0, 0)])))


def _named(name):
    """(the date in a file name, the rest of the name)"""
    when, rest = murli._day_of(name)
    short = SHORT_NAME.match(name)
    if not when and short:
        try:
            return date(2000 + int(short[1]), int(short[2]), int(short[3])), name[short.end():]
        except ValueError:
            pass
    return when, rest


def in_folder(folder):
    """{date: [paths]} of the Murli files in a folder. Only when it has none are the folders inside it looked through.
    A file without a date in its name may be anything, so these folders are then looked through as well."""
    level, found, nameless = [str(folder)], {}, {}
    for depth in range(LEVELS + 1):
        below, unnamed = [], []
        for place in level:
            with os.scandir(place) as entries:
                for entry in entries:
                    name, end = os.path.splitext(entry.name)
                    if entry.is_dir():
                        below.append(entry.path)
                    elif end.lower() in murli.READS and not name.startswith('~'):
                        when, rest = _named(name)
                        many = when and ONE_MORE.search(rest) or not when and A_MONTH.search(name)
                        if many or not when and depth == 0 and end.lower() != '.txt':
                            unnamed.append((entry.path, when, found if many else nameless))
                        elif when:
                            found.setdefault(when, []).append(entry.path)
        for path, named, into in unnamed[:MOST_UNNAMED]:
            for when in _dates_inside(path) or ([named] if named else []):
                into.setdefault(when, []).append(path)
        if found:
            break
        level = below
    for when, paths in nameless.items():
        found.setdefault(when, []).extend(paths)
    return dict(sorted(found.items()))


def _dates_inside(path):
    """Without the dates of long ago, when an Avyakt Murli was spoken for the first time."""
    try:
        return list(dict.fromkeys(when for when, _, _ in _by_day(_lines(murli.open_lines(path))) if when.year >= 2000))
    except Exception:
        return []


def by_week(dates_):
    """{the Monday: [dates]}"""
    weeks = {}
    for day in sorted(dates_):
        weeks.setdefault(day - timedelta(days=day.weekday()), []).append(day)
    return weeks


def coming_week(weeks, today):
    """The first week that is not over yet, or the last one there is."""
    return next((monday for monday, days in weeks.items() if days[-1] > today), max(weeks, default=None))


def take_all(paths, days=None):
    """([Taken] by date, [what is wrong with the other files]). Of a file with many days, only these `days`."""
    found, taken, problems, double = [], {}, [], {}
    for path in sorted(paths):
        name = os.path.basename(path)
        try:
            inside = take(path)
        except PermissionError:
            problems.append(f'{name}: open in another program')
        except ValueError as error:
            problems.append(f'{name}: {str(error).rstrip(".")}')
        except Exception:
            problems.append(f'{name}: cannot be read')
        else:
            found += [one for one in inside if days is None or len(inside) == 1 or one.date in days]
    for one in sorted(found, key=lambda one: len(one.missing)):     # of two files for one day, the more complete one
        first = taken.setdefault((one.language, one.date), one)
        if first is not one:
            double.setdefault(one.name, []).append(first.name)
    problems += [f'{name}: the same date{"" if len(others) == 1 else "s"} as {others[0] if len(set(others)) == 1 else "other files"}'
                 for name, others in double.items()]
    return sorted(taken.values(), key=lambda one: one.date), sorted(problems)


def combine(taken, before, language):
    """The new days as one text, with the other days of the same weeks that were there `before`.
    A Sunday whose points are typed already stays as it is, and is taken out of `taken`."""
    lines, days = murli.clean(before).split('\n'), murli.read(before, language).days
    typed = {day.date for day in days if _has_points(day)}
    weeks = {one.date.isocalendar()[:2] for one in taken}
    taken[:] = [one for one in taken if not (one.points_wanted and one.date in typed)]
    new = {one.date for one in taken}
    ends = [day.line for day in days[1:]] + [len(lines)]
    texts = [(one.date, one.text) for one in taken]
    texts += [(day.date, '\n'.join(lines[day.line:end]).strip()) for day, end in zip(days, ends)
              if day.date.isocalendar()[:2] in weeks and day.date not in new]
    return '\n\n'.join(text for _, text in sorted(texts, key=lambda one: one[0]))


def dates(days):
    """04, 05 Jan, 01 - 07 Feb"""
    runs = []
    for day in days:
        if runs and (day - runs[-1][-1]).days == 1 and day.month == runs[-1][-1].month:
            runs[-1].append(day)
        else:
            runs.append([day])
    pieces = []                                 # (its month, what is written)
    for run in runs:
        words = [f'{run[0]:%d} - {run[-1]:%d}'] if len(run) > 2 else [f'{day:%d}' for day in run]
        pieces += [((run[0].year, run[0].month), text) for text in words]
    return ', '.join(text + (f' {murli.MONTHS[month[1] - 1]}' if n == len(pieces) - 1 or pieces[n + 1][0] != month else '')
                     for n, (month, text) in enumerate(pieces))


def report(taken, problems, stayed=()):
    """What the person should know: (kind of message, text)."""
    text = [f'Taken from the full Murli: {dates([one.date for one in taken])}.' if taken else 'Nothing was taken.']
    if stayed:
        text.append(f'{dates(stayed)} stays as it was, with the points you typed.')
    wanted = [one.date for one in taken if one.points_wanted]
    if wanted:
        text.append(f'Sunday {dates(wanted)}: type its points in the empty lines under the main heading.')
    absent = {}
    for one in taken:
        for part in one.missing:
            absent.setdefault(PARTS[part], []).append(one.date)
    text += [f'No {part} in {dates(days)}.' for part, days in absent.items()]
    if problems:
        text.append(f'Not used: {"; ".join(problems)}.')
    return ('failed' if not taken and not stayed else 'partly' if absent or problems or wanted else 'done'), ' '.join(text)
