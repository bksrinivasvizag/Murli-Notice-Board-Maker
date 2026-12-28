"""Reading RTF files, as different programs write them."""
import unittest

import common
import murli


def lines(text, head=r'\ansi\ansicpg1252\deff0{\fonttbl{\f0\froman\fcharset0 Times;}{\f1\fnil\fcharset2 Symbol;}{\f2\fcharset204 Arial Cyr;}}'):
    return murli._rtf_lines(f'{{\\rtf1{head}{text}}}'.encode('latin-1'))


def texts(text, **more):
    return [line for line, _, _ in lines(text, **more)]


class Rtf(unittest.TestCase):
    def test_word(self):
        made = lines(r"{\*\generator Word;}{\info{\title No text}}{\stylesheet{\s1 heading 1;}}\pard\plain \li720\f0 {\rtlch \ltrch \b \u3114\'3f\u3074\'3f}"
                     "{\\u3095\\'3f:- \n}\\par \\pard\\plain {\\b\\b0 one}{\\v hidden}{\\deleted gone} two\\par")
        self.assertEqual([made[0][0], made[0][2], made[1]], ['ప\u0c02గ:- ', 36, ('one two', 0, 0)])
        self.assertAlmostEqual(made[0][1], 2 / 5)

    def test_other_programs(self):
        self.assertEqual(texts('\\uc0\\u2352 \\u2366 \\u2350  a\\\n\\u-10179 \\u-8704 \\\n'), ['राम a', '😀'])           # Mac: a line ends with a backslash
        self.assertEqual(texts(r'\pard\sa200\f0\fs22\lang9 \u2325?\u2381?\zwj\u2359? b\par'), ['क्\u200dष b'])       # WordPad
        self.assertEqual(texts(r'{\upr{?}{\*\ud{\u2352?}}}\par'), ['र'])
        self.assertEqual(texts(r'\u2352\par \u2366?x\par'), ['र', 'ाx'])                   # the sign for old programs was forgotten

    def test_signs(self):
        self.assertEqual(texts(r"\ldblquote a\rdblquote  \endash  b\~c\_d\-e \{f\}\\ \'93x\'94 {\f2 \'cf}\tab g\line h\par"),
                         ['“a” – b\u00a0c-de {f}\\ “x” П\tg\nh'])

    def test_numbers_and_bullets(self):
        self.assertEqual(texts(r"{\listtext\pard\plain 1.\tab}one\par{\listtext\f1 \'b7\tab}two\par{\pntext\f1 v\tab}three\par{\listtext\tab}four\par"),
                         ['1. one', '❖ two', '❖ three', 'four'])

    def test_what_is_no_text(self):
        self.assertEqual(texts(r'{\pict\wmetafile8 0102}{\*\unknown {no} no}{\footnote no\par}{\field{\*\fldinst HYPERLINK "x"}{\fldrslt yes}}'
                               '{\\pict\\bin7 a}\\par}\\par'), ['yes'])

    def test_a_table(self):
        self.assertEqual(texts(r'\trowd\cellx100\cellx200\pard\intbl a\par b\cell c\cell\row\pard after\par'), ['a\nb\tc', 'after'])

    def test_the_date_in_the_page_header(self):
        self.assertEqual(texts(r'{\header\pard 04-01-27\par}one\par\sect{\header 05-01-27}{\footer 3\par}two\par\sect{\header 06-01-27\par}06-01-27\par three'),
                         ['', '04-01-27', 'one', '', '05-01-27', 'two', '06-01-27', 'three'])

    def test_an_old_font(self):
        text = '\n'.join(texts('Nrsz sdf rtgh ' * 40 + r'\par' + r'\u-3999?\u-3998?'))
        self.assertTrue(murli.is_old_font(text))
        self.assertTrue(text.endswith('ab'))

    def test_the_inside_counts_and_not_the_name(self):
        folder = common.folder(self)
        for name, data, right in (('a.txt', b'{\\rtf1 one\\par}', 'one'), ('a.docx', b'{\\rtf1 two}', 'two'), ('a.rtf', b'three', None),
                                  ('b.rtf', b'', None), ('c.rtf', b'PK..', None), ('d.rtf', b'{\\rtf1 cut off \\u30', 'cut off \x1e')):
            (folder / name).write_bytes(data)
            if right:
                self.assertEqual(murli.open_text(folder / name), right)
            else:
                self.assertRaises(ValueError, murli.open_text, folder / name)


if __name__ == '__main__':
    unittest.main()
