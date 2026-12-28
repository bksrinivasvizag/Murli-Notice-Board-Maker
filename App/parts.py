"""“Parts found”: every paragraph of the text, and what it was taken for. Both can be corrected here.

Each paragraph stands in a box of its own, which shows its lines of the text. What is typed in a box is written into the
text at once; the page then reads the text again and calls show(). Nothing else is kept here, so the two always agree.
"""
import math
from dataclasses import dataclass

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QTextCursor
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHeaderView, QLabel, QMenu, QTableWidget, QTableWidgetItem, QTextEdit,
                               QVBoxLayout, QWidget)

import murli

KIND, SIGN, TEXT = range(3)                     # the columns
WIDTHS = {KIND: 170, SIGN: 26}


class Choice(QComboBox):
    """A list to choose from: {value: what it is called}. It also ignores the mouse wheel."""

    def __init__(self, items, name=''):
        super().__init__()
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.fill(items)

    def fill(self, items):
        with QSignalBlocker(self):
            self.clear()
            for value, text in items.items():
                self.addItem(text, value)

    def show_value(self, value):
        with QSignalBlocker(self):
            self.setCurrentIndex(self.findData(value))

    def wheelEvent(self, event):
        event.ignore()


class Box(QTextEdit):
    """The text of one paragraph, as high as it needs to be."""
    parted = Signal(int)                        # Enter, at this place
    joined = Signal(int)                        # Backspace at the beginning: -1. Delete at the end: 1
    undone = Signal(bool)                       # Ctrl+Z, or Ctrl+Y
    entered = Signal()
    menu = Signal(object)

    def __init__(self, text):
        super().__init__(objectName='part', acceptRichText=False, undoRedoEnabled=False, tabChangesFocus=True)
        self.setAccessibleName('Text of this part')
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setPlainText(text)
        self.pressed = False

    def height_at(self, width):
        self.document().setTextWidth(width - 2)
        return math.ceil(self.document().size().height()) + 2

    def mousePressEvent(self, event):
        self.pressed = True
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.pressed = False
        super().mouseReleaseEvent(event)

    def being_selected(self):
        """True while the mouse goes over its words. When words were dragged away, nobody tells that the button was let go."""
        return self.pressed and QApplication.mouseButtons() != Qt.MouseButton.NoButton

    def wheelEvent(self, event):
        event.ignore()                          # the whole list moves

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.entered.emit()

    def keyPressEvent(self, event):
        cursor = self.textCursor()
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if cursor.hasSelection():
                cursor.removeSelectedText()
            self.parted.emit(cursor.position())
        elif event.matches(QKeySequence.StandardKey.Undo) or event.matches(QKeySequence.StandardKey.Redo):
            self.undone.emit(event.matches(QKeySequence.StandardKey.Undo))
        elif event.key() == Qt.Key.Key_Backspace and not cursor.hasSelection() and cursor.atStart():
            self.joined.emit(-1)
        elif event.key() == Qt.Key.Key_Delete and not cursor.hasSelection() and cursor.atEnd():
            self.joined.emit(1)
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        self.menu.emit(event.globalPos())


@dataclass
class Row:
    day: int                                    # its place in the week
    key: str                                    # '2026-12-28|3', or '' for a new part without text
    first: int                                  # the lines of the text it shows
    last: int
    source: str                                 # what these lines say
    words: str                                  # the same as the page has it, without its label
    kind: Choice
    sign: QLabel
    box: Box


