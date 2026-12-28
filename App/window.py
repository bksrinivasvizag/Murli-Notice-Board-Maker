"""The app's window: a Hindi tab and a Telugu tab. Text on the left, the finished page on the right."""
import ctypes
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QPoint, QRunnable, QSignalBlocker, QStandardPaths, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
                               QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea,
                               QSizePolicy, QSlider, QSpinBox, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget,
                               QTextBrowser, QToolButton, QVBoxLayout, QWidget)

import fullmurli
import murli
import names
import options as choices
import page as layout
import pageview
import pdffile
import picture
import updates
import whatsapp
import wordfile

APP_NAME = 'Murli Notice Board Maker'
VERSION = '1.13.0'
TAB_TITLES = {murli.HINDI: 'हिन्दी  Hindi', murli.TELUGU: 'తెలుగు  Telugu'}
MOST_WEEKS = 60                                 # shown of a folder
ENDS = {'pdf': '.pdf', 'word': '.docx', 'jpeg': '.jpg', 'whatsapp': '.docx'}
SEVERAL = 'Save multiple files'
CAN_OPEN = f'Word, RTF or text ({" ".join("*" + end for end in murli.READS)})'
SOME_DAYS = [date(2027, 1, day) for day in range(4, 11)]    # to show a file name while there is no text
WORD_SECONDS, SECONDS_PER_FILE = 90, 15         # Word may be slow the first time. After this, do without it.

# With the usual Segoe UI, Qt draws “తెలుగు” in pieces.
STYLE = """
* { font-family: "Nirmala UI"; }
QTabBar { font-size: 11pt; }
#paneTitle { font-weight: 600; }
#quiet { color: palette(placeholder-text); }
#careful { color: #b87500; }
#kind { font-weight: 600; }
#editor { font-size: 12pt; }
#banner { background: #fff4ce; border: 1px solid #f0d58a; border-radius: 6px; }
#banner QLabel { color: #5c4400; }
#banner QPushButton { color: #5c4400; background: #ffffff; border: 1px solid #d9bb62; border-radius: 4px; padding: 5px 14px; }
#bar { background: palette(window); border: 1px solid palette(mid); border-radius: 8px; }
QPushButton[main="yes"] { font-weight: 600; padding: 7px 28px; color: #ffffff; background: #1f5fae;
                          border: 2px solid #1f5fae; border-radius: 5px; }
QPushButton[main="yes"]:hover { background: #2a6fc4; border-color: #2a6fc4; }
QPushButton[main="yes"]:pressed { background: #184c8c; }
QPushButton[main="yes"]:focus { border-color: #8fbcf2; }
QPushButton[main="yes"]:disabled { background: #5b7ba3; border-color: #5b7ba3; color: #d5dfeb; }
QPushButton[main="no"] { padding: 7px 20px; }
QPushButton[main="row"] { padding: 7px 12px; }
QPushButton[main="corner"] { padding: 3px 12px; }
QPushButton[main="news"] { font-weight: 600; padding: 3px 12px; color: #ffffff; background: #1f5fae; border: 1px solid #1f5fae;
                           border-radius: 4px; }
QPushButton[main="news"]:hover { background: #2a6fc4; }
QPushButton[main="news"]:focus { border-color: #8fbcf2; }
QPushButton[chip="yes"] { padding: 4px 9px; border: 1px solid palette(mid); border-radius: 4px; background: palette(button); }
QPushButton[chip="yes"]:hover { border-color: #4c8fdd; }
QPushButton[chip="yes"]:checked { background: #1f5fae; border-color: #1f5fae; color: #ffffff; }
QPushButton[chip="yes"]:focus { border-color: #8fbcf2; }
QPushButton[chip="bad"] { padding: 4px 9px; border: 1px solid #d99a2b; border-radius: 4px; color: #d99a2b; background: palette(button); }
QPushButton[chip="bad"]:checked { background: #8a5a06; color: #ffffff; }
#missing { color: palette(placeholder-text); border: 1px dashed palette(mid); border-radius: 4px; padding: 4px 8px; }
QToolButton[letter="yes"] { min-width: 20px; padding: 4px; border: 1px solid palette(mid); border-radius: 4px; }
QToolButton[letter="yes"]:checked { background: #1f5fae; border-color: #1f5fae; color: #ffffff; }
QToolButton[letter="yes"]:focus { border-color: #8fbcf2; }
#status { font-size: 11pt; font-weight: 600; padding: 7px 12px; border: 1px solid transparent; border-radius: 6px; }
#status[kind="ready"] { border-color: palette(mid); font-weight: 400; }
#status[kind="working"] { color: #0f3d73; background: #dcebfc; border-color: #9cc3ee; }
#status[kind="done"] { color: #0b5a1f; background: #dcf5df; border-color: #8fce9b; }
#status[kind="partly"] { color: #5c4400; background: #fff4ce; border-color: #f0d58a; }
#status[kind="failed"] { color: #7a1016; background: #fde7e9; border-color: #f1b8bd; }
"""


class Task(QRunnable):
    """Run `work` away from the window, then hand its result back to the window."""

    class Signals(QObject):
        finished = Signal(object, object)

    def __init__(self, work, finished):
        super().__init__()
        self.setAutoDelete(False)           # Python owns it, see LanguagePage._start
        self.work, self.signals = work, Task.Signals()
        self.signals.finished.connect(finished)

    def run(self):
        try:
            result, error = self.work(), None
        except Exception as problem:
            result, error = None, problem
        self.signals.finished.emit(result, error)


