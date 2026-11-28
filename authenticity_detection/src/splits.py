"""Pure-python helper: balanced train/val/test split by class (80/10/10)."""
import random


def split_indices(labels, max_per_class=0, seed=0):
    """labels: list of class ids, one per sample. Returns (train_idx, val_idx, test_idx).
    If max_per_class > 0, at most that many samples are used from each class."""
    rng = random.Random(seed)
    by_class = {}
    for i, y in enumerate(labels):
        by_class.setdefault(y, []).append(i)
    train, val, test = [], [], []
    for y in sorted(by_class):
        idxs = by_class[y]
        rng.shuffle(idxs)
        if max_per_class:
            idxs = idxs[:max_per_class]
        n = len(idxs)
        a, b = int(n * 0.8), int(n * 0.9)
        train += idxs[:a]
        val += idxs[a:b]
        test += idxs[b:]
    return train, val, test
