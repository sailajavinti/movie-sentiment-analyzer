"""Text preprocessing shared by model training and prediction.

clean_text() looks only at the single review it is given and learns nothing
from the dataset, so it cannot leak test data into training.
"""

import html
import re
import unicodedata
from functools import lru_cache

import nltk
from nltk.corpus import stopwords

# Words that can flip the meaning of a sentence. They are never removed.
NEGATIONS = {
    "no", "not", "nor", "never", "none", "nobody", "nothing",
    "neither", "nowhere", "without",
}

HTML_TAG = re.compile(r"</?[a-z][^<>]*>")
URL = re.compile(r"(?:https?://|www\.)\S+")

# Order matters: the special cases must come before the general "n't" rule.
CONTRACTIONS = [
    (re.compile(r"\bcan't\b|\bcannot\b|\bcant\b"), "can not"),
    (re.compile(r"\bwon't\b|\bwont\b"), "will not"),
    (re.compile(r"\bshan't\b"), "shall not"),
    (re.compile(r"\bain't\b|\baint\b"), "is not"),
    (re.compile(r"n't\b"), " not"),
    # The same words typed without an apostrophe.
    (re.compile(r"\b(do|does|did|is|are|was|were|has|have|had|could|would|should)nt\b"),
     r"\1 not"),
    (re.compile(r"'(s|re|ve|ll|m|d)\b"), " "),
]


@lru_cache(maxsize=1)
def get_stop_words():
    """Return NLTK's English stopwords, minus the negation words."""
    try:
        words = stopwords.words("english")
    except LookupError:
        # First run only: download the stopword list.
        if not nltk.download("stopwords", quiet=True):
            raise RuntimeError(
                "Could not download NLTK stopwords. Check your internet "
                "connection and run: python -m nltk.downloader stopwords"
            )
        words = stopwords.words("english")
    return frozenset(words) - NEGATIONS


def clean_text(text, remove_stopwords=True):
    """Turn a raw review into lowercase words separated by single spaces."""
    if not isinstance(text, str):
        raise TypeError("Review text must be a string.")

    text = html.unescape(text).lower()
    text = HTML_TAG.sub(" ", text)
    text = URL.sub(" ", text)

    # Treat curly and look-alike apostrophes as a normal apostrophe.
    text = re.sub("[\u2018\u2019\u00b4`]", "'", text)
    # Remove accents, for example "cliché" becomes "cliche".
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()

    for pattern, replacement in CONTRACTIONS:
        text = pattern.sub(replacement, text)

    # Replace punctuation and symbols with spaces; split() tidies whitespace.
    words = re.sub(r"[^a-z0-9]+", " ", text).split()

    if remove_stopwords:
        stop_words = get_stop_words()
        words = [word for word in words if word not in stop_words]

    return " ".join(words)


def prepare_data(data):
    """Clean a DataFrame of reviews and drop empty and duplicate rows.

    Call this BEFORE the train/test split, so that the same review cannot
    end up in both sets. The original DataFrame is not changed.
    """
    data = data.dropna(subset=["review", "sentiment"]).copy()
    data["clean_review"] = data["review"].apply(clean_text)
    data = data[data["clean_review"] != ""]
    return data.drop_duplicates(subset="clean_review").reset_index(drop=True)