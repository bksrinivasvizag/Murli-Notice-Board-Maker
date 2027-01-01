"""The pages, and the PDF made from them."""
import io
import unittest

import common
import pypdfium2
from PySide6.QtGui import QGuiApplication, QImage, QPainter

import murli
import options
import page
import pdffile

app = QGuiApplication.instance() or QGuiApplication([])


FONTS = {'usual fonts': (), 'printed fonts': page.fonts(murli.TELUGU)}      # the second may not be on every PC


def pages(language, change=None, marks=None, have=(), breaks=None):
    own = options.defaults(language, have)
    if change:
        change(own)
        options.set_page(own)
    return page.make(murli.read(common.text(language), language).days, own, marks or {}, language, breaks), own


class Pages(unittest.TestCase):
    def full(self, made, own):
        for one in made:
            self.assertEqual(one.over, 0)
            footer = next(i for i in one.items if i.part == 'footer')
            self.assertAlmostEqual(footer.rect.bottom(), own['height'] - own['margins']['bottom'], delta=1.5)
            last = max((i for i in one.items if i.part != 'footer'), key=lambda i: i.rect.bottom())
            self.assertLess(abs(footer.rect.top() - last.rect.bottom() - one.gap), 3)       # no empty space at the end
            for item in one.items:
                self.assertGreaterEqual(item.rect.left(), own['margins']['left'] - .1)
                spare = 2 if item.part == 'info' else 0         # empty room, so that no word is wrapped
                self.assertLessEqual(item.rect.right() - spare, own['width'] - own['margins']['right'] + .1)

    def test_every_page_is_full(self):
        for language, fonts in ((murli.HINDI, 'usual fonts'), *((murli.TELUGU, name) for name in FONTS)):
            for size, landscape in (('Legal', False), ('A4', False), ('A4', True), ('Letter', False)):
                with self.subTest(language=language, fonts=fonts, size=size, landscape=landscape):
                    made, own = pages(language, lambda o: o.update(page=size, landscape=landscape), have=FONTS[fonts])
                    self.full(made, own)
                    self.assertEqual(len({p.size for p in made}), 1)

    def test_headings_are_one_point_bigger(self):
        for language in common.FILES:
            made, _ = pages(language)
            main = next(i for i in made[0].items if i.part == 'main')
            self.assertEqual(main.look.size, made[0].size + 1)

    def test_each_level_has_its_own_font(self):
        def change(own):
            for level, name in (('h1', 'Mangal'), ('h2', 'Aparajita'), ('h3', 'Utsaah')):
                own['levels'][level]['font'] = name
        made, own = pages(murli.HINDI, change)
        fonts = {i.part: i.look.font for i in made[0].items}
        self.assertEqual([fonts['main'], fonts['center'], fonts['under'], fonts['body']],
                         ['Mangal', 'Aparajita', 'Utsaah', own['levels']['text']['font']])

    @unittest.skipUnless(options.PRINTED[0] in FONTS['printed fonts'], 'The printed fonts are not on this PC')
    def test_english_in_a_font_without_english(self):
        made, _ = pages(murli.TELUGU, have=FONTS['printed fonts'])
        footer = next(i for i in made[0].items if i.part == 'footer')
        text, font, size, bold, *_ = footer.pieces()[-1]
        self.assertEqual([text, font, bold], ['www.madhubanmurli.org', page.ENGLISH_FONT, True])          # as heavy as the heading font
        self.assertLess(size, footer.look.size)
        self.assertEqual(''.join(piece[0] for piece in footer.pieces()), footer.text)

    def test_english_looks_as_big_as_the_letters_beside_it(self):
        """In every font: the small letters are as high as the others, and never much thinner or thicker than need be."""
        for language, words in ((murli.TELUGU, 'వెబ్‌సైట్: www.madhubanmurli.org'), (murli.HINDI, 'वेबसाइट: www.madhubanmurli.org')):
            for family in page.fonts(language):
                look = page.Look(family, 25)
                item = page.Item('footer', look, words, page.shape(words, look, 2000)[1], 0, 2000)
                text, font, size, bold, *_ = item.pieces()[-1]
                share = page._height(page.SMALL, font) * size / (page._height(page.BODY[language], family) * look.size)
                self.assertEqual(text, 'www.madhubanmurli.org' if (font, size) != (family, 25) else words)
                self.assertAlmostEqual(share / page.AS_HIGH[language], 1, delta=page.NEARLY + .03, msg=family)
                if font != family:
                    beside = page._thickness(page.BODY[language], family) * look.size
                    here, other = (abs(page._thickness(page.SMALL, font, heavy) * size / beside - 1) for heavy in (bold, not bold))
                    self.assertLessEqual(here, other + .05, family)

    def test_a_sign_fits_the_letters_beside_it(self):
        """Also in a font with small letters, where ❖ came out twice as high. It stands in the middle of them."""
        for language, text in ((murli.TELUGU, '“పిల్లలూ”\nబాబా'), (murli.HINDI, '“बच्चे”\nबाबा')):
            days = murli.read(f'27-12-26\n{text}\n{text[-4:]}', language).days
            for font in page.fonts(language)[:12]:
                own = options.defaults(language)
                own['levels']['text']['font'] = font
                letters, sizes = page._height(page.BODY[language], font), []
                for percent in (100, 50, 200):
                    own['sign_sizes']['sunday'] = percent
                    [made] = page.make(days, own, {}, language)
                    sign, words = [i for i in made.items if i.part == 'sunday'][:2]
                    look, higher = sign.sign
                    high, middle = page._box(sign.text, look.font)
                    sizes.append(look.size / made.size)
                    with self.subTest(font=font, percent=percent):
                        self.assertEqual([sign.text, look.font, sign.look.size, words.sign], ['❖', 'Segoe UI Symbol', made.size, ()])
                        self.assertLess(high * look.size, letters * made.size * 1.36 * percent / 100 + .5)
                        self.assertAlmostEqual(middle * look.size + higher, letters * made.size / 2, delta=.26)
                        self.assertLess(page._measure('❖', look) + own['gaps']['sunday'] - words.x + sign.x, .01)
                self.assertAlmostEqual(sizes[1], sizes[0] / 2, delta=.05)
                self.assertAlmostEqual(sizes[2], sizes[0] * 2, delta=.1)

    def test_numbers_are_as_big_as_the_text(self):
        made, _ = pages(murli.TELUGU, lambda own: own['sign_sizes'].update(point=40))
        numbers = [i for i in made[0].items if i.part == 'point' and not i.beside]
        self.assertEqual([(i.text, i.sign, i.pieces()[0][2]) for i in numbers], [(f'{n}.', (), made[0].size) for n in (1, 2)])

    def test_space_after_numbers_and_labels(self):
        for language in common.FILES:
            for part, day in (('point', 0), ('sunday', 6), ('label', 0)):
                for gap in (3, 13, 60):
                    with self.subTest(language=language, part=part, day=day, gap=gap):
                        made, own = pages(language, lambda o: o['gaps'].update({part: gap}))
                        self.assertEqual(made[day].over, 0)
                        items = made[day].items
                        pairs = [(a, b) for a, b in zip(items, items[1:]) if a.part == part and b.beside]
                        widest = max(a.layout.lineAt(0).naturalTextWidth() / page.UNIT for a, _ in pairs)
                        self.assertEqual({round(b.x - own['margins']['left'] - widest - gap, 1) for _, b in pairs}, {0})

    def test_chosen_line_breaks(self):
        for language in common.FILES:
            day = murli.read(common.text(language), language).days[0]
            index = next(n for n, block in enumerate(day.blocks) if block.kind == 'center')
            text = day.blocks[index].text
            words = [n + 1 for n, letter in enumerate(text) if letter == ' ']
            for places in ([words[1]], [words[-1]], [words[1], words[3], words[5]]):
                with self.subTest(language=language, places=places):
                    made, _ = pages(language, breaks={f'{day.key}|{index}': [text, places]})
                    item = next(i for i in made[0].items if i.block == index)
                    begins = [item.layout.lineAt(n).textStart() for n in range(item.lines)]
                    self.assertTrue(set(places) <= set(begins), begins)
                    self.assertEqual([item.text.replace(page.BREAK, ' '), made[0].over], [text, 0])
            made, _ = pages(language, breaks={f'{day.key}|{index}': ['another text', [words[1]]]})
            usual, _ = pages(language)
            self.assertEqual([i.text for i in made[0].items], [i.text for i in usual[0].items])

    def test_a_line_ended_by_the_person_is_justified(self):
        for language in common.FILES:
            for have in FONTS.values() if language == murli.TELUGU else ((),):
                usual, _ = pages(language, have=have)
                item = max((i for i in usual[0].items if i.part == 'body' and i.block is not None), key=lambda i: i.lines)
                text, key = item.text, f'{usual[0].day.key}|{item.block}'
                second = item.layout.lineAt(1)
                words = [m.start() for m in page.re.finditer(r'\S+', text)]
                late = [w for w in words if w < second.textStart() + second.textLength()][-1]   # one word less in line 2
                for marks in ({}, {key: [text, [[words[1], words[3] - 1, 'bold', True]]]}):
                    with self.subTest(language=language, fonts=have, marks=bool(marks)):
                        made, _ = pages(language, have=have, marks=marks, breaks={key: [text, [words[1], late]]})
                        item = next(i for i in made[0].items if i.text.replace(page.BREAK, ' ') == text)
                        ended = [n for n in range(item.lines) if item.text[item.layout.lineAt(n).textStart()
                                                                          + item.layout.lineAt(n).textLength() - 1] == page.BREAK]
                        wide = [item.layout.lineAt(n).naturalTextWidth() / page.UNIT for n in ended]
                        self.assertEqual([len(ended), ended[0], made[0].over], [2, 0, 0])
                        self.assertLess(wide[0], item.width * page.FULL_ENOUGH)         # one word alone is left as it is
                        self.assertEqual(item.short_ends, {words[1] - 1})
                        self.assertAlmostEqual(wide[1], item.width, delta=.5)

    def test_a_long_website_line_stays_on_the_page(self):
        own = options.defaults(murli.TELUGU, page.fonts(murli.TELUGU))
        own['footer'] += ' మరియు ప్రతి రోజు ఉదయం మురళి క్లాస్ ఆరు గంటలకు ఇక్కడే జరుగుతుంది'
        for one in page.make(murli.read(common.text(murli.TELUGU), murli.TELUGU).days, own, {}, murli.TELUGU):
            *_, last, footer = one.items
            self.assertEqual(footer.lines, 2)
            self.assertAlmostEqual(footer.rect.bottom(), one.height - one.margins['bottom'], 3)
            self.assertLessEqual(last.rect.bottom(), footer.top + .1)

    def test_too_big_is_reported(self):
        made, _ = pages(murli.HINDI, lambda o: o.update(fill=False, size=40))
        self.assertTrue(all(p.over > 0 for p in made))


