import streamlit as st
import streamlit.components.v1 as components
import database
import classifier
from pathlib import Path
from PIL import Image
import io, uuid, math, html, os
registration_code = os.getenv(
    "CIVICTRUST_OFFICER_REGISTRATION_CODE", ""
).strip()

# CivicTrust AI - complete Streamlit application
st.set_page_config(page_title="CivicTrust AI", page_icon="🏙️", layout="wide")
BASE = Path(__file__).resolve().parent
UPLOADS = BASE / "uploads"
COMPLAINTS = UPLOADS / "complaints"
RESOLUTIONS = UPLOADS / "resolutions"
FOLLOWUPS = UPLOADS / "followups"
for folder in (COMPLAINTS, RESOLUTIONS, FOLLOWUPS):
    folder.mkdir(parents=True, exist_ok=True)

database.initialize_database()
database.reassign_unassigned_complaints()

CATEGORIES = ["Pothole", "Garbage", "Drainage", "Water Leakage", "Other"]
DEPARTMENTS = {
    "Pothole": "Road Maintenance Department",
    "Garbage": "Sanitation Department",
    "Drainage": "Drainage Department",
    "Water Leakage": "Water Supply Department",
    "Other": "General Civic Department",
}
AUTHORITY_TYPES = ["BBMP", "Greater Bengaluru Authority", "Other / Not sure"]
DEPARTMENT_OPTIONS = [
    "Road Maintenance Department", "Sanitation Department",
    "Drainage Department", "Water Supply Department",
    "General Civic Department"
]
for k, v in {"user": None, "role": None, "page": "Community Feed",
             "ai_result": None, "pending": None}.items():
    if k not in st.session_state:
        st.session_state[k] = v

st.markdown("""
<style>
.stApp{background:#f7f5ff;color:#292344}
.block-container{max-width:1120px;padding-top:1.1rem;padding-bottom:2rem}
h1,h2,h3{color:#382078}
section[data-testid="stSidebar"]{background:#f0ebff}
div[data-testid="stMetric"]{background:#fff;border:1px solid #e7defb;border-radius:14px;padding:13px}
.hero{padding:18px 22px;border-radius:18px;color:#fff;background:linear-gradient(120deg,#45218a,#7652cf);margin:8px 0 18px;text-align:center}
.hero h1{color:#fff;margin:0}.hero p{color:#f1eaff;margin:5px 0 0}
div.stButton>button,div.stFormSubmitButton>button{border-radius:10px;font-weight:650;border:1px solid #d9cef7}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"]{background:#5b35a5;color:#fff}
[data-testid="stForm"]{background:#fff;border:1px solid #e8e0f8;border-radius:14px;padding:18px}
</style>
""", unsafe_allow_html=True)

def val(row, key, default=""):
    try:
        x = row[key]
        return default if x is None else x
    except (KeyError, TypeError, IndexError):
        return default

def save_image(upload, folder):
    if upload is None:
        return None
    if Path(upload.name).suffix.lower() not in (".jpg", ".jpeg", ".png", ".jfif"):
        raise ValueError("Only JPG and PNG images are accepted.")
    dest = folder / f"{uuid.uuid4().hex}.jpg"
    with Image.open(io.BytesIO(upload.getvalue())) as im:
        im.convert("RGB").save(dest, "JPEG", quality=94)
    return str(dest)

def image(path, width=440):
    if path and Path(path).is_file():
        st.image(path, width=width)

def logout():
    st.session_state.user = None
    st.session_state.role = None
    st.session_state.ai_result = None
    st.session_state.pending = None
    st.session_state.page = "Community Feed"
    st.rerun()

def evidence_for(cid):
    if hasattr(database, "get_evidence_for_complaint"):
        return database.get_evidence_for_complaint(cid)
    return {
        "resolution_evidence": database.get_resolution_evidence(cid),
        "followup_evidence": database.get_followup_evidence(cid),
    }

