"""The preview: one finished page, which can also be clicked. Clicking a part asks for its options,
and dragging over words (or a double click) selects them, to make them bold or normal. A click also
puts a cursor there: Enter moves the text after it to the next line, and Backspace brings it back."""
import re

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QTextLine
from PySide6.QtWidgets import QAbstractScrollArea, QApplication

import page as layout
from page import BREAK, UNIT

GAP = 12
WHOLE, WIDTH = 'whole', 'width'
SMALLEST, LARGEST, STEP = 20, 300, 10           # percent of the real size


class PageView(QAbstractScrollArea):
    part_clicked = Signal(str, QRect, int, int)     # its name, where it is, its block and the cursor in it (or -1)
    line_wanted = Signal(int, int, bool)        # block, place, True to begin a new line there, False to join it again
    words_selected = Signal(int, int, int, dict, QRect)     # block, start, end, how the first of them looks now, where
    dismissed = Signal()                        # clicked somewhere else
    zoomed = Signal()                           # the page is shown bigger or smaller

    def __init__(self):
        super().__init__()
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.setAccessibleName('Preview of the page')
        self.viewport().setMouseTracking(True)
        self.page, self.language, self.zoom = None, '', WHOLE
        self.message, self.guides, self.part = '', False, ''
        self.picture = None
        self.sharpen = QTimer(self, singleShot=True, interval=120)      # until then, the old picture is stretched
        self.sharpen.timeout.connect(self._draw_again)
        self.over = None                        # the item under the mouse
        self.pressed = None                     # (item, place in the text, position)
        self.selection = None                   # (item, start, end)
        self.caret = None                       # (item, place), always at the beginning of a word or the end

    # ---------------------------------------------------------------- what to show

    def show_page(self, page, language):
        changed_size = not self.page or not page or (self.page.width, self.page.height) != (page.width, page.height)
        self.page, self.language, self.picture = page, language, None
        self.over = self.pressed = self.selection = self.caret = None
        self._arrange()
        if changed_size:
            self.verticalScrollBar().setValue(0)

    def show_message(self, text):
        self.message = text
        self.show_page(None, '')

    def set_zoom(self, zoom, at=None):
        """WHOLE, WIDTH or a percentage. The place `at`, or the middle of the view, stays where it is."""
        if self.page is None:
            self.zoom = zoom
            self.zoomed.emit()
            return
        self.dismissed.emit()
        at = at or QPointF(self.viewport().rect().center())
        sheet, scale = self._sheet(), self._scale()
        x, y = (at.x() - sheet.left()) / scale, (at.y() - sheet.top()) / scale
        self.zoom = zoom
        self.sharpen.start()
        self._arrange()
        sheet, scale = self._sheet(), self._scale()
        for bar, off in ((self.horizontalScrollBar(), sheet.left() + x * scale - at.x()),
                         (self.verticalScrollBar(), sheet.top() + y * scale - at.y())):
            bar.setValue(bar.value() + round(off))

    def zoom_step(self, up, at=None):
        """To the next or the last full 10%."""
        now = self.percent()
        wanted = (now // STEP + 1) * STEP if up else (-(-now // STEP) - 1) * STEP
        self.set_zoom(max(SMALLEST, min(LARGEST, wanted)), at)

    def percent(self):
        return round(self._scale() * 72 / 96 * 100) if self.page else self.zoom if isinstance(self.zoom, int) else 100

    def _draw_again(self):
        self.picture = None
        self.viewport().update()

    def set_guides(self, on):
        self.guides = on
        self.viewport().update()

    def set_part(self, part):
        self.part = part
        self.viewport().update()

    def clear_selection(self):
        self.selection = None
        self.viewport().update()

    # ---------------------------------------------------------------- sizes

    def _scale(self):
        """Screen pixels for each point."""
        room = self.viewport().size()
        width = (room.width() - 2 * GAP) / self.page.width
        if self.zoom == WIDTH:
            return max(.1, width)
        if self.zoom == WHOLE:
            return max(.1, min(width, (room.height() - 2 * GAP) / self.page.height))
        return self.zoom / 100 * 96 / 72

    def _sheet(self):
        scale, room = self._scale(), self.viewport().size()
        width, height = round(self.page.width * scale), round(self.page.height * scale)
        left = max(GAP, (room.width() - width) // 2) - self.horizontalScrollBar().value()
        top = max(GAP, (room.height() - height) // 2) - self.verticalScrollBar().value()
        return QRect(left, top, width, height)

    def _arrange(self):
        across, down = self.horizontalScrollBar(), self.verticalScrollBar()
        if self.page is None:
            across.setRange(0, 0)
            down.setRange(0, 0)
        else:
            scale, room = self._scale(), self.viewport().size()
            across.setRange(0, max(0, round(self.page.width * scale) + 2 * GAP - room.width()))
            down.setRange(0, max(0, round(self.page.height * scale) + 2 * GAP - room.height()))
            down.setPageStep(room.height())
            down.setSingleStep(40)
        self.viewport().update()
        self.zoomed.emit()

    def resizeEvent(self, event):
        if self.zoom in (WHOLE, WIDTH):
            self.picture = None
        self._arrange()

    def scrollContentsBy(self, dx, dy):
        self.dismissed.emit()
        self.viewport().update()

    # ---------------------------------------------------------------- drawing

    def paintEvent(self, event):
        painter = QPainter(self.viewport())
        palette = self.palette()
        dark = palette.window().color().lightness() < 128
        painter.fillRect(self.viewport().rect(), QColor('#2d2d2d' if dark else '#d9dce1'))
        if self.page is None:
            painter.setPen(palette.placeholderText().color())
            painter.drawText(self.viewport().rect().adjusted(24, 24, -24, -24),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)
            return
        sheet, scale = self._sheet(), self._scale()
        sharp = self.devicePixelRatioF()
        if self.picture is None or self.picture.devicePixelRatio() != sharp:
            self.picture = QPixmap(max(1, round(sheet.width() * sharp)), max(1, round(sheet.height() * sharp)))
            self.picture.setDevicePixelRatio(sharp)
            self.picture.fill(QColor('white'))
            inside = QPainter(self.picture)
            inside.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
            inside.scale(sheet.width() / self.page.width, sheet.height() / self.page.height)
            layout.draw(inside, self.page, self.language)
            inside.end()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(sheet, self.picture)

        painter.translate(sheet.topLeft())
        painter.scale(scale, scale)
        thin = 1 / scale
        if self.guides:
            m = self.page.margins
            painter.setPen(QPen(QColor('#1f5fae'), 1.5 * thin, Qt.PenStyle.DashLine))
            painter.drawRect(QRectF(m['left'], m['top'], self.page.width - m['left'] - m['right'],
                                    self.page.height - m['top'] - m['bottom']))
        for item in self.page.items:
            chosen = item.part == self.part
            if chosen or item is self.over:
                painter.setPen(QPen(QColor('#1f5fae' if chosen else '#8fb8ea'), (2 if chosen else 1.2) * thin))
                painter.drawRect(item.rect.adjusted(-2, 0, 2, 0))
        if self.selection:
            for box in self._boxes(*self.selection):
                painter.fillRect(box, QColor(42, 112, 198, 80))
        if self.caret and self.hasFocus():
            item, place = self.caret
            line = item.layout.lineForTextPosition(place)
            x = item.x + line.cursorToX(place)[0] / UNIT
            top = item.top + line.lineNumber() * item.step
            painter.fillRect(QRectF(x - 1.5 * thin, top + item.step * .06, 2.5 * thin, item.step * .88), QColor('#d0342c'))

    def _boxes(self, item, start, end):
        for number in range(item.lines):
            line = item.layout.lineAt(number)
            first, last = line.textStart(), line.textStart() + line.textLength()
            a, b = max(start, first), min(end, last)
            if a < b:
                x1, x2 = line.cursorToX(a)[0] / UNIT, line.cursorToX(b)[0] / UNIT
                yield QRectF(item.x + min(x1, x2), item.top + number * item.step, abs(x2 - x1), item.step)

    # ---------------------------------------------------------------- mouse

    def _at(self, position):
        """The item under the mouse, and the place in its text."""
        if self.page is None:
            return None, 0
        sheet, scale = self._sheet(), self._scale()
        point = QPointF((position.x() - sheet.left()) / scale, (position.y() - sheet.top()) / scale)
        for item in self.page.items:
            if item.rect.adjusted(-3, 0, 3, 0).contains(point):
                return item, self._place(item, point)
        return None, 0

    @staticmethod
    def _place(item, point):
        number = min(item.lines - 1, max(0, int((point.y() - item.top) / item.step)))
        return item.layout.lineAt(number).xToCursor((point.x() - item.x) * UNIT,
                                                    QTextLine.CursorPosition.CursorOnCharacter)

    @staticmethod
    def _word_starts(item):
        return [m.start() for m in re.finditer(r'\S+', item.text)] + [len(item.text)]

    def _near(self, item, position):
        """The gap between two words that is nearest to the mouse, so that no word is ever cut."""
        sheet, scale = self._sheet(), self._scale()
        x, y = (position.x() - sheet.left()) / scale, (position.y() - sheet.top()) / scale
        number = min(item.lines - 1, max(0, int((y - item.top) / item.step)))
        place = item.layout.lineAt(number).xToCursor((x - item.x) * UNIT)
        for word in re.finditer(r'\S+', item.text):
            if word.start() <= place <= word.end() and place - word.start() <= word.end() - place:
                return word.start()
        return next(start for start in self._word_starts(item) if start >= place)

    def set_caret(self, block, place):
        item = next((i for i in self.page.items if i.block == block), None) if self.page else None
        self.caret = (item, place) if item and self._can_mark(item) else None
        self.viewport().update()

    def select(self, block, start, end):
        """Show these words as selected again, after the page was made anew."""
        item = next((i for i in self.page.items if i.block == block), None) if self.page else None
        self.selection = (item, start, end) if item and self._can_mark(item) else None
        self.viewport().update()

    def _can_mark(self, item):
        """Words can be marked in the pasted text, not in what the app adds itself."""
        return item.block is not None and item.text.replace(BREAK, ' ') == self.page.day.blocks[item.block].text

    def _words(self, item, a, b):
        """Grow to whole words, so that no syllable is ever cut."""
        a, b = min(a, b), max(a, b)
        words = [m.span() for m in re.finditer(r'\S+', item.text)]
        found = [w for w in words if w[1] > a and w[0] <= b]
        if not found and words:                 # on the space after a word
            found = [min(words, key=lambda w: abs(w[1] - a))]
        return (item, found[0][0], found[-1][1]) if found else None

    def _screen(self, box):
        sheet, scale = self._sheet(), self._scale()
        return QRectF(sheet.left() + box.x() * scale, sheet.top() + box.y() * scale,
                      box.width() * scale, box.height() * scale).toAlignedRect()

    def mousePressEvent(self, event):
        self.dismissed.emit()
        self.selection = self.caret = None
        if event.button() == Qt.MouseButton.LeftButton:
            item, place = self._at(event.position())
            self.pressed = (item, place, event.position()) if item else None
        self.viewport().update()

    def mouseMoveEvent(self, event):
        if self.pressed and event.buttons() & Qt.MouseButton.LeftButton:
            item, start, begin = self.pressed
            if self._can_mark(item) and (self.selection or (event.position() - begin).manhattanLength()
                                         >= QApplication.startDragDistance()):
                sheet, scale = self._sheet(), self._scale()
                point = QPointF((event.position().x() - sheet.left()) / scale,
                                (event.position().y() - sheet.top()) / scale)
                self.selection = self._words(item, start, self._place(item, point))
                self.viewport().update()
            return
        item, _ = self._at(event.position())
        if item is not self.over:
            self.over = item
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor if not item else Qt.CursorShape.IBeamCursor
                                      if self._can_mark(item) else Qt.CursorShape.PointingHandCursor)
            self.viewport().update()

    def mouseReleaseEvent(self, event):
        pressed, self.pressed = self.pressed, None
        if self.selection:
            self._tell_selection()
        elif pressed and event.button() == Qt.MouseButton.LeftButton:
            item = pressed[0]
            self.caret = (item, self._near(item, event.position())) if self._can_mark(item) else None
            self.viewport().update()
            self.part_clicked.emit(item.part, self._screen(item.rect), *((item.block, self.caret[1]) if self.caret else (-1, -1)))

    def mouseDoubleClickEvent(self, event):
        item, place = self._at(event.position())
        if item and self._can_mark(item):
            self.dismissed.emit()
            self.selection, self.pressed, self.caret = self._words(item, place, place), None, None
            self._tell_selection()

    def _tell_selection(self):
        if not self.selection:
            return
        item, start, end = self.selection
        now = {**{name: getattr(item.look, name) for name in layout.STYLES}, 'letters': 100}
        for a, b, what, value in item.spans:
            if a <= start < b:
                now[what] = value
        boxes = list(self._boxes(item, start, end))
        self.viewport().update()
        if boxes:
            self.words_selected.emit(item.block, start, end, now, self._screen(boxes[0]))

    def keyPressEvent(self, event):
        key = event.key()
        if not self.caret:
            super().keyPressEvent(event)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Backspace):
            self.line_wanted.emit(self.caret[0].block, self.caret[1], key != Qt.Key.Key_Backspace)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            item, place = self.caret
            starts = self._word_starts(item)
            number = starts.index(place) + (1 if key == Qt.Key.Key_Right else -1)
            self.caret = item, starts[max(0, min(len(starts) - 1, number))]
            self.dismissed.emit()               # the small bar still speaks of the place before
            self.viewport().update()
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event):
        self.viewport().update()

    def focusOutEvent(self, event):
        self.viewport().update()

    def leaveEvent(self, event):
        self.over = None
        self.viewport().update()

    def wheelEvent(self, event):
        if not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            super().wheelEvent(event)
        elif self.page and event.angleDelta().y():
            self.zoom_step(event.angleDelta().y() > 0, event.position())
            event.accept()
