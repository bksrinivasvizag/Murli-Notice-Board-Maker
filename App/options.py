"""Every choice the person can make, its first value, and keeping them for next time."""
import copy
import json
import os
from pathlib import Path

from murli import HINDI, NAMES, SIGNED, TELUGU

PAGES = {'Legal': (612, 1008), 'A4': (595.28, 841.89), 'Letter': (612, 792), 'A3': (841.89, 1190.55),
         'A5': (419.53, 595.28)}
CUSTOM = 'Custom'
IMAGES = {'Phone, 1080 × 1920': (1080, 1920), 'Phone, extra sharp': (2160, 3840)}     # JPEG sizes in pixels, upright
SMALLEST_IMAGE, LARGEST_IMAGE = 200, 8000
KINDS = {'pdf': 'PDF', 'word': 'Word', 'jpeg': 'JPEG', 'whatsapp': 'WhatsApp'}
SAVING = 'folder', 'folders', 'several', 'names', 'own_names', 'per_day', 'image', 'open_after', 'full_folder'  # where files are, not part of the look
PRINTED = 'Brahma Unicode', 'Priyaanka Unicode'      # the fonts of the printed Telugu boards, heading and text
UNITS = {'inches': 72, 'cm': 72 / 2.54, 'mm': 72 / 25.4}
LEVELS = {'h1': 'Heading 1', 'h2': 'Heading 2', 'h3': 'Heading 3', 'text': 'Text'}
PARTS = {'title': 'Page title', 'info': 'Date line', 'main': 'Main heading', 'label': 'Question labels',
         'section': 'Dharna, song', 'point': 'Points', 'sunday': 'Sunday points', 'center': 'Vardan, Slogan', 'under': 'Avyakt headings',
         'body': 'Paragraphs', 'footer': 'Website line'}
GAPS = {'point': 'Space after numbers', 'sunday': 'Space after Sunday signs', 'label': 'Space after question labels'}
SIGN_SIZES = {'point': 'Size of the sign before points', 'sunday': 'Size of Sunday signs'}     # percent
SMALLEST_SIGN, LARGEST_SIGN = 30, 200
CLOSEST_LINES, WIDEST_LINES, LARGEST_SPACE = 60, 300, 200      # percent, percent, points
SMALLEST_GAP, LARGEST_GAP = 3, 150             # with less, Word would jump to its next tab stop
# What stands before each point: as it was typed, numbers from 1 on, or this sign.
SIGNS = {'': 'As typed', '1.': '1. 2. 3.', **{sign: sign for sign in '❖★✦●•◆➤✿'}}
LONGEST_SIGN = 6
ALIGN = {'left': 'Left', 'center': 'Centre', 'right': 'Right', 'justify': 'Justify'}


def _part(level, bold, align, adjust=0, underline=False):
    return {'level': level, 'bold': bold, 'italic': False, 'underline': underline, 'align': align, 'adjust': adjust}


def defaults(language, have=()):
    """Taken from the printed notice boards of each language. `have` names the fonts on this PC."""
    telugu = language == TELUGU
    heading, text = ('Gidugu', 'Mandali') if telugu else ('Kokila', 'Kokila')
    heavy = True                                # the heading font needs to be made bold
    if telugu and all(font in have for font in PRINTED):
        (heading, text), heavy = PRINTED, False
    return {
        'page': 'Legal', 'width': 612, 'height': 1008, 'landscape': False,
        'margins': {'top': 18, 'bottom': 18, 'left': 42, 'right': 42} if telugu
        else {'top': 18, 'bottom': 14, 'left': 35, 'right': 30},
        'fill': True, 'same': True, 'size': 17 if telugu else 25, 'spacing': 100,
        'auto_lines': True, 'lines': 110, 'auto_topics': True, 'topics': 8,         # percent of the closest lines; points
        'gaps': {'point': 13 if telugu else 17, 'sunday': 13 if telugu else 17, 'label': 13},       # points between a number or label and its text
        'sign_sizes': dict.fromkeys(SIGN_SIZES, 100),               # 100 fits the letters beside it
        'levels': {'h1': {'font': heading, 'plus': 1}, 'h2': {'font': heading, 'plus': 1},
                   'h3': {'font': heading, 'plus': 1}, 'text': {'font': text, 'plus': 0}},
        'parts': {
            'title': _part('h3', telugu and heavy, 'center', -3), 'info': _part('text', telugu, 'justify', -4),
            'main': _part('h1', heavy, 'center'), 'label': _part('h2', heavy, 'left'),
            'section': _part('h2', heavy, 'left'), 'point': {**_part('text', False, 'justify'), 'sign': ''},
            'sunday': {**_part('text', False, 'justify'), 'sign': '❖'},
            'center': _part('h2', heavy, 'center'), 'under': _part('h3', heavy, 'center', 0, True),
            'body': _part('text', False, 'justify'), 'footer': _part('h3', heavy, 'center', -4)},
        'title': '“మురళి సారము”' if telugu else '“मुरली सार”',
        'footer': ('పూర్తి మురళి కొరకు వెబ్‌సైట్: ' if telugu else 'पूरी मुरली के लिए वेबसाइट: ') + 'www.madhubanmurli.org',
        'folder': '', 'folders': dict.fromkeys(KINDS, ''),          # a kind with its own folder is saved without asking
        'several': dict.fromkeys(KINDS, False),                     # the kinds that are saved together with one click
        'own_names': dict.fromkeys(KINDS, False), 'names': dict.fromkeys(KINDS, ''),        # typed file names, see names.py
        'per_day': dict.fromkeys(KINDS, False),                     # a file for each day; pictures always are
        'open_after': False, 'full_folder': '', 'image': {'width': 1080, 'height': 1920},
    }