def complaint_card(c, officer_view=False):
    st.markdown(f"### {val(c,'category','Civic issue')}")
    a,b,d = st.columns(3)
    a.write(f"**ID:** {val(c,'public_id','—')}")
    b.write(f"**Status:** {val(c,'status','Pending')}")
    d.write(f"**Priority:** {val(c,'priority_score',0)}")
    st.write("**Location:**", val(c,"location","Not available"))
    st.write(val(c,"description",""))
    if officer_view:
        st.write("**Citizen:**", val(c,"citizen_name","Not available"))
    image(val(c,"image_path"))

def gps_widget():
    components.html("""
    <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">
      <button id="gps" style="padding:11px 16px;background:#5145cd;color:white;border:0;border-radius:9px;font-weight:650;cursor:pointer">
        📍 Detect my location
      </button>
      <span id="msg" style="font:13px Arial;color:#444">Your device location will fill the address automatically.</span>
    </div>
    <script>
    const btn=document.getElementById('gps');
    const msg=document.getElementById('msg');
    btn.addEventListener('click',()=>{
      if(!navigator.geolocation){msg.textContent='This browser does not support GPS.';return;}
      btn.disabled=true; msg.textContent='Requesting GPS permission…';
      navigator.geolocation.getCurrentPosition(async pos=>{
        const lat=pos.coords.latitude, lon=pos.coords.longitude;
        msg.textContent='GPS received. Sending coordinates to CivicTrust AI…';
        // Do not call the address service from the browser. Send coordinates
        // to Streamlit; Python performs reverse geocoding with a timeout.
        const target=new URL(window.parent.location.href);
        target.searchParams.set('gps_lat',String(lat));
        target.searchParams.set('gps_lon',String(lon));
        target.searchParams.set('gps_acc',String(Math.round(pos.coords.accuracy)));
        target.searchParams.delete('gps_address');
        window.parent.location.assign(target.toString());
      },err=>{
        btn.disabled=false;
        const reasons={1:'Location permission denied. Allow location access in browser settings.',2:'GPS position unavailable. Turn on device location and try again.',3:'GPS request timed out. Please try again.'};
        msg.textContent=reasons[err.code]||'Could not detect your location.';
      },{enableHighAccuracy:true,timeout:30000,maximumAge:0});
    });
    </script>""", height=66)

def get_gps():
    try:
        lat, lon = st.query_params.get("gps_lat"), st.query_params.get("gps_lon")
        if lat and lon:
            lat, lon = float(lat), float(lon)
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return lat, lon
    except (ValueError, TypeError):
        pass
    return None, None


def get_gps_address():
    """Resolve the saved GPS coordinates to an address on the server."""
    existing = str(st.query_params.get("gps_address", "")).strip()
    if existing:
        return existing

    lat, lon = get_gps()
    if lat is None or lon is None:
        return ""

    try:
        from urllib.parse import urlencode
        from urllib.request import Request, urlopen
        query = urlencode({
            "format": "jsonv2", "lat": lat, "lon": lon,
            "zoom": 18, "addressdetails": 1
        })
        request = Request(
            "https://nominatim.openstreetmap.org/reverse?" + query,
            headers={
                "User-Agent": "CivicTrustAI/1.0 (civic issue reporting app)",
                "Accept": "application/json"
            }
        )
        with urlopen(request, timeout=8) as response:
            import json
            data = json.loads(response.read().decode("utf-8"))
        address_data = data.get("address", {})
        parts = [
            address_data.get("road"),
            address_data.get("neighbourhood") or address_data.get("suburb")
                or address_data.get("village") or address_data.get("town")
                or address_data.get("city"),
            address_data.get("city_district") or address_data.get("county"),
            address_data.get("state")
        ]
        address = ", ".join(dict.fromkeys(x for x in parts if x))
        address = address or data.get("display_name", "")
        if address:
            st.query_params["gps_address"] = address
            return address
        st.session_state["gps_lookup_error"] = "The address service returned no address for these coordinates."
    except Exception as exc:
        st.session_state["gps_lookup_error"] = (
            f"Could not look up the GPS address ({type(exc).__name__}). "
            "Check your internet connection and try Detect location again."
        )
    return ""


def clear_gps():
    st.session_state.pop("gps_lookup_error", None)
    for k in ("gps_lat","gps_lon","gps_acc","gps_address"):
        if k in st.query_params:
            del st.query_params[k]

