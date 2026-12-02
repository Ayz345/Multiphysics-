"""What a quote holds of its source: the head of a match (core findings F-2 and F-6; R-161).

`g4autofill.quoted_in` squashes both texts - spaces and signs out - so where a number began is read in the text as it
was. A number may begin after a full stop only where that stop ends a sentence: whitespace after it, and no digit
before it. Nothing begins inside an exponent. Every other head is as it was. The rows are the diagnostic's 53, each
with the answer it must have, and R-161's own.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import g4autofill                                         # noqa: E402

ROWS = [
    (1, True, '30 dakika izle', "Sicaklik 80 C'yi gecmesin. 30 dakika izle."),
    (2, True, '30 dakika izle', "Sicaklik 80 C'yi gecmesin, 30 dakika izle."),
    (3, True, '30 dakika izle', "Sicaklik 80 C'yi gecmesin.\n30 dakika izle."),
    (4, True, '30 minutes', 'Keep it under 80 C. 30 minutes is enough.'),
    (5, True, '30 minutes', 'Keep it under 80 C; 30 minutes is enough.'),
    (6, False, '5 bar', 'It runs at 1.5 bar.'),
    (7, True, '5 bar', 'Pressure is high. 5 bar at the inlet.'),
    (8, True, 'factor is 1.02', 'The multiplication factor is 1.02.'),
    (9, False, '5 bar', 'The gauge reads -5 bar.'),
    (10, False, '5 bar', 'The gauge is low. -5 bar at the inlet.'),
    (11, True, '-5 bar', 'The gauge is low. -5 bar at the inlet.'),
    (12, False, '5 bar', 'The gauge reads -.5 bar.'),
    (13, False, '5 bar', 'The gauge reads +5 bar.'),
    (14, True, '+5 bar', 'The gauge is high. +5 bar at the inlet.'),
    (15, True, '1,5 bar', 'Bas\u0131n\xe7 y\xfcksek. 1,5 bar ile ba\u015fla.'),
    (16, False, '5 bar', 'Bas\u0131n\xe7 y\xfcksek. 1,5 bar ile ba\u015fla.'),
    (17, True, '1.5 bar', 'Bas\u0131n\xe7 y\xfcksek. 1,5 bar ile ba\u015fla.'),
    (18, False, '5 bar', 'Bas\u0131n\xe7 1,5 bar.'),
    (19, True, '1,5 bar', 'Pressure is high. 1,5 bar at the inlet.'),
    (20, False, '5 bar', 'Pressure is high. 1,5 bar at the inlet.'),
    (21, True, '1,500 W', 'Power is high. 1,500 W into the bar.'),
    (22, False, '500 W', 'Power is high. 1,500 W into the bar.'),
    (23, True, '2.500 kW', 'G\xfc\xe7 y\xfcksek. 2.500 kW ver.'),
    (24, False, '500 kW', 'G\xfc\xe7 y\xfcksek. 2.500 kW ver.'),
    (25, True, '1.02e5 Pa', 'Pressure is high. 1.02e5 Pa at the inlet.'),
    (26, False, '02e5 Pa', 'Pressure is high. 1.02e5 Pa at the inlet.'),
    (27, False, '5 Pa', 'Pressure is high. 1.02e5 Pa at the inlet.'),
    (28, False, 'e5 Pa', 'Pressure is high. 1.02e5 Pa at the inlet.'),
    (29, False, '4 bar', 'Try these: 3. 4 bar'),
    (30, True, '3. 4 bar', 'Try these: 3. 4 bar'),
    (31, False, '4 bar', '1) 4 bar 2) 6 bar'),
    (32, True, '5 bar', 'Pressure\n5 bar at the inlet'),
    (33, True, '5 bar', 'The list ends.\n5 bar at the inlet'),
    (34, False, '5 bar', 'Step 1.\n5 bar at the inlet'),
    (35, False, '30 minutes', 'Keep it under 80. 30 minutes is enough.'),
    (36, True, '5 bar', '5 bar at the inlet.'),
    (37, False, '5 bar', '. 5 bar at the inlet.'),
    (38, False, '5 bar', '1.5 bar at the inlet.'),
    (39, False, '5 bar', '.5 bar at the inlet.'),
    (40, False, '5 bar', 'It runs at .5 bar.'),
    (41, False, '5 bar', 'It runs at (.5 bar).'),
    (42, True, '.5 bar', 'It runs at .5 bar.'),
    (43, False, '5 bar', 'Somewhere between 1...5 bar.'),
    (44, False, '5 bar', 'About ...5 bar.'),
    (45, True, '30 minutes', 'Keep it under 80 %. 30 minutes is enough.'),
    (46, True, '30 minutes', 'Keep it warm (about 80). 30 minutes is enough.'),
    (47, True, '30 dakika', 'Diren\xe7 5 \u03a9. 30 dakika izle.'),
    (48, True, '5 bar', 'The pressure is min. 5 bar.'),
    (49, False, '30 minutes', 'Keep it under 80 C.30 minutes is enough.'),
    (50, True, '80 C. 30 minutes', 'Keep it under 80 C. 30 minutes is enough.'),
    (51, False, 'under 80 C.', 'Keep it under 80 C. 30 minutes is enough.'),
    (52, True, 'factor is 1.02.', 'The multiplication factor is 1.02.'),
    (53, False, 'under 8', 'Keep it under 80 C. 30 minutes is enough.'),
]

# The rule's own cases: the quote, the source, whether it is held.
RULE = [
    ("5 dakika", "30e 5 dakika izle.", True),        # the e and the 5 are not adjacent in the text (R-161b)
    ("5 dakika", "30'e 5 dakika izle.", True),
    ("5 Pa", "It is 1.02e5 Pa.", False),             # an exponent's digits (F-6)
    ("5 Pa", "It is 1.02E5 Pa.", False),
    ("e5 Pa", "It is 1.02e5 Pa.", False),            # nor the e itself (R-161a)
    ("e5 Pa", "It is at e5 Pa.", True),              # no digit before that e
    ("5 Pa", "It is at e5 Pa.", True),               # nor a number the 5 would be the exponent of (R-168)
    ("e 5 dakika", "30e 5 dakika izle.", True),      # nor a digit adjacent after it
    ("1.02e5 Pa", "It is 1.02e5 Pa.", True),
    # R-167: a stop after a space or a stop is no sentence's end; an exponent's e may follow a stop, and its sign is its own
    ("5 bar", "It runs at 3 . 5 bar.", False),
    ("5 bar", "It runs at 1.. 5 bar.", False),
    ("5 bar", "It runs at 1... 5 bar.", False),
    ("5 bar", "... 5 bar at the inlet.", False),
    ("30 minutes", "Keep it warm (about 80). 30 minutes.", True),
    ("5 bar", " . 5 bar at the inlet.", False),
    ("5 Pa", "It is 1.e5 Pa.", False),
    ("e5 Pa", "It is 1.e5 Pa.", False),
    ("5 Pa", "It is 1.02e-5 Pa.", False),
    ("-5 Pa", "It is 1.02e-5 Pa.", False),
    ("e-5 Pa", "It is 1.02e-5 Pa.", False),
    ("5 Pa", "It is 1.02e+5 Pa.", False),
    ("+5 Pa", "It is 1.02e+5 Pa.", False),
    ("e+5 Pa", "It is 1.02e+5 Pa.", False),
    ("1.02e-5 Pa", "It is 1.02e-5 Pa.", True),
    ("-5 Pa", "It is a size-5 Pa-s.", True),         # an e of a word: no number before it
    ("-5 Pa", "It was 30e -5 Pa.", True),            # not adjacent in the text
    ("5 bar", "It runs at 1.5 bar.", False),
    ("5 bar", "It runs at .5 bar.", False),
    ("5 bar", "Step 1. 5 bar then.", False),         # a digit before the stop
    ("5 bar", "It ends... 5 bar then.", True),       # read before the first stop of the run (R-167a)
    ("5 bar", "It ends...5 bar then.", False),       # no whitespace after it
    ("8030 minutes", "Keep it under 80 %. 30 minutes.", False),   # no digits glued across it
    ("30 minutes", "Keep it under 80 %. 30 minutes.", True),
    ("30 minutes", "Area is 5 m². 30 minutes is enough.", True),
    ("80 C.", "Keep it under 80 C", False),          # the quote's own stop is not dropped
    ("30 dakika", "İSTANBUL'DA İLK 80 C. 30 dakika izle.", True),   # lower() lengthens a dotted I
    ("30 dakika", "İSTANBUL'DA İLK 80. 30 dakika izle.", False),
    ("30 dakika", "İİİİ 80 C. 30 dakika izle.", True),
    ("5 bar", "İİİİ 1.5 bar.", False),
    ("5 bar", "İİİİ .5 bar.", False),
]


class WhereAQuoteBegins(unittest.TestCase):

    def test_the_diagnostics_rows(self):
        for n, held, quote, source in ROWS:
            with self.subTest(row=n, quote=quote, source=source):
                self.assertEqual(g4autofill.quoted_in(quote, source), held)

    def test_the_rules_own_rows(self):
        for quote, source, held in RULE:
            with self.subTest(quote=quote, source=source):
                self.assertEqual(g4autofill.quoted_in(quote, source), held)

    def test_a_squash_of_the_source_is_the_old_one(self):
        """The map changes no squashed text: the same characters, in the same order."""
        for _n, _held, quote, source in ROWS:
            for turkish in (False, True):
                for text in (quote, source):
                    raw = g4autofill._decimal_commas(text, turkish).lower()
                    squashed = "".join(m.group() for m in g4autofill._KEPT.finditer(raw))
                    self.assertEqual(g4autofill._normalise_quote(text, turkish), squashed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
