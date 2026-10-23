import streamlit as st

st.set_page_config(
    page_title="CivicTrust AI",
    page_icon="🏙️",
    layout="wide"
)

st.title("🏙️ CivicTrust AI")
st.subheader("Intelligent Civic Issue Reporting & Evidence Monitoring")

st.write(
    "A platform to report civic issues, track their resolution, "
    "and monitor evidence after an issue is marked as resolved."
)

st.divider()

st.header("Report a Civic Issue")

with st.form("complaint_form"):
    category = st.selectbox(
        "Issue Category",
        ["Pothole", "Garbage", "Drainage", "Water Leakage"]
    )

    description = st.text_area("Describe the issue")

    location = st.text_input("Location")

    image = st.file_uploader(
        "Upload Complaint Image",
        type=["jpg", "jpeg", "png"]
    )

    submitted = st.form_submit_button("Submit Complaint")

    if submitted:
        if not description.strip() or not location.strip() or image is None:
            st.error("Please complete all fields and upload an image.")
        else:
            st.success("Complaint details validated successfully!")
            st.write("Category:", category)
            st.write("Description:", description)
            st.write("Location:", location)
            st.image(image, caption="Complaint Evidence", width=400)