# Sidebar
st.sidebar.title("🏙️ CivicTrust AI")
st.sidebar.caption("Smart Civic Issue Management")
if st.session_state.user:
    st.sidebar.success(f"Welcome, {val(st.session_state.user,'name','User')}")
    st.sidebar.caption(f"Role: {st.session_state.role.title()}")
    if st.sidebar.button("Logout", use_container_width=True):
        logout()

# Authentication
if not st.session_state.user:
    _, center_brand, _ = st.columns([1, 1.15, 1])
    with center_brand:
        logo_path = BASE / "civictrust_logo.png"
        if logo_path.exists():
            st.image(str(logo_path), width=245)
        else:
            st.warning("Logo file not found. Place civictrust_logo.png beside app.py.")
        st.markdown('<div style="text-align:center;margin:0 0 12px"><h2 style="margin:0;color:#45218a">CivicTrust AI</h2><span style="color:#7967a8">Report • Track • Resolve</span></div>', unsafe_allow_html=True)
    _, center_login, _ = st.columns([1, 1.15, 1])
    with center_login:
        kind = st.radio("Account type",["Citizen","Authorized Officer"],horizontal=True)
        if kind == "Citizen":
            t1,t2 = st.tabs(["Sign in","Create account"])
            with t1:
                with st.form("citizen_login"):
                    email=st.text_input("Email")
                    password=st.text_input("Password",type="password")
                    go=st.form_submit_button("Sign in",use_container_width=True)
                if go:
                    u=database.authenticate_citizen(email.strip(),password)
                    if u:
                        st.session_state.user=u; st.session_state.role="citizen"; st.rerun()
                    else: st.error("Invalid email or password.")
            with t2:
                with st.form("citizen_register"):
                    name=st.text_input("Full name")
                    email=st.text_input("Email",key="reg_email")
                    password=st.text_input("Password",type="password",key="reg_password")
                    confirm=st.text_input("Confirm password",type="password")
                    go=st.form_submit_button("Create account",use_container_width=True)
                if go:
                    if not name.strip() or not email.strip(): st.error("Enter name and email.")
                    elif len(password)<8: st.error("Password must be at least 8 characters.")
                    elif password!=confirm: st.error("Passwords do not match.")
                    else:
                        try:
                            database.register_citizen(name.strip(),email.strip().lower(),password)
                            st.success("Account created. Please sign in.")
                        except Exception as e: st.error(str(e))
        else:
            ot1,ot2=st.tabs(["Officer sign in","Officer registration"])
            with ot1:
                with st.form("officer_login"):
                    email=st.text_input("Official email")
                    password=st.text_input("Password",type="password")
                    go=st.form_submit_button("Officer sign in",use_container_width=True)
                if go:
                    u=database.authenticate_officer(email.strip(),password)
                    if u:
                        st.session_state.user=u; st.session_state.role="officer"; st.rerun()
                    else: st.error("Invalid officer credentials.")
            with ot2:
                st.caption("Officer accounts require an administrator-issued registration code.")
                registration_code=os.getenv("CIVICTRUST_OFFICER_REGISTRATION_CODE","")
                with st.form("officer_register"):
                    officer_name=st.text_input("Full name")
                    officer_email=st.text_input("Official email")
                    officer_password=st.text_input("Create password",type="password")
                    officer_confirm=st.text_input("Confirm password",type="password")
                    authority_type=st.selectbox("Which civic authority do you work for?",AUTHORITY_TYPES)
                    department=st.selectbox("Your department",DEPARTMENT_OPTIONS)
                    designation=st.text_input("Officer designation",placeholder="Example: Health Inspector")
                    jurisdiction=st.text_input("Assigned zone / ward / jurisdiction",placeholder="Use the same jurisdiction configured for complaints")
                    reg_code=st.text_input("Administrator registration code",type="password")
                    register=st.form_submit_button("Submit officer registration",use_container_width=True)
                if register:
                    if not registration_code:
                        st.error("Officer registration is currently disabled. Ask the system administrator to configure the registration code.")
                    elif reg_code!=registration_code:
                        st.error("Invalid administrator registration code.")
                    elif not all([officer_name.strip(),officer_email.strip(),officer_password,department,jurisdiction.strip()]):
                        st.error("Complete all required officer details.")
                    elif len(officer_password)<8 or officer_password!=officer_confirm:
                        st.error("Use a password of at least 8 characters and make sure both passwords match.")
                    else:
                        try:
                            database.create_officer(name=officer_name.strip(), email=officer_email.strip(), password=officer_password, authority_type=authority_type, department=department, designation=designation.strip() or None, jurisdiction=jurisdiction.strip())
                            st.success("Officer account created. You can now sign in.")
                        except Exception as e: st.error(f"Registration failed: {e}")
    st.stop()
    
