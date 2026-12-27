"""The Word file for WhatsApp, with *stars* around everything bold."""
import re
import unittest

import common
from docx import Document
from PySide6.QtGui import QGuiApplication

import murli
import options
import page
import whatsapp

app = QGuiApplication.instance() or QGuiApplication([])
STARRED = {'main', 'section', 'center', 'under'}


class WhatsApp(unittest.TestCase):
    def lines(self, language, marks=None, text=None, have=()):
        own = options.defaults(language, have)
        self.week = murli.read(text or common.text(language), language)
        path = common.folder(self) / 'x.docx'
        whatsapp.build(page.make(self.week.days, own, marks or {}, language), own, language, 'x', path)
        return [p.text for p in Document(path).paragraphs]

    def test_headings_have_stars_and_text_does_not(self):
        for language in common.FILES:
            for have in ((), page.fonts(language)):         # the printed heading font is heavy without being “bold”
                lines = self.lines(language, have=have)
                for day in self.week.days:
                    for block in day.blocks:
                        with self.subTest(language=language, day=day.short, text=block.text[:30]):
                            if block.kind in STARRED:
                                self.assertIn(f'*{block.text}*', lines)
                            elif block.kind == 'qa':
                                self.assertIn(f'*{block.label}* {block.text}', lines)
                            else:
                                self.assertIn(f'{block.label} {block.text}'.strip(), lines)

    def test_every_star_works_in_whatsapp(self):
        for language in common.FILES:
            for line in self.lines(language):
                self.assertEqual(line.count('*') % 2, 0, line)
                for before, words, after in re.findall(r'(^|.)\*([^*]+)\*(.|$)', line):
                    self.assertEqual([before.strip(), words, after.strip()], ['', words.strip(), ''], line)
                self.assertNotRegex(line, r'\*www|org\*')

    def test_the_date_line_has_one_pair_of_stars(self):
        lines = self.lines(murli.TELUGU)
        self.assertEqual(lines[1], f'*{"  ".join(self.week.days[0].info)}*')

    def test_marked_words(self):
        text = '28-12-26\n"मीठे बच्चे"\nयह ब्राह्मण कुल सबसे बड़ा है'
        body = 'यह ब्राह्मण कुल सबसे बड़ा है'
        lines = self.lines(murli.HINDI, {'2026-12-28|1': [body, [[3, 15, 'bold', True], [0, len(body), 'italic', True], [0, 9, 'underline', True], [0, 9, 'letters', 95]]]}, text)
        self.assertIn(f'{body[:3]}*{body[3:15].strip()}*{body[15:] if body[14] != " " else " " + body[15:]}', lines)

    def test_stars_already_typed_are_not_doubled(self):
        lines = self.lines(murli.HINDI, text='28-12-26\n*"मीठे बच्चे"*\nयह कुल है')
        self.assertIn('*"मीठे बच्चे"*', lines)


if __name__ == '__main__':
    unittest.main()
