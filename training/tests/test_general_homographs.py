import unittest

from general_homographs import analyze, pipeline


class Homographs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nlp = pipeline()

    def parse(self, text):
        return [(key, pos, hint) for _, _, key, pos, hint, _ in analyze(self.nlp(text))]

    def test_proper_and_common(self):
        self.assertEqual(self.parse("We traveled to Turkey. We ate turkey for dinner."),
                         [("turkey_PROPN", "PROPN", ""), ("turkey", "NOUN", "")])

    def test_grammar(self):
        self.assertEqual(self.parse("I can fish in the lake. The fish swam away."),
                         [("fish", "VERB", ""), ("fish", "NOUN", "")])
        self.assertEqual(self.parse("I saw a saw."),
                         [("see", "VERB", ""), ("saw", "NOUN", "")])

    def test_context(self):
        for text, expected in [
            ("A bat lived in the cave.", "animal"),
            ("He held a baseball bat.", "sports"),
            ("The bank approved the loan.", "finance"),
            ("We sat on the river bank.", "shore"),
            ("The mouse ate the cheese.", "animal"),
            ("I bought a computer mouse.", "device"),
            ("I found a bat. The cave was dark.", "uncertain"),
            ("The bank near the river offers loans.", "uncertain"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.parse(text)[0][-1], expected)
