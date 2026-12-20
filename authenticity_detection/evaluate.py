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
import argparse
from pathlib import Path
import numpy as np
from sklearn.metrics import precision_recall_fscore_support

from predict import analyze_image
from src.fusion import LIKELY_GENUINE, LIKELY_AI, POSSIBLE_MANIP, UNCERTAIN
from src.metrics import save_confusion_matrix

BASE_DIR = Path(__file__).resolve().parent
FOLDERS = {"real": LIKELY_GENUINE, "ai_generated": LIKELY_AI, "edited": POSSIBLE_MANIP}
OUTCOMES = [LIKELY_GENUINE, LIKELY_AI, POSSIBLE_MANIP, UNCERTAIN]
EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def main(root=None, output_dir=None):
    root = Path(root).resolve() if root else BASE_DIR / "test_images"
    output_dir = Path(output_dir).resolve() if output_dir else BASE_DIR / "results"
    rows = []
    for folder, expected in FOLDERS.items():
        d = root / folder
        for f in sorted(os.listdir(d)) if d.is_dir() else []:
            if f.lower().endswith(EXT):
                r = analyze_image(str(d / f))
                rows.append({"file": f"{folder}/{f}", "expected": expected, "predicted": r["verdict"],
                             "confidence": r["confidence"],
                             "ai_score": (r["ai_generated"] or {}).get("score"),
                             "manip_score": (r["manipulation"] or {}).get("score"),
                             "reasons": " | ".join(r["reasons"])})
    missing = [folder for folder in FOLDERS if not (root / folder).is_dir()]
    if missing:
        raise SystemExit(f"Missing test folders under {root}: {', '.join(missing)}")
    if not rows:
        raise SystemExit(f"No image files found under {root}. Expected images in real, ai_generated, and edited folders.")

    output_dir.mkdir(parents=True, exist_ok=True)
    with open(output_dir / "sample_testing_results.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    exp = [OUTCOMES.index(r["expected"]) for r in rows]
    prd = [OUTCOMES.index(r["predicted"]) for r in rows]
    cm = np.zeros((4, 4), dtype=int)
    for e, p in zip(exp, prd):
        cm[e, p] += 1
    save_confusion_matrix(cm, OUTCOMES, str(output_dir / "final_confusion_matrix.png"), "Final 4-outcome results")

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
    with open(output_dir / "final_metrics.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="test image root (defaults to authenticity_detection/test_images)")
    parser.add_argument("--output-dir", type=Path, help="output directory (defaults to authenticity_detection/results)")
    args = parser.parse_args()
    main(args.root, args.output_dir)