# Citizen app - feed is first/home
if st.session_state.role == "citizen":
    user=st.session_state.user
    try: my_total = len(database.get_user_complaints(user["id"]))
    except Exception: my_total = 0
    st.markdown(f'<div class="hero"><h1>Welcome, {html.escape(str(val(user,"name","Citizen")))} 👋</h1><p>{my_total} complaints submitted</p></div>',unsafe_allow_html=True)
    nav=st.columns(4)
    for col,label,page in zip(nav,["🌍 Community Feed","＋ Report Issue","📋 My Complaints","👤 Profile"],["Community Feed","Report Issue","My Complaints","Profile"]):
        if col.button(label,use_container_width=True,type="primary" if st.session_state.page==page else "secondary"):
            st.session_state.page=page; st.rerun()
    page=st.session_state.page

    if page=="Community Feed":
        st.subheader("🌍 Community Feed")
        st.caption("Only complaints marked Public appear here. Private complaints remain private.")
        try: feed=database.get_public_feed()
        except Exception as e: feed=[]; st.error(f"Feed error: {e}")
        if not feed: st.info("No public complaints yet. Report an issue to get started.")
        for c in feed:
            with st.container(border=True):
                st.markdown(f"### {val(c,'category','Civic issue')}")
                st.caption(f"{val(c,'public_id')} • {val(c,'status','Pending')}")
                st.write(val(c,"description",""))
                st.write("📍",val(c,"location","Area not provided"))
                image(val(c,"image_path"),500)
                count=val(c,"support_count",None)
                if count is None: count=database.get_support_count(c["id"])
                st.write(f"❤️ {count} supports")
                supported=database.user_has_supported(c["id"],user["id"])
                if st.button("Remove support" if supported else "❤️ Support",key=f"support_{c['id']}"):
                    database.toggle_support(c["id"],user["id"]); st.rerun()
                with st.expander("💬 Comments"):
                    for cm in database.get_comments(c["id"]):
                        st.write(f"**{val(cm,'citizen_name','Citizen')}:** {val(cm,'message','')}")
                    with st.form(f"comment_{c['id']}"):
                        msg=st.text_input("Write a comment")
                        send=st.form_submit_button("Post")
                    if send:
                        if msg.strip(): database.add_comment(c["id"],user["id"],msg.strip()); st.rerun()
                        else: st.warning("Enter a comment.")

    elif page=="Report Issue":
        st.subheader("＋ Report a Civic Issue")
        lat, lon = get_gps()
        gps_address = get_gps_address() if lat is not None else ""
        manual_mode = bool(st.session_state.get("gps_skipped", False))
        if lat is None:
            st.caption("Location is optional. You can use GPS or enter your area manually.")
            if not manual_mode:
                gps_widget()
                if st.button("Continue without GPS", key="skip_gps", use_container_width=True):
                    st.session_state["gps_skipped"] = True
                    st.rerun()
            else:
                st.success("GPS skipped. Enter the area or landmark below.")
        elif gps_address:
            st.success("Location detected")
            st.caption(gps_address)
            st.caption(f"GPS accuracy: about {st.query_params.get('gps_acc', 'unknown')} metres. Exact coordinates remain private.")
        else:
            st.warning("GPS coordinates received but the address could not be resolved.")
            if st.button("Continue without GPS", key="skip_gps_address", use_container_width=True):
                clear_gps(); st.session_state["gps_skipped"] = True; st.rerun()
            manual_mode = True

        with st.form("report_form"):
            manual_area = st.text_input("Enter your area / landmark", placeholder="Example: Kengeri", disabled=bool(lat is not None and gps_address)) if (lat is None or manual_mode) else ""
            desc = st.text_area("Describe the issue", placeholder="Briefly explain the civic issue...")
            upload = st.file_uploader("Issue photograph", type=["jpg", "jpeg", "png", "jfif"])
            visibility = st.radio("Visibility", ["Public", "Private"], horizontal=True)
            analyse = st.form_submit_button("Continue", use_container_width=True)

        if analyse:
            if not desc.strip():
                st.error("Please describe the issue.")
            elif upload is None:
                st.error("Please upload an issue photograph.")
            elif (lat is None or manual_mode) and not manual_area.strip():
                st.error("Enter your area or landmark, or use GPS.")
            else:
                saved = None
                try:
                    saved = save_image(upload, COMPLAINTS)
                    with st.spinner("Analysing image..."):
                        try:
                            result = classifier.classify_complaint(saved)
                        except Exception as model_error:
                            result = {"predicted_category": None, "confidence": None,
                                      "classification_status": "manual",
                                      "model_errors": [str(model_error)],
                                      "message": "AI model could not run; please select the category manually."}
                    st.session_state.ai_result = result
                    has_gps_location = bool(gps_address and lat is not None and not manual_mode)
                    final_location = gps_address if has_gps_location else manual_area.strip()
                    st.session_state.pending = {
                        "description": desc.strip(),
                        "location": final_location,
                        "authority": "BBMP",
                        "jurisdiction": final_location,
                        "image_path": saved,
                        "visibility": visibility,
                        "latitude": lat if has_gps_location else None,
                        "longitude": lon if has_gps_location else None,
                    }
                    st.rerun()
                except Exception as e:
                    if saved and Path(saved).exists(): Path(saved).unlink()
                    st.error(f"Could not prepare complaint: {e}")

        if st.session_state.ai_result and st.session_state.pending:
            result = st.session_state.ai_result
            pending = st.session_state.pending
            raw_confidence = result.get("confidence")
            confidence = float(raw_confidence) if raw_confidence is not None else None
            predicted = result.get("predicted_category")
            st.divider()
            st.markdown("### 🤖 AI Classification")
            st.write("**Prediction:**", predicted or "No reliable prediction")
            if confidence is not None:
                st.progress(max(0, min(confidence, 1)))
                st.write(f"Model confidence: {confidence*100:.1f}%")
            else:
                st.info("Confidence is unavailable because the model did not return a score.")
            for model_error in result.get("model_errors", []):
                st.warning(f"AI model detail: {model_error}")
            mode = "auto" if predicted and confidence is not None and confidence >= .8 else ("confirm" if predicted and confidence is not None and confidence >= .5 else "manual")
            if mode == "auto":
                st.success("High confidence: category selected automatically.")
                category = predicted if predicted in CATEGORIES else "Other"
                st.write("**Selected category:**", category)
            else:
                st.warning("Please confirm the suggested category." if mode == "confirm" else "Low confidence: select the category manually.")
                idx = CATEGORIES.index(predicted) if predicted in CATEGORIES else 0
                category = st.selectbox("Select category", CATEGORIES, index=idx, key="category_choice")

            if st.button("Submit complaint", type="primary", use_container_width=True):
                try:
                    public_id = database.save_complaint(
                        citizen_name=user["name"],
                        category=category,
                        description=pending["description"],
                        location=pending["location"],
                        image_path=pending["image_path"],
                        user_id=user["id"],
                        visibility=pending["visibility"],
                        latitude=pending["latitude"],
                        longitude=pending["longitude"],
                        authority_type=pending["authority"],
                        jurisdiction=pending["jurisdiction"],
                        ai_category=category,
                        ai_confidence=confidence,
                    )
                    st.session_state.ai_result = None
                    st.session_state.pending = None
                    st.success("Complaint submitted successfully.")
                    st.code(str(public_id))
                    st.info("The complaint was routed to its department. If no matching officer is available, it is sent to the General Civic Department queue.")
                    clear_gps()
                    st.session_state["gps_skipped"] = False
                    st.rerun()
                except Exception as e:
                    st.error(f"Complaint submission failed: {e}")

    elif page=="My Complaints":
        st.subheader("📋 My Complaints")
        try: complaints=database.get_user_complaints(user["id"])
        except Exception as e: complaints=[]; st.error(str(e))
        if not complaints: st.info("You have not submitted complaints yet.")
        for c in complaints:
            with st.expander(f"{val(c,'public_id')} • {val(c,'category')} • {val(c,'status')}"):
                complaint_card(c)
                st.write("**Visibility:**",val(c,"visibility","Private"))
                if val(c,"status")=="Awaiting Citizen Confirmation":
                    st.warning("The officer submitted resolution evidence. Please verify.")
                    try:
                        ev=evidence_for(c["id"])
                        for item in ev.get("resolution_evidence",[]): image(val(item,"image_path"),400)
                    except Exception as e: st.error(f"Evidence error: {e}")
                    x,y=st.columns(2)
                    if x.button("Yes, resolved",key=f"yes_{c['id']}"):
                        try: database.confirm_complaint_resolution(c["id"],user["id"],True,None); st.success("Resolution confirmed."); st.rerun()
                        except Exception as e: st.error(str(e))
                    if y.button("No, still unresolved",key=f"no_{c['id']}"): st.session_state[f"no_reason_{c['id']}"]=True
                    if st.session_state.get(f"no_reason_{c['id']}",False):
                        reason=st.text_area("Explain why it is not resolved",key=f"reason_{c['id']}")
                        if st.button("Submit follow-up",key=f"follow_{c['id']}"):
                            if not reason.strip(): st.warning("Enter a reason.")
                            else:
                                try: database.confirm_complaint_resolution(c["id"],user["id"],False,reason.strip()); st.success("Follow-up submitted."); st.rerun()
                                except Exception as e: st.error(str(e))
    elif page=="Profile":
        st.subheader("👤 Profile")
        st.write("**Name:**",val(user,"name"))
        st.write("**Email:**",val(user,"email"))
        st.caption("Your private complaint data and precise GPS coordinates are not shown in the community feed.")

