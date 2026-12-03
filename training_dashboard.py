"""User-friendly dashboard that demonstrates the water-leakage model training.

Run from the project root:

    streamlit run training_dashboard.py

It visualises the whole pipeline that lives in ai_models/water_leak_model:
  - the dataset that was built (splits, class balance, samples)
  - the training run (configuration, loss / accuracy / F1 curves, epochs)
  - the held-out test evaluation (accuracy, per-class metrics, confusion matrix)
  - a live single-image prediction sandbox
"""

import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
import torch
import torch.nn as nn
from PIL import Image
from sklearn.metrics import accuracy_score, classification_report
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

# --------------------------------------------------
# PATHS
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "ai_models" / "water_leak_model"
DATASET_DIR = MODEL_DIR / "dataset"
MODEL_PATH = MODEL_DIR / "water_leakage_model.pth"
CLASS_NAMES_PATH = MODEL_DIR / "class_names.json"
HISTORY_PATH = MODEL_DIR / "training_history.json"
MANIFEST_PATH = DATASET_DIR / "manifest.csv"

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

CLASS_LABELS = {
    "water_leakage": "Water Leakage",
    "no_water_leakage": "No Water Leakage",
}

DEVICE = torch.device("mps" if torch.backends.mps.is_available() else "cpu")

EVAL_TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])


# --------------------------------------------------
# DATA LOADING HELPERS
# --------------------------------------------------

@st.cache_resource(show_spinner=False)
def load_model(model_path_str, mtime):
    """Load the trained checkpoint once and cache it for the whole session."""
    checkpoint = torch.load(model_path_str, map_location=DEVICE)

    class_to_idx = checkpoint.get("class_to_idx")
    if class_to_idx is None:
        with CLASS_NAMES_PATH.open() as file:
            class_to_idx = json.load(file)

    index_to_name = {index: name for name, index in class_to_idx.items()}

    model = models.resnet18(weights=None)
    model.fc = nn.Linear(model.fc.in_features, len(index_to_name))
    model.load_state_dict(checkpoint["model_state_dict"])
    model = model.to(DEVICE)
    model.eval()

    return model, index_to_name


@st.cache_data(show_spinner=False)
def load_history(mtime):
    with HISTORY_PATH.open() as file:
        return json.load(file)


@st.cache_data(show_spinner=False)
def load_manifest(mtime):
    return pd.read_csv(MANIFEST_PATH)


def model_signature():
    """A cache key that changes whenever the model file is rewritten."""
    return MODEL_PATH.stat().st_mtime if MODEL_PATH.exists() else None


def count_images(folder):
    if not folder.exists():
        return 0
    return sum(
        1 for path in folder.rglob("*") if path.suffix.lower() in IMAGE_SUFFIXES
    )


@st.cache_data(show_spinner=False)
def sample_paths(folder_str, limit, seed):
    folder = Path(folder_str)
    files = sorted(
        path for path in folder.rglob("*")
        if path.suffix.lower() in IMAGE_SUFFIXES
    )
    if not files:
        return []
    frame = pd.Series([str(path) for path in files])
    frame = frame.sample(n=min(limit, len(frame)), random_state=seed)
    return frame.tolist()


def predict_image(model, index_to_name, image):
    """Return (predicted_class, confidence, probability dict) for one image."""
    rgb = image.convert("RGB")
    tensor = EVAL_TRANSFORM(rgb).unsqueeze(0).to(DEVICE)

    with torch.no_grad():
        outputs = model(tensor)
        flipped = model(torch.flip(tensor, dims=[3]))
        outputs = (outputs + flipped) / 2
        probabilities = torch.softmax(outputs, dim=1)[0].cpu()

    predicted_index = int(probabilities.argmax())
    predicted_class = index_to_name[predicted_index]
    confidence = float(probabilities[predicted_index]) * 100

    probs = {
        index_to_name[i]: float(probabilities[i]) * 100
        for i in range(len(index_to_name))
    }
    return predicted_class, confidence, probs


def evaluate_test_set(model, index_to_name):
    """Run the model over the whole test split with flip TTA.

    Returns a per-image DataFrame (path, true label, prediction, confidence).
    """
    test_dir = DATASET_DIR / "test"
    dataset = datasets.ImageFolder(test_dir, transform=EVAL_TRANSFORM)
    loader = DataLoader(dataset, batch_size=32, shuffle=False, num_workers=0)

    records = []
    position = 0

    with torch.no_grad():
        for images, labels in loader:
            images = images.to(DEVICE)
            outputs = model(images)
            flipped = model(torch.flip(images, dims=[3]))
            outputs = (outputs + flipped) / 2
            probabilities = torch.softmax(outputs, dim=1)

            confidences, predictions = probabilities.max(dim=1)

            for row in range(images.size(0)):
                path, true_index = dataset.samples[position]
                records.append({
                    "path": path,
                    "true": index_to_name[int(true_index)],
                    "predicted": index_to_name[int(predictions[row])],
                    "confidence": round(float(confidences[row]) * 100, 2),
                    "correct": int(true_index) == int(predictions[row]),
                })
                position += 1

    return pd.DataFrame(records)


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="Water Leak Model — Training Dashboard",
    page_icon="💧",
    layout="wide",
)