def set_look(widget, name, value):
    """Change a property the stylesheet looks at."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class Number(QDoubleSpinBox):
    """A number field that ignores the mouse wheel, so that scrolling past it changes nothing."""

    def __init__(self, low, high, step=1.0, suffix='', name='', width=74):
        super().__init__(minimum=low, maximum=high, singleStep=step, suffix=suffix, decimals=2)
        self.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.setKeyboardTracking(False)
        self.setFixedWidth(width)
        self.setAccessibleName(name)
        self.setToolTip(name)

    def textFromValue(self, value):
        return f'{value:.2f}'.rstrip('0').rstrip('.')

    def wheelEvent(self, event):
        event.ignore()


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


class SignChoice(Choice):
    """What stands before each point. “Other sign…” asks for one."""
    chosen = Signal(str)
    OTHER = 'other'

    def __init__(self, name):
        super().__init__({**choices.SIGNS, self.OTHER: 'Other sign…'}, name)
        self.shown = ''
        self.currentIndexChanged.connect(self._changed)

    def show_value(self, sign):
        self.shown = sign
        if self.findData(sign) < 0:
            with QSignalBlocker(self):
                self.insertItem(self.count() - 1, sign, sign)
        super().show_value(sign)

    def _changed(self):
        sign = self.currentData()
        if sign == self.OTHER:
            text, given = QInputDialog.getText(self, APP_NAME, 'Type or paste the sign to put before each point:')
            sign = ' '.join(text.split())[:choices.LONGEST_SIGN] if given else ''
            sign = sign or self.shown
        self.show_value(sign)
        self.chosen.emit(sign)


class PartEditor(QObject):
    """The controls for one part of the page: heading level, bold, italic, underline, position, extra points, sign."""
    changed = Signal(str, str, object)          # part, what, value

    def __init__(self, part):
        super().__init__()
        self.part = part
        self.level = Choice(choices.LEVELS, 'Heading level')
        self.bold = QToolButton(text='B', checkable=True, toolTip='Bold')
        self.underline = QToolButton(text='U', checkable=True, toolTip='Underline')
        self.italic = QToolButton(text='I', checkable=True, toolTip='Italic')
        for button, property_ in ((self.bold, 'bold'), (self.italic, 'italic'), (self.underline, 'underline')):
            button.setProperty('letter', 'yes')
            button.setAccessibleName(button.toolTip())
            font = button.font()
            getattr(font, 'set' + property_.capitalize())(True)
            button.setFont(font)
            button.toggled.connect(lambda on, name=property_: self.changed.emit(self.part, name, on))
        self.align = Choice(choices.ALIGN, 'Position')
        self.adjust = Number(-20, 40, .5, ' pt', 'Extra points for this part only', 66)
        self.level.currentIndexChanged.connect(lambda: self.changed.emit(self.part, 'level', self.level.currentData()))
        self.align.currentIndexChanged.connect(lambda: self.changed.emit(self.part, 'align', self.align.currentData()))
        self.adjust.valueChanged.connect(lambda value: self.changed.emit(self.part, 'adjust', value))
        self.sign = SignChoice('What stands before each point')
        self.sign.setFixedWidth(96)
        self.sign.view().setMinimumWidth(130)   # the open list shows its longer names in full
        self.sign.chosen.connect(lambda sign: self.changed.emit(self.part, 'sign', sign))
        self.widgets = (self.level, self.bold, self.italic, self.underline, self.align, self.adjust, self.sign)

    def used(self):
        """The controls that mean something for this part."""
        return self.widgets if self.part in murli.SIGNED else self.widgets[:-1]

    def show_values(self, options):
        own = options['parts'][self.part]
        self.level.show_value(own['level'])
        self.align.show_value(own['align'])
        for widget, value in ((self.bold, own['bold']), (self.italic, own['italic']), (self.underline, own['underline'])):
            with QSignalBlocker(widget):
                widget.setChecked(value)
        with QSignalBlocker(self.adjust):
            self.adjust.setValue(own['adjust'])
        if 'sign' in own:
            self.sign.show_value(own['sign'])
        spread = self.part == 'info'
        self.align.setEnabled(not spread)
        self.align.setToolTip('The date line is always spread over the width' if spread else 'Position')


class Dates(QSyntaxHighlighter):
    """Colour the date lines, so it is clear where each page begins."""

    def highlightBlock(self, text):
        if murli._day_of(text)[0]:
            shape = QTextCharFormat()
            dark = QApplication.palette().window().color().lightness() < 128
            shape.setForeground(QColor('#7db7ff' if dark else '#1f5fae'))
            shape.setFontWeight(QFont.Weight.Bold)
            self.setFormat(0, len(text), shape)


class ImageSize(QWidget):
    """The width and height of a JPEG picture, in pixels."""

    def __init__(self, image, sheet):
        super().__init__()
        self.sheet = sheet
        lying = sheet[0] > sheet[1]
        self.shape = QComboBox()
        self.shape.setAccessibleName('Image size')
        for name, size in choices.IMAGES.items():
            self.shape.addItem(name, size[::-1] if lying else size)
        short = 1080
        self.shape.addItem('Shape of the page', (round(short * sheet[0] / sheet[1]), short) if lying
                           else (short, round(short * sheet[1] / sheet[0])))
        self.shape.addItem(choices.CUSTOM, None)
        self.across, self.down = QSpinBox(), QSpinBox()
        for box, name, pixels in ((self.across, 'Image width', image[0]), (self.down, 'Image height', image[1])):
            box.setAccessibleName(name)
            box.setRange(choices.SMALLEST_IMAGE, choices.LARGEST_IMAGE)
            box.setSuffix(' px')
            box.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            box.setValue(pixels)
            box.valueChanged.connect(self._changed)
        self.stretch = QLabel(objectName='quiet')
        self.shape.activated.connect(self._shape_chosen)
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        for widget in (self.shape, self.across, QLabel('×'), self.down, self.stretch):
            line.addWidget(widget)
        line.addStretch(1)
        self._changed()

    def pixels(self):
        return self.across.value(), self.down.value()

    def _shape_chosen(self):
        size = self.shape.currentData()
        if size:
            for box, pixels in zip((self.across, self.down), size):
                with QSignalBlocker(box):
                    box.setValue(pixels)
            self._changed()
        else:
            self.across.setFocus()
            self.across.selectAll()

    def _changed(self):
        sizes = [self.shape.itemData(n) for n in range(self.shape.count() - 1)]
        self.shape.setCurrentIndex(next((n for n, size in enumerate(sizes) if tuple(size) == self.pixels()), len(sizes)))
        taller = (self.down.value() / self.across.value()) / (self.sheet[1] / self.sheet[0])
        much = round((max(taller, 1 / taller) - 1) * 100)
        self.stretch.setText(f'Stretched {much}% {"taller" if taller > 1 else "wider"}' if much else '')


def documents():
    return os.path.normpath(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))


def listed(words):
    *first, last = words
    return f'{", ".join(first)} and {last}' if first else last


def ask_folder(parent, start, title='Choose where to save'):
    name = QFileDialog.getExistingDirectory(parent, title, start)
    return os.path.normpath(name) if name else ''


class DayChooser(QDialog):
    """The Murlis of a folder, or of a file with many days, one row for each week, to tick the days that are wanted."""
    OTHER_FOLDER = 2                            # what exec() gives when another folder or file is wanted

    def __init__(self, parent, place, files, today=None, kind='Folder'):
        super().__init__(parent)
        self.setWindowTitle(f'Full Murlis from a {kind.lower()}')
        self.files, self.days = files, {}
        place = QLineEdit(place, readOnly=True)
        place.setAccessibleName(kind)
        change = QPushButton('Change…')
        change.clicked.connect(lambda: self.done(self.OTHER_FOLDER))
        top = QHBoxLayout()
        for widget in (QLabel(kind), place, change):
            top.addWidget(widget)
        weeks = fullmurli.by_week(files)
        about = QLabel('Click a week to choose it, or tick single days.' if files else
                       'There are no Word, RTF or text files with a date in this folder. Choose another one with “Change…”.',
                       wordWrap=True)
        inside, first = QWidget(), None
        grid = QGridLayout(inside)
        grid.setHorizontalSpacing(14)
        for column, name in enumerate(('', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun') if files else ()):
            grid.addWidget(QLabel(name, objectName='quiet'), 0, column)
        coming = fullmurli.coming_week(weeks, today or date.today())
        self.weeks = {}
        for row, (monday, days) in enumerate(list(weeks.items())[-MOST_WEEKS:], 1):
            week = self.weeks[monday] = QPushButton(f'{self._name(monday)} - {self._name(monday + timedelta(days=6))}')
            week.setProperty('chip', 'yes')
            week.setToolTip('Choose this week')
            week.clicked.connect(lambda _=False, days=days: self.choose(days))
            grid.addWidget(week, row, 0)
            for day in days:
                box = self.days[day] = QCheckBox(f'{day.day:02}', checked=monday == coming)
                box.setAccessibleName(self._name(day))
                box.setToolTip('\n'.join(os.path.basename(path) for path in files[day]))
                box.toggled.connect(self._count)
                grid.addWidget(box, row, day.weekday() + 1)
            if monday == coming:
                first = week
        grid.setColumnStretch(8, 1)
        grid.setRowStretch(len(self.weeks) + 1, 1)
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(inside)
        every, none = QPushButton('All days'), QPushButton('None')
        every.clicked.connect(lambda: self.choose(self.days))
        none.clicked.connect(lambda: self.choose(()))
        cancel, self.take = QPushButton('Cancel'), QPushButton(default=True)
        cancel.setProperty('main', 'no')
        self.take.setProperty('main', 'yes')
        cancel.clicked.connect(self.reject)
        self.take.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addWidget(every)
        buttons.addWidget(none)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.take)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(12)
        outer.addLayout(top)
        outer.addWidget(about)
        if files:
            outer.addWidget(area, 1)
        for button in (every, none):
            button.setVisible(bool(files))
        outer.addLayout(buttons)
        self._count()
        self.resize(640, min(560, 190 + 40 * len(self.weeks)))
        self.take.setFocus()
        if first:
            QTimer.singleShot(0, self, lambda: area.ensureWidgetVisible(first, 0, 120))

    @staticmethod
    def _name(day):
        return f'{day.day:02} {murli.MONTHS[day.month - 1]}'

    def choose(self, days):
        for day, box in self.days.items():
            box.setChecked(day in days)

    def chosen(self):
        return [day for day, box in self.days.items() if box.isChecked()]

    def paths(self):
        return list(dict.fromkeys(path for day in self.chosen() for path in self.files[day]))

    def _count(self):
        count = len(self.chosen())
        self.take.setText(f'Take {count} day{"" if count == 1 else "s"}')
        self.take.setEnabled(count > 0)


class KindRows(QObject):
    """The choices for one kind of file: whether “Save multiple files” makes it, its folder, its name, and one file or one for each day."""

    def __init__(self, parent, grid, row, kind, language, options, days, usual, ticked):
        super().__init__(parent)
        name = choices.KINDS[kind]
        self.kind, self.days, own = kind, days, options['own_names'][kind]
        self.usual = names.automatic(kind, language)
        self.typed = options['names'][kind] or self.usual
        self.tick = QCheckBox(name, objectName='kind', checked=ticked)
        self.folder = QLineEdit(options['folders'][kind], placeholderText='No folder chosen')
        self.folder.setClearButtonEnabled(True)
        self.folder.setAccessibleName(f'{name} folder')
        self.folder.textChanged.connect(lambda text: self.tick.setChecked(bool(text.strip())))
        change = QPushButton('Change…')
        change.setAccessibleName(f'Change the {name} folder')
        change.clicked.connect(lambda: self.choose(parent, usual))
        self.automatic = QRadioButton('Automatic', checked=not own, toolTip='The date comes from the text')
        self.manual = QRadioButton('Manual', checked=own, toolTip='Type a name of your own')
        self.name = QLineEdit(enabled=own)
        self.name.setAccessibleName(f'{name} file name')
        self.one = QRadioButton('One file, all days', checked=not options['per_day'][kind])
        self.each = QRadioButton('One file for each day', checked=options['per_day'][kind])
        for pair in ((self.automatic, self.manual), (self.one, self.each)):
            group = QButtonGroup(self)
            for button in pair:
                group.addButton(button)
        self.about = QLabel(wordWrap=True)
        files = [self.one, self.each]
        if kind == 'jpeg':                      # always one for each day
            self.size = ImageSize((options['image']['width'], options['image']['height']), (options['width'], options['height']))
            files = [self.size]
        for number, (label, widgets, last) in enumerate((('Folder', [self.folder], change),
                                                         ('Name', [self.automatic, self.manual, self.name], QLabel(ENDS[kind], objectName='quiet')),
                                                         ('Size' if kind == 'jpeg' else 'Files', [*files, self.about], None))):
            line = QHBoxLayout()
            line.setSpacing(10)
            for widget in widgets:
                line.addWidget(widget, 1 if isinstance(widget, (QLineEdit, QLabel)) else 0)
            grid.addWidget(QLabel(label, objectName='quiet'), row + number, 1)
            grid.addLayout(line, row + number, 2)
            if last:
                grid.addWidget(last, row + number, 3)
        grid.addWidget(self.tick, row, 0)
        self.manual.toggled.connect(self._by_hand)
        self.each.toggled.connect(self._show)
        self.name.textChanged.connect(self._name_typed)
        self._show()

    def choose(self, parent, usual):
        folder = ask_folder(parent, self.folder.text() or usual)
        if folder:
            self.folder.setText(folder)
            self.tick.setChecked(True)          # also when the same folder was chosen again

    def place(self):
        text = self.folder.text().strip()
        return os.path.normpath(text) if text else ''

    def per_day(self):
        return self.kind == 'jpeg' or self.each.isChecked()

    def pattern(self):
        return self.typed if self.manual.isChecked() else self.usual

    def titles(self):
        return names.titles(self.pattern(), self.days, self.per_day(), self.kind)

    def _by_hand(self, on):
        self.name.setEnabled(on)
        self._show()
        if on:
            self.name.setFocus()
            self.name.selectAll()

    def _name_typed(self, text):
        self.typed = names.keep(text.strip().rstrip('.').strip(), self.days, self.per_day())
        self._tell()

    def _show(self):
        """The name of the first file, as it will be."""
        with QSignalBlocker(self.name):
            self.name.setText(names.fill(self.pattern(), self.days[:1] if self.per_day() else self.days))
        self._tell()

    def _tell(self):
        titles, dated = self.titles(), names.dated(self.pattern())
        if len(titles) > 1:
            text = f'{len(titles)} files, up to “{titles[-1]}”' if dated else f'{len(titles)} files, with the date in front: “{titles[0]}”'
        else:
            text = '1 file' if dated else '1 file. Without a date, its name always stays the same.'
        self.about.setText(text)
        self.about.setObjectName('quiet' if dated else 'careful')
        self.about.style().polish(self.about)

    def problem(self):
        name = choices.KINDS[self.kind]
        if self.place() and not Path(self.place()).is_absolute():
            return f'Choose the {name} folder with Change….'
        if self.tick.isChecked() and not self.place():
            return f'Choose the {name} folder with Change…, or take the tick of {name} away.'
        wrong = names.problem(max(self.titles(), key=len) if self.pattern() else '')
        return f'{name}: {wrong}' if wrong else ''


class SaveOptions(QDialog):
    """For each kind of file its folder, its name and its files, so that its Save button needs no questions, and which kinds
    are saved together. `now` is for the first click on “Save multiple files”: the last button then saves."""

    def __init__(self, parent, language, options, usual, now=False, days=()):
        super().__init__(parent)
        self.now = now
        self.setWindowTitle(f'Save multiple {language} files' if now else f'File save options for {language}')
        about = QLabel(f'Tick the files that “{SEVERAL}” makes. One click then saves them all, each into its own folder, without '
                       'asking. The other Save buttons use the same choices. Without a folder, they ask each time.', wordWrap=True)
        inside = QWidget()
        grid = QGridLayout(inside)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(2, 1)
        first = now and not any(options['several'].values())
        self.kinds = {}
        for number, kind in enumerate(choices.KINDS):
            line = QFrame(frameShape=QFrame.Shape.HLine, objectName='between')
            grid.addWidget(line, number * 4, 0, 1, 4)
            ticked = bool(options['folders'][kind]) if first else options['several'][kind]
            self.kinds[kind] = KindRows(self, grid, number * 4 + 1, kind, language, options, list(days) or SOME_DAYS, usual, ticked)
        self.size_ = self.kinds['jpeg'].size
        scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inside)
        self.open_after = QCheckBox('Open the folder after saving', checked=options['open_after'])
        self.problem = QLabel(wordWrap=True)
        self.problem.setStyleSheet('color: #d65151;')
        cancel, done = QPushButton('Cancel'), QPushButton('Save' if now else 'OK', default=True)
        cancel.setProperty('main', 'no')
        done.setProperty('main', 'yes')
        cancel.clicked.connect(self.reject)
        done.clicked.connect(self._finish)
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        buttons.addWidget(self.open_after)
        buttons.addWidget(self.problem, 1)
        buttons.addWidget(cancel)
        buttons.addWidget(done)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        outer.addWidget(about)
        outer.addWidget(scroll, 1)
        outer.addLayout(buttons)
        # As high as everything in it, but never higher than the screen: then the middle part can be scrolled.
        high = self.sizeHint().height() - scroll.sizeHint().height() + inside.sizeHint().height() + 8
        self.resize(940, min(high, self.screen().availableGeometry().height() - 50))
        done.setFocus()

    def _finish(self):
        problem = next(filter(None, (rows.problem() for rows in self.kinds.values())), '')
        word, whatsapp_ = self.kinds['word'], self.kinds['whatsapp']
        if not problem and word.tick.isChecked() and whatsapp_.tick.isChecked() and word.place().lower() == whatsapp_.place().lower() \
                and {title.lower() for title in word.titles()} & {title.lower() for title in whatsapp_.titles()}:
            problem = 'Word and WhatsApp would get the same name in the same folder. Change one name or one folder.'
        if not problem and self.now and not any(rows.tick.isChecked() for rows in self.kinds.values()):
            problem = 'Tick at least one, and choose its folder with Change….'
        self.problem.setText(problem)
        if not problem:
            self.accept()

    def values(self):
        def of_each(what):
            return {kind: what(rows) for kind, rows in self.kinds.items()}
        return {'folders': of_each(KindRows.place), 'several': of_each(lambda rows: rows.tick.isChecked()),
                'own_names': of_each(lambda rows: rows.manual.isChecked()),
                'names': of_each(lambda rows: '' if rows.typed == rows.usual else rows.typed), 'per_day': of_each(KindRows.per_day),
                'image': dict(zip(('width', 'height'), self.size_.pixels())), 'open_after': self.open_after.isChecked()}


class SaveBox(QDialog):
    """The last look at the name, the folder and the kind of file."""

    def __init__(self, parent, name, folder, pages, kind, per_day, image=(1080, 1920), sheet=(612, 1008), picture='28-12-2026'):
        super().__init__(parent)
        self.setWindowTitle('Save the page' if pages == 1 else f'Save {pages} pages')
        self.name = QLineEdit(name)
        self.name.setAccessibleName('File name')
        self.folder = QLineEdit(folder)
        self.folder.setAccessibleName('Folder')
        change = QPushButton('Change…')
        change.clicked.connect(self._choose)
        self.pdf, self.word = QCheckBox('PDF', checked=kind == 'pdf'), QCheckBox('Word', checked=kind == 'word')
        self.jpeg = QCheckBox('JPEG' if pages == 1 else 'JPEG (one for each day)', checked=kind == 'jpeg')
        self.whatsapp = QCheckBox('WhatsApp (Word with *stars*)', checked=kind == 'whatsapp')
        self.whatsapp.setToolTip('Copy the text from this file into WhatsApp. The headings and bold words then show in bold.')
        self.one = QRadioButton('One file, all days', checked=not per_day)
        self.each = QRadioButton('One file for each day', checked=per_day)
        self.image = ImageSize(image, sheet)
        self.about_jpeg = QLabel(f'JPEG: named like “{picture}”. You can change this in File save options.', objectName='quiet')
        self.always = QCheckBox('Save here every time, without asking', toolTip='You can change this in File save options')
        self.problem = QLabel(wordWrap=True)
        self.problem.setStyleSheet('color: #d65151;')
        grid = QGridLayout()
        for row, (label, widgets) in enumerate((('File name', [self.name]), ('Folder', [self.folder, change]),
                                                ('Make', [self.pdf, self.word, self.jpeg, self.whatsapp]),
                                                ('Image size', [self.image]), ('', [self.about_jpeg]),
                                                ('Files', [self.one, self.each]), ('', [self.always]))):
            grid.addWidget(QLabel(label), row, 0)
            line = QHBoxLayout()
            for widget in widgets:
                line.addWidget(widget, 1 if isinstance(widget, QLineEdit) else 0)
            if not isinstance(widgets[0], QLineEdit):
                line.addStretch(1)
            grid.addLayout(line, row, 1)
        self.several = pages > 1
        for box in (self.pdf, self.word, self.jpeg, self.whatsapp):
            box.toggled.connect(self._kinds_changed)
        self._kinds_changed()
        cancel, save = QPushButton('Cancel'), QPushButton('Save', default=True)
        save.setProperty('main', 'yes')
        cancel.setProperty('main', 'no')
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self._finish)
        buttons = QHBoxLayout()
        buttons.addWidget(self.problem, 1)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(14)
        outer.addLayout(grid)
        outer.addLayout(buttons)
        self.resize(620, self.sizeHint().height())
        save.setFocus()

    def _kinds_changed(self):
        self.image.setEnabled(self.jpeg.isChecked())
        self.about_jpeg.setVisible(self.jpeg.isChecked())
        self.name.setEnabled(self.chosen() != ['jpeg'])
        for button in (self.one, self.each):    # pictures are always one for each day
            button.setEnabled(self.several and (self.pdf.isChecked() or self.word.isChecked() or self.whatsapp.isChecked()))

    def _choose(self):
        self.folder.setText(ask_folder(self, self.folder.text()) or self.folder.text())

    def chosen(self):
        """The ticked kinds of file."""
        return [kind for kind in choices.KINDS if getattr(self, kind).isChecked()]

    def name_of(self, kind):
        """As it is typed. When several kinds are made, WhatsApp says so in its name: it is a Word file as well."""
        name = self.name.text().strip().rstrip('.').strip()
        if len(self.chosen()) == 1:
            return name
        return name.removesuffix(' WhatsApp') + (' WhatsApp' if kind == 'whatsapp' else '')

    def _finish(self):
        wrong = names.problem(self.name.text().strip().rstrip('.').strip())
        if wrong and self.chosen() != ['jpeg']:
            self.problem.setText(wrong)
        elif not Path(self.folder.text().strip()).is_absolute():
            self.problem.setText('Choose a folder with Change….')
        elif not self.chosen():
            self.problem.setText('Tick at least one: PDF, Word, JPEG or WhatsApp.')
        else:
            self.accept()


class Help(QDialog):
    """How everything works, one topic at a time. It may stay open beside the work."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f'How to use {APP_NAME}')
        topics = re.split(r'(?m)^## ', Path(__file__).with_name('help.md').read_text('utf-8'))[1:]
        self.topics, self.text = QListWidget(), QTextBrowser(openExternalLinks=True)
        self.topics.setAccessibleName('Topics')
        self.text.setAccessibleName('Help')
        self.texts = [f'## {topic}' for topic in topics]
        for topic in topics:
            self.topics.addItem(topic.partition('\n')[0])
        self.topics.currentRowChanged.connect(lambda n: self.text.setMarkdown(self.texts[n]))
        self.topics.setCurrentRow(0)
        self.topics.setFixedWidth(self.topics.sizeHintForColumn(0) + 40)
        line = QHBoxLayout(self)
        line.setContentsMargins(14, 14, 14, 14)
        line.setSpacing(12)
        line.addWidget(self.topics)
        line.addWidget(self.text, 1)
        self.resize(900, 600)


