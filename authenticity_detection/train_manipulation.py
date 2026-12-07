"""Train the manipulation classifier on ELA features (Random Forest).

Example (CASIA v2 has folders named Au = authentic, Tp = tampered):
    python train_manipulation.py --au_dir data/casia/Au --tp_dir data/casia/Tp --max_per_class 1500
"""
import argparse
import os
import random
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

from src.manipulation import extract_features, MODEL_PATH
from src.metrics import evaluate_binary

EXT = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff")


def collect(folder, n, seed=0):
    files = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(EXT)]
    random.Random(seed).shuffle(files)
    return files[:n]


def featurize(files):
    X, ok = [], []
    for f in files:
        try:
            X.append(extract_features(f))
            ok.append(f)
        except Exception as exc:
            print("skip", f, exc)
    return np.array(X), ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--au_dir", required=True, help="authentic images")
    ap.add_argument("--tp_dir", required=True, help="tampered images")
    ap.add_argument("--max_per_class", type=int, default=1500)
    args = ap.parse_args()

    Xa, _ = featurize(collect(args.au_dir, args.max_per_class))
    Xt, _ = featurize(collect(args.tp_dir, args.max_per_class))
    X = np.vstack([Xa, Xt])
    y = np.array([0] * len(Xa) + [1] * len(Xt))
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

    clf = RandomForestClassifier(n_estimators=300, min_samples_leaf=3, class_weight="balanced",
                                 random_state=42, n_jobs=-1)
    clf.fit(Xtr, ytr)
    os.makedirs(os.path.dirname(os.path.abspath(MODEL_PATH)), exist_ok=True)
    joblib.dump(clf, os.path.abspath(MODEL_PATH))
    print("saved ->", os.path.abspath(MODEL_PATH))
    evaluate_binary(yte, clf.predict(Xte), ["Authentic", "Tampered"],
                    "results/manipulation", "Manipulation detector (test set)")


if __name__ == "__main__":
    main()
