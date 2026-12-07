"""Run the FULL module (predict.analyze_image) on labelled test images.

Folders:
    test_images/real/           -> expected "Likely Genuine"
    test_images/ai_generated/   -> expected "Likely AI-Generated"
    test_images/edited/         -> expected "Possible Manipulation"

Creates results/sample_testing_results.csv, results/final_confusion_matrix.png
and results/final_metrics.json.   Run:  python evaluate.py
"""
import csv
import json
import os
import sys
import numpy as np
from sklearn.metrics import precision_recall_fscore_support

from predict import analyze_image
from src.fusion import LIKELY_GENUINE, LIKELY_AI, POSSIBLE_MANIP, UNCERTAIN
from src.metrics import save_confusion_matrix

FOLDERS = {"real": LIKELY_GENUINE, "ai_generated": LIKELY_AI, "edited": POSSIBLE_MANIP}
OUTCOMES = [LIKELY_GENUINE, LIKELY_AI, POSSIBLE_MANIP, UNCERTAIN]
EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
BASE = os.path.dirname(os.path.abspath(__file__))   # works from any folder
RESULTS = os.path.join(BASE, "results")


def main(root=None):
    root = root or os.path.join(BASE, "test_images")
    rows = []
    for folder, expected in FOLDERS.items():
        d = os.path.join(root, folder)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.lower().endswith(EXT):
                r = analyze_image(os.path.join(d, f))
                rows.append({"file": f"{folder}/{f}", "expected": expected, "predicted": r["verdict"],
                             "confidence": r["confidence"],
                             "ai_score": (r["ai_generated"] or {}).get("score"),
                             "manip_score": (r["manipulation"] or {}).get("score"),
                             "reasons": " | ".join(r["reasons"])})
    if not rows:
        raise SystemExit(f"No test images found in {root}. Put images in real/, ai_generated/, edited/ there.")

    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "sample_testing_results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    exp = [OUTCOMES.index(r["expected"]) for r in rows]
    prd = [OUTCOMES.index(r["predicted"]) for r in rows]
    cm = np.zeros((4, 4), dtype=int)
    for e, p in zip(exp, prd):
        cm[e, p] += 1
    save_confusion_matrix(cm, OUTCOMES, os.path.join(RESULTS, "final_confusion_matrix.png"), "Final 4-outcome results")

    classes = [0, 1, 2]  # Uncertain counts as 'not correct' for every class
    p, r, f1, _ = precision_recall_fscore_support(exp, prd, labels=classes, zero_division=0)
    summary = {
        "n_images": len(rows),
        "accuracy_strict": float(np.mean(np.array(exp) == np.array(prd))),
        "uncertain_rate": float(np.mean(np.array(prd) == 3)),
        "per_class": {OUTCOMES[c]: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f1[i])}
                      for i, c in enumerate(classes)},
        "confusion_matrix": cm.tolist(), "label_order": OUTCOMES,
    }
    with open(os.path.join(RESULTS, "final_metrics.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)   # optional: python evaluate.py <test_images_folder>