class PartsList(QWidget):
    changed = Signal()                          # the text is to be read again now
    corrected = Signal(str, str, str)           # '2026-12-28|3', its text, what it is
    entered = Signal(int)                       # somebody works on this day

    def __init__(self, editor):
        super().__init__()
        self.editor, self.rows, self.heads = editor, [], {}
        self.empty = None                       # the line of a new part that has no text yet
        self.goto = None                        # (line, column) for the cursor when the list is made again
        self.wanted = None                      # (line, kind) of words that were made a part of their own
        about = QLabel('On the left, choose what a paragraph is. To correct its text, click in it: <b>Enter</b> cuts it in two, and '
                       '<b>Backspace</b> at its beginning joins it to the part above. You can also select words and right-click them.',
                       objectName='quiet', wordWrap=True)
        about.setContentsMargins(6, 4, 6, 4)
        self.table = QTableWidget(0, 3)
        self.table.setAccessibleName('Parts found')
        self.table.horizontalHeader().hide()
        self.table.verticalHeader().hide()
        for header in (self.table.verticalHeader(), self.table.horizontalHeader()):
            header.setMinimumSectionSize(10)
        self.table.setShowGrid(False)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setTabKeyNavigation(False)
        self.table.setVerticalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.table.verticalScrollBar().setSingleStep(18)
        for column, width in WIDTHS.items():
            self.table.setColumnWidth(column, width)
        self.table.horizontalHeader().setSectionResizeMode(TEXT, QHeaderView.ResizeMode.Stretch)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(about)
        outer.addWidget(self.table, 1)
        self.again = QTimer(self, singleShot=True, interval=100)
        self.again.timeout.connect(self.changed)

    # ---- showing the text

    def show_week(self, week, signs):
        """`signs` are what stands before each paragraph on the page: [[sign, …] of each day]."""
        text = self.editor.toPlainText()
        places = murli.line_places(text)
        found = [(number, f'{day.key}|{n}', block, signs[number][n]) for number, day in enumerate(week.days)
                 for n, block in enumerate(day.blocks)]
        if self.wanted:
            line, kind = self.wanted
            self.wanted = None
            for _, key, block, _ in found:
                if block.first == line and block.kind != kind:
                    self.corrected.emit(key, block.text, kind)      # this calls show_week again
                    return
        if self.empty is not None and (self.empty >= len(places) or text[slice(*places[self.empty])].strip()):
            self.empty = None                   # it has its text now
        if self.empty is not None:
            number = max((n for n, day in enumerate(week.days) if day.line < self.empty), key=lambda n: week.days[n].line, default=None)
            if number is not None:
                at = next((n for n, (day, _, block, _) in enumerate(found) if day > number or day == number and block.first > self.empty), len(found))
                found.insert(at, (number, '', murli.Block('body', '', first=self.empty, last=self.empty), ''))
        found = [(number, key, block, sign, text[places[block.first][0]:places[block.last][1]]) for number, key, block, sign in found]
        same = [(row.day, row.box.toPlainText()) for row in self.rows] == [(number, source) for number, _, _, _, source in found]
        if not same or self.goto:
            if any(row.box.being_selected() for row in self.rows):
                self.again.start()
                return
            self._make([week.days[number].short for number in range(len(week.days))], found)
        for row, (_, key, block, sign, source) in zip(self.rows, found):
            row.key, row.first, row.last, row.source, row.words = key, block.first, block.last, source, block.text
            row.kind.show_value(block.kind)
            row.kind.setEnabled(bool(key))
            row.sign.setText(sign if sign != block.label else '')       # as it is typed, it stands in the box already

    def _make(self, days, found):
        focus = self.goto or self._cursor()
        self.goto = None
        bar, bold = self.table.verticalScrollBar(), self.table.font()
        before = bar.value()
        bold.setBold(True)
        self.table.setUpdatesEnabled(False)
        self.rows, self.heads = [], {}
        if focus:
            self.setFocus()                     # or it would go from box to box while they are taken away
        self.table.setRowCount(0)
        self.table.setRowCount(len(found) + len({number for number, *_ in found}))
        width = self.table.viewport().width() - sum(WIDTHS.values())
        place, shown = 0, None
        for number, key, block, sign, source in found:
            if number != shown:
                shown = number
                self.table.setSpan(place, 0, 1, 3)
                item = QTableWidgetItem(days[number])
                item.setFont(bold)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.table.setItem(place, 0, item)
                self.table.setRowHeight(place, 30)
                self.heads[number] = place
                place += 1
            row = Row(number, key, block.first, block.last, source, block.text, Choice(murli.KINDS, 'What this paragraph is'),
                      QLabel(alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop), Box(source))
            row.sign.setContentsMargins(0, 5, 0, 0)
            self._connect(row, place)
            holder = QWidget()                  # the choice stays at the top of a high row
            inside = QVBoxLayout(holder)
            inside.setContentsMargins(0, 0, 0, 0)
            inside.addWidget(row.kind)
            inside.addStretch(1)
            self.table.setCellWidget(place, KIND, holder)
            self.table.setCellWidget(place, SIGN, row.sign)
            self.table.setCellWidget(place, TEXT, row.box)
            self._fit(row, place, row.box.height_at(width))
            self.rows.append(row)
            place += 1
        self.table.setUpdatesEnabled(True)
        self.table.doItemsLayout()              # now, because the places are needed for what follows
        bar.setValue(before)
        if focus:
            self._put_cursor(*focus)

    def _connect(self, row, place):
        row.kind.currentIndexChanged.connect(lambda _: self._chosen(row))
        row.box.textChanged.connect(lambda: self._typed(row))
        row.box.parted.connect(lambda at: self.cut(row, at))
        row.box.joined.connect(lambda side: self.join(row, side))
        row.box.undone.connect(self._undo)
        row.box.entered.connect(lambda: self.entered.emit(row.day))
        row.box.menu.connect(lambda where: self._menu(row).exec(where))
        row.box.cursorPositionChanged.connect(lambda: self._keep_in_view(row.box))
        row.box.document().documentLayout().documentSizeChanged.connect(
            lambda size: self._fit(row, place, math.ceil(size.height()) + 2))

    def _fit(self, row, place, height):
        self.table.setRowHeight(place, max(height, row.kind.sizeHint().height()) + 4)

    def _keep_in_view(self, box):
        if box is self.window().focusWidget():
            view, bar = self.table.viewport(), self.table.verticalScrollBar()
            line = box.cursorRect()
            top = box.viewport().mapTo(view, line.topLeft()).y()
            bottom = top + line.height()
            if top < 0:
                bar.setValue(bar.value() + top - 8)
            elif bottom > view.height():
                bar.setValue(bar.value() + bottom - view.height() + 8)

    def show_day(self, number):
        if number in self.heads:
            self.table.doItemsLayout()
            self.table.scrollTo(self.table.model().index(self.heads[number], 0), QTableWidget.ScrollHint.PositionAtTop)

    # ---- the cursor, as (line of the text, column)

    def _cursor(self):
        inside = self.window().focusWidget()
        row = next((row for row in self.rows if row.box is inside), None)
        if row:
            before = row.box.toPlainText()[:row.box.textCursor().position()]
            return row.first + before.count('\n'), len(before) - before.rfind('\n') - 1

    def _put_cursor(self, line, column):
        row = next((row for row in self.rows if row.first <= line <= row.last), None)
        if row:
            lines = row.box.toPlainText().split('\n')
            before = lines[:line - row.first]
            cursor = row.box.textCursor()
            cursor.setPosition(sum(len(one) + 1 for one in before) + min(column, len(lines[len(before)])))
            row.box.setTextCursor(cursor)
            row.box.setFocus()
            self._keep_in_view(row.box)

    # ---- changing the text

    def _chosen(self, row):
        if row.key:
            self.corrected.emit(row.key, row.words, row.kind.currentData())

    def _write(self, row, new, last=None):
        """Put `new` in place of the lines of this row, or of the lines up to `last`. Only what differs is written, so that
        Ctrl+Z works as everywhere."""
        text = self.editor.toPlainText()
        places, last = murli.line_places(text), last or row
        if last.last >= len(places) or any(text[places[one.first][0]:places[one.last][1]] != one.source for one in (row, last)):
            self.changed.emit()                 # the text was changed elsewhere in the meantime
            return False
        begin, end = places[row.first][0], places[last.last][1]
        old, same, tail = text[begin:end], 0, 0
        while same < min(len(old), len(new)) and old[same] == new[same]:
            same += 1
        while tail < min(len(old), len(new)) - same and old[-1 - tail] == new[-1 - tail]:
            tail += 1
        cursor = QTextCursor(self.editor.document())
        cursor.setPosition(_units(text[:begin + same]))
        cursor.setPosition(_units(text[:end - tail]), QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(new[same:len(new) - tail])
        more = new.count('\n') - (last.last - row.first)
        for other in self.rows:
            if other.first > last.last:
                other.first, other.last = other.first + more, other.last + more
        if self.empty is not None and self.empty > last.last:
            self.empty += more
        row.last, row.source = last.last + more, new
        return True

    def _typed(self, row):
        new = row.box.toPlainText()
        if new != row.source and self._write(row, new) and not new.strip():
            self.empty = row.first              # its box stays, because something else may be typed in it now

    def _heading(self, row):
        """The first paragraph of a day is its main heading, and that ends with a closing quote."""
        return row.key.endswith('|0')

    def cut(self, row, at):
        """Make two parts of one. At the beginning or the end, a new part without text."""
        text = row.box.toPlainText()
        before, after = text[:at].rstrip(), text[at:].lstrip()
        if not before and not after:
            return
        if before and self._heading(row):
            before, after = murli.cut_heading(before, after)
        if self._write(row, f'{before}\n{after}'):
            line = row.first + before.count('\n')
            self.empty = line if not before else line + 1 if not after else None
            self.goto = line + 1 if before else line, 0         # in the new part
            self.changed.emit()

    def join(self, row, side):
        """Make one part of this one and the one above it, or below it."""
        at = self.rows.index(row)
        first, last = (at - 1, at) if side < 0 else (at, at + 1)
        if first < 0 or last >= len(self.rows) or self.rows[first].day != self.rows[last].day:
            return
        first, last = self.rows[first], self.rows[last]
        before, after = first.box.toPlainText().rstrip(), last.box.toPlainText().lstrip()
        if self._write(first, f'{before} {after}'.strip(), last):
            self.empty = None
            self.goto = first.first + before.count('\n'), len(before) - before.rfind('\n') - 1
            self.changed.emit()

    def make_own(self, row, begin, end, kind):
        """The words from `begin` to `end` become a part of their own, and this is what it is."""
        text = row.box.toPlainText()
        before, words, after = text[:begin].rstrip(), text[begin:end].strip(), text[end:].lstrip()
        if not words:
            return
        if before and self._heading(row):
            before, after = murli.cut_heading(before, after)
        if self._write(row, '\n'.join(piece for piece in (before, words, after) if piece)):
            line = row.first + (before.count('\n') + 1 if before else 0)
            self.empty, self.goto, self.wanted = None, (line, 0), (line, kind)
            self.changed.emit()

    def _undo(self, back):
        document = self.editor.document()
        if document.isUndoAvailable() if back else document.isRedoAvailable():
            self.editor.undo() if back else self.editor.redo()
            cursor = self.editor.textCursor()
            self.empty, self.goto = None, (cursor.blockNumber(), cursor.positionInBlock())
            self.changed.emit()

    def _menu(self, row):
        """What a right-click offers."""
        box, menu = row.box, QMenu(self)
        cursor = box.textCursor()
        own = menu.addMenu('Make the selected words a part of their own')
        own.setEnabled(cursor.hasSelection())
        for kind, name in murli.KINDS.items():
            own.addAction(name).triggered.connect(
                lambda _=False, kind=kind: self.make_own(row, cursor.selectionStart(), cursor.selectionEnd(), kind))
        at = self.rows.index(row)
        above = menu.addAction('Join with the part above')
        above.setEnabled(at > 0 and self.rows[at - 1].day == row.day)
        above.triggered.connect(lambda: self.join(row, -1))
        menu.addAction('New part below').triggered.connect(lambda: self.cut(row, len(box.toPlainText())))
        menu.addSeparator()
        for name, act, on in (('Cut', box.cut, cursor.hasSelection()), ('Copy', box.copy, cursor.hasSelection()),
                              ('Paste', box.paste, box.canPaste()), ('Select all', box.selectAll, True)):
            action = menu.addAction(name)
            action.setEnabled(on)
            action.triggered.connect(lambda _=False, act=act: act())
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        return menu


def _units(text):
    """How long Qt thinks the text is."""
    return len(text.encode('utf-16-le')) // 2
