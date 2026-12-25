"""Train and compare sentiment models, then save the best one.

Run from the project root:  python -m ml_model.train
"""

import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, brier_score_loss,
                             confusion_matrix, f1_score, log_loss,
                             precision_score, recall_score)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC

from ml_model.preprocess import clean_text, prepare_data

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = BASE_DIR / "dataset" / "imdb_reviews.csv"
MODELS_DIR = BASE_DIR / "models"

RANDOM_STATE = 42
# Keeping stopwords scored slightly higher in cross-validation.
REMOVE_STOPWORDS = False


def build_vectorizer():
    return TfidfVectorizer(
        ngram_range=(1, 2),   # single words and word pairs
        max_features=50000,
        min_df=2,             # ignore terms seen in only one review
        sublinear_tf=True,    # dampen very frequent words
    )


def build_models():
    return {
        "Logistic Regression": LogisticRegression(max_iter=1000),
        "Multinomial Naive Bayes": MultinomialNB(),
        "Linear SVM": LinearSVC(random_state=RANDOM_STATE),
    }


def load_data():
    if not DATASET_PATH.exists():
        sys.exit("Dataset not found. Run: python ml_model/download_data.py")

    data = pd.read_csv(DATASET_PATH)
    if not {"review", "sentiment"}.issubset(data.columns):
        sys.exit("The dataset must have 'review' and 'sentiment' columns.")
    if not set(data["sentiment"].dropna()) <= {"positive", "negative"}:
        sys.exit("Sentiment values must be 'positive' or 'negative'.")

    total = len(data)
    data = prepare_data(data)  # removes empty and duplicate reviews
    data["text"] = data["review"].apply(clean_text,
                                        remove_stopwords=REMOVE_STOPWORDS)
    print(f"Reviews: {total} loaded, {len(data)} after removing duplicates")
    return data


def cross_validate(texts, labels):
    """Return the mean and spread of F1 for each model (training data only)."""
    scores = {name: [] for name in build_models()}
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)

    for number, (fit_rows, check_rows) in enumerate(folds.split(texts, labels), 1):
        print(f"  Cross-validation fold {number}/5...", flush=True)
        # The vectorizer is fitted inside each fold, so nothing leaks.
        vectorizer = build_vectorizer()
        x_fit = vectorizer.fit_transform(texts.iloc[fit_rows])
        x_check = vectorizer.transform(texts.iloc[check_rows])

        for name, model in build_models().items():
            model.fit(x_fit, labels.iloc[fit_rows])
            scores[name].append(
                f1_score(labels.iloc[check_rows], model.predict(x_check)))

    return {name: (np.mean(values), np.std(values))
            for name, values in scores.items()}


def calibrate_if_needed(name, model, x_train, y_train):
    """Return a model that can give real probabilities.

    LinearSVC only produces raw scores, which are not probabilities.
    Calibration learns how to convert them, using cross-validation on the
    TRAINING data only. Models that already give probabilities are unchanged.
    """
    if hasattr(model, "predict_proba"):
        return model, False
    print(f"\nCalibrating {name} so it can give probabilities...")
    calibrated = CalibratedClassifierCV(
        build_models()[name], method="sigmoid", cv=5)
    calibrated.fit(x_train, y_train)
    return calibrated, True


def print_confidence_check(probabilities, y_test):
    """Show whether the confidence matches how often the model is right."""
    positive_is_predicted = probabilities >= 0.5
    confidence = np.where(positive_is_predicted, probabilities, 1 - probabilities)
    correct = positive_is_predicted == (y_test.to_numpy() == 1)
    groups = pd.cut(confidence, [0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
                    include_lowest=True)
    table = pd.DataFrame({"group": groups, "correct": correct}).groupby(
        "group", observed=True)["correct"].agg(["count", "mean"])
    table.columns = ["reviews", "actually_correct"]
    print("\nConfidence check (stated confidence vs how often it was right)")
    print(table.to_string(float_format=lambda value: f"{value:.3f}"))


def main():
    data = load_data()
    labels = (data["sentiment"] == "positive").astype(int)  # 1 = positive

    x_train_text, x_test_text, y_train, y_test = train_test_split(
        data["text"], labels, test_size=0.2, stratify=labels,
        random_state=RANDOM_STATE)
    print(f"Split: {len(y_train)} training, {len(y_test)} testing")

    cv_scores = cross_validate(x_train_text, y_train)

    start = time.perf_counter()
    vectorizer = build_vectorizer()
    x_train = vectorizer.fit_transform(x_train_text)  # training data only
    vectorize_seconds = time.perf_counter() - start
    x_test = vectorizer.transform(x_test_text)

    models = build_models()
    results = {}
    for name, model in models.items():
        start = time.perf_counter()
        model.fit(x_train, y_train)
        seconds = time.perf_counter() - start
        predicted = model.predict(x_test)
        results[name] = {
            "cv_f1": cv_scores[name][0],
            "cv_f1_std": cv_scores[name][1],
            "accuracy": accuracy_score(y_test, predicted),
            "precision": precision_score(y_test, predicted),
            "recall": recall_score(y_test, predicted),
            "f1": f1_score(y_test, predicted),
            "train_seconds": seconds,
        }

    print(f"\nTF-IDF: {x_train.shape[1]} features in {vectorize_seconds:.1f}s\n")
    table = pd.DataFrame(results).T
    print(table.to_string(float_format=lambda value: f"{value:.4f}"))

    # Choose by cross-validation, so the test set stays an unbiased check.
    best_name = max(results, key=lambda name: results[name]["cv_f1"])
    best_on_test = max(results, key=lambda name: results[name]["f1"])
    print(f"\nBest model (cross-validation): {best_name}")
    print(f"Best model on the test set:    {best_on_test}")

    final_model, calibrated = calibrate_if_needed(
        best_name, models[best_name], x_train, y_train)

    predicted = final_model.predict(x_test)
    probabilities = final_model.predict_proba(x_test)[:, 1]
    final_results = {
        "accuracy": accuracy_score(y_test, predicted),
        "precision": precision_score(y_test, predicted),
        "recall": recall_score(y_test, predicted),
        "f1": f1_score(y_test, predicted),
        "log_loss": log_loss(y_test, probabilities),
        "brier_score": brier_score_loss(y_test, probabilities),
    }
    print("\nFinal model on the test set"
          f"{' (after calibration)' if calibrated else ''}")
    for metric, value in final_results.items():
        print(f"  {metric:12} {value:.4f}")

    matrix = confusion_matrix(y_test, predicted)
    print("\nConfusion matrix (rows = actual, columns = predicted)")
    print(pd.DataFrame(matrix, index=["negative", "positive"],
                       columns=["negative", "positive"]).to_string())
    print_confidence_check(probabilities, y_test)

    MODELS_DIR.mkdir(exist_ok=True)
    joblib.dump(final_model, MODELS_DIR / "sentiment_model.joblib")
    joblib.dump(vectorizer, MODELS_DIR / "tfidf_vectorizer.joblib")
    details = {
        "model": best_name,
        "calibrated": calibrated,
        "remove_stopwords": REMOVE_STOPWORDS,
        "labels": {"0": "negative", "1": "positive"},
        "sklearn_version": sklearn.__version__,
        "comparison": results,
        "final_model_test_results": final_results,
    }
    (MODELS_DIR / "model_info.json").write_text(
        json.dumps(details, indent=2), encoding="utf-8")
    print(f"\nSaved the model, vectorizer and details to {MODELS_DIR}")


if __name__ == "__main__":
    main()