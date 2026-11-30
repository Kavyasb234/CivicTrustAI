import { useEffect, useState } from "react";
import { apiRequest } from "./api";

function OfficerDashboard() {
  const [officer, setOfficer] = useState(null);
  const [stats, setStats] = useState({});
  const [complaints, setComplaints] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    loadDashboard();
  }, []);

  async function loadDashboard() {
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
      setStats(data.stats);
      setComplaints(data.complaints || []);
    } catch (err) {
      setError(err.message || "Unable to load dashboard.");
    } finally {
      setLoading(false);
    }
  }

  function getPriority(item) {
    if (item.priority) return item.priority;

    if (item.priority_score >= 70) return "High";
    if (item.priority_score >= 40) return "Medium";

    return "Low";
  }

  function getComplaintId(item) {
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

  function formatDate(date) {
    if (!date) return "Date unavailable";

    const parsedDate = new Date(date);

    if (Number.isNaN(parsedDate.getTime())) return date;

    return parsedDate.toLocaleString("en-IN", {
      dateStyle: "medium",
      timeStyle: "short",
    });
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

  if (error) {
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

  const highPriorityCount = complaints.filter(
    (item) => getPriority(item).toLowerCase() === "high"
  ).length;

  return (
    <div className="officer-layout">
      <aside className="officer-sidebar">
        <h2>
          CivicTrust <span>AI</span>
        </h2>

        <p className="officer-label">OFFICER PORTAL</p>

        <nav>
          <a className="officer-active" href="#dashboard">
            ▦ Dashboard
          </a>
          <a href="#complaints">▤ Assigned Complaints</a>
          <a href="#map">📍 Complaint Map</a>
          <a href="#resolution">✓ Resolutions</a>
          <a href="#notifications">♧ Notifications</a>
          <a href="#profile">♙ My Profile</a>
        </nav>

        <div className="officer-department">
          <small>YOUR DEPARTMENT</small>
          <h4>{officer?.department}</h4>
          <p>{officer?.designation}</p>
        </div>
      </aside>

      <main className="officer-main" id="dashboard">
        <header className="officer-header">
          <div>
            <h2>Officer Dashboard</h2>
            <p>
              Manage and monitor your assigned civic complaints.
            </p>
          </div>

          <div className="officer-user">
            <span>🔔</span>
            <div className="officer-avatar">
              {officer?.name?.charAt(0).toUpperCase()}
            </div>
          </div>
        </header>

        <section className="officer-welcome">
          <div>
            <h2>Welcome back, {officer?.name}!</h2>
            <p>
              Here is your department's complaint overview.
            </p>
          </div>

          <span>🏢 {officer?.department}</span>
        </section>

        <section className="officer-stats">
          <div className="stat-card">
            <span>Total Assigned</span>
            <h2>{stats.total || 0}</h2>
            <small>All assigned complaints</small>
          </div>

          <div className="stat-card">
            <span>Pending</span>
            <h2>{stats.Pending || 0}</h2>
            <small>Require your attention</small>
          </div>

          <div className="stat-card">
            <span>In Progress</span>
            <h2>{stats["In Progress"] || 0}</h2>
            <small>Currently being handled</small>
          </div>

          <div className="stat-card">
            <span>Resolved</span>
            <h2>{stats.Resolved || 0}</h2>
            <small>Completed complaints</small>
          </div>
        </section>

        <section className="officer-priority">
          <div>
            <h3>⚠ High Priority Complaints</h3>
            <p>
              Complaints that need immediate attention.
            </p>
          </div>

          <span>{highPriorityCount} Require Attention</span>
        </section>

        <section className="officer-table-section" id="complaints">
          <div className="officer-table-heading">
            <div>
              <h3>Recent Assigned Complaints</h3>
              <p>
                Review and take action on reported issues.
              </p>
            </div>

            <button onClick={loadDashboard}>Refresh ↻</button>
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
                  <th>Date</th>
                </tr>
              </thead>

              <tbody>
                {complaints.length > 0 ? (
                  complaints.map((item) => (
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

                      <td>{formatDate(item.created_at)}</td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan="6" style={{ textAlign: "center", padding: "30px" }}>
                      No complaints have been assigned to your department yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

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
              Keep track of your department's work.
            </p>

            <div className="workflow-number">
              {stats["In Progress"] || 0}
            </div>

            <span>Complaints currently in progress</span>
          </div>
        </section>
      </main>
    </div>
  );
}

export default OfficerDashboard;