class Screen(unittest.TestCase):
    def ink(self, bold, have):
        """How dark the main heading is in the preview."""
        made, _ = pages(murli.TELUGU, lambda o: o['parts']['main'].update(bold=bold), have=have)
        picture = QImage(612, 1008, QImage.Format.Format_Grayscale8)
        picture.fill(255)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        page.draw(painter, made[0], murli.TELUGU)
        painter.end()
        box = next(i for i in made[0].items if i.part == 'main').rect.toAlignedRect()
        return sum(255 - picture.pixelColor(x, y).red() for x in range(box.left(), box.right())
                   for y in range(box.top(), box.bottom()))

    def test_bold_is_seen_in_a_font_without_bold_letters(self):
        for name, have in FONTS.items():
            with self.subTest(name):
                self.assertGreater(self.ink(True, have), self.ink(False, have) * 1.08)


class Pdf(unittest.TestCase):
    def test_text_can_be_copied(self):
        for language, fonts in ((murli.HINDI, 'usual fonts'), *((murli.TELUGU, name) for name in FONTS)):
            made, own = pages(language, have=FONTS[fonts])
            file = pypdfium2.PdfDocument(io.BytesIO(pdffile.make(made, language, 'x')))
            self.assertEqual(len(file), 7)
            for sheet, one in zip(file, made):
                self.assertAlmostEqual(sheet.get_width(), own['width'], delta=1)
                self.assertAlmostEqual(sheet.get_height(), own['height'], delta=1)
                got = common.squeeze(sheet.get_textpage().get_text_range()).replace('\ufffe', '-').replace('\x02', '-')
                for item in one.items:
                    with self.subTest(language=language, fonts=fonts, day=one.day.short, part=item.part):
                        self.assertEqual(got.count(common.squeeze(item.text)) > 0, True, item.text)
                self.assertEqual(len(got), sum(len(common.squeeze(i.text)) for i in one.items))     # nothing twice


