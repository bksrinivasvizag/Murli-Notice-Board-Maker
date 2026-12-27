"""Reading the pasted text."""
import unittest

import common
import murli

SUNDAY = ['main', *['sunday'] * 5, 'center', 'body', 'center', 'under', 'under', 'body']


class Reading(unittest.TestCase):
    def test_both_weeks(self):
        for language in common.FILES:
            week = murli.read(common.text(language), language)
            self.assertEqual(week.span(), '28 Dec - 03 Jan')
            self.assertEqual([len(week.days), week.ignored, week.missing()], [7, '', []])
            self.assertEqual([b.kind for b in week.days[6].blocks], SUNDAY)
            for day in week.days[:6]:
                kinds = [b.kind for b in day.blocks]
                self.assertEqual([kinds[:3], kinds.count('point'), kinds.count('center')], [['main', 'qa', 'qa'], 2, 2])

    def test_a_correction_is_kept_only_for_the_same_text(self):
        week = murli.read('28-12-26\nabc\ndef', murli.HINDI, {'2026-12-28|1': ['def', 'center']})
        self.assertEqual(week.days[0].blocks[1].kind, 'center')
        week = murli.read('28-12-26\nabc\nchanged', murli.HINDI, {'2026-12-28|1': ['def', 'center']})
        self.assertNotEqual(week.days[0].blocks[1].kind, 'center')

    def test_sunday_points(self):
        def kinds(text, **more):
            return [b.kind for b in murli.read(text, murli.HINDI, **more).days[0].blocks]
        rest = '\nवरदान:- सुखी भव\nखुश रहो।'
        for typed in ('1. एक\n2. दो', '❖ एक\n❖ दो', 'एक\nदो'):
            self.assertEqual(kinds(f'03-01-27\n"बच्चे"\n{typed}{rest}'), ['main', 'sunday', 'sunday', 'center', 'body'])
        self.assertEqual(kinds(f'04-01-27\n"बच्चे"\n1. एक\n2. दो{rest}')[1:3], ['point', 'point'])
        self.assertEqual(kinds(f'03-01-27\n"बच्चे"\nप्रश्न:- कब?\nउत्तर:- अब।\nसुनो{rest}')[3], 'body')
        self.assertEqual(kinds(f'03-01-27\n"बच्चे"\nएक{rest}', kinds={'2027-01-03|1': ['एक', 'body']})[1], 'body')

    def test_a_forgotten_closing_quote(self):
        blocks = murli.read('28-12-26\n“मीठे बच्चे\nप्रश्न:- कब?\nउत्तर:- अब।', murli.HINDI).days[0].blocks
        self.assertEqual([b.kind for b in blocks], ['main', 'qa', 'qa'])

    def test_missing_dates_and_no_dates(self):
        week = murli.read('28-12-26\nabc\n30-12-26\ndef', murli.HINDI)
        self.assertEqual([d.day for d in week.missing()], [29])
        self.assertEqual(murli.read('only words', murli.HINDI).days, [])
        self.assertEqual(murli.read('', murli.HINDI).days, [])

    def test_other_ways_to_type_it(self):
        for typed in ('28-12-26', '28/12/2026', '28.12.2026', '28 December 2026', '28th Dec, 2026', '2026-12-28'):
            with self.subTest(typed):
                week = murli.read(f'{typed}\nप्रात:मुरली ओम् शान्ति "बापदादा" मधुबन\n"मीठे बच्चे"\nप्रश्न:\nकब?\nउत्तर:\nअब।\n'
                                  'अव्यक्त इशारे - अब विदेही\nअशरीरी बनो।', murli.HINDI)
                self.assertEqual([week.span(), len(week.days[0].info)], ['28 Dec', 5])
                self.assertEqual([(b.kind, b.text) for b in week.days[0].blocks],
                                 [('main', '"मीठे बच्चे"'), ('qa', 'कब?'), ('qa', 'अब।'),
                                  ('under', 'अव्यक्त इशारे - अब विदेही'), ('body', 'अशरीरी बनो।')])

    def test_quotes_typed_as_two_single_ones(self):
        for a, b in (('‘‘', '’’'), ("''", "''"), ('“', '”'), ('"', '"'), ('‘‘', '’ ’'), ('“', '’’'), ('‘', '’')):
            for space in (' ', '\t', '    '):
                with self.subTest(a + b, space=space):
                    line = space.join(('28-12-2026', 'ప్రాతఃమురళి', 'ఓంశాంతి', f'{a}బాప్ దాదా{b}', 'మధువనం'))
                    day = murli.read(f'{line}\n{a}మధురమైన పిల్లలూ{b}\nప్రశ్న:- ఏది?', murli.TELUGU).days[0]
                    self.assertEqual(len(day.info), 5)
                    self.assertRegex(day.info[3], '^[“"‘]బాప్ దాదా[”"’]$')
                    self.assertEqual([block.kind for block in day.blocks], ['main', 'qa'])

    def test_signs_nobody_sees(self):
        plain = common.text(murli.TELUGU)
        for sign in '\u200b\ufeff\u200e\u00ad\u2060':
            odd = '\n'.join(sign + line[:30] + sign + line[30:] for line in plain.split('\n'))
            self.assertEqual(murli.read(odd, murli.TELUGU).days, murli.read(plain, murli.TELUGU).days, hex(ord(sign)))

    def test_changes_go_along_with_a_corrected_text(self):
        old = 'ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు'
        a, b = old.index('మూడు'), old.index(' ఐదు')
        marks, breaks, spaces = {'2026-12-28|1': [old, [[a, b, 'bold', True]]]}, {'2026-12-28|1': [old, [b + 1]]}, {'2026-12-28|1': [old, 9]}

        def after(*lines):
            days = murli.read('\n'.join(['28-12-26', *lines]), murli.TELUGU).days
            murli.follow(days, marks, breaks, spaces)
            return days[0].blocks
        new = 'ఒకటిన్నర రెండు మూడూ నాలుగు ఐదు ఆరు ఏడు'
        after('శీర్షిక', 'కొత్త పేరా ఇది వేరే మాట', new)                  # corrected, and moved by a new paragraph
        (key, (text, [[a, b, *what]])), = marks.items()
        self.assertEqual((key, text, text[a:b], what), ('2026-12-28|2', new, 'మూడూ నాలుగు', ['bold', True]))
        self.assertEqual(new[breaks[key][1][0]:], 'ఐదు ఆరు ఏడు')
        self.assertEqual(spaces, {key: [new, 9]})
        after('శీర్షిక')                                                  # gone, and back again
        after('శీర్షిక', new)
        self.assertEqual((list(marks), list(breaks), list(spaces)), (['2026-12-28|1'],) * 3)
        after('శీర్షిక', 'పూర్తిగా వేరే వాక్యం ఇక్కడ ఉంది కదా')             # another text gets nothing
        self.assertEqual(marks['2026-12-28|1'][0], new)

    def test_a_number_is_not_a_date(self):
        week = murli.read('28-12-26\n21 जन्मों के लिए\n5000 वर्ष\n2013 में 5 दिन', murli.HINDI)
        self.assertEqual(len(week.days), 1)

    def test_language(self):
        for language in common.FILES:
            self.assertEqual(murli.likely_language(common.text(language)), language)


if __name__ == '__main__':
    unittest.main()