def _merge(base, saved):
    """Keep saved values that still make sense; anything new or damaged gets its first value."""
    for key, value in base.items():
        new = saved.get(key) if isinstance(saved, dict) else None
        if isinstance(value, dict):
            _merge(value, new)
        elif isinstance(value, bool) or isinstance(value, str):
            if type(new) is type(value):
                base[key] = new
        elif isinstance(new, (int, float)) and not isinstance(new, bool):
            base[key] = new
    return base


def _one_for_all(old):
    """Until 1.11 all kinds of file shared one name and one choice of files."""
    if not isinstance(old, dict):
        return
    if isinstance(old.get('per_day'), bool):
        old['per_day'] = dict.fromkeys(KINDS, old['per_day'])
    name = old.get('name')
    if 'names' not in old and isinstance(name, str) and name:
        old['names'] = {'pdf': name, 'word': name, 'whatsapp': f'{name} WhatsApp'}
        old['own_names'] = dict.fromkeys(old['names'], old.get('own_name') is True)


class Store:
    """One small file with the options, the text and what was changed in the text of both languages."""

    def __init__(self, path=None, fonts=lambda language: ()):
        self.path = Path(path) if path else Path(os.environ.get('APPDATA', Path.home())) / 'Murli Notice Board' / 'saved.json'
        try:
            saved = json.loads(self.path.read_text('utf-8'))
        except (OSError, ValueError):
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        self.unit = saved.get('unit') if saved.get('unit') in UNITS else 'inches'
        self.language = saved.get('language') if saved.get('language') in NAMES else TELUGU
        self.window = saved.get('window') if isinstance(saved.get('window'), str) else ''
        self.updates = _merge({'look': True, 'install': True}, saved.get('updates'))    # look for new versions, install when closing
        self.options, self.text, self.marks, self.kinds, self.breaks, self.spaces = {}, {}, {}, {}, {}, {}
        for language in (HINDI, TELUGU):
            own = saved.get(language) if isinstance(saved.get(language), dict) else {}
            old = own.get('options')
            _one_for_all(old)
            # made before Sunday points had choices of their own
            for group in ('parts', 'gaps'):
                if isinstance(old, dict) and isinstance(old.get(group), dict) and 'point' in old[group]:
                    old[group].setdefault('sunday', old[group]['point'])
            self.options[language] = check(_merge(defaults(language, fonts(language)), old), language)
            self.text[language] = own.get('text') if isinstance(own.get('text'), str) else ''
            for name, into in (('marks', self.marks), ('kinds', self.kinds), ('breaks', self.breaks), ('spaces', self.spaces)):
                value = own.get(name)
                into[language] = {k: v for k, v in value.items() if isinstance(v, list) and len(v) == 2} \
                    if isinstance(value, dict) else {}
            for spans in self.marks[language].values():         # only bold words were remembered before, without a name
                spans[1] = [span if len(span) == 4 else [*span[:2], 'bold', *span[2:]] for span in spans[1]]

    def save(self):
        data = {'unit': self.unit, 'language': self.language, 'window': self.window, 'updates': self.updates}
        for language in (HINDI, TELUGU):
            data[language] = {'options': self.options[language], 'text': self.text[language],
                              'marks': self.marks[language], 'kinds': self.kinds[language],
                              'breaks': self.breaks[language], 'spaces': self.spaces[language]}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fresh = self.path.with_suffix('.new')
            fresh.write_text(json.dumps(data, ensure_ascii=False), 'utf-8')
            os.replace(fresh, self.path)
        except OSError:
            pass                            # not being able to remember must never stop the work


def check(options, language):
    """Repair values that would break the page."""
    first = defaults(language)
    for name, part in options['parts'].items():
        if part['level'] not in LEVELS:
            part['level'] = first['parts'][name]['level']
        if part['align'] not in ALIGN:
            part['align'] = first['parts'][name]['align']
        if name in SIGNED:
            part['sign'] = ' '.join(part['sign'].split())[:LONGEST_SIGN]
    if options['page'] not in PAGES and options['page'] != CUSTOM:
        options['page'] = 'Legal'
    for name, gap in options['gaps'].items():
        options['gaps'][name] = min(LARGEST_GAP, max(SMALLEST_GAP, gap))
    for name, percent in options['sign_sizes'].items():
        options['sign_sizes'][name] = min(LARGEST_SIGN, max(SMALLEST_SIGN, percent))
    options['lines'] = min(WIDEST_LINES, max(CLOSEST_LINES, options['lines']))
    options['topics'] = min(LARGEST_SPACE, max(0, options['topics']))
    for side, pixels in options['image'].items():
        options['image'][side] = int(min(LARGEST_IMAGE, max(SMALLEST_IMAGE, pixels)))
    set_page(options)
    return options


def set_page(options):
    """Width and height follow the chosen size and direction. With a size of one's own, the direction follows them."""
    if options['page'] in PAGES:
        short, long = PAGES[options['page']]
        options['width'], options['height'] = (long, short) if options['landscape'] else (short, long)
    else:
        for side in ('width', 'height'):
            options[side] = min(max(options[side], 100), 3000)
        options['landscape'] = options['width'] > options['height']


def copy_of(options):
    return copy.deepcopy(options)
