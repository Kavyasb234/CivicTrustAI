"""CivicTrust AI - Intelligent Civic Issue Reporting & Evidence Monitoring.

Responsive Streamlit web app designed for both phone and desktop browsers.
Combines:
- Complaint submission & SQLite persistence (database.py)
- Image validation (classifier.py)
- Evidence comparison with pHash and SSIM (image_comparison.py)
- AI evidence authenticity detection (authenticity_detection/predict.py)
"""

import json
import tempfile
import uuid
from pathlib import Path

import streamlit as st

import database
from classifier import SUPPORTED_CATEGORIES, validate_image
from image_comparison import compare_images

# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="CivicTrust AI",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Project directories
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Initialize database
database.initialize_database()

STATUSES = ["Pending", "In Progress", "Resolved", "Rejected"]
FORM_CATEGORIES = [c for c in SUPPORTED_CATEGORIES if c != "Other"] + ["Other"]

# --------------------------------------------------
# RESPONSIVE MOBILE & DESKTOP STYLES
# --------------------------------------------------

st.markdown(
    """
    <style>
    /* Keep content readable on wide desktops while clearing Streamlit's fixed top toolbar */
    .block-container {
        max-width: 1120px;
        padding-top: 4.25rem;
        padding-bottom: 3rem;
        padding-left: 1.25rem;
        padding-right: 1.25rem;
    }

    html, body, [data-testid="stAppViewContainer"] {
        overflow-x: hidden;
    }

    /* Clean header card */
    .hero-card {
        background: linear-gradient(135deg, #1E3A8A 0%, #1D4ED8 100%);
        color: #FFFFFF;
        padding: 1.4rem 1.6rem;
        border-radius: 14px;
        margin-top: 0.25rem;
        margin-bottom: 1.25rem;
    }
    .hero-card h1 {
        margin: 0 0 0.3rem 0;
        font-size: 1.85rem;
        line-height: 1.2;
        color: #FFFFFF;
    }
    .hero-card p {
        margin: 0;
        font-size: 0.98rem;
        line-height: 1.45;
        color: #E0E7FF;
    }

    /* Status badges */
    .status-badge {
        display: inline-block;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 600;
        letter-spacing: 0.01em;
    }
    .status-pending { background: #FEF3C7; color: #92400E; }
    .status-in-progress { background: #DBEAFE; color: #1E40AF; }
    .status-resolved { background: #D1FAE5; color: #065F46; }
    .status-rejected { background: #FEE2E2; color: #991B1B; }

    /* Verdict badges */
    .verdict-box {
        padding: 0.85rem 1rem;
        border-radius: 10px;
        margin: 0.5rem 0 0.75rem 0;
        border-left: 5px solid;
    }
    .verdict-genuine { background: #ECFDF5; border-color: #10B981; color: #064E3B; }
    .verdict-ai { background: #FEF2F2; border-color: #EF4444; color: #7F1D1D; }
    .verdict-manip { background: #FFFBEB; border-color: #F59E0B; color: #78350F; }
    .verdict-uncertain { background: #F1F5F9; border-color: #64748B; color: #1E293B; }

    /* Make images never overflow on small phones */
    [data-testid="stImage"] img {
        max-width: 100%;
        height: auto;
        border-radius: 8px;
    }

    /* Keep tab labels crisp without wrapping or stray scrollbar borders */
    [data-baseweb="tab"] {
        white-space: nowrap;
        flex-shrink: 0;
        padding-left: 0.65rem;
        padding-right: 0.65rem;
    }

    /* Responsive KPI metric boxes */
    [data-testid="stMetric"] {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 0.75rem 0.9rem;
    }

    /* Touch-friendly full-width form submit buttons */
    .stFormSubmitButton button, .stButton button {
        min-height: 2.6rem;
        font-weight: 600;
        border-radius: 8px;
    }

    /* Mobile breakpoint adjustments */
    @media (max-width: 640px) {
        .block-container {
            padding-top: 4.25rem;
            padding-left: 0.85rem;
            padding-right: 0.85rem;
        }
        .hero-card {
            padding: 1.05rem 1.15rem;
            border-radius: 12px;
        }
        .hero-card h1 {
            font-size: 1.4rem;
        }
        .hero-card p {
            font-size: 0.88rem;
        }
        .stFormSubmitButton button, .stButton button {
            width: 100%;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.5rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def status_badge_html(status: str) -> str:
    css_map = {
        "Pending": "status-pending",
        "In Progress": "status-in-progress",
        "Resolved": "status-resolved",
        "Rejected": "status-rejected",
    }
    cls = css_map.get(status, "status-pending")
    return f'<span class="status-badge {cls}">{status}</span>'


def save_uploaded_file(uploaded_file) -> Path:
    """Validate extension, write bytes to uploads/, verify it is a valid image."""
    extension = Path(uploaded_file.name).suffix.lower()
    if extension not in (".jpg", ".jpeg", ".png"):
        raise ValueError("Please upload a JPG, JPEG, or PNG image.")

    filename = f"{uuid.uuid4().hex}{extension}"
    target_path = UPLOAD_DIR / filename
    target_path.write_bytes(uploaded_file.getvalue())

    try:
        validate_image(str(target_path))
    except Exception:
        target_path.unlink(missing_ok=True)
        raise

    return target_path


def run_authenticity_check(image_path: str) -> dict:
    """Lazily import and run authenticity detection without crashing the app."""
    try:
        from authenticity_detection.predict import analyze_image

        return analyze_image(str(image_path))
    except Exception as exc:
        return {
            "image_path": str(image_path),
            "verdict": "Uncertain / Manual Review",
            "confidence": "low",
            "needs_manual_review": True,
            "reasons": [f"Authenticity module unavailable: {exc}"],
            "ai_generated": None,
            "manipulation": None,
            "exif": None,
            "error": str(exc),
        }


def render_authenticity_result(result: dict, expanded: bool = True) -> None:
    """Display an authenticity check dictionary cleanly on phone and desktop."""
    verdict = result.get("verdict", "Uncertain / Manual Review")
    confidence = (result.get("confidence") or "low").title()

    verdict_class = {
        "Likely Genuine": "verdict-genuine",
        "Likely AI-Generated": "verdict-ai",
        "Possible Manipulation": "verdict-manip",
    }.get(verdict, "verdict-uncertain")

    st.markdown(
        f'<div class="verdict-box {verdict_class}">'
        f"<strong>Authenticity Verdict:</strong> {verdict} "
        f"&nbsp;•&nbsp; <strong>Confidence:</strong> {confidence}"
        f"</div>",
        unsafe_allow_html=True,
    )

    ai_info = result.get("ai_generated") or {}
    manip_info = result.get("manipulation") or {}
    exif_info = result.get("exif") or {}

    c1, c2, c3 = st.columns(3)
    ai_score = ai_info.get("score")
    manip_score = manip_info.get("score")
    c1.metric("AI Score", f"{ai_score:.2f}" if ai_score is not None else "N/A")
    c2.metric("Manipulation Score", f"{manip_score:.2f}" if manip_score is not None else "N/A")
    c3.metric("Camera EXIF", "Present" if exif_info.get("camera_info_present") else "None")

    reasons = result.get("reasons") or []
    if reasons:
        with st.expander("Why this result? (Decision support details)", expanded=expanded):
            for reason in reasons:
                st.write(f"- {reason}")
            if ai_info.get("note"):
                st.caption(f"AI detector note: {ai_info['note']}")
            if manip_info.get("note"):
                st.caption(f"Manipulation note: {manip_info['note']}")
            if exif_info:
                meta_parts = []
                if exif_info.get("camera_make") or exif_info.get("camera_model"):
                    meta_parts.append(
                        f"Camera: {exif_info.get('camera_make') or ''} "
                        f"{exif_info.get('camera_model') or ''}".strip()
                    )
                if exif_info.get("image_size"):
                    w, h = exif_info["image_size"]
                    meta_parts.append(f"Size: {w}×{h}")
                if exif_info.get("software"):
                    meta_parts.append(f"Software: {exif_info['software']}")
                if meta_parts:
                    st.caption("Metadata: " + " | ".join(meta_parts))


def render_comparison_result(result: dict) -> None:
    """Display pHash + SSIM comparison results responsively."""
    c1, c2 = st.columns(2)
    c1.metric("pHash Distance", result["phash_distance"], help="0 = identical, up to 64 = very different")
    c2.metric("SSIM Similarity", f"{result['ssim']:.3f}", help="1.0 = identical, near 0 = very different")

    verdict = result["verdict"]
    if "identical" in verdict.lower():
        st.warning(f"**Verdict:** {verdict}")
    elif "somewhat" in verdict.lower():
        st.info(f"**Verdict:** {verdict}")
    else:
        st.success(f"**Verdict:** {verdict}")

    st.caption(result["note"])


# --------------------------------------------------
# HEADER
# --------------------------------------------------

st.markdown(
    """
    <div class="hero-card">
        <h1>🏙️ CivicTrust AI</h1>
        <p>
            Intelligent civic issue reporting, resolution tracking, evidence comparison,
            and AI-assisted photo authenticity review — works seamlessly on phone and desktop.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# --------------------------------------------------
# MAIN NAVIGATION TABS
# --------------------------------------------------

tab_report, tab_complaints, tab_compare, tab_auth, tab_manage = st.tabs(
    [
        "📝 Report",
        "📋 Track",
        "🔍 Compare",
        "🛡️ Verify",
        "📊 Manage",
    ]
)

# ==================================================
# TAB 1: REPORT A COMPLAINT
# ==================================================

with tab_report:
    st.subheader("Submit a Civic Complaint")
    st.caption("Upload a clear photo of the issue. On phones you can pick from your gallery or take a photo directly.")

    with st.form("complaint_form", clear_on_submit=True):
        col_left, col_right = st.columns(2)
        with col_left:
            citizen_name = st.text_input("Your Name", placeholder="e.g., Priya Sharma")
            category = st.selectbox("Issue Category", FORM_CATEGORIES)
        with col_right:
            location = st.text_input("Location", placeholder="Street, landmark, or area")
            run_auth = st.checkbox(
                "Run AI authenticity check on uploaded image",
                value=True,
                help="Checks metadata, compression consistency (ELA), and an experimental AI detector.",
            )

        description = st.text_area(
            "Describe the Issue",
            placeholder="Briefly describe the civic problem and how severe it is...",
            height=110,
        )

        image = st.file_uploader(
            "Upload Complaint Image (JPG or PNG)",
            type=["jpg", "jpeg", "png"],
        )

        submitted = st.form_submit_button("Submit Complaint", type="primary")

    if submitted:
        if not citizen_name.strip():
            st.error("Please enter your name.")
        elif not description.strip():
            st.error("Please describe the issue.")
        elif not location.strip():
            st.error("Please enter the location.")
        elif image is None:
            st.error("Please upload an image of the issue.")
        else:
            try:
                image_path = save_uploaded_file(image)
                complaint_id = database.save_complaint(
                    citizen_name=citizen_name.strip(),
                    category=category,
                    description=description.strip(),
                    location=location.strip(),
                    image_path=str(image_path),
                )

                auth_result = None
                if run_auth:
                    with st.spinner("Running authenticity check..."):
                        auth_result = run_authenticity_check(str(image_path))
                        database.save_authenticity_results(complaint_id, auth_result)

                st.success(f"Complaint submitted successfully! Your Complaint ID is **#{complaint_id}**.")
                st.image(str(image_path), caption=f"Complaint #{complaint_id} Evidence", width="stretch")
                if auth_result is not None:
                    render_authenticity_result(auth_result, expanded=False)
            except Exception as error:
                st.error(f"Could not submit complaint: {error}")

    st.caption(
        "Demo note: Submitted complaints and images are stored locally on the server. "
        "On free cloud hosting, stored demo data may reset when the app restarts."
    )


# ==================================================
# TAB 2: VIEW SUBMITTED COMPLAINTS
# ==================================================

with tab_complaints:
    st.subheader("Submitted Complaints & Tracking")

    all_complaints = database.get_all_complaints()

    if not all_complaints:
        st.info("No complaints have been submitted yet. Use the **Report** tab to create one.")
    else:
        filter_col1, filter_col2 = st.columns(2)
        with filter_col1:
            status_filter = st.selectbox("Filter by Status", ["All"] + STATUSES)
        with filter_col2:
            category_filter = st.selectbox("Filter by Category", ["All"] + FORM_CATEGORIES)

        filtered = [
            c
            for c in all_complaints
            if (status_filter == "All" or c["status"] == status_filter)
            and (category_filter == "All" or c["category"] == category_filter)
        ]

        st.caption(f"Showing {len(filtered)} of {len(all_complaints)} complaint(s).")

        for complaint in filtered:
            cid = complaint["id"]
            status = complaint["status"]

            with st.expander(f"Complaint #{cid} — {complaint['category']} — {status}"):
                st.markdown(status_badge_html(status), unsafe_allow_html=True)
                info_col, img_col = st.columns([3, 2])

                with info_col:
                    st.write(f"**Citizen:** {complaint['citizen_name']}")
                    st.write(f"**Category:** {complaint['category']}")
                    st.write(f"**Location:** {complaint['location']}")
                    st.write(f"**Description:** {complaint['description']}")
                    st.write(f"**Submitted At:** {complaint['created_at']}")

                    if complaint.get("resolution_details"):
                        st.write(f"**Resolution Details:** {complaint['resolution_details']}")
                    if complaint.get("resolved_at"):
                        st.write(f"**Resolved At:** {complaint['resolved_at']}")

                with img_col:
                    image_path_value = complaint.get("image_path")
                    if image_path_value and Path(image_path_value).is_file():
                        st.image(
                            str(image_path_value),
                            caption=f"Complaint #{cid}",
                            width="stretch",
                        )
                    else:
                        st.caption("No image file available.")

                # Authenticity report if saved
                auth_raw = complaint.get("authenticity_results")
                if auth_raw:
                    try:
                        auth_data = json.loads(auth_raw) if isinstance(auth_raw, str) else auth_raw
                        render_authenticity_result(auth_data, expanded=False)
                    except Exception:
                        pass

                # Resolution & follow-up evidence
                evidence = database.get_evidence_for_complaint(cid)
                res_ev = evidence.get("resolution_evidence", [])
                fol_ev = evidence.get("followup_evidence", [])

                if res_ev:
                    st.write("**Resolution Evidence:**")
                    for ev in res_ev:
                        ev_path = Path(ev["image_path"])
                        if ev_path.is_file():
                            st.image(str(ev_path), caption=f"Resolution uploaded {ev['created_at']}", width="stretch")

                if fol_ev:
                    st.write("**Follow-up Evidence:**")
                    for ev in fol_ev:
                        ev_path = Path(ev["image_path"])
                        if ev_path.is_file():
                            st.image(str(ev_path), caption=f"Follow-up uploaded {ev['created_at']}", width="stretch")
                        if ev.get("comparison_results"):
                            try:
                                comp = json.loads(ev["comparison_results"])
                                st.caption(
                                    f"pHash: {comp.get('phash_distance')} | "
                                    f"SSIM: {comp.get('ssim')} — {comp.get('verdict')}"
                                )
                            except Exception:
                                pass

                # Follow-up comments
                followups = database.get_followups(cid)
                if followups:
                    st.write("**Follow-up Updates:**")
                    for fu in followups:
                        st.write(f"- *{fu['created_at']}*: {fu['message']}")

                with st.form(f"followup_form_{cid}", clear_on_submit=True):
                    fu_msg = st.text_input("Add a follow-up note", placeholder="e.g., Team inspected the site")
                    fu_submit = st.form_submit_button("Post Update")
                    if fu_submit:
                        if fu_msg.strip():
                            database.add_followup(cid, fu_msg.strip())
                            st.success("Follow-up note added.")
                            st.rerun()
                        else:
                            st.error("Please enter a follow-up message.")


# ==================================================
# TAB 3: COMPARE EVIDENCE (pHash & SSIM)
# ==================================================

with tab_compare:
    st.subheader("Compare Original vs. Resolution / Follow-up Evidence")
    st.write(
        "Uses perceptual hashing (**pHash**) and structural similarity (**SSIM**) "
        "to help a human reviewer check whether a reported scene has changed."
    )

    compare_mode = st.radio(
        "Choose comparison mode",
        ["Upload two images", "Compare against a saved complaint"],
        horizontal=True,
    )

    if compare_mode == "Upload two images":
        col_a, col_b = st.columns(2)
        with col_a:
            img_file_1 = st.file_uploader("Original / Before Image", type=["jpg", "jpeg", "png"], key="cmp_1")
            if img_file_1 is not None:
                st.image(img_file_1, caption="Before", width="stretch")
        with col_b:
            img_file_2 = st.file_uploader("Resolution / After Image", type=["jpg", "jpeg", "png"], key="cmp_2")
            if img_file_2 is not None:
                st.image(img_file_2, caption="After", width="stretch")

        if st.button("Compare Images", type="primary", key="btn_cmp_upload"):
            if img_file_1 is None or img_file_2 is None:
                st.error("Please upload both images before comparing.")
            else:
                try:
                    with tempfile.TemporaryDirectory() as tmp_dir:
                        p1 = Path(tmp_dir) / f"a{Path(img_file_1.name).suffix.lower()}"
                        p2 = Path(tmp_dir) / f"b{Path(img_file_2.name).suffix.lower()}"
                        p1.write_bytes(img_file_1.getvalue())
                        p2.write_bytes(img_file_2.getvalue())
                        result = compare_images(str(p1), str(p2))
                    render_comparison_result(result)
                except Exception as error:
                    st.error(f"Could not compare images: {error}")

    else:
        complaints_with_images = [
            c
            for c in database.get_all_complaints()
            if c.get("image_path") and Path(c["image_path"]).is_file()
        ]
        if not complaints_with_images:
            st.info("No saved complaints with images yet. Submit one in **Report** or use **Upload two images**.")
        else:
            id_map = {
                f"#{c['id']} — {c['category']} ({c['location']})": c
                for c in complaints_with_images
            }
            selected_label = st.selectbox("Select Complaint", list(id_map.keys()))
            target = id_map[selected_label]

            col_a, col_b = st.columns(2)
            with col_a:
                st.image(target["image_path"], caption=f"Original Complaint #{target['id']}", width="stretch")
            with col_b:
                followup_file = st.file_uploader(
                    "Upload Follow-up / Resolution Photo",
                    type=["jpg", "jpeg", "png"],
                    key="cmp_followup",
                )
                if followup_file is not None:
                    st.image(followup_file, caption="Follow-up Photo", width="stretch")

            if st.button("Compare & Save Evidence", type="primary", key="btn_cmp_saved"):
                if followup_file is None:
                    st.error("Please upload a follow-up photo.")
                else:
                    try:
                        saved_path = save_uploaded_file(followup_file)
                        result = compare_images(target["image_path"], str(saved_path))
                        database.save_followup_evidence(
                            complaint_id=target["id"],
                            image_path=str(saved_path),
                            comparison_results=result,
                        )
                        render_comparison_result(result)
                        st.success(f"Follow-up evidence saved to Complaint #{target['id']}.")
                    except Exception as error:
                        st.error(f"Could not compare and save evidence: {error}")


# ==================================================
# TAB 4: STANDALONE AUTHENTICITY CHECK
# ==================================================

with tab_auth:
    st.subheader("AI Evidence Authenticity Check")
    st.write(
        "Check whether an image appears genuine, AI-generated, or possibly manipulated. "
        "Combines three signals: a fine-tuned ResNet18 AI detector, Error Level Analysis (ELA), and EXIF metadata."
    )
    st.caption(
        "Decision support only: missing EXIF is never treated as fake, and ambiguous images "
        "are sent to **Uncertain / Manual Review**."
    )

    auth_file = st.file_uploader(
        "Upload an Image to Analyze (JPG or PNG)",
        type=["jpg", "jpeg", "png"],
        key="auth_standalone",
    )

    if auth_file is not None:
        col_img, col_res = st.columns([1, 2])
        with col_img:
            st.image(auth_file, caption="Uploaded Image", width="stretch")
        with col_res:
            if st.button("Analyze Image", type="primary", key="btn_run_auth"):
                try:
                    with tempfile.TemporaryDirectory() as tmp_dir:
                        ext = Path(auth_file.name).suffix.lower()
                        temp_path = Path(tmp_dir) / f"check{ext}"
                        temp_path.write_bytes(auth_file.getvalue())
                        with st.spinner("Analyzing image (first run loads models, please wait)..."):
                            result = run_authenticity_check(str(temp_path))
                    render_authenticity_result(result, expanded=True)
                except Exception as error:
                    st.error(f"Could not analyze image: {error}")


# ==================================================
# TAB 5: MANAGE & DASHBOARD
# ==================================================

with tab_manage:
    st.subheader("📊 Complaint Dashboard")

    stats = database.get_dashboard_stats()
    m1, m2, m3 = st.columns(3)
    m1.metric("Total Complaints", stats.get("total", 0))
    m2.metric("Pending", stats.get("Pending", 0))
    m3.metric("In Progress", stats.get("In Progress", 0))

    m4, m5 = st.columns(2)
    m4.metric("Resolved", stats.get("Resolved", 0))
    m5.metric("Rejected", stats.get("Rejected", 0))

    st.divider()
    st.subheader("🔧 Complaint Management")
    st.caption("Demo management panel: update complaint status, resolution notes, and resolution proof.")

    if "management_message" in st.session_state:
        msg_type, msg_text = st.session_state.pop("management_message")
        if msg_type == "success":
            st.success(msg_text)
        else:
            st.error(msg_text)

    complaints_list = database.get_all_complaints()
    if not complaints_list:
        st.info("Submit a complaint before managing it.")
    else:
        complaint_ids = [c["id"] for c in complaints_list]
        selected_id = st.selectbox(
            "Select Complaint ID",
            complaint_ids,
            format_func=lambda cid: f"Complaint #{cid}",
            key="management_complaint_id",
        )

        selected_complaint = database.get_complaint_by_id(selected_id)
        if selected_complaint is not None:
            st.markdown(
                f"**Category:** {selected_complaint['category']} &nbsp;•&nbsp; "
                f"**Location:** {selected_complaint['location']} &nbsp;•&nbsp; "
                f"{status_badge_html(selected_complaint['status'])}",
                unsafe_allow_html=True,
            )
            st.write(f"**Description:** {selected_complaint['description']}")

            current_status = selected_complaint["status"]
            if current_status not in STATUSES:
                current_status = "Pending"

            with st.form("manage_complaint_form"):
                new_status = st.selectbox(
                    "Update Status",
                    STATUSES,
                    index=STATUSES.index(current_status),
                )
                resolution_details = st.text_area(
                    "Resolution Details",
                    value=selected_complaint["resolution_details"] or "",
                    placeholder="Describe the action taken or reason for the status change.",
                )
                resolution_photo = st.file_uploader(
                    "Optional: Upload Resolution Evidence Photo",
                    type=["jpg", "jpeg", "png"],
                    key="manage_res_photo",
                )
                update_button = st.form_submit_button("Save Changes", type="primary")

            if update_button:
                try:
                    database.update_complaint_status(selected_id, new_status)
                    database.update_resolution_details(
                        selected_id,
                        resolution_details.strip() or None,
                    )
                    if resolution_photo is not None:
                        res_path = save_uploaded_file(resolution_photo)
                        database.save_resolution_evidence(selected_id, str(res_path))

                    st.session_state["management_message"] = (
                        "success",
                        f"Complaint #{selected_id} updated successfully!",
                    )
                except Exception as error:
                    st.session_state["management_message"] = (
                        "error",
                        f"Error updating complaint: {error}",
                    )
                st.rerun()