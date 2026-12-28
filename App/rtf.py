"""The text of an RTF file, as Word, WordPad and LibreOffice write it.

An RTF file is plain letters: {groups}, \\words with a number behind them, and the text in between. What stands in
a group ends with it. Telugu and Hindi letters are written as \\u3108, followed by a sign for old programs.
"""
import re
from dataclasses import dataclass, replace

TOKEN = re.compile(rb"\\([A-Za-z]+)(-?\d{1,10})? ?|\\'([0-9A-Fa-f]{2})|\\([^A-Za-z])|([{}])|[\r\n]+|([^\\{}\r\n]+)|\\", re.S)
LETTERS = {'tab': '\t', 'line': '\n', 'lbr': '\n', 'emdash': '—', 'endash': '–', 'bullet': '•', 'lquote': '‘', 'rquote': '’',
           'ldblquote': '“', 'rdblquote': '”', 'emspace': ' ', 'enspace': ' ', 'qmspace': ' ', 'zwj': '\u200d', 'zwnj': '\u200c',
           '~': '\u00a0', '_': '-', '{': '{', '}': '}', '\\': '\\'}
NOT_TEXT = {'colortbl', 'stylesheet', 'info', 'pict', 'nonshppict', 'fldinst', 'footnote', 'annotation', 'xe', 'tc', 'filetbl',
            'nonesttables', 'template', 'private', 'objdata', 'footer', 'footerl', 'footerr', 'footerf'}
HEADERS = {'header', 'headerl', 'headerr', 'headerf'}
CHARSETS = {77: 'mac_roman', 128: 'cp932', 129: 'cp949', 134: 'gbk', 136: 'cp950', 161: 'cp1253', 162: 'cp1254', 163: 'cp1258',
            177: 'cp1255', 178: 'cp1256', 186: 'cp1257', 204: 'cp1251', 222: 'cp874', 238: 'cp1250', 255: 'cp850'}
SYMBOLS = 2                                     # the charset of fonts with signs in place of letters


@dataclass
class State:
    """What holds until the group ends."""
    into: str = 'text'                          # or 'header', 'number', 'fonts', '' for what is no text
    bold: bool = False
    hidden: bool = False
    font: int = -1
    after: int = 1                              # how many signs for old programs follow a \\u
    indent: int = 0
    table: bool = False


def is_rtf(data):
    return data.lstrip()[:5] == b'{\\rtf'


def sections(data):
    """[(the lines of the page header, [(text, how much of it is bold, indent in points)])]"""
    return _Reader().read(data)