# Officer portal
elif st.session_state.role=="officer":
    officer=st.session_state.user
    st.markdown('<div class="hero"><h1>🛡️ Officer Dashboard</h1><p>Manage assigned civic complaints and monitor resolution.</p></div>',unsafe_allow_html=True)
    st.write("**Authority:**", val(officer, "authority_type", "Not configured"))
    st.write("**Department:**",val(officer,"department","Not configured"))
    st.write("**Jurisdiction:**",val(officer,"jurisdiction","Not configured"))
    try:
        complaints=database.get_officer_complaints(officer["id"])
        # Derive dashboard metrics from the exact rows shown to this officer.
        stats={"total":len(complaints), "Pending":0, "In Progress":0,
               "Awaiting Citizen Confirmation":0, "Resolved":0, "Rejected":0}
        for item in complaints:
            status = val(item, "status", "Pending")
            if status in stats:
                stats[status] += 1
    except Exception as e:
        complaints=[]; stats={}; st.error(f"Dashboard error: {e}")
    try:
        all_count = len(database.get_all_complaints())
        st.caption(f"System complaint records: {all_count}")
    except Exception as db_error:
        st.error(f"Database check failed: {db_error}")
    is_general_civic = val(officer, "department") == "General Civic Department"
    unassigned_general = [
        c for c in complaints
        if val(c, "assigned_department") == "General Civic Department"
        and val(c, "assigned_officer_id", None) is None
    ]

    tab_labels = ["📊 Overview", "🧰 Manage complaints", "📸 Resolution evidence"]
    if is_general_civic:
        tab_labels.append("📥 General Civic Queue")
    dashboard_tabs = st.tabs(tab_labels)
    t1, t2, t3 = dashboard_tabs[:3]

    with t1:
        row=st.columns(3)
        for col,label,key in zip(row,["Total","Pending","In Progress"],["total","Pending","In Progress"]):
            col.metric(label,stats.get(key,0))
        row=st.columns(3)
        for col,label,key in zip(row,["Awaiting confirmation","Resolved","Rejected"],["Awaiting Citizen Confirmation","Resolved","Rejected"]):
            col.metric(label,stats.get(key,0))

        if is_general_civic:
            st.subheader("General Civic Department")
            st.metric("Unassigned complaints awaiting review", len(unassigned_general))
            st.caption("These complaints could not be matched to a specific department officer and are waiting in the General Civic queue.")

        st.subheader("Priority queue")
        if not complaints:
            st.info("No complaints are currently assigned or routed to your department.")
        for c in sorted(complaints,key=lambda x:float(val(x,"priority_score",0) or 0),reverse=True):
            with st.expander(f"{val(c,'public_id')} • {val(c,'category')} • Priority {val(c,'priority_score',0)}"):
                complaint_card(c,True)
                if val(c, "assigned_officer_id", None) is None:
                    st.warning("General Civic queue • Not yet assigned to an individual officer")

    with t2:
        active=[c for c in complaints if val(c,"status") not in ("Resolved","Rejected","Awaiting Citizen Confirmation")]
        if not active: st.info("No active assigned complaints.")
        else:
            choices={f"{val(c,'public_id')} - {val(c,'category')}":c["id"] for c in active}
            label=st.selectbox("Select complaint",list(choices),key="manage_select")
            cid=choices[label]; c=database.get_complaint_by_id(cid)
            complaint_card(c,True)
            statuses=["Pending","In Progress","Rejected"]
            current=val(c,"status","Pending")
            with st.form("status_form"):
                status=st.selectbox("Status",statuses,index=statuses.index(current) if current in statuses else 0)
                details=st.text_area("Work details",value=val(c,"resolution_details",""))
                save=st.form_submit_button("Save changes")
            if save:
                try:
                    database.update_complaint_status(cid,status)
                    database.update_resolution_details(cid,details.strip() or None)
                    st.success("Complaint updated."); st.rerun()
                except Exception as e: st.error(str(e))
    with t3:
        active=[c for c in complaints if val(c,"status") not in ("Resolved","Rejected","Awaiting Citizen Confirmation")]
        if not active: st.info("No complaints awaiting resolution evidence.")
        else:
            choices={f"{val(c,'public_id')} - {val(c,'category')}":c["id"] for c in active}
            label=st.selectbox("Choose complaint",list(choices),key="evidence_select")
            cid=choices[label]; c=database.get_complaint_by_id(cid)
            st.write("Original image"); image(val(c,"image_path"),420)
            upload=st.file_uploader("After-resolution photograph",type=["jpg","jpeg","png"],key="resolution_upload")
            if st.button("Compare and submit evidence",type="primary"):
                if upload is None: st.warning("Upload an after-resolution image.")
                else:
                    try:
                        path=save_image(upload,RESOLUTIONS)
                        comparison=database.compare_resolution_images(val(c,"image_path"),path)
                        database.submit_resolution_for_confirmation(cid,officer["id"],path,comparison)
                        st.success("Evidence submitted. Citizen confirmation is required."); st.rerun()
                    except Exception as e: st.error(f"Evidence submission failed: {e}")
            st.caption("Image similarity supports review but does not independently prove issue resolution.")
            try:
                ev=evidence_for(cid)
                for item in ev.get("resolution_evidence",[]): image(val(item,"image_path"),320)
            except Exception as e: st.error(str(e))

    if is_general_civic:
        with dashboard_tabs[3]:
            st.subheader("📥 Unassigned General Civic Complaints")
            st.caption("This queue contains active complaints that could not be matched to a specific officer. Review them and coordinate the correct department.")
            if not unassigned_general:
                st.success("The General Civic queue is clear.")
            else:
                for queued in sorted(
                    unassigned_general,
                    key=lambda x: float(val(x, "priority_score", 0) or 0),
                    reverse=True
                ):
                    with st.expander(
                        f"{val(queued,'public_id')} • {val(queued,'category')} • Priority {val(queued,'priority_score',0)}"
                    ):
                        complaint_card(queued, True)
                        st.info("This complaint is visible to General Civic officers because no matching department officer was found.")

st.divider()
st.caption("© 2026 CivicTrust AI • Smart civic issue reporting and evidence monitoring")