import unittest
from datetime import date, timedelta

import common                                   # noqa: F401
import names

WEEK = [date(2026, 12, 28) + timedelta(n) for n in range(7)]
SPAN, LONG = '28 Dec - 03 Jan', '28-12-2026 - 03-01-2027'


class Names(unittest.TestCase):
    def test_automatic(self):
        for kind, one, first in (('pdf', f'{SPAN} Telugu Murli Notice Board', '28 Dec Telugu Murli Notice Board'),
                                 ('word', f'{SPAN} Telugu Murli Notice Board', '28 Dec Telugu Murli Notice Board'),
                                 ('whatsapp', f'{SPAN} Telugu WhatsApp', '28 Dec Telugu WhatsApp'),
                                 ('jpeg', LONG, '28-12-2026')):
            name = names.automatic(kind, 'Telugu')
            self.assertEqual(names.titles(name, WEEK, False, kind), [one])
            self.assertEqual(names.titles(name, WEEK, True, kind)[0], first)
            self.assertEqual(names.titles(name, WEEK[:1], False, kind), [first])
            self.assertEqual(len(set(names.titles(name, WEEK, True, kind))), 7)

    def test_the_dates_of_a_typed_name_follow_the_text(self):
        after = [day + timedelta(7) for day in WEEK]
        for typed, each, later in ((f'Vizag {SPAN}', False, 'Vizag 04 Jan - 10 Jan'), (f'{LONG} Vizag', False, '04-01-2027 - 10-01-2027 Vizag'),
                                   ('28 Dec Vizag', True, '04 Jan Vizag'), ('Vizag (28-12-2026)', True, 'Vizag (04-01-2027)'),
                                   (f'{SPAN} Vizag', True, '04 Jan Vizag'), ('Vizag', False, 'Vizag'),
                                   ('28 Dec Vizag', False, '28 Dec Vizag')):        # one file for the week, so this is no date of it
            self.assertEqual(names.titles(names.keep(typed, WEEK, each), after, each, 'pdf')[0], later, typed)

    def test_no_two_files_have_one_name(self):
        self.assertEqual(names.titles('Vizag', WEEK, True, 'pdf')[:2], ['28 Dec Vizag', '29 Dec Vizag'])
        self.assertEqual(names.titles('Vizag', WEEK, True, 'jpeg')[6], '03-01-2027 Vizag')
        self.assertEqual(names.titles('Vizag', WEEK[:1], True, 'jpeg'), ['Vizag'])       # one day: just as it was typed
        self.assertEqual(names.titles(names.FULL, [WEEK[0], WEEK[0], WEEK[1]], True, 'jpeg'), ['28-12-2026', '28-12-2026 (2)', '29-12-2026'])

    def test_names_that_cannot_be_used(self):
        for name, good in (('Vizag', True), ('మురళి', True), ('', False), ('a/b', False), ('a:b', False), ('a' * 151, False)):
            self.assertEqual(not names.problem(name), good, name)


if __name__ == '__main__':
    unittest.main()
