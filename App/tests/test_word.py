"""The Word file, counted by Microsoft Word itself."""
import json
import math
import unittest

import common
from docx import Document
from docx.oxml.ns import qn
from PySide6.QtGui import QGuiApplication

import murli
import options
import page
import wordfile

app = QGuiApplication.instance() or QGuiApplication([])


class Word(unittest.TestCase):
    def made(self, language, have=(), first_words=0, **change):
        own = options.defaults(language, have)
        own.update(change)
        options.set_page(own)
        week = murli.read(common.text(language), language)
        breaks = {}
        for day in week.days if first_words else ():        # every paragraph goes to a new line after so many words
            for n, block in enumerate(day.blocks):
                spaces = [i for i, letter in enumerate(block.text) if letter == ' ']
                if len(spaces) >= first_words:
                    breaks[f'{day.key}|{n}'] = [block.text, [spaces[first_words - 1] + 1]]
        return json.loads(json.dumps(wordfile.describe(page.make(week.days, own, {}, language, breaks), own, language, 'x')))

    def test_text_and_fonts(self):
        for language in common.FILES:
            data, path = self.made(language), common.folder(self) / 'x.docx'
            wordfile.build(data, path)
            file = Document(path)
            rows = [row for day in data['days'] for row in day]
            self.assertEqual([common.squeeze(p.text) for p in file.paragraphs],
                             [common.squeeze(''.join(r[0] for r in row['runs'])) for row in rows])
            self.assertEqual(file.styles['Heading 1'].font.size.pt, data['levels']['h1'][1])
            self.assertEqual(sum(bool(p.paragraph_format.page_break_before) for p in file.paragraphs), 6)

    def test_signs_have_a_font_that_knows_them(self):
        own = options.defaults(murli.TELUGU)
        own['parts']['sunday']['sign'] = '★'
        days = murli.read('03-01-27\n“పిల్లలూ”\nఒకటి ❖ రెండు\nమూడు', murli.TELUGU).days
        path = common.folder(self) / 'x.docx'
        wordfile.build(wordfile.describe(page.make(days, own, {}, murli.TELUGU), own, murli.TELUGU, 'x'), path)
        runs = [(run.text, run.font.name) for p in Document(path).paragraphs for run in p.runs if p.text.startswith('★')]
        self.assertEqual([text for text, font in runs if font == 'Segoe UI Symbol'], ['★', '❖', '★'])

    def test_signs_are_as_big_and_as_high_as_on_the_page(self):
        own = options.defaults(murli.TELUGU)
        days = murli.read('03-01-27\n“పిల్లలూ”\nఒకటి\nమూడు', murli.TELUGU).days
        for percent in (100, 60, 200):
            own['sign_sizes']['sunday'] = percent
            made = page.make(days, own, {}, murli.TELUGU)
            look, higher = next(i.sign for i in made[0].items if i.sign)
            path = common.folder(self) / 'x.docx'
            wordfile.build(json.loads(json.dumps(wordfile.describe(made, own, murli.TELUGU, 'x'))), path)
            file = Document(path)
            self.assertEqual([file.styles['Murli Sunday Points'].font.name, file.styles['Murli Sunday Points'].font.size.pt], ['Mandali', made[0].size])
            signs = [run for p in file.paragraphs for run in p.runs if run.text == '❖']
            self.assertEqual([run.font.size.pt for run in signs], [look.size] * 2)
            for run in signs:
                place = run._r.rPr.find(qn('w:position'))
                self.assertEqual(int(place.get(qn('w:val'))) if place is not None else 0, higher * 2)
                order = [child.tag.split('}')[1] for child in run._r.rPr]
                self.assertEqual(order, [t for t in ('rFonts', 'b', 'bCs', 'i', 'iCs', 'color', 'position', 'sz', 'szCs', 'u', 'lang') if t in order])

    def test_letters_that_were_pulled_up(self):
        """Only the spaces are narrower in Word too, so that it breaks the lines in the same places."""
        own = options.defaults(murli.HINDI)
        days = murli.read(common.text(murli.HINDI), murli.HINDI).days
        seen = 0
        for size in range(20, 28):
            own.update(fill=False, size=size)
            made = page.make(days, own, {}, murli.HINDI)
            tight = {item.text: item.tight[0][2] for p in made for item in p.items if item.tight and not item.spans}
            path = common.folder(self) / 'x.docx'
            wordfile.build(wordfile.describe(made, own, murli.HINDI, 'x'), path)
            for paragraph in Document(path).paragraphs:
                text = paragraph.text.split('\t')[-1]
                narrow = {(run.text.strip(), run._r.rPr.find(qn('w:spacing')).get(qn('w:val'))) for run in paragraph.runs
                          if run._r.rPr is not None and run._r.rPr.find(qn('w:spacing')) is not None}
                if text in tight:
                    self.assertEqual(narrow, {('', str(-math.ceil(tight[text] * 20)))})
                    seen += 1
                else:
                    self.assertEqual(narrow, set())
        self.assertGreater(seen, 2)

    def test_styles_letter_spacing_and_space_above(self):
        for language in common.FILES:
            own = options.defaults(language)
            days = murli.read(common.text(language), language).days[:1]
            day, block = days[0], next(n for n, b in enumerate(days[0].blocks) if b.kind == 'body')
            text = day.blocks[block].text
            end = text.index(' ', len(text) // 2)
            marks = {f'{day.key}|{block}': [text, [[0, end, 'italic', True], [0, end, 'underline', True], [0, end, 'letters', 94]]]}
            made = page.make(days, own, marks, language, {}, {f'{day.key}|{block}': [text, 30]})
            path = common.folder(self) / 'x.docx'
            wordfile.build(json.loads(json.dumps(wordfile.describe(made, own, language, 'x'))), path)
            row = next(p for p in Document(path).paragraphs if common.squeeze(p.text) == common.squeeze(text))
            self.assertGreater(row.paragraph_format.space_before.pt, 29)
            marked = ''
            for run in row.runs:
                settings = run._r.rPr
                if settings is not None and settings.find(qn('w:iCs')) is not None and settings.find(qn('w:iCs')).get(qn('w:val')) == '1':
                    marked += run.text
                    self.assertEqual([run.italic, run.underline], [True, True])
                    self.assertLess(int(settings.find(qn('w:spacing')).get(qn('w:val'))), 0)
                    order = [child.tag.split('}')[1] for child in settings]
                    self.assertEqual(order, [t for t in ('rFonts', 'b', 'bCs', 'i', 'iCs', 'color', 'spacing', 'sz', 'szCs', 'u', 'lang') if t in order])
            self.assertEqual(marked.strip(), text[:end].strip())

    def test_room_for_a_long_website_line(self):
        own = options.defaults(murli.TELUGU, page.fonts(murli.TELUGU))
        own['footer'] += ' మరియు ప్రతి రోజు ఉదయం మురళి క్లాస్ ఆరు గంటలకు ఇక్కడే జరుగుతుంది'
        pages = page.make(murli.read(common.text(murli.TELUGU), murli.TELUGU).days, own, {}, murli.TELUGU)
        path = common.folder(self) / 'x.docx'
        wordfile.build(wordfile.describe(pages, own, murli.TELUGU, 'x'), path)
        section, footer = Document(path).sections[0], pages[0].items[-1]
        self.assertAlmostEqual(section.bottom_margin.pt, own['margins']['bottom'] + 2 * footer.step, delta=.1)

    def test_only_a_very_short_line_is_not_justified(self):
        own = options.defaults(murli.TELUGU)
        days = murli.read(common.text(murli.TELUGU), murli.TELUGU).days
        breaks = {}
        for day in days:
            for n, block in enumerate(day.blocks):
                spaces = [i for i, letter in enumerate(block.text) if letter == ' ']
                if len(spaces) >= 6:
                    breaks[f'{day.key}|{n}'] = [block.text, [spaces[5] + 1]]
        made = page.make(days, own, {}, murli.TELUGU, breaks)
        text = ''.join(run[0] for day in wordfile.describe(made, own, murli.TELUGU, 'x')['days'] for row in day for run in row['runs'])
        seen = set()
        for item in (i for one in made for i in one.items if i.look.align == 'justify' and page.BREAK in i.text):
            first, rest = item.text.split(page.BREAK, 1)
            short = page._measure(first, item.look) < item.width / 2
            self.assertIn(first + ('\t' if short else '') + page.BREAK + rest, text)      # a tab stops Word from spreading it
            seen.add(short)
        self.assertEqual(seen, {True, False})

    @unittest.skipUnless(wordfile.word_is_installed(), 'Microsoft Word is not on this PC')
    def test_word_needs_one_page_for_each_day(self):
        own = common.folder(self)
        jobs = [(self.made(language, page=size), own / f'{language} {size}.docx')
                for language in common.FILES for size in ('Legal', 'A4')]
        jobs.append((self.made(murli.HINDI, gaps={'point': 3, 'sunday': 3, 'label': 60}), own / 'spaces.docx'))
        jobs.append((self.made(murli.TELUGU, page.fonts(murli.TELUGU), 2), own / 'chosen lines.docx'))
        jobs.append((self.made(murli.TELUGU, page.fonts(murli.TELUGU)), own / 'printed fonts.docx'))
        process = wordfile.start(jobs, own)
        self.assertEqual(process.wait(110), wordfile.CHECKED)
        self.assertTrue(all(path.exists() for _, path in jobs))


if __name__ == '__main__':
    unittest.main()
