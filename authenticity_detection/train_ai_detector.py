"""Train the AI-generated image detector (ResNet18, transfer learning).

Two folder layouts are detected automatically:
  A) data_dir/ai/  and  data_dir/real/     (any image size; split 80/10/10 here)
  B) data_dir/train|test/REAL|FAKE          (CIFAKE layout, tiny 32x32 images)
Folders named FAKE / AI / AI_GENERATED are treated as the AI class.

Example:
    python train_ai_detector.py --data_dir data/ai_detection/dataset --max_per_class 4000 --epochs 3
"""
import argparse
import os
import random
import io
import numpy as np
import torch
import torch.nn as nn
from PIL import Image, ImageFile
from torch.utils.data import DataLoader, Subset
from torchvision import datasets, models, transforms

from src.ai_detector import build_model, IMAGENET_MEAN, IMAGENET_STD, WEIGHTS_PATH
from src.metrics import evaluate_binary
from src.splits import split_indices

ImageFile.LOAD_TRUNCATED_IMAGES = True
AI_NAMES = {"fake", "ai", "ai_generated", "ai-generated", "generated"}


def safe_loader(path):
    """Never crash on a broken image: return a blank one instead."""
    try:
        with open(path, "rb") as fh:
            img = Image.open(fh)
            img.load()
            return img.convert("RGB")
    except Exception:
        return Image.new("RGB", (224, 224))


class RandomJPEG:
    """Augmentation: re-compress randomly so normal JPEG/WhatsApp compression is not learned as 'fake'."""
    def __init__(self, p=0.5):
        self.p = p

    def __call__(self, img):
        if random.random() < self.p:
            buf = io.BytesIO()
            img.convert("RGB").save(buf, "JPEG", quality=random.randint(50, 95))
            buf.seek(0)
            img = Image.open(buf).convert("RGB")
        return img


class RandomRescale:
    """Augmentation: randomly shrink the photo so the model does not depend on image size."""
    def __init__(self, p=0.5, min_scale=0.25):
        self.p, self.min_scale = p, min_scale

    def __call__(self, img):
        if random.random() < self.p:
            s = random.uniform(self.min_scale, 1.0)
            w, h = img.size
            img = img.resize((max(int(w * s), 32), max(int(h * s), 32)), Image.BILINEAR)
        return img


class ToBinary:
    """Map class folder index -> 1 (AI-generated) or 0 (real). A class, so it can be pickled."""
    def __init__(self, ai_idx):
        self.ai_idx = set(ai_idx)

    def __call__(self, y):
        return 1 if y in self.ai_idx else 0


def to_binary(ds):
    ai_idx = {i for c, i in ds.class_to_idx.items() if c.lower() in AI_NAMES}
    if not ai_idx:
        raise SystemExit(f"No AI class folder found in {ds.classes}. Name it ai, AI or FAKE.")
    ds.target_transform = ToBinary(ai_idx)
    return ds


