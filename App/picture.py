"""Save one page as a JPEG picture of any size, for phones and screens."""
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage, QPainter

import page as layout

QUALITY = 100                   # the best; about 1 MB for 1080 × 1920


def make(page, language, width, height):
    """The page is stretched to fill the picture. It is drawn at that size, so the letters stay sharp."""
    image = QImage(width, height, QImage.Format.Format_RGB32)
    if image.isNull():
        raise MemoryError('the picture is too big')
    image.fill(QColor('white'))
    painter = QPainter(image)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    painter.scale(width / page.width, height / page.height)
    layout.draw(painter, page, language)
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, 'JPG', QUALITY):
        raise OSError('the picture could not be written')
    return bytes(buffer.data())
