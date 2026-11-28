"""Shared helper: print + save accuracy/precision/recall/F1 and confusion matrix."""
import json
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (accuracy_score, precision_recall_fscore_support,
                             confusion_matrix)


def save_confusion_matrix(cm, labels, path, title):
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labels)))
    ax.set_yticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=30, ha="right")
    ax.set_yticklabels(labels)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(title)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, int(cm[i, j]), ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def evaluate_binary(y_true, y_pred, labels, out_prefix, title):
    """labels = [negative_name, positive_name]; saves <prefix>_metrics.json and _confusion_matrix.png"""
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    p, r, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    res = {"accuracy": float(accuracy_score(y_true, y_pred)), "precision": float(p),
           "recall": float(r), "f1": float(f1), "confusion_matrix": cm.tolist(),
           "labels": labels, "n_samples": int(len(y_true))}
    os.makedirs(os.path.dirname(out_prefix) or ".", exist_ok=True)
    with open(out_prefix + "_metrics.json", "w") as fh:
        json.dump(res, fh, indent=2)
    save_confusion_matrix(cm, labels, out_prefix + "_confusion_matrix.png", title)
    print(json.dumps(res, indent=2))
    return res
