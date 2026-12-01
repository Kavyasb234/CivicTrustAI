
import streamlit as st
from pathlib import Path
import uuid
import database
from drainage_classifier import predict_drainage_image
from water_leakage_classifier import predict_water_leakage_image


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="CivicTrust AI",
    page_icon="🏙️",
    layout="wide",
)

# Initialize database
database.initialize_database()

# Project directories
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# PAGE TITLE
# --------------------------------------------------

st.title("🏙️ CivicTrust AI")
st.subheader("Smart Civic Complaint Management System")

st.write(
    "Report civic issues, track complaint status, "
    "and view resolution details."
)

st.divider()


# --------------------------------------------------
# SUBMIT A COMPLAINT
# --------------------------------------------------

st.header("📝 Submit a Complaint")

with st.form("complaint_form", clear_on_submit=True):

    citizen_name = st.text_input("Your Name")

    category = st.selectbox(
        "Issue Category",
        [
            "Pothole",
            "Garbage",
            "Drainage",
            "Water Leakage",
        ],
    )

    description = st.text_area(
        "Describe the Issue",
        placeholder="Explain the civic problem...",
    )

    location = st.text_input(
        "Location",
        placeholder="Enter the location of the issue",
    )

    image = st.file_uploader(
        "Upload an Image of the Issue",
        type=["jpg", "jpeg", "png"],
    )

    submitted = st.form_submit_button("Submit Complaint")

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
                # Generate a unique filename
                extension = Path(image.name).suffix.lower()

                if extension not in [".jpg", ".jpeg", ".png"]:
                    st.error("Please upload a JPG or PNG image.")
                else:
                    filename = f"{uuid.uuid4().hex}{extension}"
                    image_path = UPLOAD_DIR / filename

                    # Save uploaded image
                    image_path.write_bytes(image.getvalue())

                    # Run AI assessment for supported categories
                    ai_prediction = None
                    ai_confidence = None

                    if category == "Drainage":
                        try:
                            ai_prediction, ai_confidence = predict_drainage_image(image)
                        except Exception as ai_error:
                            st.warning(
                                f"AI assessment could not be completed: {ai_error}"
                            )

                    elif category == "Water Leakage":
                        try:
                            ai_prediction, ai_confidence = (
                                predict_water_leakage_image(image)
                            )
                        except Exception as ai_error:
                            st.warning(
                                f"AI assessment could not be completed: {ai_error}"
                            )

                    # Save complaint in the database
                    complaint_id = database.save_complaint(
                        citizen_name=citizen_name.strip(),
                        category=category,
                        description=description.strip(),
                        location=location.strip(),
                        image_path=str(image_path),
                    )

                    st.success(
                        f"Complaint submitted successfully! "
                        f"Your complaint ID is {complaint_id}."
                    )

                    # Display AI assessment
                    if ai_prediction == "drainage_issue":
                        st.info("AI Assessment: Possible culvert blockage detected.")

                    elif ai_prediction == "no_drainage_issue":
                        st.info("AI Assessment: No visible culvert blockage detected.")

                    elif ai_prediction == "water_leakage":
                        st.warning(
                            "AI Assessment: Possible water leakage detected "
                            "(leaking/broken pipe, tap, or water connection)."
                        )

                    elif ai_prediction == "no_water_leakage":
                        st.info("AI Assessment: No water leakage detected.")

                    if ai_prediction is not None:
                        st.caption(
                            f"Model score: {ai_confidence:.2f}%. "
                            "This is a preliminary assessment and should be "
                            "verified by a human reviewer."
                        )

            except Exception as error:
                st.error(f"Could not submit complaint: {error}")


st.divider()


# --------------------------------------------------
# VIEW SUBMITTED COMPLAINTS
# --------------------------------------------------

st.header("📋 Submitted Complaints")

complaints = database.get_all_complaints()

if not complaints:
    st.info("No complaints have been submitted yet.")