class LettersAlone(unittest.TestCase):
    def items(self, language, size, text='', breaks=None):
        own = options.defaults(language)
        own.update(fill=False, size=size)
        days = murli.read(text or common.text(language), language).days
        return days, [i for p in page.make(days, own, {}, language, breaks) for i in p.items if i.block is not None and i.look.align != 'center']

    def test_none_stand_on_a_last_line(self):
        pulled, left = 0, []
        for language in common.FILES:
            for size in range(17, 30):
                for item in self.items(language, size)[1]:
                    left += [(size, item.text[-30:]) for one in page._alone(item.layout, item.text) if one[2] <= page.FEW]
                    self.assertGreaterEqual(item.look.size, size - .5)
                    pulled += bool(item.tight)
        self.assertGreater(pulled, 10)
        self.assertLessEqual(len(left), 1, left)        # rarely the spaces would have to become too narrow

    def test_they_are_counted_as_one_reads_them(self):
        for word, count in (('है।', 1), ('क्या', 1), ('बनो।', 2), ('శక్తి', 2), ('చేయండి.', 3), ('క్ష్మీ', 1), ('“”', 0)):
            self.assertEqual(len(page.LETTER.findall(word)), count, word)

    def test_lines_the_person_ended(self):
        text = '28-12-26\n“बच्चे”\n' + 'एक बाप से पूरा वर्सा लेने की हॉबी रखनी है और सब बातों को भूल जाना है ' * 3
        days, items = self.items(murli.HINDI, 25, text)
        line = items[-1].layout.lineAt(1)
        place = days[0].blocks[1].text.index(' ', line.textStart()) + 1       # after the first word of line 2
        key = f'{days[0].key}|1'
        breaks = {key: [days[0].blocks[1].text, [place]]}
        item = self.items(murli.HINDI, 25, text, breaks)[1][-1]
        self.assertEqual([item.layout.lineAt(1).textStart(), item.text[place - 1], bool(item.tight)], [place, page.BREAK, True])
        # A short line the person made on purpose stays
        end = days[0].blocks[1].text.rindex(' ') + 1
        breaks[key][1] = [end]
        item = self.items(murli.HINDI, 25, text, breaks)[1][-1]
        self.assertEqual(item.layout.lineAt(item.lines - 1).textStart(), end)


