"""Download the IMDb movie review dataset and save it as dataset/imdb_reviews.csv.

The data is Stanford's Large Movie Review Dataset (Maas et al., 2011),
repackaged as the "imdb-data" package on the npm registry.
Run from the project root:  python ml_model/download_data.py
"""

import base64
import hashlib
import io
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

import pandas as pd

URL = "https://registry.npmjs.org/imdb-data/-/imdb-data-1.0.0.tgz"
SHA512 = (
    "oRU2ZzAnfvWA5BBNhuUUAkFcKGX8lez/ZVXLRSQ2sN3m8Z37qWXm1HnE/"
    "V4KGQVTVKtpyoIG8KqP/xgFvemQFw=="
)
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "dataset" / "imdb_reviews.csv"


def main():
    print("Downloading dataset (about 26 MB)...")
    try:
        with urllib.request.urlopen(URL, timeout=60) as response:
            archive = response.read()
    except OSError as error:
        sys.exit(f"Download failed: {error}")

    # Make sure the file is complete and has not been changed.
    if base64.b64encode(hashlib.sha512(archive).digest()).decode() != SHA512:
        sys.exit("Downloaded file failed the integrity check. Please try again.")

    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        records = json.load(tar.extractfile("package/reviews.json"))

    data = pd.DataFrame(records).rename(columns={"t": "review", "s": "sentiment"})
    data["sentiment"] = data["sentiment"].map({1: "positive", 0: "negative"})

    counts = data["sentiment"].value_counts().to_dict()
    if counts != {"positive": 25000, "negative": 25000}:
        sys.exit(f"Unexpected label counts: {counts}")

    OUTPUT_PATH.parent.mkdir(exist_ok=True)
    data[["review", "sentiment"]].to_csv(OUTPUT_PATH, index=False, encoding="utf-8")
    print(f"Saved {len(data)} reviews to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