else:
    for complaint in complaints:

        complaint_id = complaint["id"]
        status = complaint["status"]

        with st.expander(
            f"Complaint #{complaint_id} — "
            f"{complaint['category']} — {status}"
        ):

            st.write(f"**Citizen:** {complaint['citizen_name']}")
            st.write(f"**Category:** {complaint['category']}")
            st.write(f"**Location:** {complaint['location']}")
            st.write(f"**Description:** {complaint['description']}")
            st.write(f"**Status:** {status}")
            st.write(f"**Submitted At:** {complaint['created_at']}")

            image_path_value = complaint["image_path"]

            if image_path_value:
                complaint_image = Path(image_path_value)

                if complaint_image.is_file():
                    st.image(
                        str(complaint_image),
                        caption=f"Image for Complaint #{complaint_id}",
                        width=400,
                    )

            resolution = complaint["resolution_details"]

            if resolution:
                st.write("**Resolution Details:**")
                st.write(resolution)

            if status == "Resolved":
                st.success("This complaint has been resolved.")

            elif status == "Rejected":
                st.warning("This complaint has been rejected.")

            elif status == "In Progress":
                st.info("Action is being taken on this complaint.")

            else:
                st.info("This complaint is awaiting action.")


st.divider()


# --------------------------------------------------
# COMPLAINT MANAGEMENT
# --------------------------------------------------

st.header("🔧 Complaint Management")

st.caption(
    "Demo management panel: select a complaint to update "
    "its status and resolution details."
)

# Display messages saved before the last page refresh
if "management_message" in st.session_state:
    st.success(st.session_state.pop("management_message"))

if not complaints:
    st.info("Submit a complaint before managing it.")

else:
    complaint_ids = [complaint["id"] for complaint in complaints]

    selected_id = st.selectbox(
        "Select Complaint ID",
        complaint_ids,
        key="management_complaint_id",
    )

    # Retrieve the latest complaint information
    selected_complaint = database.get_complaint_by_id(selected_id)

    if selected_complaint is not None:

        st.write(f"**Category:** {selected_complaint['category']}")
        st.write(f"**Location:** {selected_complaint['location']}")
        st.write(f"**Description:** {selected_complaint['description']}")
        st.write(
            f"**Current Status:** {selected_complaint['status']}"
        )

        statuses = [
            "Pending",
            "In Progress",
            "Resolved",
            "Rejected",
        ]

        current_status = selected_complaint["status"]

        if current_status not in statuses:
            current_status = "Pending"

        with st.form("manage_complaint_form"):

            new_status = st.selectbox(
                "Update Status",
                statuses,
                index=statuses.index(current_status),
            )

            resolution_details = st.text_area(
                "Resolution Details",
                value=selected_complaint["resolution_details"] or "",
                placeholder=(
                    "Describe the action taken or the reason "
                    "for the status change."
                ),
            )

            update_button = st.form_submit_button("Save Changes")

            if update_button:
                try:
                    # Update complaint status
                    status_updated = database.update_complaint_status(
                        selected_id,
                        new_status,
                    )

                    # Update resolution information
                    details_updated = database.update_resolution_details(
                        selected_id,
                        resolution_details.strip() or None,
                    )

                    if status_updated or details_updated:
                        st.session_state["management_message"] = (
                            f"Complaint #{selected_id} updated successfully!"
                        )
                    else:
                        st.session_state["management_message"] = (
                            "No complaint was updated. "
                            "Please check the selected complaint."
                        )

                except Exception as error:
                    st.session_state["management_message"] = (
                        f"Error updating complaint: {error}"
                    )

                # Refresh the page to show the latest saved information
                st.rerun()


st.divider()


# --------------------------------------------------
# DASHBOARD STATISTICS
# --------------------------------------------------

st.header("📊 Complaint Dashboard")

stats = database.get_dashboard_stats()

col1, col2, col3 = st.columns(3)

col1.metric("Total Complaints", stats.get("total", 0))
col2.metric("Pending Complaints", stats.get("Pending", 0))
col3.metric("In Progress", stats.get("In Progress", 0))

col4, col5 = st.columns(2)

col4.metric("Resolved", stats.get("Resolved", 0))
col5.metric("Rejected", stats.get("Rejected", 0))