class Spacing(unittest.TestCase):
    def test_own_space_between_lines_and_topics(self):
        for language in common.FILES:
            def own(options_):
                options_.update(auto_lines=False, lines=120, auto_topics=False, topics=15)
            made, _ = pages(language, own)
            for one in made:
                self.assertEqual([round(one.lines), one.gap, one.over], [120, 15, 0])
                items = [i for i in one.items if i.part != 'footer']
                for before, item in zip(items, items[1:]):
                    if item.gap:
                        self.assertAlmostEqual(item.top - max(i.rect.bottom() for i in items[:items.index(item)]), 15)
                self.assertGreaterEqual(one.items[-1].top - max(i.rect.bottom() for i in items), 14.9)      # the website line too
            for name in ('auto_lines', 'auto_topics'):
                made, chosen = pages(language, lambda o: o.update(auto_lines=False, lines=105, auto_topics=False, topics=9) or o.update({name: True}))
                self.assertTrue(all(one.over == 0 for one in made))
                self.assertGreater(len({round(one.lines if name == 'auto_lines' else one.gap, 1) for one in made}), 1)

    def test_more_space_at_one_place(self):
        for language in common.FILES:
            own = options.defaults(language)
            days = murli.read(common.text(language), language).days
            block = next(n for n, b in enumerate(days[0].blocks) if b.kind == 'section')
            wanted = {f'{days[0].key}|{block}': [days[0].blocks[block].text, 40], f'{days[0].key}|footer': [own['footer'], 25],
                      f'{days[1].key}|0': ['another text', 30]}
            made = page.make(days, own, {}, language, {}, wanted)
            place = next(n for n, i in enumerate(made[0].items) if i.block == block)
            before = max(i.rect.bottom() for i in made[0].items[:place])
            self.assertAlmostEqual(made[0].items[place].top - before, made[0].gap + 40)
            self.assertGreaterEqual(made[0].items[-1].top - max(i.rect.bottom() for i in made[0].items[:-1]), made[0].gap + 24.9)
            self.assertEqual([[i.extra for i in made[1].items if i.extra], made[0].over], [[], 0])


