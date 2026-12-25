"""Predict the sentiment of a movie review using the saved model.

Example:
    from ml_model.predict import predict_sentiment
    predict_sentiment("A wonderful film with brilliant acting.")
"""

import json
from functools import lru_cache
from pathlib import Path

import joblib

from ml_model.preprocess import clean_text

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
MODEL_PATH = MODELS_DIR / "sentiment_model.joblib"
VECTORIZER_PATH = MODELS_DIR / "tfidf_vectorizer.joblib"
INFO_PATH = MODELS_DIR / "model_info.json"

# The longest review in the IMDb dataset has about 14,000 characters.
MAX_REVIEW_CHARS = 20000


class InvalidReviewError(ValueError):
    """The review cannot be analysed. The message is safe to show to users."""


class ModelUnavailableError(Exception):
    """The trained model files are missing or cannot be loaded."""


@lru_cache(maxsize=1)
def load_artifacts():
    """Load the model, vectorizer and settings once, then reuse them."""
    missing = [path.name for path in (MODEL_PATH, VECTORIZER_PATH, INFO_PATH)
               if not path.exists()]
    if missing:
        raise ModelUnavailableError(
            f"Missing model files: {', '.join(missing)}. "
            "Train the model first with: python -m ml_model.train")
    try:
        model = joblib.load(MODEL_PATH)
        vectorizer = joblib.load(VECTORIZER_PATH)
        info = json.loads(INFO_PATH.read_text(encoding="utf-8"))
    except Exception as error:
        raise ModelUnavailableError(
            "The model files could not be loaded. Re-train the model with: "
            "python -m ml_model.train") from error
    return model, vectorizer, bool(info.get("remove_stopwords", False))


def predict_sentiment(review):
    """Return the sentiment of a review.

    The result looks like:
        {"sentiment": "Positive", "confidence": 0.93,
         "probabilities": {"positive": 0.93, "negative": 0.07}}

    "confidence" is the calibrated probability of the predicted sentiment.
    Raises InvalidReviewError for unusable input and ModelUnavailableError
    when the model has not been trained.
    """
    if not isinstance(review, str):
        raise InvalidReviewError("The review must be text.")
    if not review.strip():
        raise InvalidReviewError("The review cannot be empty.")
    if len(review) > MAX_REVIEW_CHARS:
        raise InvalidReviewError(
            f"The review is too long (maximum {MAX_REVIEW_CHARS} characters).")

    model, vectorizer, remove_stopwords = load_artifacts()

    # Exactly the same cleaning that was used for training.
    cleaned = clean_text(review, remove_stopwords=remove_stopwords)
    features = vectorizer.transform([cleaned])
    if features.nnz == 0:
        raise InvalidReviewError(
            "The review contains no words the model recognises. "
            "Please write a few sentences in English.")

    probabilities = model.predict_proba(features)[0]
    positive = float(probabilities[list(model.classes_).index(1)])
    negative = 1.0 - positive

    return {
        "sentiment": "Positive" if positive >= 0.5 else "Negative",
        "confidence": round(max(positive, negative), 4),
        "probabilities": {
            "positive": round(positive, 4),
            "negative": round(negative, 4),
        },
    }