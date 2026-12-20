# CivicTrust AI

**Intelligent Civic Issue Reporting, Resolution & Evidence Monitoring Platform**

A responsive Streamlit web application that works smoothly on both **phones and desktops**.

## Features

- **Report Issue**: Submit civic complaints (Pothole, Garbage, Drainage, Water Leakage, Other) with photo upload, image validation, and optional automatic AI authenticity check.
- **Complaints & Tracking**: Filter complaints by status/category, inspect photos, view authenticity verdicts, track resolution evidence, and post follow-up updates.
- **Compare Evidence**: Compare original complaint photos with resolution/follow-up photos using **pHash** and **SSIM** (`image_comparison.py`). Results support human reviewers and never auto-prove resolution.
- **Authenticity Check**: Standalone image check combining a fine-tuned ResNet18 AI detector, Error Level Analysis (ELA) Random Forest model, and EXIF metadata (`authenticity_detection/predict.py`).
- **Manage & Dashboard**: Live KPI metrics and demo complaint management panel to update status, resolution notes, and resolution proof.

## Run Locally

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Run Tests

```bash
pytest tests authenticity_detection/tests
```

## Deploy to Streamlit Community Cloud (Free Public Link)

1. Merge this branch into `main` on GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io/) and sign in with GitHub (`Kavyasb234`).
3. Click **Create app** → select:
   - **Repository**: `Kavyasb234/CivicTrustAI`
   - **Branch**: `main`
   - **Main file path**: `app.py`
4. Open **Advanced settings** → choose **Python 3.11** (recommended).
5. Click **Deploy**.
6. Once live, open **Settings → Sharing** and make sure the app is set to **Public** (anyone with the link can open it on phone or desktop without logging in).

> **Note on cloud storage**: Free Streamlit Community Cloud containers use ephemeral storage, so SQLite (`civictrust.db`) and uploaded photos in `uploads/` persist while the app runs and may reset after a container restart or sleep. For permanent multi-user persistence, connect an external database and object storage (e.g., Supabase or PostgreSQL + S3).
