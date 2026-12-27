"""New versions, from the app's page on GitHub: look for one, fetch it, check it, and install it when the app closes."""
import hashlib
import json
import os
import re
import sys
from collections import namedtuple
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

PAGE = 'https://github.com/bksrinivasvizag/Murli-Notice-Board-Maker'
LATEST = 'https://api.github.com/repos/bksrinivasvizag/Murli-Notice-Board-Maker/releases/latest'
FILES = f'{PAGE}/releases/download/'            # nothing is ever fetched from another place
FIRST_LOOK, LOOK_AGAIN = 20, 6 * 60 * 60        # seconds after the start
PATIENCE = 30000                                # milliseconds without an answer
NOT_REACHED = 'GitHub could not be reached. Is this PC connected to the internet?'

Release = namedtuple('Release', 'version text name url size sha notes')


def numbers(text):
    """(1, 10, 0) from “v1.10.0”, or None."""
    found = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', str(text).strip())
    return tuple(int(n) for n in found.groups()) if found else None


def read(answer):
    """The release in GitHub's answer, or None when it has no installer that can be checked."""
    try:
        data = json.loads(answer)
        version = numbers(data['tag_name'])
        if not version or data.get('draft') or data.get('prerelease'):
            return None
        for file in data['assets']:
            sha = re.fullmatch(r'sha256:([0-9a-f]{64})', str(file.get('digest')).lower())
            if sha and re.fullmatch(r'[\w.-]*Setup[\w.-]*\.exe', file['name']) and file['browser_download_url'].startswith(FILES):
                return Release(version, '.'.join(map(str, version)), file['name'], file['browser_download_url'], int(file['size']),
                               sha.group(1), str(data.get('body') or ''))
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def can_install():
    """Only a copy that Setup installed can be replaced by Setup."""
    return bool(getattr(sys, 'frozen', False)) and Path(sys.executable).with_name('unins000.exe').exists()


def is_whole(file, release):
    try:
        with open(file, 'rb') as opened:
            return hashlib.file_digest(opened, 'sha256').hexdigest() == release.sha
    except OSError:
        return False


class Updates(QObject):
    """Keep it for as long as the app runs: Qt breaks down when Python clears it away in the middle of the work."""
    changed = Signal()                          # something else is to be shown
    looked = Signal(bool)                       # a look has ended; whether the person asked for it

    def __init__(self, version, folder=None, parent=None):
        super().__init__(parent)
        self.version = numbers(version)
        self.folder = Path(folder or Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Murli Notice Board' / 'Updates')
        self.found, self.file, self.percent, self.problem = None, None, None, ''
        self.reply, self.net = None, QNetworkAccessManager(self)

    def _get(self, address):
        request = QNetworkRequest(QUrl(address))
        request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, 'Murli Notice Board Maker')
        request.setTransferTimeout(PATIENCE)
        self.problem = ''
        self.reply = self.net.get(request)
        return self.reply

    def _done(self):
        reply, self.reply = self.reply, None
        reply.deleteLater()
        return (reply, reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute),
                reply.error() == QNetworkReply.NetworkError.NoError)

    def look(self, asked=False):
        if not self.reply:
            self._get(LATEST).finished.connect(lambda: self._looked(asked))

    def _looked(self, asked):
        reply, code, good = self._done()
        if good or code == 404:                 # 404: nothing has been published yet
            found = read(bytes(reply.readAll())) if good else None
            found = found if found and found.version > self.version else None
            if found != self.found:
                self.found, self.file = found, None
            if found and not self.file and is_whole(self.folder / found.name, found):
                self.file = self.folder / found.name        # fetched the last time already
            self._tidy()
        else:
            self.problem = NOT_REACHED
        self.changed.emit()
        self.looked.emit(asked)

    def _tidy(self):
        """Old installers are of no use any more."""
        for file in self.folder.glob('*') if self.folder.is_dir() else ():
            if file != self.file:
                try:
                    file.unlink()
                except OSError:
                    pass

    def fetch(self):
        if self.reply or self.file or not self.found:
            return
        release, sha, size = self.found, hashlib.sha256(), 0
        part = self.folder / f'{release.name}.part'
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            opened = open(part, 'wb')
        except OSError as problem:
            self.problem = f'The new version could not be saved. ({problem})'
            self.changed.emit()
            return
        reply = self._get(release.url)
        self.percent = 0

        def more():
            nonlocal size
            data = bytes(reply.readAll())
            size += len(data)
            sha.update(data)
            try:
                opened.write(data)
            except OSError as problem:
                self.problem = f'The new version could not be saved. ({problem})'
                reply.abort()
                return
            percent = min(100, size * 100 // max(1, release.size))
            if percent != self.percent:
                self.percent = percent
                self.changed.emit()

        def finished():
            good = self._done()[2]
            self.percent = None
            try:
                opened.close()
                if good and sha.hexdigest() == release.sha:
                    os.replace(part, self.folder / release.name)
                    self.file = self.folder / release.name
                else:
                    self.problem = self.problem or ('The new version did not arrive whole, so it was thrown away. It is tried again later.'
                                                    if good else NOT_REACHED)
                    part.unlink(missing_ok=True)
            except OSError as problem:
                self.problem = f'The new version could not be saved. ({problem})'
            self.changed.emit()
        reply.readyRead.connect(more)
        reply.finished.connect(finished)
        self.changed.emit()

    def stop(self):
        """The app closes. What was not fetched whole is fetched again the next time."""
        self.blockSignals(True)
        if self.reply:
            self.reply.abort()

    def install(self, again):
        """Start Setup, which waits until this app has ended. `again` opens the app when it is done."""
        if not self.file or not is_whole(self.file, self.found):
            return False
        os.environ['PYINSTALLER_RESET_ENVIRONMENT'] = '1'       # the new app must not take over anything from this one
        try:
            os.startfile(self.file, 'open', '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /UPDATE' + (' /RESTART' if again else ''))
        except OSError:
            return False
        return True
