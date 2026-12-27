"""Save pages as a PDF that looks exactly like the preview and keeps its Unicode text.

A PDF normally knows only which shapes to draw, and Telugu and Hindi letters join into shapes that no
longer say which letters they were. So every word also gets its real text (“ActualText”), which is
what a reader uses for copying and searching.
"""
import re
from io import BytesIO

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QSizeF
from PySide6.QtGui import QPageSize, QPainter, QPdfWriter
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, TextStringObject

import page as layout
from murli import TELUGU

DOTS = 1200                     # for each inch

PIECE = re.compile(rb'\nBT\n(.*?)\nET\n', re.S)
# Qt draws such a font twice, a little apart. Many readers then find the text twice.
TWICE = re.compile(rb'\n1 0 (?:0|\.3) -1 0 0 Tm\n/Span << /ActualText <> >> BDC\n.*?EMC', re.S)
SIZE = re.compile(rb'^/F\d+ ([\d.]+) Tf')


def make(pages, language, title):
    """The finished PDF as bytes."""
    store = QByteArray()
    device = QBuffer(store)
    device.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(device)
    writer.setResolution(DOTS)
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    writer.setTitle(title)
    painter, words = None, []
    for one in pages:
        writer.setPageSize(QPageSize(QSizeF(one.width, one.height), QPageSize.Unit.Point, '',
                                     QPageSize.SizeMatchPolicy.ExactMatch))
        if painter is None:
            painter = QPainter(writer)
        else:
            writer.newPage()
        painter.save()
        painter.scale(DOTS / 72, DOTS / 72)
        words.append([])
        layout.draw(painter, one, language, words[-1])
        painter.restore()
    if painter is not None:
        painter.end()
    device.close()
    plain = bytes(store.data())
    return _with_text(plain, words, language)


def _with_text(plain, words, language):
    writer = PdfWriter(clone_from=PdfReader(BytesIO(plain)))
    for page, texts in zip(writer.pages, words):
        content = page['/Contents'].get_object()
        data = content.get_data()
        if len(PIECE.findall(data)) != len(texts):
            return plain                        # looks right all the same, so better than nothing
        following = iter(texts)

        def add(found):
            drawing = found.group(1)
            single = TWICE.sub(b'', drawing)
            if single != drawing:
                size = float(SIZE.match(single).group(1))
                single = b'2 Tr %.4f w\n%s\n0 Tr' % (size * layout.THICKER, single)
            text = (b'\xfe\xff' + next(following).encode('utf-16-be')).hex().encode()
            return b'\n/Span <</ActualText <' + text + b'>>> BDC\nBT\n' + single + b'\nET\nEMC\n'
        content.set_data(PIECE.sub(add, data))
    writer.root_object[NameObject('/Lang')] = TextStringObject('te-IN' if language == TELUGU else 'hi-IN')
    writer.add_metadata({'/Creator': 'Murli Notice Board Maker', '/Producer': 'Murli Notice Board Maker'})
    result = BytesIO()
    writer.write(result)
    return result.getvalue()
