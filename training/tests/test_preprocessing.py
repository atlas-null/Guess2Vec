import importlib
import unittest

pipeline = importlib.import_module("03_tokenize")


class PreprocessingTests(unittest.TestCase):
    def test_links_and_citations(self):
        text = 'Read [https://example.org field notes][12] and <a href="x">reports</a>.'
        self.assertEqual(pipeline.clean(text), "Read field notes and reports.")
        self.assertEqual(pipeline.clean("See https://example.org. Next"), "See. Next")

    def test_no_article_filter(self):
        articles = [{"id": "1", "title": "List of farms", "text": "https://example.org"},
                    {"id": "2", "title": "Alice", "text": "Alice grows carrots. Farmers grow wheat."}]
        nlp = pipeline.spacy.load("en_core_web_sm", exclude=["ner", "parser"])
        nlp.add_pipe("sentencizer")
        empty, record = pipeline.tokenize(nlp, list(pipeline.prepare(articles)), 1, 2)
        self.assertEqual(empty["sentences"], [])
        self.assertEqual((record["id"], record["title"]), ("2", "Alice"))
        self.assertEqual(len(record["sentences"]), 2)
        self.assertIn(("alice_PROPN", "PROPN"), record["sentences"][0])
        self.assertIn(("grow", "VERB"), record["sentences"][0])
        self.assertIn(("farmer", "NOUN"), record["sentences"][1])

    def test_end_sections_and_markup(self):
        text = "References matter. <ref>source</ref>\r\n\r\nA &amp; B.\n== See also ==\nOther"
        self.assertEqual(pipeline.clean(text), "References matter.\n\nA & B.")
        self.assertEqual(pipeline.clean("Crop.\nReferences\n\nLiving people"), "Crop.")
        self.assertEqual(pipeline.clean("[https://example.org]"), "")

    def test_training_filters(self):
        from collections import Counter
        cleaner = importlib.import_module("02_clean")
        counts = Counter()
        records = [
            {"id": i, "title": title, "text": text}
            for i, (title, text) in enumerate([
                ("List of farms", "A B C"), ("Rice", "Rice may refer to:"),
                ("Empty", "https://example.org"), ("Stub", "A B"),
                ("Alice", "Alice grows wheat.[1]\nReferences\nBooks"),
            ])
        ]
        kept = list(cleaner.clean_articles(records, counts=counts, min_words=3))
        self.assertEqual(kept, [{"id": 4, "title": "Alice", "text": "Alice grows wheat."}])
        self.assertEqual(counts, dict(list_or_index=1, disambiguation=1, empty=1, short=1, kept=1))
