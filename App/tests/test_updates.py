"""New versions, from a server on this PC in place of GitHub."""
import hashlib
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import common
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

import options
import updates
import window

app = QApplication.instance() or QApplication([])
window.prepare(app)
KEPT = []                                       # the app has one Updates for as long as it runs, so none is cleared away here
SETUP = b'MZ' + bytes(range(256)) * 3000


class GitHub(BaseHTTPRequestHandler):
    answers = {}

    def do_GET(self):
        code, data = self.answers.get(self.path, (404, b''))
        self.send_response(code)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


class Updates(unittest.TestCase):
    def setUp(self):
        self.folder = common.folder(self)
        server = ThreadingHTTPServer(('127.0.0.1', 0), GitHub)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.place = f'http://127.0.0.1:{server.server_port}'
        for name, value in (('LATEST', f'{self.place}/latest'), ('FILES', f'{self.place}/download/')):
            patcher = patch.object(updates, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.updates = self.make('1.10.0')

    def make(self, version):
        KEPT.append(updates.Updates(version, self.folder / 'Updates'))
        return KEPT[-1]

    def publish(self, version='v1.11.0', data=SETUP, sha=None, name='Murli-Setup.exe', place=None, **more):
        file = {'name': name, 'browser_download_url': f'{place or self.place}/download/{name}', 'size': len(data),
                'digest': sha if sha is not None else 'sha256:' + hashlib.sha256(SETUP).hexdigest()}
        GitHub.answers = {'/latest': (200, json.dumps({'tag_name': version, 'assets': [file], 'body': '- Better\n\n## Download\nx', **more}).encode()),
                          f'/download/{name}': (200, data)}

    def wait(self, of, act):
        act()
        loop = QEventLoop()
        QTimer.singleShot(20000, loop.quit)
        look = QTimer()
        look.timeout.connect(lambda: of.reply or loop.quit())
        look.start(5)
        loop.exec()

    def look(self):
        self.wait(self.updates, self.updates.look)
        return self.updates.found and self.updates.found.text

    def test_which_version_is_newer(self):
        for version, found in (('v1.11.0', '1.11.0'), ('1.10.1', '1.10.1'), ('v2.0.0', '2.0.0'), ('v1.10.0', None), ('v1.9.9', None), ('new', None)):
            self.publish(version)
            self.assertEqual(self.look(), found, version)

    def test_only_a_whole_release_counts(self):
        for more in ({'sha': ''}, {'name': 'Source.zip'}, {'place': 'http://elsewhere.example'}, {'draft': True}, {'prerelease': True}, {'assets': None}):
            self.publish(**more)
            self.assertIsNone(self.look(), more)
        for answer, problem in (((200, b'<html>'), ''), ((404, b''), ''), ((500, b''), updates.NOT_REACHED)):
            GitHub.answers = {'/latest': answer}
            self.assertIsNone(self.look())
            self.assertEqual(self.updates.problem, problem)

    def test_fetch_and_install(self):
        self.publish()
        (self.folder / 'Updates').mkdir()
        (self.folder / 'Updates' / 'old.exe').write_bytes(b'old')
        self.look()
        self.wait(self.updates, self.updates.fetch)
        self.assertEqual([f.name for f in (self.folder / 'Updates').iterdir()], ['Murli-Setup.exe'])
        self.assertEqual(self.updates.file.read_bytes(), SETUP)
        with patch.object(updates.os, 'startfile') as start:
            self.assertTrue(self.updates.install(True))
            self.assertIn('/UPDATE /RESTART', start.call_args.args[2])
            self.assertTrue(self.updates.install(False))
            self.assertNotIn('/RESTART', start.call_args.args[2])
        again = self.make('1.10.0')      # the next time it is there already
        self.wait(again, again.look)
        self.assertEqual(again.file, self.updates.file)
        self.updates.file.write_bytes(b'something else')
        with patch.object(updates.os, 'startfile') as start:
            self.assertFalse(self.updates.install(True))
            self.assertFalse(start.called)
        newest = self.make('1.11.0')     # after the update its installer goes
        self.wait(newest, newest.look)
        self.assertEqual([newest.found, list((self.folder / 'Updates').iterdir())], [None, []])

    def test_a_broken_file_is_thrown_away(self):
        self.publish(data=SETUP[:-5])
        self.look()
        self.wait(self.updates, self.updates.fetch)
        self.assertIsNone(self.updates.file)
        self.assertIn('did not arrive whole', self.updates.problem)
        self.assertEqual(list((self.folder / 'Updates').iterdir()), [])

    def test_in_the_window(self):
        store = options.Store(self.folder / 'saved.json')
        with patch.object(updates, 'can_install', return_value=True):
            made = window.MainWindow(store)
            KEPT.append(made)
            made.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            made.show()
            self.addCleanup(made.close)
            made.updates.folder, made.updates.version = self.folder / 'Updates', (1, 10, 0)
            self.assertFalse(made.news.isVisible())
            self.publish('v1.10.0')
            with patch.object(QMessageBox, 'information') as said:
                self.wait(made.updates, made._look_now)
                self.assertIn('newest version', said.call_args.args[2])
            GitHub.answers = {'/latest': (500, b'')}
            with patch.object(QMessageBox, 'warning') as said:
                self.wait(made.updates, made._look)                     # by itself it says nothing
                self.assertFalse(said.called)
                self.wait(made.updates, made._look_now)
                self.assertTrue(said.called)
            store.updates['install'] = False
            self.publish()
            self.wait(made.updates, made._look)
            self.assertEqual([made.news.isVisible(), made.news.text(), made.updates.file], [True, 'New version 1.11.0', None])
            with patch.object(updates.os, 'startfile') as start, patch.object(window.NewVersion, 'exec') as box:
                box.return_value = QDialog.DialogCode.Rejected
                made.news.click()
                self.assertFalse(made.waiting)
                box.return_value = QDialog.DialogCode.Accepted
                self.wait(made.updates, made.news.click)                # fetched, closed, installed, opened again
                self.assertFalse(made.isVisible())
                self.assertIn('/RESTART', start.call_args.args[2])
        self.assertEqual(options.Store(self.folder / 'saved.json').updates, {'look': True, 'install': False})

    def test_install_when_closing(self):
        for allowed, ending, times in ((True, False, 1), (False, False, 0), (True, True, 0)):
            store = options.Store(self.folder / f'{allowed}{ending}.json')
            store.updates['install'] = allowed
            with patch.object(updates, 'can_install', return_value=True), patch.object(updates.os, 'startfile') as start:
                made = window.MainWindow(store)
                KEPT.append(made)
                made.updates.folder, made.updates.version, made.ending = self.folder / f'{allowed}{ending}', (1, 10, 0), ending
                self.publish()
                self.wait(made.updates, made._look)
                self.assertEqual(bool(made.updates.file), allowed)
                made.close()
                self.assertEqual(start.call_count, times)

    def test_close_in_the_middle_of_a_download(self):
        self.publish()
        with patch.object(updates, 'can_install', return_value=True), patch.object(updates.os, 'startfile') as start:
            made = window.MainWindow(options.Store(self.folder / 'saved.json'))
            KEPT.append(made)
            made.updates.folder, made.updates.version = self.folder / 'Updates', (1, 10, 0)
            made.store.updates['install'] = False
            self.wait(made.updates, made._look)
            made.waiting, made.store.updates['install'] = True, True
            made.updates.fetch()
            with patch.object(QMessageBox, 'warning') as said:
                made.close()
            self.assertEqual([made.updates.reply, made.updates.file, start.called, said.called], [None, None, False, False])
            self.assertEqual(list((self.folder / 'Updates').iterdir()), [])

    def test_help_and_about(self):
        made = window.MainWindow(options.Store(self.folder / 'saved.json'))
        self.addCleanup(made.close)
        help_ = window.Help()
        self.assertGreater(help_.topics.count(), 10)
        for number in range(help_.topics.count()):
            help_.topics.setCurrentRow(number)
            self.assertIn(help_.topics.item(number).text(), help_.text.toPlainText())
        box = window.NewVersion(made, updates.Release((1, 11, 0), '1.11.0', 'x', 'x', 1, 'x', '- Better\n\n## Download\nx'), True)
        self.assertEqual(box.findChild(window.QTextBrowser).toPlainText().strip(), 'Better')
        with patch.object(QMessageBox, 'exec') as shown, patch.object(window.QDesktopServices, 'openUrl') as opened:
            made._about()
            self.assertTrue(shown.called)
            self.assertFalse(opened.called)


if __name__ == '__main__':
    unittest.main()