class _Reader:
    def __init__(self):
        self.state, self.outer, self.fonts, self.usual = State(), [], {}, 'cp1252'
        self.done, self.heads, self.lines = [], [], []
        self.bytes, self.leave_out = bytearray(), 0
        self._new_line()
        self.cells = []

    def _new_line(self):
        self.text, self.number, self.head = [], [], []      # [(text, bold)], and only the text of the others

    def read(self, data):
        place, star = 0, False                  # after \* comes a word that may be left out when it is not known
        while place < len(data):
            found = TOKEN.match(data, place)
            place = found.end()
            word, number, code, sign, brace, plain = found.groups()
            if code or plain:
                own = bytes([int(code, 16)]) if code else plain
                skipped = min(self.leave_out, len(own))
                self.leave_out -= skipped
                self.bytes += own[skipped:]
                continue
            self._write_bytes()
            if brace:
                self.leave_out = 0
                if brace == b'{':
                    self.outer.append(self.state)
                    self.state = replace(self.state)
                elif self.outer:
                    self._close(self.outer.pop())
            elif word:
                name, value = word.decode(), int(number) if number else None
                if name == 'bin':               # a picture, not written as letters
                    place += max(0, value or 0)
                elif self.leave_out and name in LETTERS:
                    self.leave_out -= 1
                else:
                    self.leave_out = 0
                    self._word(name, value, star)
            elif sign:
                if self.leave_out:
                    self.leave_out -= 1
                elif sign in b'\r\n':
                    self._end_line()
                else:
                    self._write(LETTERS.get(sign.decode('latin-1'), ''))
            if any((word, sign, brace)):
                star = sign == b'*'
        self._write_bytes()
        if any(text.strip() for text, _ in self.text):
            self._end_line()
        self._end_section()
        return self.done

    def _close(self, before):
        if self.state.into == 'header' != before.into:
            self._end_header_line()
        self.state = before

    # ---- text

    def _write_bytes(self):
        if self.bytes:
            charset, page = self.fonts.get(self.state.font, (0, ''))
            data, self.bytes = bytes(self.bytes), bytearray()
            self._write(_decoded(data, page or CHARSETS.get(charset, self.usual)))

    def _write(self, text):
        state = self.state
        if not text or state.hidden:
            return
        if state.into == 'text':
            self.text.append((text, state.bold))
        elif state.into == 'number':            # signs from a font of signs are not the letters they seem to be
            self.number.append('•' if self.fonts.get(state.font, (0, ''))[0] == SYMBOLS and text.strip() else text)
        elif state.into == 'header':
            self.head.append(text)

    # ---- lines

    def _take_line(self):
        """(text, bold, indent) of the paragraph that ends here. Its number stands in front, as in a Word file."""
        number, text = _whole(self.number).strip(), _whole(text for text, _ in self.text)
        if number:
            text = (number if re.search(r'\w', number) else '❖') + ' ' + text
        heavy, all_ = (sum(len(re.sub(r'\s', '', text)) for text, bold in self.text if bold or both) for both in (False, True))
        self._new_line()
        return text, heavy / max(1, all_), self.state.indent / 20

    def _end_line(self):
        if self.state.into == 'header':
            self._end_header_line()
        elif self.state.into == 'text' and self.state.table:
            self.text.append(('\n', False))     # still the same cell of the table
        elif self.state.into == 'text':
            self.lines.append(self._take_line())

    def _end_header_line(self):
        self.heads.append(_whole(self.head))
        self.head = []

    def _end_section(self):
        self.done.append((self.heads, self.lines))
        self.heads, self.lines = [], []

    # ---- words

    def _word(self, name, value, may_be_left_out):
        state, on = self.state, value != 0
        if name == 'u' and value is not None:
            self.leave_out = state.after
            value += 0x10000 if value < 0 else 0
            if 0xF020 <= value <= 0xF0FF:       # a font of signs, or an old font that Windows takes for one
                self._write(_decoded(bytes([value - 0xF000]), 'cp1252'))
            elif 0 < value < 0x110000:
                self._write(chr(value))
        elif name == 'uc':
            state.after = max(0, value or 0)
        elif name in ('listtext', 'pntext'):
            state.into = state.into and 'number'
        elif name == 'fonttbl':
            state.into = 'fonts'
        elif name in HEADERS:
            state.into = 'header'
        elif name == 'ud':                      # the same text once more, in Unicode
            state.into = 'text'
        elif name in NOT_TEXT or name == 'upr' or may_be_left_out:
            state.into = ''
        elif name == 'f':
            state.font = value
            if state.into == 'fonts':
                self.fonts.setdefault(value, (0, ''))
        elif state.into == 'fonts':
            charset, page = self.fonts.get(state.font, (0, ''))
            if name == 'fcharset':
                self.fonts[state.font] = value or 0, page
            elif name == 'cpg':
                self.fonts[state.font] = charset, f'cp{value}'
        elif name in ('ansicpg', 'mac', 'pc', 'pca'):
            self.usual = f'cp{value}' if name == 'ansicpg' else {'mac': 'mac_roman', 'pc': 'cp437', 'pca': 'cp850'}[name]
        elif name == 'plain':
            state.bold = state.hidden = False
        elif name == 'b':
            state.bold = on
        elif name in ('v', 'deleted'):
            state.hidden = on
        elif name == 'pard':
            state.indent, state.table = 0, False
        elif name == 'li':
            state.indent = value or 0
        elif name == 'intbl':
            state.table = on
        elif name == 'par':
            self._end_line()
        elif name == 'sect':
            if self.text:
                self.lines.append(self._take_line())
            self._end_section()
        elif name == 'cell' and state.into == 'text':
            self.cells.append(self._take_line()[0].strip())
        elif name == 'row' and state.into == 'text':
            self.lines.append(('\t'.join(self.cells), 0, 0))
            self.cells = []
            self._new_line()
        elif name in ('nestcell', 'nestrow'):
            self._write('\t' if name == 'nestcell' else '\n')
        elif name in LETTERS and len(name) > 1:
            self._write(LETTERS[name])


def _decoded(data, page):
    try:
        return data.decode(page, 'replace')
    except LookupError:
        return data.decode('cp1252', 'replace')


def _whole(pieces):
    """Letters beyond the first 65536 are written as two halves."""
    return ''.join(pieces).encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'replace')
