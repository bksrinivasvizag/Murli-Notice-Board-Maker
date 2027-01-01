"""The window, used as a person would."""
import json
import os
import re
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import common
from PySide6.QtCore import QEventLoop, QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

import murli
import names
import options
import page as layout
import window

app = QApplication.instance() or QApplication([])
window.prepare(app)


class Window(unittest.TestCase):
    def setUp(self):
        self.folder = common.folder(self)
        self.state = self.folder / 'state' / 'saved.json'
        self.state.parent.mkdir()
        self.window = self.open()

    def open(self):
        made = window.MainWindow(options.Store(self.state))
        made.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        made.show()
        self.addCleanup(made.close)
        return made

    def load(self, language):
        self.window.open_files([str(common.FILES[language])])
        page = self.window.tabs.currentWidget()
        page.options['folder'] = str(self.folder)
        return page

    def item(self, page, part):
        return next(i for i in page.pages[page.day].items if i.part == part)

    def at(self, page, item, across=.5):
        sheet, scale = page.view._sheet(), page.view._scale()
        return QPoint(int(sheet.left() + (item.rect.x() + item.rect.width() * across) * scale),
                      int(sheet.top() + (item.top + item.step / 2) * scale))

    def save(self, page, pdf, word, each=False, existing='', whatsapp=False, jpeg=None, folder=None):
        named = {'pdf': 'Week', 'word': 'Week', 'jpeg': names.FULL, 'whatsapp': 'Week WhatsApp'}
        wanted = {'pdf': pdf, 'word': word, 'jpeg': jpeg, 'whatsapp': whatsapp}
        page.write({kind: (folder or str(self.folder), named[kind], each or kind == 'jpeg') for kind in named if wanted[kind]}, jpeg, existing)
        return self.wait(page)

    def test_files_open_in_their_own_tab(self):
        for language in common.FILES:
            page = self.load(language)
            self.assertEqual([page.language, len(page.pages), page.chips.count()], [language, 7, 7])

    def test_click_a_heading(self):
        page = self.load(murli.TELUGU)
        QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, 'main')))
        self.assertTrue(page.bar.isVisible())
        page.bar_editor.level.setCurrentIndex(page.bar_editor.level.findData('h3'))
        page.bar_editor.underline.click()
        self.assertEqual([page.options['parts']['main']['level'], self.item(page, 'main').look.underline], ['h3', True])
        self.assertTrue(page.bar.isVisible())
        QTest.keyClick(page, Qt.Key.Key_Escape)
        self.assertFalse(page.bar.isVisible())

    def test_click_a_number_to_change_its_space(self):
        page = self.load(murli.TELUGU)
        QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, 'main')))
        self.assertTrue(page.bar_gap.isHidden())
        QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, 'point'), .2))
        self.assertFalse(page.bar_gap.isHidden())
        self.assertEqual(page.bar_gap.value(), page.options['gaps']['point'])
        before = [i.x for i in page.pages[0].items if i.part == 'point' and i.beside][0]
        page.bar_gap.setValue(page.bar_gap.value() + 20)
        after = [i.x for i in page.pages[0].items if i.part == 'point' and i.beside][0]
        self.assertAlmostEqual(after - before, 20, delta=1)

    def test_choose_where_a_heading_breaks(self):
        page = self.load(murli.TELUGU)

        def click(number, across):
            item = self.item(page, 'center')
            line = item.layout.lineAt(number)
            box = line.naturalTextRect()
            sheet, scale = page.view._sheet(), page.view._scale()
            x = item.x + (box.left() + box.width() * across) / layout.UNIT
            QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(
                int(sheet.left() + x * scale), int(sheet.top() + (item.top + item.step * (number + .5)) * scale)))
        first = self.item(page, 'center').text
        click(0, .01)
        self.assertFalse(page.bar_break.isEnabled())            # the first word already begins a line
        click(0, .6)
        word = page.place[1]
        self.assertTrue(page.bar_break.isEnabled() and page.bar_auto.isHidden())
        page.bar_break.click()
        item = self.item(page, 'center')
        self.assertEqual(item.layout.lineAt(1).textStart(), word)
        self.assertEqual(item.text.count(layout.BREAK), 1)
        click(1, .01)
        self.assertEqual(page.place[1], word)
        self.assertIn('Join', page.bar_break.text())
        page.store.save()
        self.assertEqual(options.Store(self.state).breaks[murli.TELUGU], page.breaks)
        page.bar_auto.click()
        self.assertEqual([self.item(page, 'center').text, page.breaks], [first, {}])

    def test_enter_and_backspace_in_normal_text(self):
        for language, part in ((murli.TELUGU, 'body'), (murli.HINDI, 'point')):
            page = self.load(language)
            number = next(n for n, i in enumerate(page.pages[0].items) if i.part == part and i.block is not None)
            usual = [i.text for i in page.pages[0].items]
            QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, page.pages[0].items[number], .5))
            place = page.view.caret[1]
            QTest.keyClick(page.view, Qt.Key.Key_Return)
            item = page.pages[0].items[number]
            self.assertEqual([item.text[place - 1], item.layout.lineForTextPosition(place).textStart()], [layout.BREAK, place])
            self.assertFalse(page.bar.isVisible())
            QTest.keyClick(page.view, Qt.Key.Key_Right)
            QTest.keyClick(page.view, Qt.Key.Key_Return)
            self.assertEqual(page.pages[0].items[number].text.count(layout.BREAK), 2)
            QTest.keyClick(page.view, Qt.Key.Key_Backspace)
            QTest.keyClick(page.view, Qt.Key.Key_Left)
            QTest.keyClick(page.view, Qt.Key.Key_Backspace)
            self.assertEqual([[i.text for i in page.pages[0].items], page.breaks], [usual, {}])

    def test_the_bar_is_as_wide_as_its_contents(self):
        page = self.load(murli.TELUGU)
        for part in ('center', 'point', 'title', 'main', 'footer', 'body', 'info', 'label', 'center'):
            QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, part), .3))
            size = page.bar.size()
            QTest.qWait(5)
            page.bar.layout().activate()
            self.assertEqual((page.bar.isVisible(), size), (True, page.bar.sizeHint()), part)

    def test_corrected_text_keeps_the_changed_words(self):
        page = self.load(murli.TELUGU)
        item = next(i for i in page.pages[0].items if i.part == 'body' and i.block == 7)
        start, end = item.text.index(' ') + 1, item.text.index(' ', 30)
        page.words = item.block, start, end
        page._mark('bold', True)
        cursor = page.editor.textCursor()
        cursor.setPosition(page.editor.toPlainText().index('\n') + 1)
        cursor.insertText('ముందు ఒక కొత్త పేరా\n')
        cursor.setPosition(page.editor.toPlainText().index(item.text) + len(item.text))
        cursor.insertText(' కూడా')
        page.refresh()
        now = next(i for i in page.pages[0].items if i.spans)
        self.assertEqual((now.block, now.text[start:end], now.spans), (8, item.text[start:end], ((start, end, 'bold', True),)))

    def test_pages_follow_the_dates(self):
        page = self.window.pages[murli.TELUGU]
        page.set_text('29-12-26\nరెండవ రోజు\n28-12-26\nమొదటి రోజు')
        self.assertEqual(([one.day.short for one in page.pages], page.week.span()), (['28 Dec', '29 Dec'], '28 Dec - 29 Dec'))

    def test_a_page_size_of_ones_own(self):
        page = self.load(murli.TELUGU)
        page.size.setCurrentIndex(page.size.findData(options.CUSTOM))
        page.wide.setValue(17)
        page.high.setValue(11)
        self.assertEqual((page.wide.value(), page.high.value(), page.turn.currentData()), (17, 11, True))
        self.assertEqual(page.options['image'], {'width': 1920, 'height': 1080})
        page.turn.setCurrentIndex(page.turn.findData(False))
        self.assertEqual((page.wide.value(), page.high.value(), page.options['image']['height']), (11, 17, 1920))

    def test_names_and_folders_that_cannot_be_used(self):
        page = self.load(murli.TELUGU)
        for name, folder, good in (('Week', str(self.folder), True), ('Week', 'Murli', False), ('Week', '', False),
                                   ('a/b', str(self.folder), False), ('a' * 200, str(self.folder), False)):
            box = window.SaveBox(page, name, folder, 7, 'pdf', False)
            box._finish()
            self.assertEqual((box.result() == 1, bool(box.problem.text())), (good, not good), (name, folder))

    def test_make_a_word_bold_and_normal_again(self):
        page = self.load(murli.HINDI)
        for wanted in (1, 0):
            body = self.item(page, 'body')
            QTest.mouseDClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, body, .3))
            _, start, end = page.view.selection
            self.assertNotIn(' ', body.text[start:end])
            page.bar_styles['bold'].click()
            self.assertEqual(len(self.item(page, 'body').spans), wanted)
        self.assertEqual(page.marks, {})

    def test_change_selected_words(self):
        page = self.load(murli.TELUGU)
        body = self.item(page, 'body')
        QTest.mouseDClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, body, .3))
        _, start, end = page.view.selection
        for name in ('italic', 'underline'):
            page.bar_styles[name].click()
        for _ in range(3):
            QTest.mouseClick(page.bar_spacing[1], Qt.MouseButton.LeftButton)
        self.assertEqual(self.item(page, 'body').spans, ((start, end, 'italic', True), (start, end, 'underline', True), (start, end, 'letters', 97)))
        self.assertEqual([page.bar.isVisible(), page.view.selection[1:], page.bar_letters.value()], [True, (start, end), 97])
        page._hide_bar()
        QTest.mouseDClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, 'body'), .3))
        self.assertEqual([button.isChecked() for button in page.bar_styles.values()], [False, True, True])
        for name in ('italic', 'underline'):
            page.bar_styles[name].click()
        page.bar_letters.setValue(100)
        self.assertEqual(page.marks, {})

    def test_bold_words_from_before(self):
        self.state.write_text(json.dumps({'telugu': {'marks': {'2026-12-28|1': ['x', [[0, 1, True]]]}}}), 'utf-8')
        self.assertEqual(options.Store(self.state).marks[murli.TELUGU], {'2026-12-28|1': ['x', [[0, 1, 'bold', True]]]})

    def test_space_between_lines_and_topics(self):
        page = self.load(murli.TELUGU)
        before = {one.size for one in page.pages}
        self.assertFalse(page.own_lines.isEnabled() or page.own_topics.isEnabled())
        for name, field in (('lines', page.own_lines), ('topics', page.own_topics)):
            next(c for c, path in page.bound if path == (f'auto_{name}',)).click()
            self.assertTrue(field.isEnabled())
        self.assertEqual({one.size for one in page.pages}, before)          # nothing gets smaller only by that
        page.own_topics.setValue(30)
        page.own_lines.setValue(130)
        self.assertEqual({(round(one.lines), one.gap) for one in page.pages}, {(130, 30)})
        self.assertFalse(page.closest.isEnabled())

    def test_more_space_at_one_place(self):
        page = self.load(murli.TELUGU)
        for part, name in (('section', '|'), ('footer', '|footer')):
            QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, part)))
            self.assertTrue(page.bar_extra.isVisible())
            for _ in range(4):
                QTest.mouseClick(page.bar_above[3], Qt.MouseButton.LeftButton)
            self.assertEqual([self.item(page, part).extra, page.bar.isVisible()], [8, True])
            self.assertTrue(any(name in key for key in page.spaces))
            page.bar_extra.setValue(0)
            self.assertEqual(page.spaces, {})
            page._hide_bar()

    def test_everything_is_remembered(self):
        page = self.load(murli.HINDI)
        page.size.setCurrentIndex(page.size.findData('A4'))
        self.window.close()
        page = self.open().tabs.currentWidget()
        self.assertEqual([page.language, page.options['page'], len(page.pages)], [murli.HINDI, 'A4', 7])

    def test_save_pdf(self):
        page = self.load(murli.TELUGU)
        self.assertEqual(self.save(page, True, False), 'done')
        self.assertEqual(self.save(page, True, False, existing='keep'), 'done')
        self.assertEqual(self.save(page, True, False, True), 'done')
        names = sorted(f.name for f in self.folder.glob('*.*'))
        self.assertEqual(len(names), 9)
        self.assertIn('Week (2).pdf', names)

    def test_save_whatsapp(self):
        page = self.load(murli.TELUGU)
        self.assertEqual(self.save(page, True, False, whatsapp=True), 'done')
        self.assertEqual(sorted(f.name for f in self.folder.glob('*.*')), ['Week WhatsApp.docx', 'Week.pdf'])
        box = window.SaveBox(page, 'x', str(self.folder), 7, 'whatsapp', False)
        self.assertEqual([box.pdf.isChecked(), box.word.isChecked(), box.whatsapp.isChecked()], [False, False, True])

    def test_save_jpeg(self):
        page = self.load(murli.TELUGU)
        self.assertEqual(self.save(page, True, False, jpeg=(1080, 1920)), 'done')
        pictures = sorted(self.folder.glob('*.jpg'))
        self.assertEqual([len(pictures), len(list(self.folder.glob('*.pdf')))], [7, 1])
        for file in pictures:
            image = QImage(str(file))
            self.assertEqual([image.width(), image.height()], [1080, 1920])
            self.assertEqual(image.pixelColor(2, 2).name(), '#ffffff')
        self.assertEqual(self.save(page, False, False, jpeg=(300, 500), existing='replace'), 'done')
        self.assertEqual([len(list(self.folder.glob('*.jpg'))), QImage(str(pictures[0])).width()], [7, 300])

    def test_the_save_box_tells_the_name_of_a_picture(self):
        page = self.load(murli.TELUGU)
        for kind, typed in (('jpeg', False), ('pdf', True)):
            box = window.SaveBox(page, 'x', str(self.folder), 7, kind, False)
            self.assertEqual([box.about_jpeg.isHidden(), box.name.isEnabled()], [typed, typed])
            box.jpeg.setChecked(True)
            box.word.setChecked(True)
            self.assertEqual([box.about_jpeg.isHidden(), box.name.isEnabled()], [False, True])

    def test_choose_the_image_size(self):
        page = self.load(murli.TELUGU)
        sizes = []

        def person(box):                        # what the person does in the save box
            sizes.append((box.image.pixels(), box.image.shape.currentText(), box.one.isEnabled()))
            box.image.across.setValue(1500)
            sizes.append((box.image.pixels(), box.image.shape.currentText(), box.one.isEnabled()))
            return window.QDialog.DialogCode.Accepted
        with patch.object(window.SaveBox, 'exec', person), patch.object(page, 'write') as write:
            page.save('jpeg')
            page.save('pdf')
        self.assertEqual(sizes[:3], [((1080, 1920), 'Phone, 1080 × 1920', False), ((1500, 1920), 'Custom', False),
                                     ((1500, 1920), 'Custom', True)])           # it is remembered
        self.assertEqual([call.kwargs['jpeg'] for call in write.call_args_list], [(1500, 1920), None])
        self.assertEqual(page.options['image'], {'width': 1500, 'height': 1920})
        page.turn.setCurrentIndex(1)            # a page on its side gets a picture on its side
        self.assertEqual(page.options['image'], {'width': 1920, 'height': 1500})
        size = window.ImageSize((1920, 1080), (1008, 612))
        self.assertEqual([size.shape.currentIndex(), size.stretch.text()], [0, 'Stretched 8% wider'])
        size.shape.setCurrentIndex(2)
        size.shape.activated.emit(2)
        self.assertEqual([size.pixels(), size.stretch.text()], [(1779, 1080), ''])

    def until(self, ready, seconds=60):
        """Wait as the running app does, so that the work in the background is not held up."""
        loop, look = QEventLoop(), QTimer()
        QTimer.singleShot(seconds * 1000, loop.quit)
        look.timeout.connect(lambda: ready() and loop.quit())
        look.start(10)
        loop.exec()

    def wait(self, page):
        self.until(lambda: not page.saving)
        return page.status.property('kind')

    def test_a_kind_with_its_own_folder_is_saved_without_asking(self):
        page = self.load(murli.TELUGU)
        pictures, texts = self.folder / 'JPEG', self.folder / 'WhatsApp'

        def options_box(box):
            box.kinds['jpeg'].folder.setText(str(pictures))
            box.kinds['whatsapp'].folder.setText(str(texts))
            box.size_.across.setValue(540)
            box.size_.down.setValue(960)
            return window.QDialog.DialogCode.Accepted
        with patch.object(window.SaveOptions, 'exec', options_box):
            page._save_options()
        with patch.object(window.SaveBox, 'exec', return_value=window.QDialog.DialogCode.Rejected) as asked:
            page.save_jpeg.click()
            self.assertEqual(self.wait(page), 'done')
            page.save_whatsapp.click()
            self.assertEqual(self.wait(page), 'done')
            self.assertFalse(asked.called)
            page.save_pdf.click()               # this one has no folder of its own
            self.assertTrue(asked.called)
        self.assertEqual([len(list(pictures.iterdir())), QImage(str(next(pictures.iterdir()))).width()], [7, 540])
        self.assertEqual([f.name.endswith(' WhatsApp.docx') for f in texts.iterdir()], [True])
        self.assertEqual(page.folder.text(), str(self.folder))
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            page._reset()
        self.assertEqual(page.options['folders']['jpeg'], str(pictures))       # the look is reset, not the folders
        page.keep.timeout.emit()
        self.assertEqual(options.Store(self.state).options[murli.TELUGU]['folders'], page.options['folders'])

    def folders(self, page, *kinds):
        """Give these kinds a folder of their own, to be saved together."""
        places = {kind: self.folder / f'{kind} files' for kind in kinds}
        page.options['folders'].update({kind: str(place) for kind, place in places.items()})
        page.options['several'].update(dict.fromkeys(kinds, True))
        page._sync()
        return places

    def test_save_multiple_files(self):
        page, asked, name = self.load(murli.TELUGU), [], '28 Dec - 03 Jan Telugu Murli Notice Board'
        places = {kind: self.folder / kind for kind in ('pdf', 'jpeg', 'whatsapp')}

        def person(box):                        # the first click asks which files go where
            asked.append(box.windowTitle())
            box._finish()
            self.assertIn('Tick at least one', box.problem.text())
            box.kinds['pdf'].tick.setChecked(True)
            box._finish()
            self.assertIn('Choose the PDF folder', box.problem.text())
            for kind, place in places.items():
                with patch.object(window, 'ask_folder', return_value=str(place)):
                    box.kinds[kind].choose(box, '')
            self.assertEqual([box.kinds[kind].tick.isChecked() for kind in options.KINDS], [True, False, True, True])
            box._finish()
            return box.result()
        with patch.object(window.SaveOptions, 'exec', person), patch.object(window.SaveBox, 'exec') as box:
            page.save_several.click()
            self.assertEqual(self.wait(page), 'done')
            self.assertEqual({kind: len(list(place.iterdir())) for kind, place in places.items()}, {'pdf': 1, 'jpeg': 7, 'whatsapp': 1})
            self.assertEqual(page.status.text(), '✓ Saved PDF, JPEG and WhatsApp: 9 files in 3 folders.')
            with patch.object(page, '_ask_existing', return_value='replace') as again:      # from now on one click is enough
                page.save_several.click()
                self.assertEqual(self.wait(page), 'done')
            self.assertEqual([len(again.call_args.args[0]), len(asked), box.called], [9, 1, False])
        self.assertEqual({kind: len(list(place.iterdir())) for kind, place in places.items()}, {'pdf': 1, 'jpeg': 7, 'whatsapp': 1})
        self.assertEqual(page._saved_places(True), {places['pdf']: ['PDF'], places['jpeg']: ['JPEG'], places['whatsapp']: ['WhatsApp']})
        self.assertEqual(list(page._saved_places(False).values()), [['PDF'], ['JPEG'], ['WhatsApp']])
        self.assertIn(str(places['jpeg']), page.save_several.toolTip())
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            page._reset()
        page.keep.timeout.emit()
        self.assertEqual(options.Store(self.state).options[murli.TELUGU]['several'],
                         {'pdf': True, 'word': False, 'jpeg': True, 'whatsapp': True})

    def test_every_kind_has_its_own_name_and_files(self):
        page = self.load(murli.TELUGU)
        places = self.folders(page, 'pdf', 'word', 'jpeg', 'whatsapp')
        page.options['image'] = {'width': 270, 'height': 480}

        def person(box):
            pdf, word, jpeg, whatsapp = box.kinds.values()
            self.assertEqual([rows.name.text() for rows in box.kinds.values()],
                             ['28 Dec - 03 Jan Telugu Murli Notice Board', '28 Dec - 03 Jan Telugu Murli Notice Board', '28-12-2026',
                              '28 Dec - 03 Jan Telugu WhatsApp'])
            word.each.click()                   # the name shows what it will be
            self.assertEqual([word.name.text(), pdf.each.isChecked()], ['28 Dec Telugu Murli Notice Board', False])
            self.assertIn('7 files, up to “03 Jan Telugu', word.about.text())
            whatsapp.manual.click()
            whatsapp.name.setText('Vizag 28-12-2026 - 03-01-2027.')
            jpeg.manual.click()
            jpeg.name.setText('Board 28-12-2026')
            self.assertEqual([pdf.name.isEnabled(), whatsapp.name.isEnabled(), jpeg.name.isEnabled()], [False, True, True])
            box._finish()
            return box.result()
        with patch.object(window.SaveOptions, 'exec', person):
            self.assertTrue(page._save_options())
        page.save_several.click()
        self.assertIn(self.wait(page), ('done', 'partly'))
        made = {kind: sorted(file.name for file in place.iterdir()) for kind, place in places.items()}
        self.assertEqual({kind: len(found) for kind, found in made.items()}, {'pdf': 1, 'word': 7, 'jpeg': 7, 'whatsapp': 1})
        self.assertEqual([found[0] for found in made.values()], ['28 Dec - 03 Jan Telugu Murli Notice Board.pdf', '01 Jan Telugu Murli Notice Board.docx',
                                                                 'Board 01-01-2027.jpg', 'Vizag 28-12-2026 - 03-01-2027.docx'])
        self.assertIn('16 files in 4 folders', page.status.text())
        page.keep.timeout.emit()
        kept = options.Store(self.state).options[murli.TELUGU]
        self.assertEqual([kept['per_day']['pdf'], kept['per_day']['word'], kept['own_names']['whatsapp'], kept['names']['whatsapp'], kept['names']['jpeg']],
                         [False, True, True, 'Vizag {full dates}', 'Board {full dates}'])
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            page._reset()
        self.assertEqual(page._choice('whatsapp')[1], 'Vizag {full dates}')

    def test_automatic_and_manual(self):
        page = self.load(murli.TELUGU)
        box = window.SaveOptions(page, 'Telugu', page.options, '', days=page._days()[:1])       # a text with one day
        rows = box.kinds['pdf']
        self.assertEqual([rows.automatic.isChecked(), rows.name.isEnabled(), rows.name.text(), rows.about.text()],
                         [True, False, '28 Dec Telugu Murli Notice Board', '1 file'])
        rows.manual.click()
        self.assertTrue(rows.name.isEnabled())
        rows.name.setText('Vizag')
        self.assertIn('always stays the same', rows.about.text())
        rows.automatic.click()
        self.assertEqual([rows.name.text(), rows.name.isEnabled(), rows.about.text()], ['28 Dec Telugu Murli Notice Board', False, '1 file'])
        self.assertEqual([box.values()['own_names']['pdf'], box.values()['names']['pdf']], [False, 'Vizag'])
        page.options.update(box.values())
        box = window.SaveOptions(page, 'Telugu', page.options, '')          # without any text; the typed name is there again
        rows = box.kinds['pdf']
        self.assertEqual(rows.name.text(), '04 Jan - 10 Jan Telugu Murli Notice Board')
        rows.manual.click()
        self.assertEqual(rows.name.text(), 'Vizag')
        rows.each.click()
        self.assertIn('date in front: “04 Jan Vizag”', rows.about.text())
        rows.name.setText('Vizag 04 Jan')
        rows.one.click()                        # the date of the first day becomes the dates of the week
        self.assertEqual(rows.name.text(), 'Vizag 04 Jan - 10 Jan')

    def test_names_that_do_not_go_together(self):
        page = self.load(murli.TELUGU)
        self.folders(page, 'word', 'whatsapp')
        page.options['folders']['whatsapp'] = page.options['folders']['word'].upper()
        box = window.SaveOptions(page, 'Telugu', page.options, '', days=page._days())
        box._finish()
        self.assertEqual([box.result(), box.problem.text()], [1, ''])
        rows = box.kinds['whatsapp']
        rows.manual.click()
        for name, told in (('28 Dec - 03 Jan telugu murli notice board', 'the same name in the same folder'), ('a/b', 'WhatsApp: The file name'),
                           (' ', 'WhatsApp: The file name'), ('a' * 200, 'too long')):
            box.setResult(0)
            rows.name.setText(name)
            box._finish()
            self.assertEqual(box.result(), 0)
            self.assertIn(told, box.problem.text())
        rows.tick.setChecked(False)
        rows.name.setText('28 Dec - 03 Jan Telugu Murli Notice Board')      # not saved together, so nothing is wrong
        box._finish()
        self.assertEqual(box.result(), 1)

    def test_word_and_whatsapp_with_one_name(self):
        page = self.load(murli.TELUGU)
        places = self.folders(page, 'word', 'whatsapp')
        page.options['own_names'].update(word=True, whatsapp=True)
        page.options['names'].update(word='Vizag', whatsapp='Vizag')
        page.save_several.click()
        self.assertIn(self.wait(page), ('done', 'partly'))
        files = [place / 'Vizag.docx' for place in places.values()]
        self.assertTrue(all(file.exists() for file in files))
        self.assertNotEqual(files[0].read_bytes(), files[1].read_bytes())

    def test_choices_from_version_1_11(self):
        for own, name, each in ((True, 'Vizag {dates}', True), (False, 'Vizag', False), (False, '', True)):
            store = options.Store(self.state)
            old = store.options[murli.TELUGU]
            for new in ('names', 'own_names'):
                del old[new]
            old.update(own_name=own, name=name, per_day=each)
            store.save()
            now = options.Store(self.state).options[murli.TELUGU]
            self.assertEqual(now['per_day'], dict.fromkeys(options.KINDS, each))
            self.assertEqual(now['names'], {'pdf': name, 'word': name, 'jpeg': '', 'whatsapp': name and f'{name} WhatsApp'})
            self.assertEqual(now['own_names'], {'pdf': own, 'word': own, 'jpeg': False, 'whatsapp': own})

    def test_what_is_typed_in_the_save_box(self):
        page = self.load(murli.TELUGU)
        always, name, also = False, '28 Dec - 03 Jan Board', ()

        def person(box):
            box.name.setText(name or box.name.text())
            box.always.setChecked(always)
            for kind in also:
                getattr(box, kind).setChecked(True)
            return window.QDialog.DialogCode.Accepted
        with patch.object(window.SaveBox, 'exec', person), patch.object(page, 'write') as write:
            def made():
                return {kind: name for kind, (_, name, _) in write.call_args.args[0].items()}
            page.save_pdf.click()
            self.assertEqual([page.options['own_names']['pdf'], made()], [False, {'pdf': '{dates} Board'}])
            also = 'whatsapp', 'jpeg'
            page.save_word.click()              # WhatsApp files are Word files as well
            self.assertEqual(made(), {'word': '{dates} Board', 'whatsapp': '{dates} Board WhatsApp', 'jpeg': '{full dates}'})
            name = ''                           # not touched: each kind gets its own automatic name
            page.save_word.click()
            self.assertEqual(made(), {'word': '{dates} Telugu Murli Notice Board', 'whatsapp': '{dates} Telugu WhatsApp', 'jpeg': '{full dates}'})
            also = 'word',
            page.save_whatsapp.click()
            self.assertEqual(made(), {'word': '{dates} Telugu Murli Notice Board', 'whatsapp': '{dates} Telugu WhatsApp'})
            page.options['own_names'].update(word=True, whatsapp=True)
            page.options['names'].update(word='Vizag', whatsapp='Vizag')
            page.save_whatsapp.click()          # both go into one folder here, so they cannot have one name
            self.assertEqual(made(), {'word': 'Vizag', 'whatsapp': 'Vizag WhatsApp'})
            page.options['own_names'].update(word=False, whatsapp=False)
            always, also, name = True, (), '28 Dec - 03 Jan Board'
            page.save_pdf.click()
            page.save_pdf.click()               # without a question now
            self.assertEqual([made(), page.options['own_names']], [{'pdf': '{dates} Board'}, {'pdf': True, 'word': False, 'jpeg': False, 'whatsapp': False}])
            name = ''                           # nothing typed: it stays automatic
            page.save_whatsapp.click()
            self.assertEqual([made(), page.options['own_names']['whatsapp']], [{'whatsapp': '{dates} Telugu WhatsApp'}, False])

    def test_choose_what_is_saved_together(self):
        page = self.load(murli.TELUGU)
        page.options['folders']['pdf'] = str(self.folder)       # chosen in an older version
        box = window.SaveOptions(page, 'Telugu', page.options, '', now=True)
        self.assertEqual([kind for kind, rows in box.kinds.items() if rows.tick.isChecked()], ['pdf'])
        box.kinds['pdf'].tick.setChecked(False)      # its folder stays, for its own button
        self.assertEqual([box.values()['several']['pdf'], box.values()['folders']['pdf']], [False, str(self.folder)])
        box.kinds['word'].folder.setText(str(self.folder))
        self.assertTrue(box.kinds['word'].tick.isChecked())
        box.kinds['word'].folder.clear()
        self.assertFalse(box.kinds['word'].tick.isChecked())
        box = window.SaveOptions(page, 'Telugu', page.options, '')
        self.assertFalse(any(rows.tick.isChecked() for rows in box.kinds.values()))
        with patch.object(window.SaveOptions, 'exec', return_value=window.QDialog.DialogCode.Rejected):
            page.save_several.click()
        self.assertIsNone(page.saving)

    def test_one_of_multiple_files_cannot_be_saved(self):
        page = self.load(murli.TELUGU)
        places = self.folders(page, 'pdf', 'jpeg', 'whatsapp')
        places['jpeg'].write_text('a file where the folder should be')
        page.save_several.click()
        self.assertEqual(self.wait(page), 'partly')
        self.assertTrue(page.status.text().startswith('✓ Saved ') and 'JPEG not saved. The folder cannot be reached' in page.status.text())
        self.assertEqual([len(list(places[kind].iterdir())) for kind in ('pdf', 'whatsapp')], [1, 1])
        places['jpeg'].unlink()
        pdf = next(places['pdf'].iterdir())
        with open(pdf, 'rb'), patch.object(page, '_ask_existing', return_value='replace'):
            page.save_several.click()
            self.assertEqual(self.wait(page), 'partly')
        self.assertIn(f'✓ Saved JPEG and WhatsApp: 8 files in 2 folders. {pdf.name} not saved: open in another program', page.status.text())
        self.assertEqual([len(list(place.iterdir())) for place in places.values()], [1, 7, 1])
        for place in places.values():
            for file in place.iterdir():
                file.unlink()
            place.rmdir()
            place.write_text('no folder')
        page.save_several.click()
        self.assertEqual(self.wait(page), 'failed')

    def test_the_others_are_saved_when_word_is_not(self):
        page = self.load(murli.TELUGU)
        places = self.folders(page, 'pdf', 'word')
        with patch.object(window.wordfile, 'start', side_effect=OSError('no')):
            page.save_several.click()
            self.assertEqual(self.wait(page), 'partly')
        self.assertIn('Word not saved. The Word file could not be made.', page.status.text())
        self.assertEqual([len(list(place.iterdir())) for place in places.values()], [1, 0])
        with patch.object(page, '_ask_existing', return_value='replace'):
            page.save_several.click()
            self.assertIn(self.wait(page), ('done', 'partly'))
        self.assertEqual([len(list(place.iterdir())) for place in places.values()], [1, 1])

    def test_open_the_folder_after_saving(self):
        page = self.load(murli.TELUGU)

        def tick(box):
            box.open_after.setChecked(True)
            return window.QDialog.DialogCode.Accepted
        with patch.object(window.os, 'startfile') as opened:
            self.assertEqual(self.save(page, True, False), 'done')
            self.assertFalse(opened.called)
            with patch.object(window.SaveOptions, 'exec', tick):
                page._save_options()
            self.assertEqual(self.save(page, True, False, existing='replace', folder=str(self.folder / 'PDF')), 'done')
            opened.assert_called_once_with(self.folder / 'PDF')

    def test_zoom(self):
        page = self.load(murli.TELUGU)
        view, usual = page.view, page.view.percent()
        self.assertEqual([page.percent.text(), page.zoom_buttons['whole'].isChecked()], [f'{usual}%', True])
        page.zoom.setValue(121)
        self.assertEqual([view.percent(), page.percent.text(), page.zoom_buttons['whole'].isChecked()], [120, '120%', False])
        self.assertAlmostEqual(view._sheet().width(), 612 * 96 / 72 * 1.2, delta=1)
        item = self.item(page, 'center')
        view.verticalScrollBar().setValue(int(item.top * view._scale()))
        spot = view._screen(item.rect).center()     # with Ctrl and the wheel, the place under the mouse stays there
        QApplication.sendEvent(view.viewport(), QWheelEvent(QPointF(spot), QPointF(view.viewport().mapToGlobal(spot)), QPoint(), QPoint(0, 120),
                                                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                                                            Qt.ScrollPhase.NoScrollPhase, False))
        self.assertEqual([page.zoom.value(), page.percent.text()], [130, '130%'])
        self.assertLess((view._screen(item.rect).center() - spot).manhattanLength(), 5)
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=spot)
        self.assertEqual(page.bar_editor.part, 'center')        # clicking still finds the right place
        page.zoom_buttons['whole'].click()
        self.assertEqual([view.percent(), page.zoom_buttons['whole'].isChecked()], [usual, True])
        for _ in range(40):
            view.zoom_step(True)
        self.assertEqual(page.percent.text(), '300%')

    def test_save_here_every_time(self):
        page = self.load(murli.HINDI)
        asked = []

        def person(box):
            asked.append(box)
            box.folder.setText(str(self.folder / 'PDF'))
            box.always.setChecked(True)
            return window.QDialog.DialogCode.Accepted
        with patch.object(window.SaveBox, 'exec', person):
            for existing in ('', 'replace'):
                with patch.object(page, '_ask_existing', return_value='replace') as again:
                    page.save_pdf.click()
                    self.assertEqual([self.wait(page), again.called], ['done', bool(existing)])
            self.assertEqual(len(asked), 1)
        self.assertEqual([page.options['folders']['pdf'], len(list((self.folder / 'PDF').iterdir()))], [str(self.folder / 'PDF'), 1])

    def test_an_open_file_is_not_damaged(self):
        page = self.load(murli.TELUGU)
        self.save(page, True, False)
        before = (self.folder / 'Week.pdf').read_bytes()
        with open(self.folder / 'Week.pdf', 'rb'):
            self.assertEqual(self.save(page, True, False, existing='replace'), 'failed')
        self.assertEqual((self.folder / 'Week.pdf').read_bytes(), before)
        self.assertEqual([f.name for f in self.folder.glob('*.*')], ['Week.pdf'])

    def test_save_word(self):
        page = self.load(murli.HINDI)
        self.assertIn(self.save(page, False, True), ('done', 'partly'))
        self.assertTrue((self.folder / 'Week.docx').exists())

    def read(self, page, act):
        act()
        self.assertFalse(page.full.isEnabled())
        self.until(lambda: not page.tasks)
        self.assertTrue(page.full.isEnabled())
        return self.window.tabs.currentWidget()

    def test_full_murli_files(self):
        page = self.load(murli.TELUGU)
        days = page.week.days
        files = [str(common.full_murli(self.folder / f'{n}.docx', murli.TELUGU, days[n], False)) for n in (3, 0, 1)]
        page.set_text('27-12-26\nold\n\n' + page.editor.toPlainText()[page.editor.toPlainText().index('03-01-27'):])
        self.assertEqual([d.short for d in page.week.days], ['27 Dec', '03 Jan'])
        with patch.object(window.QFileDialog, 'getOpenFileNames', return_value=(files, '')):
            self.read(page, page.from_files.trigger)
        self.assertEqual([d.short for d in page.week.days], ['28 Dec', '29 Dec', '31 Dec', '03 Jan'])
        self.assertEqual([page.status.property('kind'), page.options['full_folder']], ['done', str(self.folder)])
        page._show_day(0)
        page.editor.undo()
        self.assertIn('old', page.editor.toPlainText())

    def test_full_murlis_from_a_folder(self):
        page = self.load(murli.HINDI)
        days = page.week.days
        months = self.folder / 'Murlis'
        (months / 'empty').mkdir(parents=True)
        for day in (days[0], days[4], days[6]):
            common.full_murli(months / f'{day.date:%d-%m-%y}.docx', murli.HINDI, day, True)
        (months / '11-01-27.docx').write_bytes(b'')
        page.set_text('')
        seen = []

        def person(box):
            seen.append(box)
            if len(seen) == 1:                  # there is nothing in the first folder
                self.assertFalse(box.take.isEnabled())
                return box.OTHER_FOLDER
            box.weeks[date(2027, 1, 11)].click()
            self.assertEqual(box.chosen(), [date(2027, 1, 11)])
            box.weeks[date(2026, 12, 28)].click()
            self.assertEqual([box.chosen(), box.take.text()], [[days[0].date, days[4].date, days[6].date], 'Take 3 days'])
            box.days[days[6].date].click()
            return window.QDialog.DialogCode.Accepted
        with patch.object(window.DayChooser, 'exec', person), \
                patch.object(window.QFileDialog, 'getExistingDirectory', side_effect=[str(months / 'empty'), str(months)]) as asked:
            self.read(page, page.from_folder.trigger)
            self.assertEqual([[d.short for d in page.week.days], page.status.property('kind')], [['28 Dec', '01 Jan'], 'done'])
            self.assertEqual([page.options['full_folder'], asked.call_count], [str(months), 2])
            self.read(page, page.from_folder.trigger)           # next time it begins with this folder
            self.assertEqual([len(seen), asked.call_count], [3, 2])

    def test_one_file_with_many_days(self):
        page = self.load(murli.HINDI)
        days = page.week.days
        file = common.month(self.folder / 'January 2027 Murli.docx', murli.HINDI, days)
        page.set_text('')
        seen, answers = [], []

        def person(box):
            seen.append(box)
            self.assertEqual([len(box.days), box.windowTitle()], [7, 'Full Murlis from a file' if len(seen) < 6 else 'Full Murlis from a folder'])
            box.choose([day.date for day in days[2:4]])
            return answers.pop(0)
        yes, no = window.QDialog.DialogCode.Accepted, window.QDialog.DialogCode.Rejected
        with patch.object(window.DayChooser, 'exec', person), \
                patch.object(window.QFileDialog, 'getOpenFileNames', return_value=([str(file)], '')) as asked, \
                patch.object(window.QFileDialog, 'getOpenFileName', return_value=(str(file), '')):
            answers[:] = [no]
            self.read(page, page.from_files.trigger)
            self.assertEqual([page.editor.toPlainText(), page.status.property('kind') == 'working'], ['', False])
            for act in (page.from_files.trigger, page._choose_text, lambda: self.window.open_files([str(file)])):
                page.set_text('')
                answers[:] = [yes]
                self.read(page, act)
                self.assertEqual([[d.short for d in page.week.days], page.status.property('kind')], [['30 Dec', '31 Dec'], 'done'])
                self.assertLess(len(page.editor.toPlainText()), 6000)
            before = asked.call_count
            answers[:] = [window.DayChooser.OTHER_FOLDER]
            with patch.object(window.QFileDialog, 'getOpenFileNames', return_value=([], '')) as again:
                self.read(page, lambda: self.window.open_files([str(file)]))
            self.assertEqual([again.call_count, asked.call_count], [1, before])
            page.set_text('')
            answers[:] = [yes]                                  # the same file, found in its folder
            self.read(page, lambda: self.window.open_files([str(self.folder)]))
            self.assertEqual([[d.short for d in page.week.days], len(seen), page.status.property('kind')], [['30 Dec', '31 Dec'], 6, 'done'])

    def test_rtf_files(self):
        page = self.load(murli.TELUGU)
        days = page.week.days
        files = [str(common.as_rtf(common.full_murli(self.folder / f'{n}.docx', murli.TELUGU, days[n], False))) for n in (0, 1)]
        short = self.folder / 'short.rtf'
        short.write_text('{\\rtf1\\ansi 28-12-26\\par {\\b \\u3114?\\u3074?}\\par}', 'ascii')
        dropped = QMimeData()
        dropped.setUrls([QUrl.fromLocalFile(path) for path in (*files, str(self.folder / 'a.pdf'))])
        self.assertEqual([os.path.normpath(path) for path in self.window._dropped(SimpleNamespace(mimeData=lambda: dropped))], files)
        for act, found in ((page.from_files.trigger, ['28 Dec', '29 Dec']), (page._choose_text, ['28 Dec'])):
            page.set_text('')
            with patch.object(window.QFileDialog, 'getOpenFileNames', return_value=(files, '')) as many, \
                    patch.object(window.QFileDialog, 'getOpenFileName', return_value=(files[0], '')) as one:
                self.read(page, act)
            self.assertIn('*.rtf', (many.call_args or one.call_args).args[3])
            self.assertEqual([[d.short for d in page.week.days], page.status.property('kind')], [found, 'done'])
        page.open_text(str(short))
        self.assertEqual(page.editor.toPlainText(), '28-12-26\nప\u0c02')
        short.write_text('no RTF', 'ascii')
        page.open_text(str(short))
        self.assertEqual([page.status.property('kind'), page.status.text()], ['failed', 'This is not an RTF file that can be read.'])

    def test_a_folder_that_is_gone(self):
        page = self.load(murli.HINDI)
        page.options['full_folder'] = str(self.folder / 'gone')
        with patch.object(window.QFileDialog, 'getExistingDirectory', return_value='') as asked:
            self.read(page, page.from_folder.trigger)
        self.assertEqual([asked.call_count, page.status.property('kind'), len(page.pages)], [1, 'failed', 7])

    def test_type_the_points_of_a_sunday(self):
        page = self.load(murli.TELUGU)
        file = common.full_murli(self.folder / 'sunday.docx', murli.TELUGU, page.week.days[6], False)
        page.set_text('')
        self.read(page, lambda: self.window.open_files([str(file)]))
        self.assertEqual([page.status.property('kind'), [b.kind for b in page.week.days[0].blocks][:2]], ['partly', ['main', 'center']])
        cursor = page.editor.textCursor()
        cursor.setPosition(page.editor.document().findBlockByNumber(2).position())
        page.editor.setTextCursor(cursor)
        page.editor.insertPlainText('ఒకటి\nరెండు')
        page.refresh()
        self.assertEqual([i.text for i in page.pages[0].items if i.part == 'sunday'], ['❖', 'ఒకటి', '❖', 'రెండు'])
        self.read(page, lambda: self.window.open_files([str(file)]))          # the typed points are not lost
        self.assertIn('stays as it was', page.status.text())
        self.assertIn('ఒకటి\nరెండు', page.editor.toPlainText())

    def test_one_full_file_in_the_other_tab(self):
        page = self.load(murli.HINDI)
        file = common.full_murli(self.folder / 'one.docx', murli.HINDI, page.week.days[2], True)
        page.set_text('')
        self.window.tabs.setCurrentWidget(self.window.pages[murli.TELUGU])
        telugu = self.window.tabs.currentWidget()
        shown = self.read(telugu, lambda: self.window.open_files([str(file)]))
        self.assertIs(shown, page)
        self.assertEqual([[d.short for d in page.week.days], page.status.property('kind')], [['30 Dec'], 'done'])
        self.assertLess(len(page.editor.toPlainText()), 3000)

    def test_the_sign_before_points(self):
        page = self.load(murli.TELUGU)

        def signs(day, part):
            return [i.text for i in page.pages[day].items if i.part == part and not i.beside]
        self.assertEqual([signs(0, 'point'), signs(6, 'sunday')], [['1.', '2.'], ['❖'] * 5])
        panel = {editor.part: editor.sign for editor in page.editors if editor.part in murli.SIGNED}
        panel['sunday'].setCurrentIndex(panel['sunday'].findData('1.'))
        self.assertEqual([signs(0, 'point'), signs(6, 'sunday')], [['1.', '2.'], ['1.', '2.', '3.', '4.', '5.']])
        for typed, given, shown in (('✪', True, '✪'), ('', True, '✪'), ('x', False, '✪')):
            with patch.object(window.QInputDialog, 'getText', return_value=(typed, given)):
                panel['sunday'].setCurrentIndex(panel['sunday'].findData('other'))
            self.assertEqual([signs(6, 'sunday'), panel['sunday'].currentData()], [[shown] * 5, shown])
        page._show_day(6)
        QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, 'sunday')))
        self.assertEqual([page.bar_editor.sign.isHidden(), page.bar_editor.sign.currentData()], [False, '✪'])
        QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, 'main')))
        self.assertTrue(page.bar_editor.sign.isHidden())
        page.store.save()
        self.assertEqual(options.Store(self.state).options[murli.TELUGU]['parts']['sunday']['sign'], '✪')

    def test_choose_sunday_point_in_parts_found(self):
        page = self.load(murli.HINDI)
        page.show_found.click()
        row = next(row for row in page.found.rows if row.source.startswith('1)'))
        self.assertEqual(row.sign.text(), '')
        row.kind.setCurrentIndex(row.kind.findData('sunday'))
        self.assertEqual(row.sign.text(), '❖')
        self.assertIn('❖', [i.text for i in page.pages[0].items if i.part == 'sunday'])

    WRONG = ('26-12-26 ఓంశాంతి\n“కొత్త సంవత్సరము సమాధాన వరదానము:- సుఖీ భవ\nబాబా తోడు\n\nస్లోగన్:- సంతోషము\n'
             '28-12-26\n“పిల్లలూ”\nప్రశ్న:- ఎప్పుడు?')

    def parts(self, text):
        """(the page, what stands in the list for one day) with a text whose first two parts are stuck together."""
        page = self.load(murli.TELUGU)
        page.set_text(text)
        page.show_found.click()
        return page, lambda day=0: [(row.kind.currentData(), row.box.toPlainText()) for row in page.found.rows if row.day == day]

    @staticmethod
    def put(box, at, end=None):
        cursor = box.textCursor()
        cursor.setPosition(at)
        cursor.setPosition(at if end is None else end, cursor.MoveMode.KeepAnchor)
        box.setTextCursor(cursor)

    def test_cut_a_part_in_two(self):
        page, parts = self.parts(self.WRONG)
        wrong = [('main', '“కొత్త సంవత్సరము సమాధాన వరదానము:- సుఖీ భవ\nబాబా తోడు'), ('center', 'స్లోగన్:- సంతోషము')]
        self.assertEqual([parts(), parts(1)], [wrong, [('main', '“పిల్లలూ”'), ('qa', 'ప్రశ్న:- ఎప్పుడు?')]])
        box = page.found.rows[0].box
        self.put(box, box.toPlainText().index('వర'))
        QTest.keyClick(box, Qt.Key.Key_Return)
        right = [('main', '“కొత్త సంవత్సరము సమాధాన”'), ('center', 'వరదానము:- సుఖీ భవ'), ('body', 'బాబా తోడు'), wrong[1]]
        self.assertEqual([parts(), len(parts(1))], [right, 2])
        self.assertIn('సమాధాన”\nవరదానము:- సుఖీ భవ\nబాబా తోడు\n\nస్లోగన్', page.editor.toPlainText())
        self.assertEqual([block.kind for block in page.pages[0].day.blocks], ['main', 'center', 'body', 'center'])
        self.assertIs(self.window.focusWidget(), page.found.rows[1].box)            # one can go on typing there
        QTest.keyClick(page.found.rows[1].box, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        while parts() != wrong:                 # every step of it can be taken back
            self.assertTrue(page.editor.document().isUndoAvailable())
            QTest.keyClick(self.window.focusWidget(), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertIn(self.WRONG, page.editor.toPlainText())

    def test_the_list_shows_the_day_and_the_cursor(self):
        page = self.load(murli.TELUGU)
        page._show_day(5)
        page.show_found.click()
        table = page.found.table

        def top(number):
            return table.visualItemRect(table.item(page.found.heads[number], 0)).top()
        self.assertEqual(top(5), 0)
        page._show_day(2)
        self.assertEqual(top(2), 0)
        row = next(row for row in page.found.rows if row.day == 4 and len(row.source) > 300)
        self.put(row.box, 200)
        QTest.keyClick(row.box, Qt.Key.Key_Return)
        box = self.window.focusWidget()
        self.assertEqual(box.textCursor().position(), 0)
        place = box.mapTo(table.viewport(), box.cursorRect().bottomLeft()).y()
        self.assertTrue(0 < place <= table.viewport().height(), place)

    def test_join_two_parts(self):
        page, parts = self.parts('28-12-26\n“పిల్లలూ”\nబాబా\n\nతోడు\nస్లోగన్:- సంతోషము\n29-12-26\n“బాబా”')
        QTest.keyClick(page.found.rows[0].box, Qt.Key.Key_Backspace)                # there is nothing above it
        self.put(page.found.rows[2].box, 0)
        QTest.keyClick(page.found.rows[2].box, Qt.Key.Key_Backspace)
        self.assertEqual(parts()[1:], [('body', 'బాబా తోడు'), ('center', 'స్లోగన్:- సంతోషము')])
        box = self.window.focusWidget()
        self.assertEqual(box.textCursor().position(), len('బాబా'))
        self.put(box, len(box.toPlainText()))
        QTest.keyClick(box, Qt.Key.Key_Delete)
        self.assertEqual(parts()[1:], [('body', 'బాబా తోడు స్లోగన్:- సంతోషము')])
        self.put(page.found.rows[-1].box, 0)
        QTest.keyClick(page.found.rows[-1].box, Qt.Key.Key_Backspace)               # another day is not touched
        self.assertEqual(parts(1), [('main', '“బాబా”')])

    def test_type_in_a_part(self):
        page, parts = self.parts(self.WRONG.replace('సమాధాన ', 'సమాధాన”\n'))
        row, other = page.found.rows[2], page.found.rows[4]
        high = page.found.table.rowHeight(3)
        self.put(row.box, 0)
        row.box.insertPlainText('ఒకటి ' * 60)
        self.assertGreater(page.found.table.rowHeight(3), high * 2)
        self.assertIn('ఒకటి బాబా తోడు', page.editor.toPlainText())                  # at once, and the page a moment later
        self.until(lambda: not page.later.isActive())
        self.assertIn('ఒకటి', page.pages[0].day.blocks[2].text)
        self.assertIs(page.found.rows[2], row)                                      # the box one types in stays
        row.box.setPlainText('వరదానము:- భవ\nఖుష్')                                  # two lines: two parts
        self.assertEqual(other.first, 8)
        self.until(lambda: not page.later.isActive())
        self.assertEqual(parts()[2:4], [('center', 'వరదానము:- భవ'), ('body', 'ఖుష్')])
        row = page.found.rows[3]
        row.box.clear()                         # its empty box waits for another text
        self.until(lambda: not page.later.isActive())
        self.assertEqual([parts()[3][1], page.found.rows[3].kind.isEnabled(), len(page.pages[0].day.blocks)], ['', False, 4])
        page.found.rows[3].box.insertPlainText('బాబా')
        self.until(lambda: not page.later.isActive())
        self.assertEqual([parts()[3], page.found.rows[3].kind.isEnabled()], [('body', 'బాబా'), True])
        page.editor.setPlainText('26-12-26\n“కొత్తది”\nశివబాబా తోడు')              # changed elsewhere: nothing is spoilt
        page.found.rows[2].box.insertPlainText('x')
        self.assertEqual([page.editor.toPlainText().count('x'), parts()[1][1]], [0, 'శివబాబా తోడు'])

    def test_the_size_of_the_sign(self):
        page = self.load(murli.TELUGU)
        page._show_day(6)

        def click(part):
            QTest.mouseClick(page.view.viewport(), Qt.MouseButton.LeftButton, pos=self.at(page, self.item(page, part)))

        def size():
            return next(i.sign[0].size for i in page.pages[6].items if i.sign)
        click('sunday')
        before, (_, less, field, more) = size(), page.bar_size
        self.assertEqual([field.isHidden(), field.value()], [False, 100])
        for _ in range(3):
            less.click()
        self.assertEqual([field.value(), page.options['sign_sizes'], page.bar.isHidden()], [70, {'point': 100, 'sunday': 70}, False])
        self.assertAlmostEqual(size(), before * .7, delta=.5)
        more.click()
        panel = next(control for control, path in page.bound if path == ('sign_sizes', 'sunday'))
        self.assertEqual(panel.value(), 80)
        panel.setValue(150)
        self.assertEqual(field.value(), 150)
        self.assertGreater(size(), before)
        click('main')
        self.assertTrue(field.isHidden())
        page._change_part('sunday', 'sign', '1.')               # numbers have no size of their own
        click('sunday')
        self.assertTrue(field.isHidden())
        page.store.save()
        again = json.loads(self.state.read_text('utf-8'))
        self.assertEqual(options.Store(self.state).options[murli.TELUGU]['sign_sizes'], {'point': 100, 'sunday': 150})
        again['telugu']['options']['sign_sizes'] = {'point': 5000}
        again['hindi']['options'].pop('sign_sizes')             # as before 1.15
        self.state.write_text(json.dumps(again), 'utf-8')
        store = options.Store(self.state)
        self.assertEqual([store.options[name]['sign_sizes'] for name in ('telugu', 'hindi')], [{'point': 200, 'sunday': 100}, {'point': 100, 'sunday': 100}])

    def test_a_new_part(self):
        page, parts = self.parts('28-12-26\nవరదానము:- సుఖీ భవ\nబాబా')
        self.put(page.found.rows[0].box, 0)
        QTest.keyClick(page.found.rows[0].box, Qt.Key.Key_Return)                   # above the first one
        self.assertEqual([text for _, text in parts()], ['', 'వరదానము:- సుఖీ భవ', 'బాబా'])
        self.window.focusWidget().insertPlainText('“పిల్లలూ”')
        self.until(lambda: not page.later.isActive())
        self.assertEqual(parts()[:2], [('main', '“పిల్లలూ”'), ('center', 'వరదానము:- సుఖీ భవ')])
        row = page.found.rows[-1]
        self.put(row.box, 4)
        QTest.keyClick(row.box, Qt.Key.Key_Return)                                  # below the last one
        self.assertEqual([text for _, text in parts()][-2:], ['బాబా', ''])
        QTest.keyClick(self.window.focusWidget(), Qt.Key.Key_Return)                # one is enough
        self.window.focusWidget().insertPlainText('స్లోగన్:- సంతోషము')
        self.until(lambda: not page.later.isActive())
        self.assertEqual([parts()[-1], len(parts())], [('center', 'స్లోగన్:- సంతోషము'), 4])

    def test_words_become_a_part_of_their_own(self):
        page, parts = self.parts(self.WRONG.replace('వరదానము:-', 'వరము'))
        row = page.found.rows[0]
        self.assertFalse(page.found._menu(row).actions()[0].isEnabled())
        begin = row.box.toPlainText().index('వరము')
        self.put(row.box, begin, begin + len('వరము సుఖీ'))
        own, above, below, *_ = page.found._menu(row).actions()
        self.assertEqual([own.isEnabled(), above.isEnabled(), below.isEnabled()], [True, False, True])
        next(action for action in own.menu().actions() if action.text() == murli.KINDS['center']).trigger()
        self.assertEqual(parts()[:4], [('main', '“కొత్త సంవత్సరము సమాధాన”'), ('center', 'వరము సుఖీ'), ('body', 'భవ'), ('body', 'బాబా తోడు')])
        self.assertEqual(page.pages[0].day.blocks[1].kind, 'center')
        page.found._menu(page.found.rows[2]).actions()[1].trigger()
        self.assertEqual(parts()[1][1], 'వరము సుఖీ భవ')

    def test_the_list_waits_for_the_mouse(self):
        page, parts = self.parts(self.WRONG)
        rows, box = page.found.rows, page.found.rows[1].box.viewport()
        QTest.mousePress(box, Qt.MouseButton.LeftButton, pos=QPoint(20, 8))
        page.editor.setPlainText('28-12-26\nవరదానము:- భవ')
        page._read_now()
        self.assertIs(page.found.rows, rows)
        QTest.mouseRelease(box, Qt.MouseButton.LeftButton, pos=QPoint(20, 8))
        self.until(lambda: page.found.rows is not rows)
        self.assertEqual(parts(), [('center', 'వరదానము:- భవ')])

    def test_options_from_before_sunday_points(self):
        page = self.load(murli.TELUGU)
        page.store.save()
        saved = json.loads(self.state.read_text('utf-8'))
        own = saved[murli.TELUGU]['options']
        del own['parts']['sunday'], own['gaps']['sunday'], own['parts']['point']['sign']
        own['parts']['point'].update(bold=True, adjust=2)
        own['gaps']['point'] = 21
        self.state.write_text(json.dumps(saved), 'utf-8')
        new = options.Store(self.state).options[murli.TELUGU]
        self.assertEqual([new['parts']['sunday'][n] for n in ('bold', 'adjust', 'sign')] + [new['gaps']['sunday']], [True, 2, '❖', 21])
        self.assertEqual(new['parts']['point']['sign'], '')

    def test_the_app_opens_only_once(self):
        name = f'test {self.folder.name}'          # Windows allows no \\ in it
        self.assertTrue(window.is_first(name))
        with patch.object(window, 'open_window', side_effect=[None, 0x7fffffff]) as looked:    # the first is still starting
            self.assertFalse(window.is_first(name))
        self.assertEqual(looked.call_count, 2)
        with patch.object(window, 'open_window', return_value=None):
            self.assertTrue(window.is_first(name, .3))          # never lock the person out

    def test_wrong_language_and_reset(self):
        page = self.window.pages[murli.TELUGU]
        page.editor.setPlainText(common.text(murli.HINDI))
        page.refresh()
        self.assertFalse(page.banner_button.isHidden())
        page.banner_button.click()
        page = self.window.tabs.currentWidget()
        self.assertEqual([page.language, len(page.pages)], [murli.HINDI, 7])
        page.size.setCurrentIndex(page.size.findData('A4'))
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            page._reset()
        self.assertEqual(page.options['page'], options.defaults(murli.HINDI)['page'])


if __name__ == '__main__':
    unittest.main()
