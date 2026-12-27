"""The names of the files. They are kept with a mark in place of the dates, so that every text gets its own dates."""
import re

from murli import MONTHS

SHORT, FULL = '{dates}', '{full dates}'         # 04 Jan - 10 Jan, and 04-01-2027 - 10-01-2027; for one day only that day
LONGEST = 150                                   # without the ending


def _written(days):
    """{mark: the dates as they are written}."""
    ends = list(dict.fromkeys((days[0], days[-1])))
    return {FULL: ' - '.join(f'{day:%d-%m-%Y}' for day in ends),
            SHORT: ' - '.join(f'{day.day:02} {MONTHS[day.month - 1]}' for day in ends)}


def automatic(kind, language):
    if kind == 'jpeg':
        return FULL
    # WhatsApp files are Word files as well, so the name has to tell them apart.
    return f'{SHORT} {language} {"WhatsApp" if kind == "whatsapp" else "Murli Notice Board"}'


def fill(name, days):
    for mark, dates in _written(days).items():
        name = name.replace(mark, dates)
    return name


def keep(text, days, each):
    """A typed name with marks in place of its dates: those of all the days, and with a file for `each` day also the first one."""
    for group in (days, days[:1]) if each else (days,):
        for mark, dates in _written(group).items():
            text = text.replace(dates, mark)
    return text


def dated(name):
    return SHORT in name or FULL in name


def titles(name, days, each, kind):
    """The names of all files of one kind, without the ending. No two are the same: a name without a date gets it in front."""
    if not each or len(days) == 1:
        return [fill(name, days)]
    if not dated(name):
        name = f'{FULL if kind == "jpeg" else SHORT} {name}'
    seen, made = {}, []
    for day in days:
        seen[day] = seen.get(day, 0) + 1
        own = name
        for mark, date in _written([day]).items():
            own = own.replace(mark, f'{date} ({seen[day]})' if seen[day] > 1 else date)
        made.append(own)
    return made


def problem(name):
    """What is wrong with a file name, or nothing."""
    if not name or re.search(r'[\\/:*?"<>|]', name):
        return 'The file name is empty or has one of these signs: \\ / : * ? " < > |'
    return 'The file name is too long.' if len(name) > LONGEST else ''