class Words(unittest.TestCase):
    """What a person can change in selected words."""

    def first(self, language, *spans, size=22, block=None):
        own = options.defaults(language)
        own.update(fill=False, size=size)
        day = murli.read(common.text(language), language).days[0]
        block = next(n for n, b in enumerate(day.blocks) if b.kind == 'section') if block is None else block
        text = day.blocks[block].text
        marks = {f'{day.key}|{block}': [text, [[0, len(text), *span] for span in spans]]} if spans else {}
        made = page.make([day], own, marks, language)
        return made, next(i for i in made[0].items if i.block == block)

    def test_letter_spacing_is_a_share_of_the_width(self):
        for language in common.FILES:
            usual = self.first(language)[1].layout.lineAt(0).naturalTextWidth()
            for percent in (90, 95, 105):
                item = self.first(language, ('letters', percent))[1]
                self.assertAlmostEqual(item.layout.lineAt(0).naturalTextWidth() / usual * 100, percent, delta=.6)
                self.assertTrue(all((gap < 0) == (percent < 100) for gap in item.gaps()))
            self.assertEqual(set(self.first(language)[1].gaps()), {0})

    def test_a_line_comes_up_with_closer_letters(self):
        text = '05-01-27\n“పిల్లలూ”\nపాట:- మిమ్మల్ని పొంది మేము జగత్తునే పొందాము... (తుమ్హే పాకే హమ్ నే...)'
        own = options.defaults(murli.TELUGU)
        own['fill'] = False
        day = murli.read(text, murli.TELUGU).days[0]
        whole = day.blocks[1].text

        def lines(size, percent):
            own['size'] = size
            made = page.make([day], own, {f'{day.key}|1': [whole, [[0, len(whole), 'letters', percent]]]}, murli.TELUGU)
            return made[0].items[-2].lines
        size = next(s / 2 for s in range(20, 100) if lines(s / 2, 100) == 2)        # the first at which it does not fit
        self.assertEqual(lines(size, 95), 1)

    def test_styles_of_words_and_parts(self):
        for language in common.FILES:
            made, item = self.first(language, ('italic', True), ('underline', True), ('bold', True))
            self.assertEqual([piece[3:] for piece in item.pieces()], [(True, True, True)] * len(item.pieces()))
            self.assertEqual(page._underlined(item, 0, len(item.text)), [(0, len(item.text))])
            made, _ = pages(language, lambda o: o['parts']['body'].update(italic=True))
            self.assertEqual({i.look.italic for i in made[0].items if i.part == 'body'}, {True})
            self.assertEqual({i.look.italic for i in made[0].items if i.part != 'body'}, {False})

    def test_the_pdf_keeps_its_text(self):
        for language in common.FILES:
            for spans in ((('italic', True), ('bold', True)), (('underline', True), ('letters', 92), ('italic', True))):
                made, _ = self.first(language, *spans)
                sheet = pypdfium2.PdfDocument(io.BytesIO(pdffile.make(made, language, 'x')))[0]
                got = common.squeeze(sheet.get_textpage().get_text_range()).replace('\ufffe', '-').replace('\x02', '-')
                self.assertEqual(got, common.squeeze(''.join(i.text for i in made[0].items)))


if __name__ == '__main__':
    unittest.main()
