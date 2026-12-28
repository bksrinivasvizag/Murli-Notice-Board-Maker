"""Taking the notice board parts out of the files of whole Murlis."""
import os
import unittest
from datetime import date

import common
import fullmurli
import murli


def parts(day):
    return [(block.kind, common.squeeze(block.label + block.text).replace('-', '')) for block in day.blocks]


class Taking(unittest.TestCase):
    def setUp(self):
        self.folder = common.folder(self)

    def week(self, language):
        return murli.read(common.text(language), language).days

    def test_the_same_as_the_printed_board(self):
        """Each day is made into a whole Murli, and must come back as it was."""
        for language in common.FILES:
            for number, day in enumerate(self.week(language)[:6]):
                for broken in (False, True):
                    with self.subTest(language, day=day.short, broken=broken):
                        path = common.full_murli(self.folder / f'{language}{number}{broken}.docx', language, day, broken)
                        [one] = fullmurli.take(path)
                        self.assertEqual([one.language, one.date, one.missing], [language, day.date, []])
                        self.assertGreater(one.left_out, 4000)
                        again = murli.read(one.text, language).days
                        self.assertEqual([len(again), again[0].info], [1, day.info])
                        self.assertEqual(parts(again[0]), parts(day))
                        [same] = fullmurli.take(common.as_rtf(path))
                        self.assertEqual([same.date, same.text, same.missing], [one.date, one.text, []])

    def test_a_sunday_leaves_space_for_the_points(self):
        for language in common.FILES:
            day = self.week(language)[6]
            for broken in (False, True):
                with self.subTest(language, broken=broken):
                    [one] = fullmurli.take(common.full_murli(self.folder / f'{language}{broken}.docx', language, day, broken))
                    self.assertEqual([one.missing, one.points_wanted], [[], True])
                    again = murli.read(one.text, language).days[0]
                    self.assertEqual(parts(again), [part for part in parts(day) if part[0] != 'sunday'])
                    self.assertEqual(one.text.split('\n')[2:5], ['', '', ''])
                    lines = one.text.split('\n')
                    lines[2:4] = 'क', 'ख'           # what the person types there
                    self.assertEqual([b.kind for b in murli.read('\n'.join(lines), language).days[0].blocks][:4],
                                     ['main', 'sunday', 'sunday', 'center'])

    def test_a_sunday_with_typed_points_stays(self):
        def sunday(text, wanted):
            return fullmurli.Taken('', murli.HINDI, date(2027, 1, 3), f'03-01-27\n"नया"\n{text}वरदान:- भव', points_wanted=wanted)
        typed, taken = '03-01-27\n"बच्चे"\n❖ एक\nवरदान:- भव', [sunday('\n\n\n', True)]
        self.assertEqual([fullmurli.combine(taken, typed, murli.HINDI), taken], [typed, []])
        self.assertIn('03 Jan stays as it was', fullmurli.report([], [], [date(2027, 1, 3)])[1])
        taken = [sunday('\n\n\n', True)]
        self.assertIn('"नया"', fullmurli.combine(taken, '03-01-27\n"बच्चे"\nवरदान:- भव', murli.HINDI))
        self.assertIn('Sunday 03 Jan: type its points', fullmurli.report(taken, [])[1])

    def test_a_page_number_after_the_last_word(self):
        path = self.folder / 'a.txt'
        path.write_text('04-01-27\n“मीठे बच्चे”\nवरदान:- सुखी भव\nखुश रहो। 4/4', 'utf-8')
        self.assertTrue(fullmurli.take(path)[0].text.endswith('खुश रहो।'))

    def test_notes_do_not_belong_to_the_board(self):
        day = self.week(murli.HINDI)[1]
        note = 'विशेष नोट:- आज का दिन सभी को बहुत प्यार से मनाना है और सबको सुनाना है।'
        [one] = fullmurli.take(common.full_murli(self.folder / 'note.docx', murli.HINDI, day, True, note))
        self.assertEqual(parts(murli.read(one.text, murli.HINDI).days[0]), parts(day))

    def test_many_days_in_one_file(self):
        """The same as from a file for each day, whether the dates stand in the page headers or in the text."""
        for language in common.FILES:
            days = self.week(language)
            alone = [fullmurli.take(common.full_murli(self.folder / f'{language}{n}.docx', language, day, False))[0]
                     for n, day in enumerate(days)]
            headers = common.month(self.folder / f'{language}.docx', language, days)
            typed = self.folder / f'{language}.txt'
            typed.write_text('\n'.join(murli.open_text(self.folder / f'{language}{n}.docx') for n in range(7)), 'utf-8')
            for path in (headers, typed, common.as_rtf(headers)):
                with self.subTest(language, file=path.name):
                    self.assertEqual([(one.date, one.text, one.missing, one.points_wanted) for one in fullmurli.take(path)],
                                     [(one.date, one.text, one.missing, one.points_wanted) for one in alone])
                    self.assertTrue(fullmurli.is_full(murli.open_text(path)))
            [one] = fullmurli.take_all([headers], [days[2].date])[0]
            self.assertEqual(one.text, alone[2].text)
            taken, problems = fullmurli.take_all([str(headers), str(self.folder / f'{language}1.docx')])
            self.assertEqual([len(taken), len(problems)], [7, 1])
            self.assertIn('the same date as', problems[0])
            self.assertEqual(fullmurli.take_all([str(headers), str(typed)])[1][0].split(': ')[1][:18], 'the same dates as ')

    def test_a_date_in_the_long_text_is_not_a_new_day(self):
        long = 'बच्चे ' * 900
        for inside in ('18-01-69 के दिन बाबा अव्यक्त हुए।', '20-02-13', '05-01-27 को सब आयेंगे।'):
            path = self.folder / 'a.txt'
            path.write_text(f'04-01-27\tओम् शान्ति\n“मीठे बच्चे”\n{long}\n{inside}\n{long}\nवरदान:- सुखी भव\nखुश रहो।\n'
                            f'05-01-27\n“मीठे बच्चे”\n{long}\nवरदान:- भव\nएक।', 'utf-8')
            self.assertEqual([one.date.day for one in fullmurli.take(path)], [4, 5], inside)

    def test_the_heading_after_a_line_for_the_reader(self):
        from docx import Document
        document = Document()
        for text, bold in (('18-01-27\tप्रातःमुरली\tओम् शान्ति\t“बापदादा”\tमधुबन', False), ('प्रातःक्लास में सुनाने के लिए', False),
                           ('“मीठे बच्चे, रेस करो”', True), ('ओम् शान्ति। ' + 'बच्चे ' * 900, False), ('वरदान:- सुखी भव', True),
                           ('खुश रहो।', False), ('ये अव्यक्त इशारे - फालो फादर', True), ('ब्रह्मा बाप समान बनो।', False),
                           ('आज मास का तीसरा रविवार है, सभी योग करें।', False)):
            document.add_paragraph().add_run(text).bold = bold
        document.save(self.folder / 'a.docx')
        self.assertEqual(fullmurli.take(self.folder / 'a.docx')[0].text.split('\n')[1:],
                         ['“मीठे बच्चे, रेस करो”', 'वरदान:- सुखी भव', 'खुश रहो।', 'अव्यक्त इशारे', 'फालो फादर', 'ब्रह्मा बाप समान बनो।'])

    def test_a_heading_typed_in_two_paragraphs(self):
        long, rest = 'బాబా ' * 900, '\nవరదానము:- సుఖీ భవ\nతోడు'
        path = self.folder / 'a.txt'
        for heading, wanted in (('“కొత్త సమాధాన\nస్వరూపులుగా అవ్వండి”', '“కొత్త సమాధాన స్వరూపులుగా అవ్వండి”'), ('“కొత్త\nసమాధాన', '“కొత్త'), ('కొత్త\n“సమాధాన”', 'కొత్త')):
            path.write_text(f'27-12-26\n{heading}\nఓంశాంతి. {long}{rest}', 'utf-8')
            [one] = fullmurli.take(path)
            self.assertEqual([one.text.split('\n')[1:6], one.missing, one.points_wanted], [[wanted, '', '', '', 'వరదానము:- సుఖీ భవ'], ['slogan', 'under'], True])

    def test_a_point_whose_next_line_is_not_indented(self):
        lines = ['04-01-27\tप्रातःमुरली\tओम् शान्ति\t“बापदादा”\tमधुबन', '“मीठे बच्चे”', 'प्रश्न:- कब?', 'उत्तर:- अब।',
                 'ओम् शान्ति। ' + 'बच्चे ' * 14, *['बच्चे ' * 14] * 60, 'धारणा के लिए मुख्य सार:-', '1) एक बाप को', 'याद करना है।',
                 '2) मुरली', 'पढ़नी है।', 'वरदान:- सदा सुखी भव', 'बाप के साथ रहो।', 'स्लोगन:- खुश रहो।']
        path = self.folder / 'a.txt'
        path.write_text('\n'.join(lines), 'utf-8')
        [one] = fullmurli.take(path)
        self.assertEqual(one.missing, ['under'])
        self.assertEqual([b.text for b in murli.read(one.text, murli.HINDI).days[0].blocks if b.kind == 'point'],
                         ['एक बाप को याद करना है।', 'मुरली पढ़नी है।'])

    def test_text_without_the_long_part_stays_as_it_is(self):
        text = '04-01-27\tओम् शान्ति\n“मीठे बच्चे”\nएक और बात\nवरदान:- सुखी भव\nखुश रहो।'
        path = self.folder / 'a.txt'
        path.write_text(text, 'utf-8')
        self.assertEqual(fullmurli.take(path)[0].text, text)
        self.assertFalse(fullmurli.is_full(text))
        self.assertFalse(fullmurli.is_full(common.text(murli.HINDI)))

    def test_files_that_cannot_be_used(self):
        days = self.week(murli.TELUGU)
        good = common.full_murli(self.folder / 'good.docx', murli.TELUGU, days[0], False)
        double = common.full_murli(self.folder / 'good again.docx', murli.TELUGU, days[0], False)
        for name, text in (('old', '28-12-26\n' + 'Nrsz sdf rtgh ' * 40), ('nodate', 'ఓంశాంతి')):
            (self.folder / f'{name}.txt').write_text(text, 'utf-8')
        (self.folder / 'broken.docx').write_bytes(b'not a Word file')
        taken, problems = fullmurli.take_all([good, double, self.folder / 'missing.docx', self.folder / 'broken.docx',
                                                       *(self.folder / f'{n}.txt' for n in ('old', 'nodate'))])
        self.assertEqual([one.date for one in taken], [days[0].date])
        self.assertEqual([p.split(':')[0] for p in problems],
                         ['broken.docx', 'good.docx', 'missing.docx', 'nodate.txt', 'old.txt'])
        self.assertEqual([fullmurli.report(taken, problems)[0], fullmurli.report([], problems)[0], fullmurli.report(taken, [])[0]],
                         ['partly', 'failed', 'done'])

    def test_of_two_files_for_one_day_the_more_complete_one(self):
        day = self.week(murli.TELUGU)[0]
        (self.folder / '28-12-26 Vardan.txt').write_text('28-12-26\nవరదానము:- భవ\nఒకటి', 'utf-8')
        common.full_murli(self.folder / '28-12-26.docx', murli.TELUGU, day, False)
        taken, problems = fullmurli.take_all([str(path) for path in self.folder.iterdir()])
        self.assertEqual([one.name for one in taken], ['28-12-26.docx'])
        self.assertEqual(problems, ['28-12-26 Vardan.txt: the same date as 28-12-26.docx'])

    def test_files_in_a_folder(self):
        def names(folder):
            return {day.isoformat(): [os.path.basename(path) for path in paths] for day, paths in fullmurli.in_folder(folder).items()}
        month, other = self.folder / '2027' / '01 Jan 2027', self.folder / '2026' / '12 Dec 2026'
        for folder in (month, other):
            folder.mkdir(parents=True)
        for name in ('02-01-27.docx', '01 Jan 2027.docx', '~$-01-27.docx', '03-01-27.rtf', 'notes.txt', 'unknown.docx', 'AM27134.rtf'):
            (month / name).write_bytes(b'')
        (other / 'SM261231.rtf').write_bytes(b'')
        (other / 'am26126.rtf').write_bytes(b'')
        (self.folder / 'Sample.txt').write_text('01-01-27\nएक', 'utf-8')
        (self.folder / 'Sample.rtf').write_text('{\\rtf1 25.01.1969\\par one}', 'ascii')     # it must not hide the folders below
        common.full_murli(month / 'Monday.docx', murli.HINDI, self.week(murli.HINDI)[0], True)
        here = {'2026-12-28': ['Monday.docx'], '2027-01-01': ['01 Jan 2027.docx'], '2027-01-02': ['02-01-27.docx'],
                '2027-01-03': ['03-01-27.rtf']}
        self.assertEqual(names(month), here)
        dated = {day: found for day, found in here.items() if day != '2026-12-28'}
        below = {'2026-12-06': ['am26126.rtf'], '2026-12-31': ['SM261231.rtf'], **dated}
        self.assertEqual([names(self.folder / '2027'), names(self.folder)], [dated, below])
        (self.folder / 'Sample.rtf').write_text('{\\rtf1 04-01-27\\par one}', 'ascii')
        self.assertEqual(names(self.folder), {**below, '2027-01-04': ['Sample.rtf']})
        with self.assertRaises(OSError):
            fullmurli.in_folder(self.folder / 'nowhere')
        week = self.week(murli.HINDI)
        for name in ('December 2026 Murli.docx', '28-12-26 to 03-01-27.docx'):
            place = self.folder / 'whole' / name[:2] / 'Word'
            place.mkdir(parents=True)
            common.month(place / name, murli.HINDI, week)
            self.assertEqual(names(place.parent), {day.date.isoformat(): [name] for day in week})

    def test_weeks(self):
        weeks = fullmurli.by_week([date(2027, 1, 4), date(2027, 1, 3), date(2026, 12, 28), date(2027, 1, 10)])
        self.assertEqual(weeks, {date(2026, 12, 28): [date(2026, 12, 28), date(2027, 1, 3)], date(2027, 1, 4): [date(2027, 1, 4), date(2027, 1, 10)]})
        for today, monday in ((date(2026, 12, 27), date(2026, 12, 28)), (date(2027, 1, 2), date(2026, 12, 28)),
                              (date(2027, 1, 3), date(2027, 1, 4)), (date(2027, 5, 1), date(2027, 1, 4))):
            self.assertEqual(fullmurli.coming_week(weeks, today), monday)

    def test_other_days_of_the_same_week_stay(self):
        def one(day, text):
            return fullmurli.Taken('', murli.TELUGU, date(2027, 1, day), f'{day:02}-01-27\n{text}')
        before = '27-12-26\nold\n\n31-12-26\nstays\n01-01-27\nreplaced\n\n03-01-27\nSunday\nstays too\n'
        self.assertEqual(fullmurli.combine([one(1, 'new'), one(2, 'more')], before, murli.TELUGU),
                         '31-12-26\nstays\n\n01-01-27\nnew\n\n02-01-27\nmore\n\n03-01-27\nSunday\nstays too')
        self.assertEqual(fullmurli.combine([one(4, 'new')], before, murli.TELUGU), '04-01-27\nnew')

    def test_dates(self):
        self.assertEqual(fullmurli.dates([date(2027, 1, 30), date(2027, 1, 31), date(2027, 2, 1)]), '30, 31 Jan, 01 Feb')
        self.assertEqual(fullmurli.dates([date(2027, 1, day) for day in range(1, 32)]), '01 - 31 Jan')
        self.assertEqual(fullmurli.dates([date(2027, 1, day) for day in (1, 3, 4, 5, 10, 11)] + [date(2027, 2, 1)]), '01, 03 - 05, 10, 11 Jan, 01 Feb')
        self.assertEqual(fullmurli.dates([]), '')


if __name__ == '__main__':
    unittest.main()
