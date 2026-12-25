"""Tests for the saved model, predict.py and the Flask API.

Train the model first:  python -m ml_model.train
Run these tests:        python -m unittest ml_model.test_predict -v
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import joblib

from ml_model import predict
from ml_model.predict import (InvalidReviewError, ModelUnavailableError,
                              predict_sentiment)

POSITIVE_REVIEW = (
    "This film is a masterpiece. The acting is brilliant, the story is "
    "moving and I loved every minute. Highly recommended!"
)
NEGATIVE_REVIEW = (
    "What a terrible movie. The plot is boring, the acting is awful and "
    "it was a complete waste of time. I hated it."
)


def setUpModule():
    if not (predict.MODEL_PATH.exists() and predict.VECTORIZER_PATH.exists()
            and predict.INFO_PATH.exists()):
        raise unittest.SkipTest(
            "Model files not found. Run: python -m ml_model.train")


class SavedModelTests(unittest.TestCase):
    def test_files_load_and_work_together(self):
        model = joblib.load(predict.MODEL_PATH)
        vectorizer = joblib.load(predict.VECTORIZER_PATH)
        features = vectorizer.transform(["great movie"])
        self.assertEqual(features.shape[1], 50000)
        self.assertEqual(list(model.classes_), [0, 1])
        self.assertEqual(model.predict_proba(features).shape, (1, 2))


class PredictTests(unittest.TestCase):
    def test_positive_review(self):
        result = predict_sentiment(POSITIVE_REVIEW)
        self.assertEqual(result["sentiment"], "Positive")
        self.assertGreater(result["confidence"], 0.8)

    def test_negative_review(self):
        result = predict_sentiment(NEGATIVE_REVIEW)
        self.assertEqual(result["sentiment"], "Negative")
        self.assertGreater(result["confidence"], 0.8)

    def test_result_format_and_probabilities(self):
        result = predict_sentiment(POSITIVE_REVIEW)
        self.assertEqual(set(result), {"sentiment", "confidence", "probabilities"})
        self.assertTrue(0.5 <= result["confidence"] <= 1.0)
        total = sum(result["probabilities"].values())
        self.assertAlmostEqual(total, 1.0, places=3)

    def test_negation_changes_the_prediction(self):
        good = predict_sentiment("The acting was good and the story was good.")
        bad = predict_sentiment("The acting was not good and the story was not good.")
        self.assertEqual(good["sentiment"], "Positive")
        self.assertEqual(bad["sentiment"], "Negative")

    def test_html_in_review_is_ignored(self):
        result = predict_sentiment("Brilliant<br /><br />I loved it, a wonderful film.")
        self.assertEqual(result["sentiment"], "Positive")

    def test_same_input_gives_same_output(self):
        self.assertEqual(predict_sentiment(POSITIVE_REVIEW),
                         predict_sentiment(POSITIVE_REVIEW))

    def test_invalid_input_is_rejected(self):
        bad_inputs = ["", "   \n\t", None, 123, ["good"], "!!!", "<br />",
                      "qwerty zxcvb", "x" * (predict.MAX_REVIEW_CHARS + 1)]
        for value in bad_inputs:
            with self.subTest(value=str(value)[:20]):
                with self.assertRaises(InvalidReviewError):
                    predict_sentiment(value)

    def test_missing_model_files_give_clear_error(self):
        predict.load_artifacts.cache_clear()
        try:
            with mock.patch.object(predict, "MODEL_PATH", Path("missing.joblib")):
                with self.assertRaises(ModelUnavailableError):
                    predict_sentiment(POSITIVE_REVIEW)
        finally:
            predict.load_artifacts.cache_clear()


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.app import app
        cls.app = app
        cls.client = app.test_client()

    def post(self, body):
        return self.client.post("/api/predict", json=body)

    def test_positive_review(self):
        response = self.post({"review": POSITIVE_REVIEW})
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["sentiment"], "Positive")
        self.assertTrue(0.5 <= data["confidence"] <= 1.0)

    def test_negative_review(self):
        data = self.post({"review": NEGATIVE_REVIEW}).get_json()
        self.assertEqual(data["sentiment"], "Negative")

    def test_bad_requests_return_400(self):
        bodies = [{}, {"review": ""}, {"review": "   "}, {"review": None},
                  {"review": 42}, {"review": ["a"]}, {"text": "good film"},
                  {"review": "!!!"}, {"review": "x" * 20001}, [], "just text"]
        for body in bodies:
            with self.subTest(body=str(body)[:30]):
                response = self.post(body)
                self.assertEqual(response.status_code, 400)
                data = response.get_json()
                self.assertFalse(data["success"])
                self.assertTrue(data["message"])

    def test_body_that_is_not_json(self):
        response = self.client.post("/api/predict", data="not json",
                                    content_type="text/plain")
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/predict", data="{broken",
                                    content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get("/api/predict").status_code, 405)

    def test_cors_preflight(self):
        origin = "http://localhost:5500"
        response = self.client.options("/api/predict", headers={"Origin": origin})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], origin)
        self.assertEqual(response.headers["Access-Control-Allow-Credentials"], "true")

    def test_model_unavailable_returns_503(self):
        with mock.patch("backend.app.predict_sentiment",
                        side_effect=ModelUnavailableError("secret path")):
            response = self.post({"review": POSITIVE_REVIEW})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret", response.get_json()["message"])

    def test_unexpected_error_returns_500(self):
        with mock.patch("backend.app.predict_sentiment",
                        side_effect=RuntimeError("secret detail")):
            response = self.post({"review": POSITIVE_REVIEW})
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("secret", response.get_json()["message"])


class ExistingAuthStillWorksTests(unittest.TestCase):
    def test_register_and_login(self):
        import backend.database as database
        from backend.app import app

        with tempfile.TemporaryDirectory() as folder:
            # Use a temporary database so the real one is not touched.
            with mock.patch.object(database, "DATABASE_PATH",
                                   Path(folder) / "test.db"):
                database.create_tables()
                client = app.test_client()
                user = {"full_name": "Test User", "email": "Test@Example.com",
                        "password": "password123"}

                self.assertEqual(client.post("/api/register", json=user).status_code, 201)
                self.assertEqual(client.post("/api/register", json=user).status_code, 409)
                self.assertEqual(client.post("/api/login", json=user).status_code, 200)
                wrong = {**user, "password": "wrong-password"}
                self.assertEqual(client.post("/api/login", json=wrong).status_code, 401)
                short = {**user, "email": "b@example.com", "password": "short"}
                self.assertEqual(client.post("/api/register", json=short).status_code, 400)


if __name__ == "__main__":
    unittest.main()