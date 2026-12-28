# Murli Notice Board Maker

Turns a week of Unicode Telugu or Hindi Murli text into notice board pages, one full page for each date, and saves them as PDF, Word, JPEG or a Word file for WhatsApp.

## Download

| Computer | File |
|---|---|
| **Windows 10 or 11** (64-bit) | [Murli-Notice-Board-Maker-Setup.exe](https://github.com/bksrinivasvizag/Murli-Notice-Board-Maker/releases/latest/download/Murli-Notice-Board-Maker-Setup.exe) |

Run the file. If “Windows protected your PC” appears, click *More info*, then *Run anyway* (the installer is not signed). From then on the app finds new versions by itself and installs them when you close it.

## What it does

- **Text on the left, finished pages on the right.** Paste the week's text or open a file. Each date gets its own page, with the letters as big as the page allows.
- **Full Murlis:** takes only the parts for the notice board out of the Word or RTF files of whole Murlis, from a folder, from several files, or from one file with a whole month.
- **Your own look:** page size, margins, fonts and sizes for each kind of heading, spaces, and signs before points. Click on the page to change a heading, a word or a line break.
- **Save multiple files:** one click saves PDF, Word, JPEG and WhatsApp files. Each kind has its own folder, its own file name (automatic from the date, or typed), and one file for all days or one for each day.
- Everything is remembered for the next week.

**How each thing works** is in the app under *Help* (F1), and here: [App/help.md](App/help.md).

## Good to know

- Microsoft Word is used, when it is on the PC, to check that every day fits on one page in the Word file.
- The fonts you choose must be installed on the PC. A PDF carries its fonts with it; a Word file does not. No fonts come with the app. For Telugu it starts with *Brahma Unicode* and *Priyaanka Unicode* when they are installed, otherwise with *Gidugu* and *Mandali*; for Hindi with *Kokila*.
- The app sends nothing anywhere. It only asks GitHub whether there is a new version, and you can switch that off in the *Help* menu.

## For the developer

The app is in `App`: Python 3 with PySide6. `App\build.ps1` runs the tests and makes the installer with PyInstaller and Inno Setup 6. The tests need a week of text in `App\tests\telugu.txt` and `App\tests\hindi.txt`; these are not included. Without them, use `build.ps1 -SkipTests`.

To publish a version, raise `VERSION` in `App\window.py`, build, and make a GitHub release named like `v1.10.0` with the installer as `Murli-Notice-Board-Maker-Setup.exe`. Every installed copy then offers it.

## Licence

[MIT](LICENSE). The parts it is made with are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
