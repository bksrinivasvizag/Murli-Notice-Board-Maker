"""Murli Notice Board Maker: a week of Unicode text to one full page for each day, as PDF or Word."""
import sys


def main(arguments):
    if arguments[:1] == ['--word']:
        import wordfile
        return wordfile.run(*arguments[1:3])
    if arguments[:1] == ['--check']:
        return check()
    import window
    return window.show(arguments)


def check():
    """Used by build.ps1: 0 when the package has everything needed to make a PDF, a picture and a Word file."""
    try:
        import tempfile
        from pathlib import Path
        import window
        window.use_right_fonts()
        from PySide6.QtGui import QGuiApplication
        import murli
        import options
        import page
        import pdffile
        import picture
        import whatsapp
        import wordfile
        from PySide6.QtNetwork import QSslSocket
        import pythoncom, win32com.client                                       # noqa: E401, F401
        if not Path(window.__file__).with_name('help.md').exists() or not QSslSocket.supportsSsl():
            return 4
        app = QGuiApplication([])                                               # noqa: F841
        for language, text in ((murli.TELUGU, '28-12-26\nఓంశాంతి'), (murli.HINDI, '28-12-26\nओम् शान्ति')):
            own = options.defaults(language)
            pages = page.make(murli.read(text, language).days, own, {}, language)
            if not pdffile.make(pages, language, 'x').startswith(b'%PDF'):
                return 2
            if not picture.make(pages[0], language, 540, 960).startswith(b'\xff\xd8'):
                return 3
            with tempfile.TemporaryDirectory() as folder:
                wordfile.build(wordfile.describe(pages, own, language, 'x'), Path(folder) / 'x.docx')
                whatsapp.build(pages, own, language, 'x', Path(folder) / 'y.docx')
        return 0
    except Exception:
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
