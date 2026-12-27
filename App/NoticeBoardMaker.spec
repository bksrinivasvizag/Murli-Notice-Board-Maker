# PyInstaller recipe: puts the app and Python in one folder.
import re
from importlib import metadata
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

here = Path(SPECPATH)
name = 'Murli Notice Board Maker'
version = re.search(r"^VERSION = '(.+)'", (here / 'window.py').read_text('utf-8'), re.M).group(1)
numbers = tuple(int(n) for n in version.split('.')) + (0,)

# The licences of the free libraries inside the app travel with it.
licences = []
for library in ('PySide6_Essentials', 'shiboken6', 'pypdf', 'python-docx', 'lxml', 'pywin32', 'typing_extensions'):
    for file in metadata.files(library) or []:
        if re.search(r'licen[cs]e|copying|notice', str(file), re.I) and file.locate().is_file() \
                and file.suffix.lower() not in ('.py', '.pyc'):
            licences.append((str(file.locate()), f'licences/{library}'))

a = Analysis(
    [str(here / 'main.py')],
    pathex=[str(here)],
    datas=[(str(here / 'icon.ico'), '.'), (str(here / 'help.md'), '.'), *licences, *collect_data_files('docx')],
    hiddenimports=['pythoncom', 'pywintypes', 'win32com.client', 'win32timezone'],
    excludes=['tkinter', 'unittest.mock', 'cryptography', 'PIL', 'pypdfium2', 'pdfplumber'],
)
a.binaries = [b for b in a.binaries if 'opengl32sw' not in b[0].lower()]     # 20 MB for 3D, not used here

exe = EXE(
    PYZ(a.pure), a.scripts, exclude_binaries=True, name=name, console=False, upx=False,
    icon=str(here / 'icon.ico'),
    version=VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[StringFileInfo([StringTable('040904B0', [
                  StringStruct('FileDescription', name), StringStruct('ProductName', name),
                  StringStruct('FileVersion', version), StringStruct('ProductVersion', version),
                  StringStruct('OriginalFilename', f'{name}.exe')])]),
              VarFileInfo([VarStruct('Translation', [1033, 1200])])]),
)
COLLECT(exe, a.binaries, a.datas, name=name, upx=False)
