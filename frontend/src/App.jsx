import { useEffect, useState } from 'react';

import './App.css';

import OfficerDashboard from './OfficerDashboard';
import LocationPicker from './LocationPicker';
import AuthPage from './AuthPage';

// ============================================================
// SAMPLE COMPLAINTS
// ============================================================

const complaints = [
  {
    id: 1,
    category: 'Pothole',
    location: 'Near Main Road',
    distance: '350 m away',
    time: '2 hours ago',
    status: 'Pending',
    supporters: 24,
    comments: 8,
    icon: '🚧',
    priority: 'High',
  },
  {
    id: 2,
    category: 'Garbage',
    location: 'Near City Park',
    distance: '650 m away',
    time: '5 hours ago',
    status: 'In Progress',
    supporters: 18,
    comments: 5,
    icon: '🗑️',
    priority: 'Medium',
  },
  {
    id: 3,
    category: 'Drainage',
    location: '4th Cross Road',
    distance: '1.2 km away',
    time: 'Yesterday',
    status: 'Pending',
    supporters: 32,
    comments: 12,
    icon: '💧',
    priority: 'High',
  },
];


// ============================================================
// MAIN APPLICATION
// ============================================================

function App() {

  const [currentUser, setCurrentUser] = useState(null);

  const [checkingAuth, setCheckingAuth] = useState(true);

  const [showReportForm, setShowReportForm] = useState(false);

  const [submitting, setSubmitting] = useState(false);

  const [reportMessage, setReportMessage] = useState('');

  const [reportSuccess, setReportSuccess] = useState(false);
  const [showLocationPicker, setShowLocationPicker] = useState(false);
  const [selectedLocation, setSelectedLocation] = useState(null);


  // ==========================================================
  // VERIFY EXISTING LOGIN
  // ==========================================================

  useEffect(() => {

    const verifyLogin = async () => {

      const token = localStorage.getItem('civictrust_token');

      if (!token) {

        setCheckingAuth(false);

        return;

      }

      try {

        const response = await fetch(
          'http://127.0.0.1:8000/api/auth/me',
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        if (!response.ok) {
          throw new Error('Authentication failed');
        }

        const result = await response.json();

        setCurrentUser(result.user);

      } catch (error) {

        localStorage.removeItem('civictrust_token');

        localStorage.removeItem('civictrust_user');

        setCurrentUser(null);

      } finally {

        setCheckingAuth(false);

      }

    };

    verifyLogin();

  }, []);


  // ==========================================================
  // LOGOUT
  // ==========================================================

  const handleLogout = () => {

    localStorage.removeItem('civictrust_token');

    localStorage.removeItem('civictrust_user');

    setCurrentUser(null);

  };
  // ==========================================================
  // SUBMIT CITIZEN COMPLAINT
  // ==========================================================

  const handleComplaintSubmit = async (event) => {

    event.preventDefault();

    setSubmitting(true);

    setReportMessage('');

    setReportSuccess(false);

    const form = event.target;

    if (!selectedLocation) {
      setSubmitting(false);
      setReportMessage('Please select and confirm the issue location on the map.');
      return;
    }

    const formData = new FormData(form);
    formData.set('location', selectedLocation.location || 'Selected map location');
    formData.set('latitude', String(selectedLocation.latitude));
    formData.set('longitude', String(selectedLocation.longitude));

    try {

      const token = localStorage.getItem('civictrust_token');

      if (!token) {
        throw new Error('Please log in again.');
      }

      const response = await fetch(
        'http://127.0.0.1:8000/api/complaints/submit',
        {
          method: 'POST',

          headers: {
            Authorization: `Bearer ${token}`,
          },

          body: formData,
        }
      );

      const result = await response.json();

      if (!response.ok) {

        throw new Error(
          result.detail || 'Complaint submission failed.'
        );

      }

      setReportSuccess(true);

      setReportMessage(
        `Complaint submitted successfully! Complaint ID: ${result.complaint_id}`
      );

      form.reset();
      setSelectedLocation(null);

    } catch (error) {

      setReportSuccess(false);

      setReportMessage(error.message);

    } finally {

      setSubmitting(false);

    }

  };


  // ==========================================================
  // AUTHENTICATION LOADING
  // ==========================================================

  if (checkingAuth) {

    return (

      <div
        style={{
          minHeight: '100vh',
          display: 'grid',
          placeItems: 'center',
          background: '#f5f7f9',
          color: '#087d6b',
          fontSize: '16px',
          fontWeight: 'bold',
        }}
      >

        Checking your login...

      </div>

    );

  }


  // ==========================================================
  // LOGIN / REGISTRATION PAGE
  // ==========================================================

  if (!currentUser) {

    return (

      <AuthPage
        onAuthSuccess={setCurrentUser}
      />

    );

  }


  // ==========================================================
  // OFFICER DASHBOARD
  // ==========================================================

  if (currentUser.role === 'officer') {

    return (

      <>

        <button
          onClick={handleLogout}
          style={{
            position: 'fixed',
            top: '20px',
            right: '25px',
            zIndex: 100,
            background: '#0d9b83',
            color: 'white',
            border: 'none',
            borderRadius: '8px',
            padding: '11px 18px',
            fontWeight: 'bold',
            cursor: 'pointer',
          }}
        >

          Logout

        </button>

        <OfficerDashboard />

      </>

    );

  }


  // ==========================================================
  // CITIZEN DASHBOARD
  // ==========================================================

  return (

    <div className="app-layout">


      {/* FULL-PAGE COMPLAINT REPORTING */}
      {showReportForm && (
        <section className="report-page" aria-label="Report a civic issue">
          <div className="report-page-shell">
            <header className="report-page-header">
              <button
                type="button"
                className="report-back-button"
                onClick={() => {
                  if (!submitting) {
                    setShowReportForm(false);
                    setReportMessage('');
                    setReportSuccess(false);
                  }
                }}
                disabled={submitting}
              >
                ← Back to dashboard
              </button>
              <div className="report-page-brand">CivicTrust <span>AI</span></div>
            </header>

            <div className="report-page-intro">
              <span className="report-eyebrow">COMMUNITY IMPROVEMENT</span>
              <h1>Report a Civic Issue</h1>
              <p>Share the details below so the concerned department can take action.</p>
            </div>

            <div className="report-progress">
              <span className="report-progress-step active"><b>1</b> Issue details</span>
              <span className="report-progress-line" />
              <span className="report-progress-step"><b>2</b> Location</span>
              <span className="report-progress-line" />
              <span className="report-progress-step"><b>3</b> Submit</span>
            </div>

            <form className="report-form-card" onSubmit={handleComplaintSubmit}>
              <div className="report-form-section">
                <div className="report-section-heading">
                  <span className="report-section-icon">01</span>
                  <div>
                    <h2>Issue information</h2>
                    <p>Tell us what happened.</p>
                  </div>
                </div>

                <div className="report-field">
                  <label htmlFor="report-category">Issue category <span>*</span></label>
                  <select id="report-category" name="category" required defaultValue="">
                    <option value="" disabled>Select a category</option>
                    <option value="Pothole">Pothole</option>
                    <option value="Garbage">Garbage</option>
                    <option value="Drainage">Drainage</option>
                    <option value="Water Leakage">Water Leakage</option>
                    <option value="Other">Other</option>
                  </select>
                </div>

                <div className="report-field">
                  <label htmlFor="report-description">Description <span>*</span></label>
                  <textarea
                    id="report-description"
                    name="description"
                    placeholder="Describe the issue, its exact condition, and how it affects the area..."
                    required
                    rows="5"
                  />
                  <small>Include useful details so the responsible team can understand the problem.</small>
                </div>

                <div className="report-field">
                  <label htmlFor="report-image">Upload issue photograph <span>*</span></label>
                  <input
                    id="report-image"
                    type="file"
                    name="file"
                    accept="image/jpeg,image/png,image/webp"
                    required
                  />
                  <small>Accepted formats: JPG, PNG or WEBP. Maximum size: 5 MB.</small>
                </div>
              </div>

              <div className="report-form-divider" />

              <div className="report-form-section">
                <div className="report-section-heading">
                  <span className="report-section-icon">02</span>
                  <div>
                    <h2>Issue location</h2>
                    <p>Choose the place where the civic issue is located.</p>
                  </div>
                </div>

                <div className={`report-location-card ${selectedLocation ? 'is-confirmed' : ''}`}>
                  <div className="report-location-symbol">📍</div>
                  <div className="report-location-copy">
                    <strong>{selectedLocation ? 'Location confirmed' : 'No location selected yet'}</strong>
                    <p>
                      {selectedLocation
                        ? selectedLocation.location
                        : 'Use GPS or move the map pin to mark the exact issue location.'}
                    </p>
                    {selectedLocation && (
                      <small>
                        {selectedLocation.latitude.toFixed(6)}, {selectedLocation.longitude.toFixed(6)}
                      </small>
                    )}
                  </div>
                  <button
                    type="button"
                    className="report-location-button"
                    onClick={() => setShowLocationPicker(true)}
                  >
                    {selectedLocation ? 'Change location' : 'Choose on map'}
                  </button>
                </div>
              </div>

              <div className="report-form-divider" />

              <div className="report-form-section">
                <div className="report-section-heading">
                  <span className="report-section-icon">03</span>
                  <div>
                    <h2>Visibility</h2>
                    <p>Choose who can see this complaint.</p>
                  </div>
                </div>
                <div className="report-field">
                  <label htmlFor="report-visibility">Complaint visibility</label>
                  <select id="report-visibility" name="visibility" defaultValue="Public">
                    <option value="Public">Public — visible in the community feed</option>
                    <option value="Private">Private — visible only to you and authorised staff</option>
                  </select>
                </div>
              </div>

              {reportMessage && (
                <div className={`report-feedback ${reportSuccess ? 'success' : 'error'}`} role="status">
                  {reportMessage}
                </div>
              )}

              <div className="report-form-footer">
                <p><span>*</span> Required fields</p>
                <button type="submit" className="report-submit-button" disabled={submitting}>
                  {submitting ? 'Submitting...' : 'Submit complaint →'}
                </button>
              </div>

              {reportSuccess && (
                <button
                  type="button"
                  className="report-done-button"
                  onClick={() => {
                    setShowReportForm(false);
                    setReportMessage('');
                    setReportSuccess(false);
                  }}
                >
                  Return to dashboard
                </button>
              )}
            </form>
          </div>
        </section>
      )}

      {showLocationPicker && (
        <LocationPicker
          onClose={() => setShowLocationPicker(false)}
          onConfirm={(location) => {
            setSelectedLocation(location);
            setShowLocationPicker(false);
          }}
        />
      )}

      {/* ==================================================
          CITIZEN SIDEBAR
      ================================================== */}

      <aside className="sidebar">

        <div className="brand">

          CivicTrust <span>AI</span>

        </div>


        <div className="menu-label">

          MENU

        </div>


        <nav>

          <a className="active" href="#home">
            🏠 <span>Nearby Issues</span>
          </a>

          <a href="#explore">
            🗺️ <span>Explore Map</span>
          </a>

          <a href="#activity">
            📋 <span>My Complaints</span>
          </a>

          <a href="#notifications">
            🔔 <span>Notifications</span>
          </a>

          <a href="#profile">
            👤 <span>My Profile</span>
          </a>

        </nav>


        <div className="sidebar-bottom">

          <div className="help-card">

            <h4>Make a difference!</h4>

            <p>
              Support local issues and help improve your community.
            </p>

          </div>


          <p className="sidebar-footer">

            CivicTrust AI · 2026

          </p>

        </div>

      </aside>


      {/* ==================================================
          MAIN CITIZEN CONTENT
      ================================================== */}

      <main className="main-content">


        {/* TOP BAR */}

        <header className="topbar">

          <div>

            <h2>Community Feed</h2>

            <p>
              Discover and support issues around you.
            </p>

          </div>


          <div className="topbar-right">

            <button className="icon-button">

              🔔

            </button>


            <div className="profile-circle">

              {currentUser.name?.charAt(0).toUpperCase() || 'C'}

            </div>


            <button
              className="preview-switch"
              onClick={handleLogout}
              style={{
                background: '#0d9b83',
                color: 'white',
                border: 'none',
                borderRadius: '8px',
                padding: '10px 15px',
                fontWeight: 'bold',
              }}
            >

              Logout

            </button>

          </div>

        </header>


        {/* LOCATION SECTION */}

        <section className="location-banner">

          <div>

            <span className="location-icon">

              📍

            </span>


            <div>

              <small>YOUR CURRENT AREA</small>

              <h3>Nearby Complaints</h3>

              <p>
                Showing issues reported around your location
              </p>

            </div>

          </div>


          <button className="location-button">

            Detect Location

          </button>

        </section>


        {/* ==================================================
            FEED AND MAP
        ================================================== */}

        <div className="content-grid">


          {/* COMPLAINT FEED */}

          <section className="feed-section">


            <div className="feed-heading">

              <div>

                <h2>Issues Near You</h2>

                <p>
                  Help your neighbourhood by supporting local complaints.
                </p>

              </div>


              <select defaultValue="nearest">

                <option value="nearest">
                  Nearest first
                </option>

                <option value="support">
                  Most supported
                </option>

                <option value="latest">
                  Latest
                </option>

              </select>

            </div>


            {/* COMPLAINT CARDS */}

            {complaints.map((item) => (

              <article
                className="complaint-card"
                key={item.id}
              >

                <div className="complaint-image">

                  {item.icon}

                </div>


                <div className="complaint-content">


                  <div className="complaint-top">

                    <span className="category">

                      {item.category}

                    </span>


                    <span
                      className={`status ${
                        item.status === 'Pending'
                          ? 'pending'
                          : 'progress'
                      }`}
                    >

                      {item.status}

                    </span>

                  </div>


                  <h3>

                    {item.category} issue reported

                  </h3>


                  <p className="complaint-location">

                    📍 {item.location} · {item.distance}

                  </p>


                  <p className="complaint-time">

                    {item.time} · {item.priority} priority

                  </p>


                  <div className="complaint-actions">


                    <button>

                      ♡ Support · {item.supporters}

                    </button>


                    <button>

                      ▢ Comment · {item.comments}

                    </button>


                    <button className="details-button">

                      View Details →

                    </button>


                  </div>

                </div>

              </article>

            ))}


          </section>


        </div>


      </main>


      {/* ==================================================
          REPORT ISSUE BUTTON
      ================================================== */}

      <button
        className="report-button"
        onClick={() => {
          setReportMessage('');
          setReportSuccess(false);
          setSelectedLocation(null);
          setShowReportForm(true);
        }}
      >

        ＋ <span>Report an Issue</span>

      </button>


      {/* ==================================================
          MOBILE NAVIGATION
      ================================================== */}

      <nav className="mobile-nav">


        <a className="mobile-active" href="#home">

          🏠 <span>Home</span>

        </a>


        <a href="#explore">

          🗺️ <span>Explore</span>

        </a>


        <a
          href="#report"
          onClick={(event) => {
            event.preventDefault();
            setReportMessage('');
            setReportSuccess(false);
            setSelectedLocation(null);
            setShowReportForm(true);
          }}
        >

          ＋ <span>Report</span>

        </a>


        <a href="#activity">

          📋 <span>Activity</span>

        </a>


        <a href="#profile">

          👤 <span>Profile</span>

        </a>


      </nav>


    </div>

  );

}


// ============================================================
// FORM INPUT STYLING
// ============================================================

const formInputStyle = {
  width: '100%',
  padding: '12px',
  border: '1px solid #dcdcdc',
  borderRadius: '8px',
  fontSize: '14px',
  outline: 'none',
  boxSizing: 'border-box',
  background: '#ffffff',
};


// ============================================================
// EXPORT APPLICATION
// ============================================================

export default App;