st.title("💧 Water Leakage Classifier — Training Dashboard")
st.caption(
    "Demonstrates the implemented training pipeline for the "
    "Water Leakage / No Water Leakage image classifier."
)

if not MODEL_PATH.exists():
    st.error(
        "No trained model found at "
        f"{MODEL_PATH}. Train it first with ai_models/water_leak_model/train.py."
    )
    st.stop()

signature = model_signature()
model, index_to_name = load_model(str(MODEL_PATH), signature)

with st.sidebar:
    st.header("Controls")
    st.write(f"**Device:** `{DEVICE}`")
    st.write(f"**Model:** `{(MODEL_PATH.stat().st_size / 1e6):.1f} MB`")
    st.write(f"**Modified:** {pd.to_datetime(MODEL_PATH.stat().st_mtime, unit='s')}")
    if st.button("🔄 Refresh data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.divider()
    section = st.radio(
        "View",
        [
            "Overview",
            "Dataset",
            "Training",
            "Evaluation",
            "Live Prediction",
        ],
    )


# --------------------------------------------------
# OVERVIEW
# --------------------------------------------------

if section == "Overview":
    st.header("Overview")

    history = load_history(HISTORY_PATH.stat().st_mtime) if HISTORY_PATH.exists() else None
    summary = (history or {}).get("summary", {}) or {}

    train_count = count_images(DATASET_DIR / "train")
    val_count = count_images(DATASET_DIR / "val")
    test_count = count_images(DATASET_DIR / "test")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total images", f"{train_count + val_count + test_count:,}")
    col2.metric("Training images", f"{train_count:,}")
    col3.metric("Validation images", f"{val_count:,}")
    col4.metric("Test images", f"{test_count:,}")

    col5, col6, col7 = st.columns(3)
    if summary.get("best_val_macro_f1") is not None:
        col5.metric("Best val macro-F1", f"{summary['best_val_macro_f1']:.4f}")
    if summary.get("best_val_accuracy") is not None:
        col6.metric("Best val accuracy", f"{summary['best_val_accuracy']:.2f}")
    if summary.get("epochs_run") is not None:
        col7.metric("Epochs run", summary["epochs_run"])

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("🧠 Model")
        st.markdown(
            """
            | Property | Value |
            |---|---|
            | Architecture | ResNet18 (ImageNet pretrained) |
            | Input size | 224 × 224 |
            | Task | Binary classification |
            | Classes | Water Leakage / No Water Leakage |
            | Strategy | Frozen-backbone warm-up → full fine-tune |
            """
        )

    with right:
        st.subheader("🎯 Classes")
        st.markdown(
            """
            - **Water Leakage** — leaking or broken water pipes,
              public taps and water connections.
            - **No Water Leakage** — negative examples, including hard
              negatives such as puddles, rainwater and wet pavement.
            """
        )

    st.info(
        "Use the sidebar to explore the dataset, inspect the training curves, "
        "run the held-out test evaluation, or try a live prediction."
    )


# --------------------------------------------------
# DATASET
# --------------------------------------------------

elif section == "Dataset":
    st.header("Dataset")

    if not MANIFEST_PATH.exists():
        st.warning("No manifest.csv found. Run prepare_dataset.py to build the dataset.")
        st.stop()

    manifest = load_manifest(MANIFEST_PATH.stat().st_mtime)

    pivot = (
        manifest.groupby(["split", "label"])
        .size()
        .unstack(fill_value=0)
        .rename(columns=CLASS_LABELS)
    )
    pivot = pivot.reindex(["train", "val", "test"]).fillna(0).astype(int)

    st.subheader("Split composition")
    st.dataframe(pivot, use_container_width=True)

    chart_data = (
        pivot.reset_index()
        .melt(id_vars="split", var_name="class", value_name="images")
    )
    chart = (
        alt.Chart(chart_data)
        .mark_bar()
        .encode(
            x=alt.X("split:N", title="Split", sort=["train", "val", "test"]),
            y=alt.Y("images:Q", title="Images"),
            color=alt.Color("class:N", title="Class"),
            xOffset="class:N",
            tooltip=["split", "class", "images"],
        )
        .properties(height=340)
    )
    st.altair_chart(chart, use_container_width=True)

    st.subheader("Class balance")
    totals = pivot.sum().reset_index()
    totals.columns = ["class", "images"]
    donut = (
        alt.Chart(totals)
        .mark_arc(innerRadius=60)
        .encode(
            theta=alt.Theta("images:Q"),
            color=alt.Color("class:N", title="Class"),
            tooltip=["class", "images"],
        )
        .properties(height=300)
    )
    st.altair_chart(donut, use_container_width=True)

    st.divider()

    st.subheader("Sample images per class")
    chosen_label = st.selectbox(
        "Inspect class",
        ["water_leakage", "no_water_leakage"],
        format_func=lambda value: CLASS_LABELS[value],
    )

    paths = sample_paths(
        str(DATASET_DIR / "train" / chosen_label), 8, seed=7
    )

    if not paths:
        st.info("No images found for this class.")
    else:
        columns = st.columns(4)
        for position, path in enumerate(paths):
            with columns[position % 4]:
                st.image(path, caption=Path(path).name[:28])


# --------------------------------------------------
# TRAINING
# --------------------------------------------------

elif section == "Training":
    st.header("Training")

    if not HISTORY_PATH.exists():
        st.warning(
            "No training_history.json yet. It is created while "
            "train.py runs — start (or finish) a training run."
        )
        st.stop()

    history = load_history(HISTORY_PATH.stat().st_mtime)
    config = history.get("config", {})
    summary = history.get("summary", {}) or {}
    epochs = pd.DataFrame(history.get("epochs", []))

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Epochs recorded", len(epochs))
    if summary.get("best_val_macro_f1") is not None:
        col2.metric("Best val macro-F1", f"{summary['best_val_macro_f1']:.4f}")
    if summary.get("best_val_accuracy") is not None:
        col3.metric("Best val accuracy", f"{summary['best_val_accuracy']:.4f}")
    col4.metric("Early stopped", "Yes" if summary.get("early_stopped") else "No")

    if epochs.empty:
        st.info(
            "Training is currently running — the first epoch has not "
            "finished yet. Press **Refresh data** to update."
        )
        st.stop()

    st.subheader("Loss per epoch")
    loss_frame = epochs.set_index("epoch")[["train_loss", "val_loss"]]
    st.line_chart(loss_frame, height=320)

    st.subheader("Validation accuracy & macro-F1")
    metric_frame = epochs.set_index("epoch")[["val_accuracy", "val_macro_f1"]]
    st.line_chart(metric_frame, height=320)

    if "learning_rate" in epochs.columns:
        st.subheader("Learning rate schedule")
        st.line_chart(epochs.set_index("epoch")[["learning_rate"]], height=240)

    warmup_epochs = config.get("warmup_epochs")
    if warmup_epochs:
        st.caption(
            f"Phase 1 (head warm-up): epochs 1–{warmup_epochs}. "
            "Phase 2 (full fine-tune): remaining epochs."
        )

    st.divider()

    st.subheader("Run configuration")
    config_rows = [
        ("Architecture", config.get("architecture", "resnet18")),
        ("Image size", config.get("image_size")),
        ("Batch size", config.get("batch_size")),
        ("Warm-up epochs", config.get("warmup_epochs")),
        ("Fine-tune epochs", config.get("fine_tune_epochs")),
        ("Warm-up LR", config.get("warmup_lr")),
        ("Fine-tune LR", config.get("fine_tune_lr")),
        ("Label smoothing", config.get("label_smoothing")),
        ("Early-stop patience", config.get("patience")),
        ("Training images", config.get("train_images")),
        ("Validation images", config.get("val_images")),
    ]
    config_table = pd.DataFrame(
        [(name, str(value)) for name, value in config_rows],
        columns=["Setting", "Value"],
    )
    st.table(config_table)

    st.subheader("Epoch log")
    st.dataframe(epochs, use_container_width=True, height=320)


# --------------------------------------------------
# EVALUATION
# --------------------------------------------------

elif section == "Evaluation":
    st.header("Evaluation on the held-out test set")
    st.caption(
        "Metrics are computed live from the saved checkpoint using "
        "horizontal-flip test-time augmentation."
    )

    if st.button("▶️ Run evaluation", type="primary"):
        st.session_state.pop("evaluation", None)

    if "evaluation" not in st.session_state:
        with st.spinner("Running the model over the test set..."):
            st.session_state["evaluation"] = evaluate_test_set(model, index_to_name)

    results = st.session_state["evaluation"]

    actual = results["true"]
    predicted = results["predicted"]

    accuracy = accuracy_score(actual, predicted)
    report = classification_report(
        actual,
        predicted,
        output_dict=True,
        zero_division=0,
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Test images", len(results))
    col2.metric("Accuracy", f"{accuracy * 100:.2f}%")
    col3.metric("Macro precision", f"{report['macro avg']['precision']:.3f}")
    col4.metric("Macro recall", f"{report['macro avg']['recall']:.3f}")

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Per-class metrics")
        class_rows = []
        for label in sorted(index_to_name.values()):
            metrics = report.get(label)
            if not metrics:
                continue
            class_rows.append({
                "Class": CLASS_LABELS.get(label, label),
                "Precision": round(metrics["precision"], 3),
                "Recall": round(metrics["recall"], 3),
                "F1": round(metrics["f1-score"], 3),
                "Support": int(metrics["support"]),
            })
        st.dataframe(
            pd.DataFrame(class_rows), use_container_width=True, hide_index=True
        )

    with right:
        st.subheader("Confusion matrix")
        labels = sorted(index_to_name.values())
        matrix = pd.crosstab(
            actual, predicted
        ).reindex(index=labels, columns=labels, fill_value=0)

        heatmap_data = matrix.stack().reset_index()
        heatmap_data.columns = ["actual", "predicted", "count"]
        heatmap_data["actual"] = heatmap_data["actual"].map(
            lambda x: CLASS_LABELS.get(x, x)
        )
        heatmap_data["predicted"] = heatmap_data["predicted"].map(
            lambda x: CLASS_LABELS.get(x, x)
        )

        heatmap = (
            alt.Chart(heatmap_data)
            .mark_rect()
            .encode(
                x=alt.X("predicted:N", title="Predicted"),
                y=alt.Y("actual:N", title="Actual"),
                color=alt.Color("count:Q", title="Images", scale=alt.Scale(scheme="blues")),
                tooltip=[
                    alt.Tooltip("actual:N", title="Actual"),
                    alt.Tooltip("predicted:N", title="Predicted"),
                    alt.Tooltip("count:Q", title="Images"),
                ],
            )
            .properties(height=220)
        )
        labels_layer = heatmap.mark_text(baseline="middle", fontSize=16).encode(
            text="count:Q", color=alt.value("black")
        )
        st.altair_chart(
            (heatmap + labels_layer), use_container_width=True
        )

    st.divider()

    st.subheader("Prediction gallery")
    st.caption(
        "Green = correct, red = incorrect. These are held-out test images "
        "the model never saw during training."
    )

    show_only = st.radio(
        "Show",
        ["All", "Mistakes only"],
        horizontal=True,
    )
    gallery = results if show_only == "All" else results[~results["correct"]]
    gallery = gallery.head(12)

    if gallery.empty:
        st.success("No mistakes to show — the model got every displayed sample right.")

    columns = st.columns(4)
    for position, (_, row) in enumerate(gallery.iterrows()):
        with columns[position % 4]:
            st.image(row["path"])
            if row["correct"]:
                st.success(
                    f"✅ {CLASS_LABELS.get(row['predicted'], row['predicted'])} "
                    f"({row['confidence']:.1f}%)"
                )
            else:
                st.error(
                    f"❌ pred: {CLASS_LABELS.get(row['predicted'], row['predicted'])} "
                    f"({row['confidence']:.1f}%)\n\n"
                    f"true: {CLASS_LABELS.get(row['true'], row['true'])}"
                )


# --------------------------------------------------
# LIVE PREDICTION
# --------------------------------------------------

elif section == "Live Prediction":
    st.header("Live prediction")
    st.caption("Upload an image to see what the trained model predicts right now.")

    uploaded = st.file_uploader(
        "Choose an image", type=["jpg", "jpeg", "png"]
    )

    left, right = st.columns([1, 1])

    with left:
        if uploaded is not None:
            image = Image.open(uploaded)
            st.image(image, caption=uploaded.name)

    with right:
        if uploaded is not None:
            predicted_class, confidence, probabilities = predict_image(
                model, index_to_name, Image.open(uploaded)
            )

            if predicted_class == "water_leakage":
                st.error(
                    f"⚠️ Water Leakage detected — confidence {confidence:.2f}%"
                )
            else:
                st.success(
                    f"✅ No Water Leakage — confidence {confidence:.2f}%"
                )

            probability_frame = pd.DataFrame({
                "class": [CLASS_LABELS.get(k, k) for k in probabilities],
                "probability": list(probabilities.values()),
            })
            bars = (
                alt.Chart(probability_frame)
                .mark_bar()
                .encode(
                    x=alt.X("probability:Q", title="Probability (%)", scale=alt.Scale(domain=[0, 100])),
                    y=alt.Y("class:N", title="", sort="-x"),
                    color=alt.Color("class:N", legend=None),
                    tooltip=["class", alt.Tooltip("probability:Q", format=".2f")],
                )
                .properties(height=180)
            )
            st.altair_chart(bars, use_container_width=True)

            st.caption(
                "Probabilities come from the softmax output, averaged over the "
                "image and its horizontal flip."
            )
        else:
            st.info("Upload an image to run a prediction.")

    st.divider()
    st.caption(
        "This classifier is a research prototype. Predictions are a preliminary "
        "signal and should be verified by a human reviewer."
    )