def make_loaders(args):
    flat = not os.path.isdir(os.path.join(args.data_dir, "train"))
    pre = [RandomJPEG(0.5)] + ([RandomRescale(0.5)] if flat else [])
    train_tf = transforms.Compose(pre + [
        transforms.Resize((args.img_size, args.img_size)), transforms.RandomHorizontalFlip(),
        transforms.ToTensor(), transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD)])
    eval_tf = transforms.Compose([
        transforms.Resize((args.img_size, args.img_size)), transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD)])
    kw = dict(batch_size=args.batch_size, num_workers=2)

    if flat:  # layout A: data_dir/ai and data_dir/real
        base_train = to_binary(datasets.ImageFolder(args.data_dir, transform=train_tf, loader=safe_loader))
        base_eval = to_binary(datasets.ImageFolder(args.data_dir, transform=eval_tf, loader=safe_loader))
        labels = [y for _, y in base_train.samples]
        tr, va, te = split_indices(labels, args.max_per_class)
        print(f"Images used -> train {len(tr)}, validation {len(va)}, test {len(te)}")
        return (DataLoader(Subset(base_train, tr), shuffle=True, **kw),
                DataLoader(Subset(base_eval, va), **kw),
                DataLoader(Subset(base_eval, te), **kw), None)

    # layout B: CIFAKE (train/ and test/)
    full_train = to_binary(datasets.ImageFolder(os.path.join(args.data_dir, "train"), transform=train_tf, loader=safe_loader))
    val_base = to_binary(datasets.ImageFolder(os.path.join(args.data_dir, "train"), transform=eval_tf, loader=safe_loader))
    test = to_binary(datasets.ImageFolder(os.path.join(args.data_dir, "test"), transform=eval_tf, loader=safe_loader))
    n = len(full_train)
    idx = list(range(n))
    random.Random(1).shuffle(idx)
    cut = int(n * 0.9)
    train_ds, val_ds = Subset(full_train, idx[:cut]), Subset(val_base, idx[cut:])
    if args.max_per_class:
        cap = args.max_per_class * 2
        train_ds = Subset(train_ds.dataset, train_ds.indices[:cap])
        val_ds = Subset(val_ds.dataset, val_ds.indices[: max(cap // 5, 200)])
        test = Subset(test, list(range(0, len(test), max(len(test) // (cap // 2), 1))))
    return (DataLoader(train_ds, shuffle=True, **kw), DataLoader(val_ds, **kw), DataLoader(test, **kw), 32)


def predict_loader(model, loader, device):
    model.eval()
    ys, ps = [], []
    with torch.no_grad():
        for x, y in loader:
            p = torch.sigmoid(model(x.to(device))).squeeze(1).cpu().numpy()
            ps += p.tolist()
            ys += y.numpy().tolist()
    return np.array(ys), np.array(ps)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data_dir", required=True)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--batch_size", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--img_size", type=int, default=224)
    ap.add_argument("--max_per_class", type=int, default=0, help="0 = use everything")
    ap.add_argument("--results_prefix", default="results/ai_detector")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("Using device:", device)
    train_dl, val_dl, test_dl, downscale = make_loaders(args)

    model = build_model()
    try:  # start from an ImageNet-pretrained backbone (transfer learning)
        pre = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
        state = {k: v for k, v in pre.state_dict().items() if not k.startswith("fc.")}
        model.load_state_dict(state, strict=False)
    except Exception as exc:  # no internet -> train from scratch (lower accuracy)
        print("WARNING: could not load pretrained weights, training from scratch:", exc)
    model.to(device)

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr)
    loss_fn = nn.BCEWithLogitsLoss()
    best_f1 = -1
    os.makedirs(os.path.dirname(WEIGHTS_PATH), exist_ok=True)

    for epoch in range(args.epochs):
        model.train()
        total = 0
        for step, (x, y) in enumerate(train_dl, 1):
            x, y = x.to(device), y.float().unsqueeze(1).to(device)
            opt.zero_grad()
            loss = loss_fn(model(x), y)
            loss.backward()
            opt.step()
            total += loss.item()
            if step % 20 == 0:
                print(f"  epoch {epoch + 1} batch {step}/{len(train_dl)}", flush=True)
        yv, pv = predict_loader(model, val_dl, device)
        pred = (pv >= 0.5).astype(int)
        tp = int(((pred == 1) & (yv == 1)).sum())
        fp = int(((pred == 1) & (yv == 0)).sum())
        fn = int(((pred == 0) & (yv == 1)).sum())
        f1 = 2 * tp / max(2 * tp + fp + fn, 1)
        print(f"Epoch {epoch + 1}/{args.epochs}  train_loss={total / len(train_dl):.4f}  val_F1={f1:.4f}")
        if f1 > best_f1:
            best_f1 = f1
            torch.save({"state_dict": model.state_dict(), "img_size": args.img_size,
                        "downscale": downscale}, WEIGHTS_PATH)
            print("  saved best model ->", WEIGHTS_PATH)

    ckpt = torch.load(WEIGHTS_PATH, map_location=device)   # final test with the BEST weights
    model.load_state_dict(ckpt["state_dict"])
    yt, pt = predict_loader(model, test_dl, device)
    evaluate_binary(yt, (pt >= 0.5).astype(int), ["Real", "AI-generated"],
                    args.results_prefix, "AI detector (test set)")


if __name__ == "__main__":
    main()
