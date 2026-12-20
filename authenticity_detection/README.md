# AI Evidence Authenticity Detection (CivicTrust AI)

Separate Python module that checks whether an uploaded image is genuine, AI-generated or possibly manipulated.
No frontend/backend inside this folder. The FastAPI backend only calls one function.

## Outputs
`Likely Genuine` | `Likely AI-Generated` | `Possible Manipulation` | `Uncertain / Manual Review`

No image is rejected automatically from a single check. Three signals are combined (`src/fusion.py`):

| Signal | File | Method |
|---|---|---|
| AI-generated detection | `src/ai_detector.py` | ResNet18 fine-tuned (transfer learning), trained with random JPEG-compression augmentation |
| Manipulation detection | `src/manipulation.py` | Error Level Analysis features + Random Forest. Looks for *uneven* error across the image, so normal compression/resizing is not flagged. Non-JPEG images get reduced confidence |
| EXIF analysis | `src/exif_analyzer.py` | Camera make/model, timestamp, editing software, AI-tool mentions. **Missing EXIF is never treated as fake** |

## Folder layout
```
authenticity_detection/
├── predict.py                 # analyze_image(path) -> dict   (the one function to integrate)
├── train_ai_detector.py       # training code (AI detector)
├── train_manipulation.py      # training code (manipulation classifier)
├── evaluate.py                # runs full module on test_images/, makes final metrics
├── src/                       # exif_analyzer, manipulation, ai_detector, fusion, metrics
├── models/                    # ai_detector.pt, manipulation_model.joblib (best weights)
├── results/                   # metrics json, confusion matrices, sample_testing_results.csv
├── notebooks/colab_train.ipynb
├── test_images/{real,ai_generated,edited}/
├── tests/test_predict.py
└── requirements.txt
```

## Setup
```
pip install -r requirements.txt
```

## Run a prediction
```
python predict.py path/to/image.jpg
```
In FastAPI:
```python
from authenticity_detection.predict import analyze_image
result = analyze_image("uploads/evidence.jpg")
```
(Add an empty `__init__.py` in `authenticity_detection/` if you import it as a package.)

Returned structure:
```json
{
  "image_path": "...", "verdict": "Uncertain / Manual Review", "confidence": "low",
  "needs_manual_review": true, "reasons": ["..."],
  "ai_generated": {"score": 0.42, "label": "not_detected_as_ai_generated", "note": null},
  "manipulation": {"score": 0.31, "label": "no_clear_manipulation", "source": "trained_model", "note": null},
  "exif": {"has_exif": true, "camera_make": "...", "camera_model": "...", "timestamp": "...",
           "software": "...", "editing_software_detected": false, "ai_tool_in_metadata": false, "flags": []},
  "error": null
}
```
The function never raises: a corrupt file returns `Uncertain / Manual Review`.
If `models/ai_detector.pt` is missing the module still runs, but cannot return Likely Genuine/AI.

## Train (easiest: Google Colab)
Open `notebooks/colab_train.ipynb` in Colab (GPU runtime) and run the cells.
Copy back `models/ai_detector.pt`, `models/manipulation_model.joblib` and `results/`.

Local commands:
```
python train_ai_detector.py --data_dir data/cifake --max_per_class 5000 --epochs 3
python train_manipulation.py --au_dir data/casia/Au --tp_dir data/casia/Tp --max_per_class 1500
```

## Better AI detector (full-size images)
The first model was trained on CIFAKE (tiny 32x32 images) and was over-confident on big phone photos.
`notebooks/kaggle_train_fullres.ipynb` retrains it on full-size real vs AI images (AI Detection Dataset, Kaggle, malaxmels).
The checkpoint stores how images must be prepared, so `predict.py` needs no change.
`python check_ai_scores.py test_images/real` prints AI scores per image to compare real vs AI.

## Test
```
pytest tests
python evaluate.py        # works from the repository root or this folder
```
Reads test folders relative to this module by default and creates
`results/sample_testing_results.csv`, `results/final_confusion_matrix.png`, and
`results/final_metrics.json`. To use another dataset, pass `--root PATH`.

## Dataset sources (fill in exact links/licences when downloaded)
- CIFAKE: Real and AI-Generated Synthetic Images (Kaggle) - AI detector
- CASIA v2.0 Image Tampering Detection Dataset (Kaggle) - manipulation classifier
- Own real/AI civic images (potholes, garbage, streetlights) - final testing

## Results (fill after training)
| Model | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
| AI detector | | | | |
| Manipulation detector | | | | |
Confusion matrices: `results/ai_detector_confusion_matrix.png`, `results/manipulation_confusion_matrix.png`, `results/final_confusion_matrix.png`.

## Known limitations (be honest in the review)
- CIFAKE images are tiny (32x32); the AI detector may be less reliable on full-size phone photos and on newer generators. Test on your own civic images and add some to `train/REAL` and `train/FAKE`.
- ELA works best on JPEG; screenshots/PNGs get lower confidence.
- CASIA differences between authentic and tampered files can include file-format traces, so real-world accuracy can be lower than test accuracy.
- This is decision support: ambiguous images go to **Uncertain / Manual Review**.

## Known limitation: newer AI generators
The pixel-based AI detector was trained on older generators (Midjourney, DALL-E, Stable Diffusion). On test images made with Gemini it
scored LOW (0.04-0.09), so it can miss newer generators. Explicit Gemini/Imagen,
SynthID, and IPTC generator metadata now takes precedence over the pixel score.
If the file has no detectable provenance and the signals conflict, the result stays
manual review because a pixel-only detector cannot reliably distinguish a new
generator from a genuine photo without representative training data.

The complaint form permits submission when the image is uncertain and marks it for
officer review; definite AI or manipulation verdicts are blocked. Strong camera
metadata and low manipulation evidence can outweigh a conflicting pixel score.
The manipulation model artifact is serialized for scikit-learn 1.9.1; keep the
installed version aligned with `requirements.txt` to avoid compatibility warnings.
