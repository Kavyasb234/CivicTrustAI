import { useCallback, useEffect, useRef, useState } from "react";
import { apiRequest, API_BASE_URL } from "./api";

function OfficerDashboard() {
  const [officer, setOfficer] = useState(null);
  const [stats, setStats] = useState({});
  const [complaints, setComplaints] = useState([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [selectedComplaint, setSelectedComplaint] = useState(null);
  const [selectedAuthority, setSelectedAuthority] = useState("BBMP");

  const [resolutionDetails, setResolutionDetails] = useState("");
  const [resolutionFile, setResolutionFile] = useState(null);
  const [resolutionAuthenticity, setResolutionAuthenticity] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [activeView, setActiveView] = useState("dashboard");
  const [assignmentFilter, setAssignmentFilter] = useState("all");
  const [departmentAuthority, setDepartmentAuthority] = useState("BBMP");
  const [resolutionComplaintId, setResolutionComplaintId] = useState("");
  const [resolutionLookupEnabled, setResolutionLookupEnabled] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [complaintComments, setComplaintComments] = useState([]);
  const [commentsLoaded, setCommentsLoaded] = useState(false);
  const selectedComplaintRef = useRef(null);

  const authorities = ["BBMP", "Municipality"];

  function normalizeAuthority(value) {
    const authority = String(value || "").trim().toLowerCase();
    if (authority.includes("bbmp") || authority.includes("bruhat bengaluru")) return "bbmp";
    if (authority.includes("municip") || authority === "ulb") return "municipality";
    return authority;
  }

  const loadDashboard = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const token = localStorage.getItem("civictrust_token");

      if (!token) {
        throw new Error("Please log in again.");
      }

      const data = await apiRequest("/api/officer/dashboard", {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      setOfficer(data.officer);
      setStats(data.stats || {});
      setComplaints(data.complaints || []);

      // Keep the open complaint details in sync after refreshing the dashboard.
      setSelectedComplaint((currentSelected) => {
        if (!currentSelected) return null;

        const updatedComplaint = (data.complaints || []).find(
          (item) => String(item.id) === String(currentSelected.id)
        );

        return updatedComplaint || null;
      });

    } catch (err) {
      setError(err.message || "Unable to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
  const timerId = window.setTimeout(() => {
    void loadDashboard();
  }, 0);

  return () => window.clearTimeout(timerId);
}, [loadDashboard]);

  const loadNotifications = useCallback(async () => {
    try {
      const token = localStorage.getItem("civictrust_token");
      const result = await apiRequest("/api/notifications", { headers: { Authorization: `Bearer ${token}` } });
      setNotifications(result.notifications || []);
    } catch { /* dashboard remains usable if notifications fail */ }
  }, []);

  useEffect(() => { void loadNotifications(); }, [loadNotifications]);

  useEffect(() => {
    if (selectedComplaint && (activeView === "complaints" || activeView === "resolutions")) {
      selectedComplaintRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [selectedComplaint, activeView]);

  async function loadComplaintComments(complaintId) {
    const token = localStorage.getItem("civictrust_token");
    const result = await apiRequest(`/api/complaints/${complaintId}/comments`, { headers: { Authorization: `Bearer ${token}` } });
    setComplaintComments(result.comments || []);
    setCommentsLoaded(true);
  }

  function getPriority(item) {
    if (item.priority) return item.priority;

    if (item.priority_score >= 70) return "High";
    if (item.priority_score >= 40) return "Medium";

    return "Low";
  }

  function getComplaintId(item) {
    if (item.public_id) return item.public_id;
    if (item.complaint_id) return item.complaint_id;

    return `CT-${String(item.id).padStart(4, "0")}`;
  }

  function getComplaintTitle(item) {
    return (
      item.title ||
      item.category ||
      item.description ||
      "Civic Complaint"
    );
  }

  function getComplaintLocation(item) {
    return (
      item.location ||
      item.address ||
      item.area ||
      "Location not available"
    );
  }

  function getComplaintImageUrl(imagePath) {
    const normalizedPath = String(imagePath || "").replaceAll("\\", "/");
    const uploadsIndex = normalizedPath.toLowerCase().lastIndexOf("uploads/");
    if (uploadsIndex < 0) return "";
    return `${API_BASE_URL}/${normalizedPath.slice(uploadsIndex)}`;
  }

  function formatDate(date) {
    if (!date) return "Date unavailable";

    const parsedDate = new Date(date);

    if (Number.isNaN(parsedDate.getTime())) return date;

    return parsedDate.toLocaleString("en-IN", {
      dateStyle: "medium",
      timeStyle: "short",
    });
  }

  function getAssignmentStatus(item) {
    if (String(item.assigned_officer_id) === String(officer?.id)) return "Assigned to You";
    if (item.assigned_officer_id) return `Assigned · ${item.assigned_authority || "Officer"}`;
    if (item.assigned_authority) return `Assigned · ${item.assigned_authority}`;
    return "Unassigned";
  }

  function isAssignedToCurrentOfficer(item) {
    return (
      String(item.assigned_officer_id) === String(officer?.id)
    );
  }

  function canSubmitResolution(item) {
    if (["Awaiting Citizen Confirmation", "Resolved", "Rejected"].includes(item.status)) return false;
    return activeView === "resolutions" && resolutionLookupEnabled &&
      String(selectedComplaint?.id) === String(item.id);
  }

  function handleResolutionLookup(event) {
    event.preventDefault();
    const query = resolutionComplaintId.trim().toLowerCase();
    const match = complaints.find((item) => [item.public_id, item.complaint_id, String(item.id), getComplaintId(item).toLowerCase()].some((value) => String(value || "").toLowerCase() === query));
    if (!match) {
      setSelectedComplaint(null);
      setResolutionLookupEnabled(false);
      setError("Complaint ID not found in your department category.");
      return;
    }
    setError("");
    setSuccess("");
    setSelectedComplaint(match);
    setResolutionDetails("");
    setResolutionFile(null);
    setResolutionAuthenticity(null);
    setResolutionLookupEnabled(true);
  }

  async function handleTakeResponsibility() {
    if (!selectedComplaint) return;

    try {
      setSubmitting(true);
      setError("");
      setSuccess("");

      const token = localStorage.getItem("civictrust_token");

      await apiRequest(
        `/api/officer/complaints/${selectedComplaint.id}/take`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            authority: selectedAuthority,
          }),
        }
      );

      setSuccess(
        "You have successfully taken responsibility for this complaint."
      );

      setResolutionComplaintId(getComplaintId(selectedComplaint));
      setSelectedComplaint(null);
      setResolutionLookupEnabled(false);
      setActiveView("resolutions");
      await loadDashboard();

    } catch (err) {
      setError(err.message || "Unable to take responsibility.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResolutionUpload(event) {
    event.preventDefault();

    if (!selectedComplaint || !resolutionFile) {
      setError("Please select a resolution image.");
      return;
    }

    try {
      setSubmitting(true);
      setError("");
      setSuccess("");

      const token = localStorage.getItem("civictrust_token");

      const formData = new FormData();

      formData.append("details", resolutionDetails);
      formData.append("file", resolutionFile);

      const result = await apiRequest(
        `/api/officer/resolution/${selectedComplaint.id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
          body: formData,
        }
      );

      setSuccess(result.message || "Resolution submitted successfully.");
      setResolutionAuthenticity(result.authenticity || resolutionAuthenticity);

      setResolutionDetails("");
      setResolutionFile(null);

      event.target.reset();

      await loadDashboard();

    } catch (err) {
      setError(err.message || "Resolution upload failed.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleResolutionFile(file) {
    setResolutionFile(file);
    setResolutionAuthenticity(null);
    setError("");
  }

  if (loading) {
    return (
      <div className="officer-layout">
        <main className="officer-main">
          <h2>Loading Officer Dashboard...</h2>
        </main>
      </div>
    );
  }

  if (error && !officer) {
    return (
      <div className="officer-layout">
        <main className="officer-main">
          <h2>Unable to load dashboard</h2>
          <p>{error}</p>
          <button onClick={loadDashboard}>Try Again</button>
        </main>
      </div>
    );
  }

  const isOpenComplaint = (item) => !["Awaiting Citizen Confirmation", "Resolved", "Rejected"].includes(item.status);
  const highPriorityCount = complaints.filter(
    (item) => getPriority(item).toLowerCase() === "high"
  ).length;

  const needsReviewCount = complaints.filter(
    (item) => !item.assigned_officer_id && !item.assigned_authority
  ).length;
  const assignedComplaintsCount = complaints.length - needsReviewCount;

  const assignedToMeCount = complaints.filter(
    (item) => isOpenComplaint(item) && isAssignedToCurrentOfficer(item)
  ).length;
  const assignmentQueueComplaints = complaints.filter((item) => {
    const assigned = Boolean(item.assigned_officer_id || item.assigned_authority);
    if (assignmentFilter === "assigned") return assigned;
    if (assignmentFilter === "unassigned") return !assigned;
    return true;
  });
  const resolutionQueueComplaints = complaints.filter((item) => {
    if (!isOpenComplaint(item)) return false;
    return canSubmitResolution(item);
  });
  const departmentAuthorityComplaints = complaints.filter((item) =>
    normalizeAuthority(item.assigned_authority) === normalizeAuthority(departmentAuthority)
  );
  const visibleComplaints = activeView === "resolutions"
    ? []
    : activeView === "complaints" ? departmentAuthorityComplaints : assignmentQueueComplaints;

  return (
    <div className="officer-layout">

      {/* SIDEBAR */}

      <aside className="officer-sidebar">
        <h2>
          CivicTrust <span>AI</span>
        </h2>

        <p className="officer-label">OFFICER PORTAL</p>

        <nav>
          <a className={activeView === "dashboard" ? "officer-active" : ""} href="#dashboard" onClick={() => setActiveView("dashboard")}>
            Dashboard
          </a>

          <a className={activeView === "complaints" ? "officer-active" : ""} href="#complaints" onClick={(event) => { event.preventDefault(); setSelectedComplaint(null); setResolutionLookupEnabled(false); setActiveView("complaints"); }}>
            Department Complaints
          </a>

          <a className={activeView === "resolutions" ? "officer-active" : ""} href="#resolution" onClick={(event) => { event.preventDefault(); setSelectedComplaint(null); setResolutionLookupEnabled(false); setActiveView("resolutions"); }}>
            Resolutions
          </a>

          <a className={activeView === "profile" ? "officer-active" : ""} href="#profile" onClick={(event) => { event.preventDefault(); setActiveView("profile"); }}>
            My Profile
          </a>
          <a className={activeView === "notifications" ? "officer-active" : ""} href="#notifications" onClick={(event) => { event.preventDefault(); setActiveView("notifications"); void loadNotifications(); }}>
            Notifications {notifications.filter((item) => !item.is_read).length > 0 && `(${notifications.filter((item) => !item.is_read).length})`}
          </a>
        </nav>

        <div className="officer-department">
          <small>YOUR CATEGORY</small>
          <h4>{officer?.department || "General Civic Department"}</h4>
          <p>{officer?.designation || "Department Officer"}</p>
        </div>
      </aside>


      {/* MAIN DASHBOARD */}

      <main className="officer-main" id="dashboard" data-view={activeView}>

        <header className="officer-header">
          <div>
            <h2>Officer Dashboard</h2>
            <p>
              Review department complaints and manage civic issues.
            </p>
          </div>

          <div className="officer-user">
            <div className="officer-avatar">
              {officer?.name?.charAt(0).toUpperCase()}
            </div>
          </div>
        </header>

        {activeView === "profile" && <section className="officer-account-view"><div className="officer-account-card"><div className="account-avatar">{officer?.name?.charAt(0).toUpperCase()}</div><span className="report-eyebrow">OFFICER ACCOUNT</span><h2>{officer?.name}</h2><p>{officer?.email}</p><div className="account-details"><p><strong>Department</strong><span>{officer?.department || "—"}</span></p><p><strong>Designation</strong><span>{officer?.designation || "—"}</span></p><p><strong>Jurisdiction</strong><span>{officer?.jurisdiction || "—"}</span></p></div></div></section>}

        {activeView === "notifications" && <section className="officer-account-view"><div className="account-list"><h2>Notifications</h2><p>Complaint activity and citizen feedback.</p>{notifications.length === 0 ? <div className="account-empty">No notifications yet.</div> : notifications.map((notification) => <button key={notification.id} className={`notification-row ${notification.is_read ? "" : "unread"}`} onClick={async () => { const token = localStorage.getItem("civictrust_token"); await apiRequest(`/api/notifications/${notification.id}/read`, { method: "POST", headers: { Authorization: `Bearer ${token}` } }); setNotifications((items) => items.map((item) => item.id === notification.id ? { ...item, is_read: 1 } : item)); }}><span className="notification-mark">{notification.kind === "comment" ? "▢" : "♡"}</span><span><strong>{notification.message}</strong><small>{notification.category || notification.public_id || "Complaint update"} · {formatDate(notification.created_at)}</small></span>{!notification.is_read && <i>New</i>}</button>)}</div></section>}

        {activeView === "resolutions" && <section className="officer-resolution-lookup">
          <span>RESOLUTION ENTRY</span>
          <h2>Find a complaint</h2>
          <p>Enter a complaint ID from your department queue to add resolution details and evidence.</p>
          <form onSubmit={handleResolutionLookup}>
            <label htmlFor="resolution-complaint-id">Complaint ID</label>
            <div><input id="resolution-complaint-id" value={resolutionComplaintId} onChange={(event) => setResolutionComplaintId(event.target.value)} placeholder="Example: CT-1234567890" required /><button type="submit">Load complaint</button></div>
          </form>
        </section>}


        {/* WELCOME */}

        <section className="officer-welcome">
          <div>
            <h2>Welcome back, {officer?.name}!</h2>
            <p>
              Review and resolve complaints for {officer?.department || "your assigned category"}.
            </p>
          </div>

          <span>{officer?.department || "General Civic Department"}</span>
        </section>


        {/* SUCCESS AND ERROR MESSAGES */}

        {success && (
          <div className="officer-success">
            {success}
          </div>
        )}

        {error && (
          <div className="officer-error">
            {error}
          </div>
        )}


        {/* STATISTICS */}

        <section className="officer-stats">

          <div className="stat-card">
            <span>All Complaints</span>
            <h2>{stats.total || complaints.length}</h2>
            <small>Complaints in your category</small>
          </div>

          <div className="stat-card">
            <span>Needs Review</span>
            <h2>{needsReviewCount}</h2>
            <small>Waiting for an officer</small>
          </div>

          <div className="stat-card">
            <span>Resolution Queue</span>
            <h2>{assignedToMeCount}</h2>
            <small>Open work in your category</small>
          </div>

          <div className="stat-card">
            <span>Resolved</span>
            <h2>{stats.Resolved || 0}</h2>
            <small>Completed complaints</small>
          </div>

        </section>


        {/* PRIORITY */}

        <section className="officer-priority">
          <div>
            <h3>High Priority Complaints</h3>
            <p>
              Complaints that need immediate attention.
            </p>
          </div>

          <span>{highPriorityCount} Require Attention</span>
        </section>


        {/* DEPARTMENT COMPLAINTS */}

        <section className="officer-table-section" id="complaints">

          <div className="officer-table-heading">
            <div>
                <h3>{activeView === "complaints" ? `${departmentAuthority} Complaints` : activeView === "resolutions" ? "Your Assigned Resolutions" : "Department Complaints"}</h3>
              <p>
                {activeView === "complaints" ? `Complaints routed to ${departmentAuthority} in your category.` : activeView === "resolutions" ? "Complaints assigned to you and ready for resolution details and evidence." : `Complaints in ${officer?.department || "your category"}, including assigned and unassigned reports.`}
              </p>
            </div>

            {activeView === "dashboard" && <div className="assignment-filter" role="group" aria-label="Filter complaints by assignment">
              {[['all', `All ${complaints.length}`], ['unassigned', `Unassigned ${needsReviewCount}`], ['assigned', `Assigned ${assignedComplaintsCount}`]].map(([value, label]) => <button key={value} type="button" className={assignmentFilter === value ? "active" : ""} onClick={() => setAssignmentFilter(value)}>{label}</button>)}
            </div>}

            {activeView === "complaints" && <div className="assignment-filter" role="group" aria-label="Filter department complaints by authority">
              {["BBMP", "Municipality"].map((authority) => <button key={authority} type="button" className={departmentAuthority === authority ? "active" : ""} onClick={() => setDepartmentAuthority(authority)}>{authority}</button>)}
            </div>}

            <button onClick={loadDashboard}>
              Refresh
            </button>
          </div>

          <div className="table-scroll">

            <table>
              <thead>
                <tr>
                  <th>Complaint ID</th>
                  <th>Issue</th>
                  <th>Location</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Authority</th>
                  <th>Assignment</th>
                  <th>Action</th>
                </tr>
              </thead>

              <tbody>

                {visibleComplaints.length > 0 ? (

                  visibleComplaints.map((item) => (

                    <tr key={item.id}>

                      <td>{getComplaintId(item)}</td>

                      <td>{getComplaintTitle(item)}</td>

                      <td>{getComplaintLocation(item)}</td>

                      <td>
                        <span
                          className={`priority ${getPriority(item).toLowerCase()}`}
                        >
                          {getPriority(item)}
                        </span>
                      </td>

                      <td>{item.status || "Pending"}</td>

                      <td>{item.assigned_authority || "Not assigned"}</td>

                      <td>
                        {getAssignmentStatus(item)}
                      </td>

                      <td>
                        <button
                          onClick={() => {
                            setSelectedComplaint(item);
                            setResolutionLookupEnabled(false);
                            setSelectedAuthority(normalizeAuthority(item.assigned_authority) === "municipality" ? "Municipality" : "BBMP");
                            setComplaintComments([]);
                            setCommentsLoaded(false);
                            setResolutionDetails("");
                            setResolutionFile(null);
                            setResolutionAuthenticity(null);
                            setError("");
                            setSuccess("");
                          }}
                        >
                          View
                        </button>
                      </td>

                    </tr>

                  ))

                ) : (

                  <tr>
                    <td colSpan="8" style={{
                      textAlign: "center",
                      padding: "30px"
                    }}>
                      {activeView === "complaints" ? `No ${departmentAuthority} complaints in your category yet.` : `No ${assignmentFilter === "all" ? "" : assignmentFilter + " "}complaints found in your category.`}
                    </td>
                  </tr>

                )}

              </tbody>
            </table>

          </div>
        </section>


        {/* SELECTED COMPLAINT DETAILS */}

        {selectedComplaint && (

          <section className="officer-panel officer-selected-complaint officer-complaint-detail" ref={selectedComplaintRef}>

            <div className="officer-detail-heading">
              <div>
                <span>COMPLAINT · {getComplaintId(selectedComplaint)}</span>
                <h3>{getComplaintTitle(selectedComplaint)}</h3>
              </div>
              <span className="officer-status-chip">{selectedComplaint.status || "Pending"}</span>
            </div>

            <div className="officer-detail-intro">
              {getComplaintImageUrl(selectedComplaint.image_path) && <img src={getComplaintImageUrl(selectedComplaint.image_path)} alt={`${selectedComplaint.category || "Civic issue"} complaint`} onError={(event) => { event.currentTarget.hidden = true; }} />}
              <p className="officer-detail-description">{selectedComplaint.description || "No description available."}</p>
            </div>

            <div className="officer-detail-grid">
              <div><small>Category</small><strong>{selectedComplaint.category || "Other"}</strong></div>
              <div><small>Location</small><strong>{getComplaintLocation(selectedComplaint)}</strong></div>
              <div><small>Department</small><strong>{selectedComplaint.assigned_department || "General Civic Department"}</strong></div>
              <div><small>Assignment</small><strong>{getAssignmentStatus(selectedComplaint)}</strong></div>
              <div><small>Reported</small><strong>{formatDate(selectedComplaint.created_at)}</strong></div>
            </div>

            <div className="officer-comments-block">
              <div><h4>Citizen comments</h4><button type="button" onClick={() => void loadComplaintComments(selectedComplaint.id)}>{commentsLoaded ? "Refresh comments" : "View comments"}</button></div>
              {commentsLoaded && <div className="officer-comment-thread">{complaintComments.length ? complaintComments.map((comment) => <article key={comment.id}><strong>{comment.citizen_name}</strong><p>{comment.message}</p><small>{formatDate(comment.created_at)}</small></article>) : <p className="officer-comments-empty">No comments on this complaint yet.</p>}</div>}
            </div>

            {selectedComplaint.resolution_details && <div className="officer-resolution-summary"><strong>Previous resolution details</strong><p>{selectedComplaint.resolution_details}</p></div>}


            {/* UNASSIGNED COMPLAINT */}

            {!isAssignedToCurrentOfficer(selectedComplaint) && isOpenComplaint(selectedComplaint) && (

              <div className="officer-assignment">

                <h4>{selectedComplaint.assigned_officer_id ? "Reassign complaint" : "Assign complaint"}</h4>

                <p>
                  Choose BBMP or Municipality as the handling authority. The complaint will be assigned to you so you can submit its resolution.
                </p>

                <label>
                  Select Authority
                </label>

                <select
                  value={selectedAuthority}
                  onChange={(event) =>
                    setSelectedAuthority(event.target.value)
                  }
                >
                  {authorities.map((authority) => (
                    <option key={authority} value={authority}>
                      {authority}
                    </option>
                  ))}
                </select>

                <button
                  onClick={handleTakeResponsibility}
                  disabled={submitting}
                >
                  {submitting
                    ? "Processing..."
                    : `Assign to ${selectedAuthority} & continue`}
                </button>

              </div>

            )}

            {/* ASSIGNED TO CURRENT OFFICER */}

            {canSubmitResolution(selectedComplaint) && (

              <div className="officer-resolution" id="resolution">

                <h4>Submit Resolution Evidence</h4>

                <p>
                  Upload an image showing the completed civic work.
                </p>

                <p>
                  <strong>Authority:</strong>{" "}
                  {selectedComplaint.assigned_authority || "Not specified"}
                </p>

                <form onSubmit={handleResolutionUpload}>

                  <label>
                    Resolution Details
                  </label>

                  <textarea
                    value={resolutionDetails}
                    onChange={(event) =>
                      setResolutionDetails(event.target.value)
                    }
                    placeholder="Describe the work completed..."
                    required
                  />

                  <label>
                    Upload Resolution Image
                  </label>

                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={(event) => void handleResolutionFile(event.target.files[0] || null)}
                    required
                  />

                  {resolutionAuthenticity && <div className={`resolution-authenticity ${resolutionAuthenticity.verdict === "Likely Genuine" ? "verified" : "review"}`} role="status">
                    <strong>Image verdict: {resolutionAuthenticity.verdict}</strong>
                    <span>Confidence: {resolutionAuthenticity.confidence || "not available"}</span>
                    {resolutionAuthenticity.needs_manual_review && <b>Manual review recommended before confirming this resolution.</b>}
                    {resolutionAuthenticity.reasons?.length > 0 && <ul>{resolutionAuthenticity.reasons.map((reason, index) => <li key={index}>{reason}</li>)}</ul>}
                  </div>}

                  <p className="resolution-upload-note">The image authenticity check runs during upload to avoid checking the same image twice.</p>

                  <button
                    type="submit"
                    disabled={submitting || !resolutionFile}
                  >
                    {submitting
                      ? "Uploading..."
                      : "Submit Resolution"}
                  </button>

                </form>

              </div>

            )}


            {/* ASSIGNED TO ANOTHER OFFICER */}

            {!isOpenComplaint(selectedComplaint) && <div className="officer-info"><p>This complaint is {selectedComplaint.status}. It is no longer available for reassignment or resolution upload.</p></div>}

            <button
              className="officer-close-details"
              onClick={() => {
                setSelectedComplaint(null);
                setError("");
                setSuccess("");
              }}
            >
              Close Details
            </button>

          </section>

        )}


        {/* BOTTOM PANELS */}

        <section className="officer-bottom">

          <div className="officer-panel">
            <h3>Resolution Workflow</h3>

            <p>
              Complaints awaiting citizen confirmation.
            </p>

            <div className="workflow-number">
              {stats["Awaiting Citizen Confirmation"] || 0}
            </div>

            <span>Awaiting Citizen Confirmation</span>
          </div>


          <div className="officer-panel">
            <h3>Department Activity</h3>

            <p>
              Complaints currently being handled.
            </p>

            <div className="workflow-number">
              {stats["In Progress"] || 0}
            </div>

            <span>In Progress</span>
          </div>

        </section>

      </main>
    </div>
  );
}

export default OfficerDashboard;
