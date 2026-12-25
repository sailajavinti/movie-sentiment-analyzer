"""Tests for preprocess.py. Run: python -m unittest ml_model.test_preprocess -v"""

import unittest

import pandas as pd

from ml_model.preprocess import clean_text, prepare_data


class CleanTextTests(unittest.TestCase):
    def test_positive_review(self):
        self.assertEqual(
            clean_text("This movie was AMAZING!!! I loved the acting."),
            "movie amazing loved acting",
        )

    def test_negative_review(self):
        self.assertEqual(
            clean_text("A boring, terrible film... such a waste of time."),
            "boring terrible film waste time",
        )

    def test_negations_are_kept(self):
        cases = {
            "The movie is not good.": "movie not good",
            "No plot, never funny.": "no plot never funny",
            "It isn't great": "not great",
            "I don’t like it": "not like",
            "I didnt enjoy this": "not enjoy",
            "I can't recommend it": "not recommend",
            "It won't disappoint": "not disappoint",
            "Neither scary nor clever": "neither scary nor clever",
        }
        for review, expected in cases.items():
            with self.subTest(review=review):
                self.assertEqual(clean_text(review), expected)

    def test_html_and_urls_are_removed(self):
        review = 'Great<br /><br /><a href="x">film</a> http://a.com/b www.imdb.com'
        self.assertEqual(clean_text(review), "great film")

    def test_less_than_sign_is_not_treated_as_html(self):
        self.assertEqual(clean_text("I <3 this film > others"), "3 film others")

    def test_accents_entities_and_whitespace(self):
        self.assertEqual(clean_text("  Clich&eacute;d \n\t ending  "), "cliched ending")

    def test_empty_results(self):
        for review in ["", "   ", "!!!", "<br />", "the and of"]:
            with self.subTest(review=review):
                self.assertEqual(clean_text(review), "")

    def test_non_string_is_rejected(self):
        for value in [None, 5, ["good"]]:
            with self.subTest(value=value), self.assertRaises(TypeError):
                clean_text(value)


class PrepareDataTests(unittest.TestCase):
    def test_drops_missing_empty_and_duplicates(self):
        data = pd.DataFrame({
            "review": ["Good film!", "good film", "!!!", None, "Not good film"],
            "sentiment": ["positive", "positive", "negative", "negative", "negative"],
        })
        result = prepare_data(data)
        self.assertEqual(list(result["clean_review"]), ["good film", "not good film"])
        self.assertEqual(len(data), 5)  # the input is left unchanged


if __name__ == "__main__":
    unittest.main()