class NewVersion(QDialog):
    """What is new, and whether to install it now."""

    def __init__(self, parent, release, itself):
        super().__init__(parent)
        self.setWindowTitle('New version')
        about = QLabel(f'<b>Version {release.text} is available.</b> You have version {VERSION}.')
        news = QTextBrowser(openExternalLinks=True)
        news.setAccessibleName('What is new')
        news.setMarkdown(re.split(r'(?mi)^#+ *download', release.notes)[0].strip() or 'Nothing was written about this version.')
        how = QLabel('“Update now” closes the app, installs the new version and opens the app again. Your text, options and folders stay '
                     'as they are.' + (' With “Later” it is installed when you close the app.' if itself else ''), wordWrap=True)
        later, now = QPushButton('Later'), QPushButton('Update now', default=True)
        later.setProperty('main', 'no')
        now.setProperty('main', 'yes')
        later.clicked.connect(self.reject)
        now.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(later)
        buttons.addWidget(now)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(14)
        for widget in (about, news, how):
            outer.addWidget(widget)
        outer.addLayout(buttons)
        self.resize(560, 420)


class LanguagePage(QWidget):
    moved = Signal(str, str)                    # to the other tab: language, text
    full_read = Signal(object)                  # what was taken from the files of whole Murlis

    def __init__(self, language, store, temporary):
        super().__init__()
        self.language, self.store, self.temporary = language, store, temporary
        self.name = murli.NAMES[language]
        self.options, self.marks, self.kinds = store.options[language], store.marks[language], store.kinds[language]
        self.breaks, self.spaces = store.breaks[language], store.spaces[language]
        self.week, self.pages, self.day = murli.Week([]), [], 0
        self.tasks, self.saving, self.saved, self.closed = set(), None, [], False
        self.bound = []                         # (control, path in the options)
        self.editors = []
        self._fonts_that_exist()
        self._build()
        self.later = QTimer(self, singleShot=True, interval=250)
        self.later.timeout.connect(self.refresh)
        self.keep = QTimer(self, singleShot=True, interval=1500)
        self.keep.timeout.connect(store.save)
        self.watch = QTimer(self, interval=150)
        self.watch.timeout.connect(self._watch_word)
        self.editor.setPlainText(store.text[language])
        self.later.stop()
        self.refresh()

    def _fonts_that_exist(self):
        """Another PC may not have a font that was chosen on this one."""
        have = layout.fonts(self.language)
        first = choices.defaults(self.language, have)['levels']
        for level, own in self.options['levels'].items():
            if own['font'] not in have:
                own['font'] = next((f for f in (first[level]['font'], 'Nirmala UI') if f in have), have[0] if have else 'Nirmala UI')

    # ---------------------------------------------------------------- layout

    def _bind(self, control, *path):
        self.bound.append((control, path))
        if isinstance(control, Number):
            control.valueChanged.connect(lambda value: self._change(path, value))
        elif isinstance(control, Choice):
            control.currentIndexChanged.connect(lambda: self._change(path, control.currentData()))
        elif isinstance(control, QCheckBox):
            control.toggled.connect(lambda on: self._change(path, on))
        elif isinstance(control, QLineEdit):
            control.textEdited.connect(lambda text: self._change(path, text))
        return control

    def _build(self):
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)

        def row(number, title, *widgets):
            grid.addWidget(QLabel(title), number, 0)
            line = QHBoxLayout()
            line.setSpacing(6)
            for widget in widgets:
                if widget is None:
                    line.addStretch(1)
                elif isinstance(widget, int):
                    line.addSpacing(widget)
                else:
                    line.addWidget(QLabel(widget) if isinstance(widget, str) else widget, 0)
            grid.addLayout(line, number, 1)
            return line

        # Page
        self.size = self._bind(Choice({n: n for n in (*choices.PAGES, choices.CUSTOM)}, 'Page size'), 'page')
        self.turn = self._bind(Choice({False: 'Portrait', True: 'Landscape'}, 'Direction'), 'landscape')
        self.wide = self._bind(Number(1, 3000, .1, '', 'Page width', 66), 'width')
        self.high = self._bind(Number(1, 3000, .1, '', 'Page height', 66), 'height')
        self.unit = Choice({n: n for n in choices.UNITS}, 'Unit')
        self.unit.currentIndexChanged.connect(self._change_unit)
        self.lengths = [self.wide, self.high]
        margins = []
        for side in ('top', 'bottom', 'left', 'right'):
            field = self._bind(Number(0, 1000, .05, '', f'{side.capitalize()} margin', 62), 'margins', side)
            field.installEventFilter(self)      # shows the margins on the page while they are being changed
            self.lengths.append(field)
            margins += [side, field]
        self.margin_fields = self.lengths[2:]
        row(0, 'Page', self.size, self.turn, self.wide, '×', self.high, self.unit, 14, 'Margins:', *margins, None)

        # Fonts
        have = {name: name for name in layout.fonts(self.language)} or {'Nirmala UI': 'Nirmala UI'}
        headings = []
        for level in ('h1', 'h2', 'h3'):
            name = choices.LEVELS[level]
            font = self._bind(Choice(have, f'{name} font'), 'levels', level, 'font')
            font.setMinimumWidth(130)
            plus = self._bind(Number(-20, 40, .5, ' pt', f'{name}: points bigger than the text', 62), 'levels', level, 'plus')
            headings += [name, font, '+', plus, 14]
        row(1, 'Headings', *headings, None)
        font = self._bind(Choice(have, 'Text font'), 'levels', 'text', 'font')
        font.setMinimumWidth(130)
        self.points = self._bind(Number(layout.SMALLEST, layout.LARGEST, .5, ' pt', 'Text size', 70), 'size')
        self.fill = self._bind(QCheckBox('Fill the page', toolTip='Choose the biggest size that fits, and spread the lines over the page'), 'fill')
        self.same = self._bind(QCheckBox('Same size all week'), 'same')
        self.more = QPushButton('Bold and headings…', checkable=True)
        self.more.toggled.connect(lambda on: self._show_left(2 if on else 0))
        row(2, 'Text', font, 14, 'Size', self.points, 14, self.fill, 8, self.same, None, self.more)
        self.folder = QLineEdit(readOnly=True)
        self.folder.setAccessibleName('Save folder')
        self.change_folder, options = QPushButton('Change…'), QPushButton('File save options…')
        self.change_folder.clicked.connect(self._choose_folder)
        options.setToolTip(f'A folder of its own for PDF, Word, JPEG and WhatsApp, and what “{SEVERAL}” makes')
        options.clicked.connect(lambda: self._save_options())
        line = row(3, 'Save in', self.folder, self.change_folder, options)
        line.setStretch(0, 1)

        self.banner = QFrame(objectName='banner')
        self.banner_text, self.banner_button = QLabel(wordWrap=True), QPushButton()
        self.banner_button.clicked.connect(self._move_text)
        line = QHBoxLayout(self.banner)
        line.setContentsMargins(12, 6, 8, 6)
        line.addWidget(self.banner_text, 1)
        line.addWidget(self.banner_button)

        self.splitter = QSplitter(childrenCollapsible=False)
        self.splitter.setHandleWidth(20)
        self.splitter.addWidget(self._left())
        self.splitter.addWidget(self._right())
        self.splitter.setSizes([640, 580])

        self.status = QLabel(objectName='status', wordWrap=True)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.open_folder, self.open_file = QPushButton('Open folder'), QPushButton('Open file')
        self.open_folder.clicked.connect(lambda: self._open_saved(self.open_folder, True))
        self.open_file.clicked.connect(lambda: self._open_saved(self.open_file, False))
        self.save_word, self.save_pdf = QPushButton('Save Word'), QPushButton('Save PDF')
        self.save_whatsapp = QPushButton('Save WhatsApp')
        self.save_whatsapp.clicked.connect(lambda: self.save('whatsapp'))
        self.save_jpeg = QPushButton('Save JPEG')
        self.save_jpeg.clicked.connect(lambda: self.save('jpeg'))
        self.save_word.clicked.connect(lambda: self.save('word'))
        self.save_pdf.clicked.connect(lambda: self.save('pdf'))
        self.save_buttons = {'pdf': self.save_pdf, 'word': self.save_word, 'jpeg': self.save_jpeg, 'whatsapp': self.save_whatsapp}
        self.about_buttons = {'pdf': '', 'word': '', 'jpeg': 'A picture of each day, for phones and screens',
                              'whatsapp': 'A Word file with * around everything bold, to copy into WhatsApp'}
        self.save_several = QPushButton(SEVERAL)
        self.save_several.clicked.connect(self._save_several)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        for button in (self.open_folder, self.open_file, self.save_whatsapp, self.save_jpeg, self.save_word, self.save_pdf,
                       self.save_several):
            button.setProperty('main', 'yes' if button is self.save_several else 'row')
            bottom.addWidget(button)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)
        outer.addLayout(grid)
        outer.addWidget(self.banner)
        outer.addWidget(self.splitter, 1)
        outer.addLayout(bottom)
        self._build_bar()

    def _left(self):
        self.editor = QPlainTextEdit(objectName='editor')
        self.editor.setAccessibleName('Unicode text')
        self.editor.setPlaceholderText('Paste the Unicode text for the week here.\n\n'
                                       'Each day starts with its date, for example 28-12-26.\n\n'
                                       'Or take it from the full Murli files, with “Full Murlis” above.')
        self.editor.setFrameShape(QFrame.Shape.NoFrame)
        self.dates = Dates(self.editor.document())
        self.editor.textChanged.connect(self._text_changed)
        self.editor.cursorPositionChanged.connect(self._follow_cursor)

        self.found = QTableWidget(0, 2)
        self.found.setAccessibleName('Parts found')
        self.found.horizontalHeader().hide()
        self.found.verticalHeader().hide()
        self.found.setShowGrid(False)
        self.found.setFrameShape(QFrame.Shape.NoFrame)
        self.found.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.found.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.found.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

        self.stack = QStackedWidget()
        for widget in (self.editor, self.found, self._options_panel()):
            self.stack.addWidget(widget)

        self.show_text = QPushButton('Text', checkable=True, checked=True)
        self.show_found = QPushButton('Parts found', checkable=True, toolTip='See and correct what each paragraph is')
        self.left_group = QButtonGroup(self)
        for number, button in enumerate((self.show_text, self.show_found)):
            button.setProperty('chip', 'yes')
            self.left_group.addButton(button)
            button.clicked.connect(lambda _, n=number: self._show_left(n))
        self.full = QPushButton('Full Murlis', toolTip='Take only the parts for the notice board from the Word or RTF files of '
                                'whole Murlis. On a Sunday, type the points yourself.')
        menu = QMenu(self.full)
        self.from_folder, self.from_files = menu.addAction('From a folder…'), menu.addAction('From files, or one file with many days…')
        self.from_folder.triggered.connect(self._full_folder)
        self.from_files.triggered.connect(self._choose_full)
        self.full.setMenu(menu)
        opening, clear = QPushButton('Open file…', toolTip='Open a Word, RTF or text file with Unicode text'), QPushButton('Clear')
        opening.clicked.connect(self._choose_text)
        clear.clicked.connect(self._clear)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(QLabel('Unicode text', objectName='paneTitle'))
        top.addSpacing(6)
        top.addWidget(self.show_text)
        top.addWidget(self.show_found)
        top.addStretch(1)
        top.addWidget(self.full)
        top.addWidget(opening)
        top.addWidget(clear)
        return self._pane(top, self.stack, 536)

    @staticmethod
    def _pane(top, content, width):
        pane = QWidget()
        outer = QVBoxLayout(pane)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        outer.addLayout(top)
        outer.addWidget(content, 1)
        pane.setMinimumWidth(width)
        return pane

    def _options_panel(self):
        inside = QWidget()
        grid = QGridLayout(inside)
        grid.setContentsMargins(4, 4, 8, 4)
        grid.setVerticalSpacing(7)
        for column, title in enumerate(('Part of the page', 'Font', '', '', '', 'Position', 'Extra', 'In front')):
            grid.addWidget(QLabel(title, objectName='quiet'), 0, column)
        for number, (part, title) in enumerate(choices.PARTS.items(), 1):
            editor = PartEditor(part)
            editor.changed.connect(self._change_part)
            self.editors.append(editor)
            grid.addWidget(QLabel(title), number, 0)
            for column, widget in enumerate(editor.used(), 1):
                grid.addWidget(widget, number, column)
        row = len(choices.PARTS) + 1
        title = self._bind(QLineEdit(), 'title')
        footer = self._bind(QLineEdit(), 'footer')
        for name, field in (('Page title', title), ('Website line', footer)):
            field.setAccessibleName(f'{name} text')
            grid.addWidget(QLabel(f'{name} text'), row, 0)
            grid.addWidget(field, row, 1, 1, 7)
            row += 1
        # Both are for every page. Automatic uses them to fill the page.
        self.own_lines = Number(choices.CLOSEST_LINES, choices.WIDEST_LINES, 5, ' %',
                                'From one line to the next. At 100 % the lines are as close as they can be without touching.', 74)
        self.own_topics = Number(0, choices.LARGEST_SPACE, 1, ' pt', 'Between two topics, as between the Dharna points and the Vardan', 74)
        self.closest = Number(60, 200, 5, ' %', 'How close Automatic may bring the lines. Less makes room for bigger letters.', 74)
        for title, field, name in (('Space between lines', self.own_lines, 'lines'), ('Space between topics', self.own_topics, 'topics')):
            automatic = self._bind(QCheckBox('Automatic'), f'auto_{name}')
            automatic.setAccessibleName(f'{title}: automatic')
            automatic.setToolTip('The app chooses it so that the page gets full')
            grid.addWidget(QLabel(title), row, 0)
            grid.addWidget(self._bind(field, name), row, 1)
            grid.addWidget(automatic, row, 2, 1, 4)
            row += 1
        grid.addWidget(QLabel('Closest when automatic'), row, 0)
        grid.addWidget(self._bind(self.closest, 'spacing'), row, 1)
        for part, title in choices.GAPS.items():
            row += 1
            field = self._bind(Number(choices.SMALLEST_GAP, choices.LARGEST_GAP, 1, ' pt', title, 74), 'gaps', part)
            grid.addWidget(QLabel(title), row, 0)
            grid.addWidget(field, row, 1)
        buttons = QHBoxLayout()
        reset = QPushButton('Reset all options')
        reset.clicked.connect(self._reset)
        close = QPushButton('Close')
        close.clicked.connect(lambda: self.more.setChecked(False))
        buttons.addWidget(reset)
        buttons.addStretch(1)
        buttons.addWidget(close)
        grid.addLayout(buttons, row + 1, 0, 1, 8)
        grid.setColumnStretch(0, 1)
        grid.setRowStretch(row + 2, 1)
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(inside)
        return area

    def _right(self):
        self.view = pageview.PageView()
        self.view.part_clicked.connect(self._part_clicked)
        self.view.words_selected.connect(self._words_selected)
        self.view.line_wanted.connect(self._line_wanted)
        self.view.dismissed.connect(self._hide_bar)
        self.chips = QHBoxLayout()
        self.chips.setSpacing(4)
        self.many = Choice({}, 'Day')           # in place of the buttons, for more than a week
        self.many.currentIndexChanged.connect(lambda: self._show_day(self.many.currentData()))
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(QLabel('Preview', objectName='paneTitle'))
        top.addSpacing(6)
        top.addLayout(self.chips)
        top.addWidget(self.many)
        top.addStretch(1)
        pane = self._pane(top, self.view, 530)
        pane.layout().addLayout(self._zoom_row())
        return pane

    def _zoom_row(self):
        """Below the page, as in Word: how big it is shown. The files stay the same."""
        self.zoom_buttons = {}
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addStretch(1)
        for zoom, name in ((pageview.WHOLE, 'Whole page'), (pageview.WIDTH, 'Fit width')):
            button = self.zoom_buttons[zoom] = QPushButton(name, checkable=True)
            button.setProperty('chip', 'yes')
            button.clicked.connect(lambda _=False, zoom=zoom: self.view.set_zoom(zoom))
            row.addWidget(button)
        row.addSpacing(8)
        self.zoom = QSlider(Qt.Orientation.Horizontal, minimum=pageview.SMALLEST, maximum=pageview.LARGEST,
                            singleStep=pageview.STEP, pageStep=pageview.STEP)
        self.zoom.setAccessibleName('Zoom')
        self.zoom.setToolTip('Zoom. You can also hold Ctrl and turn the mouse wheel over the page.')
        self.zoom.setFixedWidth(170)
        self.zoom.valueChanged.connect(lambda value: self.view.set_zoom(round(value / 5) * 5))
        less, more = (QToolButton(text=sign, toolTip=name, autoRepeat=True) for sign, name in (('−', 'Zoom out'), ('+', 'Zoom in')))
        for button, up in ((less, False), (more, True)):
            button.setProperty('letter', 'yes')
            button.setAccessibleName(button.toolTip())
            button.clicked.connect(lambda _=False, up=up: self.view.zoom_step(up))
        self.percent = QLabel(alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.percent.setFixedWidth(44)
        for widget in (less, self.zoom, more, self.percent):
            row.addWidget(widget)
        self.view.zoomed.connect(self._zoomed)
        self._zoomed()
        return row

    def _zoomed(self):
        with QSignalBlocker(self.zoom):
            self.zoom.setValue(self.view.percent())
        self.percent.setText(f'{self.view.percent()}%')
        for zoom, button in self.zoom_buttons.items():
            button.setChecked(self.view.zoom == zoom)

    def _build_bar(self):
        """The small bar that appears beside a clicked part or over selected words."""
        self.bar = QFrame(self, objectName='bar')
        rows = QVBoxLayout(self.bar)
        rows.setContentsMargins(10, 7, 10, 7)
        line, below = QHBoxLayout(), QHBoxLayout()
        rows.addLayout(line)
        rows.addLayout(below)
        self.bar_title = QLabel(objectName='paneTitle')
        self.bar_editor = PartEditor('main')
        self.bar_editor.changed.connect(self._change_part)
        self.bar_space = QLabel('Space after')
        self.bar_gap = Number(choices.SMALLEST_GAP, choices.LARGEST_GAP, 1, ' pt', '', 66)
        self.bar_gap.valueChanged.connect(lambda value: self._change(('gaps', self.bar_editor.part), value))
        self.bar_styles = {name: QToolButton(text=name.capitalize(), checkable=True) for name in layout.STYLES}
        for name, button in self.bar_styles.items():
            button.setProperty('letter', 'yes')
            button.toggled.connect(lambda on, name=name: self._mark(name, on))
        self.bar_letters = Number(layout.TIGHTEST, layout.WIDEST, 1, ' %', 'Letter spacing of the selected words. 100 % is normal.', 58)
        self.bar_letters.valueChanged.connect(lambda percent: self._mark('letters', int(percent)))
        self.bar_spacing = self._with_steps('Letter spacing', self.bar_letters, 'Letters closer together', 'Letters further apart')
        self.bar_extra = Number(0, choices.LARGEST_SPACE, 2, ' pt', 'More space above, only here on this page', 58)
        self.bar_extra.valueChanged.connect(self._add_space)
        self.bar_above = self._with_steps('Extra space above', self.bar_extra, 'Less space above', 'More space above')
        line.addWidget(self.bar_title)
        for widget in self.bar_editor.widgets:
            line.addWidget(widget)
        line.addWidget(self.bar_space)
        line.addWidget(self.bar_gap)
        self.bar_words = *self.bar_styles.values(), *self.bar_spacing      # for selected words
        for widget in self.bar_words:
            line.addWidget(widget)
        self.bar_break, self.bar_auto = QPushButton(), QPushButton('Automatic lines')
        self.bar_break.clicked.connect(self._break_line)
        self.bar_auto.setToolTip('Let the app choose where these lines break')
        self.bar_auto.clicked.connect(lambda: self._set_breaks([]))
        below.addWidget(self.bar_break)
        below.addWidget(self.bar_auto)
        below.addStretch(1)
        for widget in self.bar_above:
            below.addWidget(widget)
        self.place = -1, -1                     # the clicked block and the cursor in it
        self.words = self.above = None
        self.bar.hide()

    @staticmethod
    def _with_steps(title, field, less, more):
        """A number with a − and a + that one can keep pressed."""
        buttons = []
        for sign, name, step in (('−', less, field.stepDown), ('+', more, field.stepUp)):
            button = QToolButton(text=sign, toolTip=name, autoRepeat=True)
            button.setProperty('letter', 'yes')
            button.setAccessibleName(name)
            button.clicked.connect(step)
            buttons.append(button)
        return QLabel(title), buttons[0], field, buttons[1]

    # ---------------------------------------------------------------- text

    def _text_changed(self):
        self.store.text[self.language] = self.editor.toPlainText()
        self.saved = []
        self.later.start()
        self.keep.start()

    def _choose_text(self):
        start = self.store.options[self.language].get('folder') or documents()
        name, _ = QFileDialog.getOpenFileName(self, f'Open {self.name} Unicode text', start, CAN_OPEN)
        if name:
            self.open_text(name)

    def open_text(self, name):
        try:
            text = murli.open_text(name)
        except PermissionError:
            self._say('failed', 'Windows did not allow this file to be opened. Close it in Word, then try again.')
        except (OSError, ValueError) as error:
            self._say('failed', str(error) if isinstance(error, ValueError) else 'This file cannot be opened.')
        else:
            other = murli.likely_language(text)
            if fullmurli.is_full(text):
                self.read_full([name])
            elif other and other != self.language:
                self.moved.emit(other, text)
            else:
                self.set_text(text)

    def _choose_full(self):
        names, _ = QFileDialog.getOpenFileNames(self, f'Choose the full {self.name} Murli files', self.options['full_folder']
                                                or documents(), CAN_OPEN)
        if names:
            self.options['full_folder'] = os.path.normpath(os.path.dirname(names[0]))
            self.keep.start()
            self.read_full(names)

    def _full_folder(self):
        if self.options['full_folder']:
            self.look_in(self.options['full_folder'])
        else:
            self._other_folder()

    def _other_folder(self):
        folder = ask_folder(self, self.options['full_folder'] or documents(),
                            f'Choose the folder with the full {self.name} Murli files')
        if folder:
            self.look_in(folder)

    def look_in(self, folder):
        """Show which days have a file in this folder, and read the ones that are chosen."""
        self.full.setEnabled(False)
        self._say('working', 'Looking in the folder…')

        def finished(files, error):
            self.full.setEnabled(True)
            self._say()
            if error:
                self._say('failed', f'This folder cannot be reached: {folder}')
                self._other_folder()
                return
            self.options['full_folder'] = os.path.normpath(folder)
            self.keep.start()
            box = DayChooser(self, self.options['full_folder'], files)
            answer = box.exec()
            if answer == DayChooser.OTHER_FOLDER:
                self._other_folder()
            elif answer == QDialog.DialogCode.Accepted:
                self.read_full(box.paths(), box.chosen())
        self._start(lambda: fullmurli.in_folder(folder), finished)

    def read_full(self, names, days=None):
        """Without `days`, the person is asked which ones are wanted when a file has more than one."""
        self.full.setEnabled(False)
        self._say('working', f'Reading {"the file" if len(names) == 1 else f"{len(names)} files"}…')

        def finished(result, error):
            self.full.setEnabled(True)
            if error:
                self._say('failed', f'The files could not be read. ({error})')
            elif days is None and len({one.name for one in result[0]}) < len(result[0]):
                self._choose_days(*result)
            else:
                self.full_read.emit(result)
        self._start(lambda: fullmurli.take_all(names, days), finished)

    def _choose_days(self, given, problems):
        self._say()
        files = {}
        for one in given:
            files.setdefault(one.date, []).append(one.name)
        box = DayChooser(self, ', '.join(dict.fromkeys(one.name for one in given)), files, kind='File')
        answer = box.exec()
        if answer == DayChooser.OTHER_FOLDER:
            self._choose_full()
        elif answer == QDialog.DialogCode.Accepted:
            days = box.chosen()
            self.full_read.emit(([one for one in given if one.date in days], problems))

    def set_text(self, text):
        self.day = 0
        self.more.setChecked(False)
        self._show_left(0)
        self.editor.selectAll()                 # so that Ctrl+Z brings the old text back
        self.editor.insertPlainText(text)
        self.editor.moveCursor(self.editor.textCursor().MoveOperation.Start)
        self.later.stop()
        self.refresh()

    def _clear(self):
        if self.editor.toPlainText():
            self.set_text('')
            self._say('ready', 'The text is cleared. Press Ctrl+Z in the text to bring it back.')

    def _move_text(self):
        other = murli.HINDI if self.language == murli.TELUGU else murli.TELUGU
        text = self.editor.toPlainText()
        self.set_text('')
        self.moved.emit(other, text)

    def _follow_cursor(self):
        """Show the day the person is working on."""
        if self.editor.hasFocus() and len(self.pages) == len(self.week.days):
            line = self.editor.textCursor().blockNumber()
            day = max((n for n, d in enumerate(self.week.days) if d.line <= line), key=lambda n: self.week.days[n].line,
                      default=self.day)
            if day != self.day:
                self._show_day(day, False)

    # ---------------------------------------------------------------- options

    def _change(self, path, value):
        if path[0] in ('width', 'height', 'margins'):
            value = value * choices.UNITS[self.store.unit]
        if path == ('fill',) and not value and self.pages:
            self.options['size'] = self.pages[self.day].size
        if path[0] in ('auto_lines', 'auto_topics') and not value and self.pages:
            # Begin with the fullest page, so that no page gets smaller letters
            name = path[0][5:]
            self.options[name] = int(min(page.lines if name == 'lines' else page.gap for page in self.pages))
        target = self.options
        for name in path[:-1]:
            target = target[name]
        lying = self.options['landscape']
        target[path[-1]] = value
        if path[0] in ('page', 'landscape', 'width', 'height'):
            wide, high = self.options['width'], self.options['height']
            if path == ('landscape',) and (wide > high) != value:
                self.options['width'], self.options['height'] = high, wide
            choices.set_page(self.options)
            image = self.options['image']
            if self.options['landscape'] != lying and (image['width'] > image['height']) == lying:      # the picture turns with the page
                image['width'], image['height'] = image['height'], image['width']
        if path == ('footer',):                 # the space above it stays
            for key, entry in self.spaces.items():
                if key.endswith('|footer'):
                    entry[0] = value.strip()
        self._options_changed()

    def _change_part(self, part, name, value):
        self.options['parts'][part][name] = value
        self._options_changed()

    def _options_changed(self):
        self.saved = []
        self.keep.start()
        self.refresh(keep_bar=True)

    def _change_unit(self):
        self.store.unit = self.unit.currentData()
        self.keep.start()
        self._sync()

    def _reset(self):
        answer = QMessageBox.question(self, APP_NAME, f'Put all {self.name} options back to the first ones?\nYour text stays.')
        if answer == QMessageBox.StandardButton.Yes:
            kept = {name: self.options[name] for name in choices.SAVING}
            self.options.clear()
            self.options.update(choices.defaults(self.language, layout.fonts(self.language)), **kept)
            self._fonts_that_exist()
            self._options_changed()

    def _choose_folder(self):
        name = ask_folder(self, self._usual_folder())
        if name:
            self.options['folder'] = name
            self.keep.start()
            self._sync()

    def _usual_folder(self):
        return self.options['folder'] or documents()

    def _save_options(self, now=False):
        box = SaveOptions(self, self.name, self.options, self._usual_folder(), now, self._days())
        if box.exec() != QDialog.DialogCode.Accepted:
            return False
        self.options.update(box.values())
        self.keep.start()
        self._sync()
        return True

    def _sync(self):
        """Show the options in the controls."""
        scale = choices.UNITS[self.store.unit]
        self.unit.show_value(self.store.unit)
        for control, path in self.bound:
            value = self.options
            for name in path:
                value = value[name]
            if control in self.lengths:
                value /= scale
            with QSignalBlocker(control):
                if isinstance(control, Number):
                    if control in self.lengths:
                        control.setSingleStep({'inches': .05, 'cm': .1, 'mm': 1}[self.store.unit])
                    control.setValue(value)
                elif isinstance(control, Choice):
                    control.show_value(value)
                elif isinstance(control, QCheckBox):
                    control.setChecked(value)
                elif control.text() != value:
                    control.setText(value)
        custom = self.options['page'] == choices.CUSTOM
        self.wide.setEnabled(custom)
        self.high.setEnabled(custom)
        self.same.setEnabled(self.options['fill'])
        self.points.setEnabled(not self.options['fill'])
        if self.options['fill'] and self.pages:
            with QSignalBlocker(self.points):
                self.points.setValue(self.pages[self.day].size)
        for name, field in (('lines', self.own_lines), ('topics', self.own_topics)):
            field.setEnabled(not self.options[f'auto_{name}'])
            if self.options[f'auto_{name}'] and self.pages:
                with QSignalBlocker(field):
                    field.setValue(round(self.pages[self.day].lines if name == 'lines' else self.pages[self.day].gap))
        self.closest.setEnabled(self.options['auto_lines'])
        for editor in (*self.editors, self.bar_editor):
            editor.show_values(self.options)
        if self.bar_editor.part in choices.GAPS:
            with QSignalBlocker(self.bar_gap):
                self.bar_gap.setValue(self.options['gaps'][self.bar_editor.part])
        own = self.options['folders']
        self.folder.setText('Each kind of file has its own folder' if all(own.values()) else self._usual_folder())
        self.change_folder.setEnabled(not all(own.values()))
        for kind, button in self.save_buttons.items():
            button.setToolTip(f'Saves straight into {own[kind]}' if own[kind] else self.about_buttons[kind])
        together = '\n'.join(f'{choices.KINDS[kind]}: {own[kind]}' for kind in self._together())
        self.save_several.setToolTip(f'Saves all of these with one click:\n{together}\n\nChange them in “File save options…”.'
                                     if together else 'Saves PDF, Word, JPEG and WhatsApp with one click, each into its own folder')

    def _together(self):
        """The kinds of file that are saved with one click. None, as long as one of them has no folder."""
        kinds = [kind for kind, on in self.options['several'].items() if on]
        return kinds if all(self.options['folders'][kind] for kind in kinds) else []

    # ---------------------------------------------------------------- showing

    def _show_left(self, number):
        self.stack.setCurrentIndex(number)
        with QSignalBlocker(self.more):
            self.more.setChecked(number == 2)
        self.left_group.setExclusive(False)     # with the options open, neither of the two is lit
        self.show_text.setChecked(number == 0)
        self.show_found.setChecked(number == 1)
        self.left_group.setExclusive(True)
        if number == 1:
            self._fill_found()

    def _fill_found(self):
        rows = [(day, n, block) for day in self.week.days for n, block in enumerate(day.blocks)]
        self.found.setRowCount(0)
        self.found_items = []
        self.found.setRowCount(len(rows) + len(self.week.days))
        row = 0
        bold = self.found.font()
        bold.setBold(True)
        for day, number, block in rows:
            if number == 0:
                self.found.setSpan(row, 0, 1, 2)
                item = QTableWidgetItem(day.short)
                item.setFont(bold)
                self.found.setItem(row, 0, item)
                row += 1
            kind = Choice(murli.KINDS, 'What this paragraph is')
            kind.show_value(block.kind)
            key = f'{day.key}|{number}'
            kind.currentIndexChanged.connect(lambda _, k=key, t=block.text, c=kind: self._correct(k, t, c.currentData()))
            self.found.setCellWidget(row, 0, kind)
            item = QTableWidgetItem()
            item.setToolTip(block.text[:600])
            self.found.setItem(row, 1, item)
            self.found_items.append(item)
            row += 1
        self.found.setRowCount(row)
        self._fill_found_texts()
        self.found.setColumnWidth(0, 170)
        self.found.resizeRowsToContents()

    def _fill_found_texts(self):
        texts = [f'{label} {block.text}'.strip()[:200] for day in self.week.days
                 for label, block in zip(layout.labels_of(day, self.options), day.blocks)]
        for item, text in zip(self.found_items, texts):
            item.setText(text)

    def _correct(self, key, text, kind):
        self.kinds[key] = [text, kind]
        self._options_changed()
        self._fill_found_texts()                # a point gets its sign at once

    def refresh(self, keep_bar=False):
        """Read the text again, lay out every page, and show the result."""
        if not keep_bar:
            self._hide_bar()
        text = self.editor.toPlainText()
        self.week = murli.read(text, self.language, self.kinds, self.options['title'])
        if murli.follow(self.week.days, self.kinds, self.marks, self.breaks, self.spaces):
            self.week = murli.read(text, self.language, self.kinds, self.options['title'])
        self.week.days.sort(key=lambda day: day.date)       # typed in another order, the pages still follow the dates
        self.pages = layout.make(self.week.days, self.options, self.marks, self.language, self.breaks, self.spaces)
        self.day = max(0, min(self.day, len(self.pages) - 1))
        self._sync()
        self._fill_chips()
        if self.stack.currentIndex() == 1 and not keep_bar:
            self._fill_found()
        self._show_page()
        self._show_banner(text)
        self._say()

    def _fill_chips(self):
        while self.chips.count():
            widget = self.chips.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        days = self.week.days
        missing = self.week.missing()
        many = len(days) + len(missing) > 8
        self.many.setVisible(many)
        if many:
            self.many.fill({n: day.short for n, day in enumerate(days)})
            self.many.show_value(self.day)
            return
        shown = sorted([(day.date, n) for n, day in enumerate(days)] + [(date, -1) for date in missing])
        for date, number in shown:
            name = f'{date.day:02} {murli.MONTHS[date.month - 1]}'
            if number < 0:
                self.chips.addWidget(QLabel(name, objectName='missing', toolTip='There is no text for this date'))
                continue
            chip = QPushButton(name, checkable=True, checked=number == self.day)
            chip.setProperty('chip', 'bad' if self.pages[number].over else 'yes')
            chip.clicked.connect(lambda _, n=number: self._show_day(n))
            self.chips.addWidget(chip)

    def _show_day(self, number, move=True):
        if number is None or not 0 <= number < len(self.pages):
            return
        self.day = number
        self._hide_bar()
        self._fill_chips()
        self._sync()
        self._show_page()
        self._say()
        if move:                                # bring its text into view as well
            block = self.editor.document().findBlockByNumber(self.week.days[number].line)
            cursor = self.editor.textCursor()
            cursor.setPosition(block.position())
            self.editor.setTextCursor(cursor)
            self.editor.verticalScrollBar().setValue(block.firstLineNumber())

    def _show_page(self):
        if self.pages:
            self.view.show_page(self.pages[self.day], self.language)
        else:
            self.view.show_message('The finished page appears here')

    def _show_banner(self, text):
        found, message, button = murli.likely_language(text), '', ''
        if murli.is_old_font(text):
            message = ('This text is typed in an old font, not in Unicode. Convert it first with the Unicode Converter, '
                       'then open the Word file it makes.')
        elif found and found != self.language and len(text) > 40:
            message, button = f'This is {murli.NAMES[found]} text.', f'Move it to the {murli.NAMES[found]} tab'
        elif self.week.ignored:
            message = f'This text comes before the first date, so it is on no page: “{self.week.ignored[:90]}”'
        self.banner.setVisible(bool(message))
        self.banner_text.setText(message)
        self.banner_button.setVisible(bool(button))
        self.banner_button.setText(button)

    def _say(self, kind='', text=''):
        """The line at the bottom. Without a text it tells how the pages are."""
        if not text and self.saving:
            kind, text = 'working', self.saving['text']
        elif not text and self.saved:
            kind, text = self.saved_look
        elif not text:
            over = [page.day.short for page in self.pages if page.over]
            if over:
                kind = 'partly'
                text = f'{", ".join(over)}: the text runs past the page. Make it smaller, or tick “Fill the page”.'
            elif self.pages:
                page = self.pages[self.day]
                count = len(self.pages)
                level = self.options['levels']['h1']['plus']
                kind = 'ready'
                text = (f'{count} page{"" if count == 1 else "s"} ready. {page.day.short}: text {page.size:g} pt, '
                        f'Heading 1 {page.size + level:g} pt.')
                missing = self.week.missing()
                if missing:
                    text += f' {len(missing)} date{"" if len(missing) == 1 else "s"} missing.'
            elif self.editor.toPlainText().strip():
                kind, text = 'partly', 'No date was found. Start each day with its date, for example 28-12-26.'
        self.status.setText(text)
        set_look(self.status, 'kind', kind)
        for button in (self.open_file, self.open_folder):
            button.setVisible(bool(self.saved) and not self.saving)
        for button in (*self.save_buttons.values(), self.save_several):
            button.setEnabled(bool(self.pages) and not self.saving)

    # ---------------------------------------------------------------- clicking on the page

    def _place_bar(self, rect):
        rows = self.bar.layout()                # while the bar is hidden, Qt does not notice that its contents changed
        for row in (*(rows.itemAt(n).layout() for n in range(rows.count())), rows):
            row.invalidate()
        self.bar.adjustSize()
        corner = self.view.viewport().mapTo(self, QPoint(rect.center().x(), rect.top()))
        x = max(8, min(self.width() - self.bar.width() - 8, corner.x() - self.bar.width() // 2))
        y = corner.y() - self.bar.height() - 8
        if y < 8:
            y = corner.y() + rect.height() + 8
        self.bar.move(x, max(8, min(self.height() - self.bar.height() - 8, y)))
        self.bar.show()
        self.bar.raise_()

    def _part_clicked(self, part, rect, block, place):
        self.view.set_part(part)
        self.bar_title.setText(choices.PARTS[part])
        self.bar_title.show()
        for widget in self.bar_words:
            widget.hide()
        self.bar_editor.part = part
        self._sync()
        for widget in self.bar_editor.widgets:
            widget.setVisible(widget in self.bar_editor.used())
        for widget in (self.bar_space, self.bar_gap):
            widget.setVisible(part in choices.GAPS)
            widget.setToolTip(choices.GAPS.get(part, ''))
        self.place = block, place
        self.bar_break.setVisible(block >= 0)
        self.bar_auto.setVisible(block >= 0 and bool(self._own_breaks()))
        day = self.week.days[self.day]
        self.above = ((f'{day.key}|{block}', day.blocks[block].text) if block >= 0 else
                      (f'{day.key}|footer', self.options['footer'].strip()) if part == 'footer' else None)
        for widget in self.bar_above:
            widget.setVisible(bool(self.above))
        if self.above:
            source, points = self.spaces.get(self.above[0], ('', 0))
            with QSignalBlocker(self.bar_extra):
                self.bar_extra.setValue(points if source == self.above[1] else 0)
        if block >= 0:
            text = day.blocks[block].text
            name = text[place:].split(' ')[0]
            name = name if len(name) < 25 else name[:24] + '…'
            inside = 0 < place < len(text)
            self.bar_break.setText('Click where a new line should begin, then press Enter' if not inside else
                                   'Join with the line above  (Backspace)' if place in self._own_breaks() else
                                   f'New line from  {name}  (Enter)')
            self.bar_break.setEnabled(inside)
        self._place_bar(rect)

    def _words_selected(self, block, start, end, now, rect):
        self.view.set_part('')
        self.words = block, start, end
        self.bar_title.hide()
        for widget in (*self.bar_editor.widgets, self.bar_space, self.bar_gap, self.bar_break, self.bar_auto, *self.bar_above):
            widget.hide()
        for name, button in self.bar_styles.items():
            with QSignalBlocker(button):
                button.setChecked(now[name])
        with QSignalBlocker(self.bar_letters):
            self.bar_letters.setValue(now['letters'])
        for widget in self.bar_words:
            widget.show()
        self._place_bar(rect)

    def _hide_bar(self):
        self.bar.hide()
        self.view.set_part('')
        self.view.clear_selection()

    def _own_breaks(self):
        """Where the person made the clicked block go to a new line."""
        day = self.week.days[self.day]
        source, places = self.breaks.get(f'{day.key}|{self.place[0]}', ('', []))
        return places if source == day.blocks[self.place[0]].text else []

    def _add_space(self, points):
        """The bar stays, so that one can go on until it looks right."""
        key, text = self.above
        self.spaces.pop(key, None)
        if points:
            self.spaces[key] = [text, points]
        self._options_changed()
        if self.place[0] >= 0:
            self.view.set_caret(*self.place)

    def _break_line(self):
        self._set_breaks(sorted(set(self._own_breaks()) ^ {self.place[1]}))

    def _line_wanted(self, block, place, begin):
        self.place = block, place
        own = self._own_breaks()
        if begin and place not in own and 0 < place < len(self.week.days[self.day].blocks[block].text):
            self._set_breaks(sorted([*own, place]))
        elif not begin and place in own:
            self._set_breaks([p for p in own if p != place])

    def _set_breaks(self, places):
        day, block = self.week.days[self.day], self.place[0]
        self.breaks.pop(f'{day.key}|{block}', None)
        if places:
            self.breaks[f'{day.key}|{block}'] = [day.blocks[block].text, places]
        self._hide_bar()
        self._options_changed()
        self.view.set_caret(*self.place)        # so that Backspace undoes it at once
        self.view.setFocus()

    def _mark(self, what, value):
        """Change the selected words. The bar and the selection stay, so that one can go on until it looks right."""
        block, start, end = self.words
        day = self.week.days[self.day]
        text, key = day.blocks[block].text, f'{day.key}|{block}'
        look = next(item.look for item in self.pages[self.day].items if item.block == block)
        usual = 100 if what == 'letters' else getattr(look, what)
        source, spans = self.marks.get(key, (text, []))
        spans = spans if source == text else []
        values = [None] * len(text)             # None is like the rest
        for a, b, name, old in spans:
            if name == what:
                values[a:b] = [old] * (min(b, len(text)) - a)
        values[start:end] = [None if value == usual else value] * (end - start)
        spans, a = [span for span in spans if span[2] != what], 0
        for b in range(1, len(values) + 1):
            if b == len(values) or values[b] != values[a]:
                if values[a] is not None:
                    spans.append([a, b, what, values[a]])
                a = b
        self.marks.pop(key, None)
        if spans:
            self.marks[key] = [text, spans]
        self._options_changed()
        self.view.select(block, start, end)

    def eventFilter(self, watched, event):
        if watched in getattr(self, 'margin_fields', ()) and event.type() in (event.Type.FocusIn, event.Type.FocusOut):
            self.view.set_guides(event.type() == event.Type.FocusIn)
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._hide_bar()
        else:
            super().keyPressEvent(event)

    # ---------------------------------------------------------------- saving

    def _ready_to_save(self):
        if self.later.isActive():
            self.later.stop()
            self.refresh()
        if not self.pages or self.saving:
            return False
        self._hide_bar()
        return True

    def _days(self):
        return [page.day.date for page in self.pages]

    def _choice(self, kind):
        """The folder, the name (with marks for the dates), and whether there is a file for each day."""
        own = self.options['own_names'][kind] and self.options['names'][kind]
        return (self.options['folders'][kind] or self._usual_folder(), own or names.automatic(kind, self.name),
                kind == 'jpeg' or self.options['per_day'][kind])

    def _save_too_long(self, kinds):
        """Whether to save these, when a day may be too long for its page."""
        over = [page.day.short for page in self.pages if page.over]
        return not over or kinds == ['whatsapp'] or QMessageBox.question(
            self, APP_NAME, f'{", ".join(over)}: the text runs past the page, so the end of it will be missing or '
            'covered.\n\nSave anyway?') == QMessageBox.StandardButton.Yes

    def save(self, kind):
        if not self._ready_to_save():
            return
        days, image, plan = self._days(), self.options['image'], {kind: self._choice(kind)}
        size, straight = (image['width'], image['height']), bool(self.options['folders'][kind])
        if not straight:
            _, name, each = self._choice('pdf' if kind == 'jpeg' else kind)
            shown = names.fill(name, days)
            box = SaveBox(self, shown, self._usual_folder(), len(days), kind, each, size,
                          (self.options['width'], self.options['height']), names.titles(self._choice('jpeg')[1], days, True, 'jpeg')[0])
            if box.exec() != QDialog.DialogCode.Accepted:
                return
            folder, each, size = os.path.normpath(box.folder.text().strip()), box.each.isChecked(), box.image.pixels()
            own = {one: self._choice(one)[1] for one in choices.KINDS}
            # A name that was not touched stands for the own name of each kind. A typed one is for all of them, but never for pictures.
            typed = box.name.text().strip() != shown or own['word'].lower() == own['whatsapp'].lower()
            plan = {one: (folder, names.keep(box.name_of(one), days, each) if typed and one != 'jpeg' else own[one], each or one == 'jpeg')
                    for one in box.chosen()}
        if not self._save_too_long(list(plan)):
            return
        if not straight:
            self._remember(plan, box.always.isChecked(), box.one.isEnabled(), size)
        self.write(plan, jpeg=size if 'jpeg' in plan else None, straight=straight)

    def _remember(self, plan, always, several_days, size):
        """What was chosen in the save box. When it is not shown again, also the folder and the name."""
        for kind, (folder, name, each) in plan.items():
            self.options['folder'] = folder
            if several_days and kind != 'jpeg':
                self.options['per_day'][kind] = each
            if always:
                self.options['folders'][kind] = folder
                if name != self._choice(kind)[1]:
                    self.options['own_names'][kind], self.options['names'][kind] = name != names.automatic(kind, self.name), name
        if 'jpeg' in plan:
            self.options['image'] = dict(zip(('width', 'height'), size))
        self.keep.start()
        self._sync()

    def _save_several(self):
        """Everything that is ticked in the file save options, each in its own way. The first time, that is chosen."""
        if not self._ready_to_save() or not (self._together() or self._save_options(now=True)):
            return
        plan, image = {kind: self._choice(kind) for kind in self._together()}, self.options['image']
        if self._save_too_long(list(plan)):
            self.write(plan, jpeg=(image['width'], image['height']) if 'jpeg' in plan else None, straight=True)

    def write(self, plan, jpeg=None, existing='', straight=False):
        """Make the files in a temporary folder first, and only then put the finished ones in place.
        `plan` has for each kind its folder, its name and whether there is a file for each day, as _choice gives them.
        `jpeg` is the width and height of the pictures. `straight`: the folders come from the file save options."""
        days, work = self._days(), Path(tempfile.mkdtemp(dir=self.temporary))
        places, sets = {}, {}
        for kind in (kind for kind in choices.KINDS if kind in plan):
            folder, name, each = plan[kind]
            titles = names.titles(name, days, each, kind)
            places[kind] = Path(folder)
            sets[kind] = list(zip(titles, [self.pages] if len(titles) == 1 else [[page] for page in self.pages]))
            (work / kind).mkdir()               # a Word and a WhatsApp file may have the same name
        files = [(kind, title) for kind, own in sets.items() for title, _ in own]
        self.saving = {'places': places, 'straight': straight, 'work': work, 'sets': sets, 'jpeg': jpeg, 'files': files, 'jobs': [],
                       'lost': [], 'note': '', 'existing': existing, 'text': 'Making the files…', 'options': choices.copy_of(self.options)}
        self.saved = []
        self._say()
        self._start(lambda: self._look(places, files), self._make)

    @staticmethod
    def _look(places, files):
        """The folders that cannot be reached, and the files that are already there."""
        gone = []
        for folder in dict.fromkeys(places.values()):
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError:
                gone.append(folder)
        return gone, [title + ENDS[kind] for kind, title in files
                      if places[kind] not in gone and (places[kind] / (title + ENDS[kind])).exists()]

    def _make(self, found, error):
        job = self.saving
        gone, there = (list(dict.fromkeys(job['places'].values())), []) if error else found
        for folder in gone:
            if not self._leave_out([kind for kind, place in job['places'].items() if place == folder],
                                   f'The folder cannot be reached: {folder}. '
                                   f'Choose another one with {"File save options…" if job["straight"] else "Change…"}.'):
                return
        if there and not job['existing']:
            job['existing'] = self._ask_existing(there)
            if not job['existing']:
                self._finish_saving('ready', 'Nothing was saved.')
                return
        job['steps'] = self._steps(job)
        self._next_step()

    def _leave_out(self, kinds, why):
        """Go on without these kinds of file. False when there is nothing else to save."""
        job = self.saving
        job['files'] = [(kind, title) for kind, title in job['files'] if kind not in kinds]
        job['lost'].append(f'{listed([choices.KINDS[kind] for kind in kinds])} not saved. {why}' if len(job['places']) > 1 else why)
        if not job['files']:
            self._finish_saving('failed', ' '.join(job['lost']))
        return bool(job['files'])

    def _steps(self, job):
        """Make one file after the other, and stop after each with what is being made next."""
        language, options = self.language, job['options']

        def files(wanted):
            for title, pages in job['sets'][wanted] if any(kind == wanted for kind, _ in job['files']) else ():
                yield title, pages, self._made(job, wanted, title)
        for title, pages, file in files('pdf'):
            yield 'Making the PDF…'
            file.write_bytes(pdffile.make(pages, language, title))
        for number, (title, (page,), file) in enumerate(files('jpeg'), 1):
            yield f'Making picture {number} of {len(job["sets"]["jpeg"])}…'
            file.write_bytes(picture.make(page, language, *job['jpeg']))
        for title, pages, file in files('whatsapp'):
            whatsapp.build(pages, options, language, title, file)
        job['jobs'] = [(wordfile.describe(pages, options, language, title), file) for title, pages, file in files('word')]

    @staticmethod
    def _made(job, kind, title):
        return job['work'] / kind / f'{title}{ENDS[kind]}'

    def _next_step(self):
        """The window gets a moment between two files, so that it does not stand still while big pictures are made."""
        job = self.saving
        if self.closed or not job:
            return
        try:
            job['text'] = next(job['steps'])
        except StopIteration:
            if job['jobs']:
                self._start_word(wordfile.word_is_installed())
            else:
                self._deliver()
        except Exception as problem:
            self._finish_saving('failed', f'The files could not be made. ({type(problem).__name__}: {problem})')
        else:
            self._say()
            QTimer.singleShot(0, self, self._next_step)

    def _ask_existing(self, there):
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText('This file already exists' if len(there) == 1 else f'{len(there)} of these files already exist')
        more = f'\nand {len(there) - 6} more' if len(there) > 6 else ''
        box.setInformativeText('\n'.join(there[:6]) + more + '\n\n“Keep both” saves the new file with a number after its name.')
        keep = box.addButton('Keep both', QMessageBox.ButtonRole.AcceptRole)
        replace = box.addButton('Replace', QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(keep)
        box.exec()
        return {keep: 'keep', replace: 'replace'}.get(box.clickedButton(), '')

    def _start_word(self, check):
        job = self.saving
        job['text'] = 'Making the Word file. Word is checking that each day fits on one page…' if check else 'Making the Word file…'
        self._say()
        try:
            job['process'] = wordfile.start(job['jobs'], job['work'], check)
        except OSError as problem:
            if self._leave_out(['word'], f'The Word file could not be made. ({problem})'):
                self._deliver()
            return
        job['check'], job['began'] = check, time.monotonic()
        self.watch.start()

    def _watch_word(self):
        job = self.saving
        code = job['process'].poll()
        late = time.monotonic() - job['began'] > WORD_SECONDS + SECONDS_PER_FILE * len(job['jobs'])
        if code is None and not late:
            return
        self.watch.stop()
        if code is None:
            job['process'].kill()               # Word is stuck; write the file without it
        if job['check'] and code not in (wordfile.CHECKED, wordfile.NOT_CHECKED, wordfile.TOO_LONG):
            self._start_word(False)
            return
        if code in (wordfile.CHECKED, wordfile.NOT_CHECKED, wordfile.TOO_LONG) and all(p.exists() for _, p in job['jobs']):
            job['note'] = {wordfile.NOT_CHECKED: 'Word could not check the pages, so look at the Word file once.',
                           wordfile.TOO_LONG: 'In Word, a day needs more than one page. Make the text a little smaller.'}.get(code, '')
            self._deliver()
        elif self._leave_out(['word'], 'The Word file could not be made.'):
            self._deliver()

    def _deliver(self):
        job = self.saving

        def work():
            """What was saved and what was not. One file that cannot be saved does not stop the others."""
            saved, failed = [], {}
            for kind, title in job['files']:
                if kind in failed and not isinstance(failed[kind], PermissionError):
                    continue                    # the folder is gone or full, so do not wait for it again and again
                folder, end, number = job['places'][kind], ENDS[kind], 2
                target = folder / f'{title}{end}'
                try:
                    while job['existing'] != 'replace' and target.exists():
                        target = folder / f'{title} ({number}){end}'
                        number += 1
                    # First beside the target, so that a broken connection never leaves half a file.
                    fresh = target.with_name(f'~{target.name}.new')
                    try:
                        shutil.copyfile(self._made(job, kind, title), fresh)
                        os.replace(fresh, target)
                    finally:
                        fresh.unlink(missing_ok=True)
                except OSError as problem:
                    failed[kind] = problem
                    if isinstance(problem, PermissionError):
                        locked.append(target.name)
                else:
                    saved.append((kind, target))
            return saved, failed

        def finished(result, error):
            saved, failed = result if result else ([], dict.fromkeys(job['places'], error))
            lost = list(job['lost'])
            if locked:
                more = f' and {len(locked) - 1} more' if len(locked) > 1 else ''
                lost.append(f'{locked[0]}{more} not saved: open in another program, or the folder is protected. '
                            'Close it, then save again.')
            for kind, problem in failed.items():
                if not isinstance(problem, PermissionError):
                    lost.append(f'{choices.KINDS[kind]} could not be saved in {job["places"][kind]}. ({problem})')
            if saved:
                self.saved = saved
                kinds = list(dict.fromkeys(choices.KINDS[kind] for kind, _ in saved))
                folders = list(dict.fromkeys(path.parent for _, path in saved))
                what = listed([path.name for _, path in saved]) if len(saved) < 3 else f'{len(saved)} files'
                if len(kinds) > 1:
                    what = f'{listed(kinds)}: {len(saved)} files' + (f' in {len(folders)} folders' if len(folders) > 1 else '')
                notes = [note for note in (f'✓ Saved {what}.', *lost, job['note']) if note]
                self._finish_saving('partly' if len(notes) > 1 else 'done', ' '.join(notes))
                for folder in folders if self.options['open_after'] else ():
                    self._open(folder)
            else:
                self._finish_saving('failed', ' '.join(lost))
        locked = []
        self._start(work, finished)

    def _finish_saving(self, kind, text):
        shutil.rmtree(self.saving['work'], ignore_errors=True)
        self.saving = None
        self.saved_look = kind, text
        self._say(kind, text)

    def _start(self, work, finished):
        def done(result, error):
            self.tasks.discard(task)
            if not self.closed:
                finished(result, error)
        task = Task(work, done)
        self.tasks.add(task)                    # keeps it alive until its result has arrived
        QThreadPool.globalInstance().start(task)

    def _saved_places(self, folders):
        """{folder or file: [kind…]} of what was just saved. Of several files of one kind, the first."""
        first, places = {}, {}
        for kind, path in self.saved:
            first.setdefault(kind, path)
        for kind, path in first.items():
            places.setdefault(path.parent if folders else path, []).append(choices.KINDS[kind])
        return places

    def _open_saved(self, button, folders):
        """When there is more than one to open, a small menu asks which."""
        places = self._saved_places(folders)
        if len(places) == 1:
            self._open(*places)
            return
        menu = QMenu(button)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for path, kinds in places.items():
            text = f'{listed(kinds)}: {path if folders else path.name}'.replace('&', '&&')
            menu.addAction(text).triggered.connect(lambda _=False, path=path: self._open(path))
        menu.popup(button.mapToGlobal(QPoint(0, -menu.sizeHint().height())))

    def _open(self, path):
        try:
            os.startfile(path)
        except OSError:
            QMessageBox.warning(self, APP_NAME, f'Windows could not open this:\n{path}')


class MainWindow(QMainWindow):
    def __init__(self, store=None):
        super().__init__()
        self.store = store or choices.Store(fonts=layout.fonts)
        self.temporary = Path(tempfile.mkdtemp(prefix='murli-notice-board-'))
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.resize(1240, 860)
        self.setMinimumSize(1120, 620)
        self.tabs = QTabWidget(documentMode=True)
        self.pages = {}
        for language in (murli.HINDI, murli.TELUGU):
            page = self.pages[language] = LanguagePage(language, self.store, self.temporary)
            page.moved.connect(self._move)
            page.full_read.connect(self._full_read)
            page.editor.setAcceptDrops(False)   # the whole window takes files
            self.tabs.addTab(page, TAB_TITLES[language])
        self.setCentralWidget(self.tabs)
        self.help, self.ending, self.again, self.waiting = None, False, False, False
        self.updates = updates.Updates(VERSION, parent=self)
        self._corner()
        self.updates.changed.connect(self._show_news)
        self.updates.looked.connect(self._looked)
        QApplication.instance().commitDataRequest.connect(self._windows_ends)
        self.look_again = QTimer(self, interval=updates.LOOK_AGAIN * 1000)
        self.look_again.timeout.connect(self._look)
        if updates.can_install():
            self.look_again.start()
            QTimer.singleShot(updates.FIRST_LOOK * 1000, self, self._look)
        self.tabs.setCurrentWidget(self.pages[self.store.language])
        self.tabs.currentChanged.connect(self._tab_changed)
        if self.store.window:
            self.restoreGeometry(QByteArray.fromBase64(self.store.window.encode()))

    def _corner(self):
        """The version, the help and new versions, at the top right."""
        menu = self.menu = QMenu(self)
        how = menu.addAction('How to use this app')
        how.setShortcut('F1')
        how.triggered.connect(self._show_help)
        self.addAction(how)                     # so that F1 works while the menu is closed
        menu.addSeparator()
        menu.addAction('Look for a new version').triggered.connect(self._look_now)
        for name, text in (('look', 'Look for new versions by itself'), ('install', 'Install a new version when the app closes')):
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(self.store.updates[name])
            action.toggled.connect(lambda on, name=name: self._update_option(name, on))
        menu.addSeparator()
        menu.addAction('About this app').triggered.connect(self._about)
        self.news, button = QPushButton(visible=False), QPushButton('Help')
        self.news.setProperty('main', 'news')
        self.news.clicked.connect(self._new_version)
        button.setProperty('main', 'corner')
        button.setMenu(menu)
        corner = QWidget()
        line = QHBoxLayout(corner)
        line.setContentsMargins(0, 2, 16, 2)
        line.setSpacing(12)
        for widget in (self.news, QLabel(f'Version {VERSION}', objectName='quiet'), button):
            line.addWidget(widget)
        self.tabs.setCornerWidget(corner)

    def _show_help(self):
        if not self.help:
            self.help = Help()
        self.help.show()
        self.help.raise_()
        self.help.activateWindow()

    def _about(self):
        box = QMessageBox(self)
        box.setWindowTitle('About this app')
        box.setIconPixmap(self.windowIcon().pixmap(48, 48))
        box.setText(f'<b>{APP_NAME}</b><br>Version {VERSION}')
        box.setInformativeText('Turns a week of Unicode Telugu or Hindi Murli text into notice board pages.\n\n'
                               'Free and open source, under the MIT licence. Made with Python, Qt (PySide6), python-docx and pypdf; '
                               'their licences are in the folder of the app.')
        page = box.addButton('Open its page on GitHub', QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Close))
        box.exec()
        if box.clickedButton() is page:
            QDesktopServices.openUrl(QUrl(updates.PAGE))

    # ---------------------------------------------------------------- new versions

    def _windows_ends(self, _):
        self.ending = True                      # Windows shuts down: no time to install anything

    def _update_option(self, name, on):
        self.store.updates[name] = on
        self.store.save()
        if on:
            self._look()

    def _look(self):
        if self.store.updates['look'] and updates.can_install():
            self.updates.look()

    def _look_now(self):
        if self.updates.found:
            self._new_version()
        else:
            self.updates.look(asked=True)

    def _looked(self, asked):
        found = self.updates.found
        if found and updates.can_install() and (self.waiting or self.store.updates['install']):
            self.updates.fetch()
        if not asked:
            return
        if found:
            self._new_version()
        elif self.updates.problem:
            QMessageBox.warning(self, APP_NAME, self.updates.problem)
        else:
            QMessageBox.information(self, APP_NAME, f'You have the newest version: {VERSION}.')

    def _show_news(self):
        found = self.updates.found
        self.news.setVisible(bool(found))
        if found:
            self.news.setText(f'Getting version {found.text}… {self.updates.percent}%' if self.waiting and self.updates.percent is not None
                              else f'New version {found.text}')
        if self.waiting and self.updates.file:
            self._install()
        elif self.waiting and self.updates.problem:
            self.waiting = False
            QMessageBox.warning(self, APP_NAME, self.updates.problem)

    def _new_version(self):
        found = self.updates.found
        if NewVersion(self, found, updates.can_install() and self.store.updates['install']).exec() != QDialog.DialogCode.Accepted:
            return
        if not updates.can_install():           # not put here by Setup, so Setup cannot replace it
            QDesktopServices.openUrl(QUrl(f'{updates.PAGE}/releases/latest'))
            return
        self.waiting = True
        if self.updates.file:
            self._install()
        else:
            self.updates.fetch()
            self._show_news()

    def _install(self):
        self.waiting, self.again = False, True
        self.close()
        self.again = False                      # when the person did not want to close after all

    def _tab_changed(self):
        page = self.tabs.currentWidget()
        self.store.language = page.language
        page._hide_bar()
        page._sync()                            # the unit may have changed in the other tab

    def _move(self, language, text):
        self.tabs.setCurrentWidget(self.pages[language])
        self.pages[language].set_text(text)

    def _full_read(self, result):
        """Put the days on the page of their own language, whichever tab the files were given to."""
        given, problems = result
        languages, used = {one.language for one in given}, []
        for language in languages:
            page, own = self.pages[language], [one for one in given if one.language == language]
            first = own[0].date
            page.set_text(fullmurli.combine(own, page.editor.toPlainText(), language))
            page._show_day(next(n for n, day in enumerate(page.week.days) if day.date == first))
            used += own
            if self.tabs.currentWidget().language not in languages:
                self.tabs.setCurrentWidget(page)
        used.sort(key=lambda one: one.date)
        stayed = sorted({one.date for one in given if one not in used})
        self.tabs.currentWidget()._say(*fullmurli.report(used, problems, stayed))

    def open_files(self, names):
        if len(names) > 1:
            self.tabs.currentWidget().read_full(names)
        elif names and os.path.isdir(names[0]):
            self.tabs.currentWidget().look_in(names[0])
        elif names:
            self.tabs.currentWidget().open_text(names[0])

    def _dropped(self, event):
        names = [url.toLocalFile() for url in event.mimeData().urls()]
        files = [name for name in names if name.lower().endswith(murli.READS)]
        return files or [name for name in names if name and os.path.isdir(name)][:1]

    def dragEnterEvent(self, event):
        if self._dropped(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        event.acceptProposedAction()
        self.open_files(self._dropped(event))

    def closeEvent(self, event):
        pages = list(self.pages.values())
        if any(page.saving for page in pages) and QMessageBox.question(
                self, APP_NAME, 'A file is still being saved. Stop and close?') != QMessageBox.StandardButton.Yes:
            event.ignore()
            return
        self.look_again.stop()
        self.updates.stop()
        if self.help:
            self.help.close()
        for page in pages:
            page.closed = True
            for timer in (page.later, page.keep, page.watch):
                timer.stop()
        self.store.window = bytes(self.saveGeometry().toBase64()).decode()
        self.store.save()
        self.hide()
        QThreadPool.globalInstance().waitForDone(20000)     # lets a file being copied finish
        for page in pages:
            if page.saving and page.saving.get('process'):  # lets Word close itself properly
                try:
                    page.saving['process'].wait(20)
                except Exception:
                    pass
        shutil.rmtree(self.temporary, ignore_errors=True)
        if updates.can_install() and not self.ending and (self.again or self.store.updates['install']):
            self.updates.install(self.again)
        event.accept()


def prepare(app):
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name('icon.ico'))))
    app.setStyleSheet(STYLE)


def use_right_fonts():
    """Windows' own font engine mixes up normal and bold letters in a PDF, so the whole app uses
    the other one. The preview and the PDF are then drawn in the same way. Call before QApplication."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'windows:fontengine=freetype')


def open_window():
    """The window of this app that is on the screen already, or None."""
    user, found = ctypes.WinDLL('user32'), []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def look(handle, _):
        title, kind = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(200)
        user.GetWindowTextW(ctypes.c_void_p(handle), title, 200)
        user.GetClassNameW(ctypes.c_void_p(handle), kind, 200)
        if title.value == APP_NAME and kind.value.startswith('Qt') and user.IsWindowVisible(ctypes.c_void_p(handle)):
            found.append(handle)
        return True
    user.EnumWindows(look, None)
    return found[0] if found else None


def is_first(name=f'{APP_NAME} is open', seconds=25):
    """False when the app is open already; its window then comes to the front. Two at once would
    overwrite each other's saved text. One that is just closing may still be saving, so wait for it."""
    kernel, user = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('user32')
    kernel.CreateMutexW.restype = ctypes.c_void_p
    end = time.monotonic() + seconds
    while True:
        mutex = ctypes.c_void_p(kernel.CreateMutexW(None, False, name))     # Windows frees it when the app ends
        if ctypes.get_last_error() != 183:      # it did not exist yet
            return True
        kernel.CloseHandle(mutex)
        window = open_window()
        if window:
            if user.IsIconic(ctypes.c_void_p(window)):
                user.ShowWindow(ctypes.c_void_p(window), 9)
            user.SetForegroundWindow(ctypes.c_void_p(window))
            return False
        if time.monotonic() > end:
            return True
        time.sleep(.2)


def show(arguments):
    if not is_first():
        return 0
    use_right_fonts()
    app = QApplication(sys.argv[:1])
    prepare(app)
    window = MainWindow()
    window.show()
    if arguments:
        QTimer.singleShot(0, lambda: window.open_files(arguments))
    return app.exec()
