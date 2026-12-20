import { useEffect, useRef, useState } from 'react';

import './App.css';

import OfficerDashboard from './OfficerDashboard';
import LocationPicker from './LocationPicker';
import AuthPage from './AuthPage';

// ============================================================
// HELPERS
// ============================================================

const getComplaintImageUrl = (imagePath) => {
  if (!imagePath) return null;

  const normalizedPath = String(imagePath)
    .replace(/\\/g, '/')
    .replace(/^\/+/, '');

  const uploadsPath = normalizedPath.startsWith('uploads/')
    ? normalizedPath
    : `uploads/${normalizedPath}`;

  return `http://127.0.0.1:8000/${encodeURI(uploadsPath)}`;
};

const formatComplaintDate = (value) => {
  if (!value) return 'Date unavailable';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
};

const formatDistance = (value) => {
  if (value === null || value === undefined) return '';
  const km = Number(value);
  if (!Number.isFinite(km)) return '';
  return km < 1 ? `${Math.round(km * 1000)} m away` : `${km.toFixed(1)} km away`;
};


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

  // Citizen complaint history
  const [myComplaints, setMyComplaints] = useState([]);
  const [loadingMyComplaints, setLoadingMyComplaints] = useState(false);
  const [myComplaintsError, setMyComplaintsError] = useState('');
  const [activeSection, setActiveSection] = useState('nearby');

  // Community feed and optional location-based sorting.
  const [communityComplaints, setCommunityComplaints] = useState([]);
  const [loadingFeed, setLoadingFeed] = useState(false);
  const [feedError, setFeedError] = useState('');
  const [feedSort, setFeedSort] = useState('latest');
  const [userCoordinates, setUserCoordinates] = useState(null);
  const [locationStatus, setLocationStatus] = useState('idle');

  // Voice typing for complaint descriptions.
  const [speechLanguage, setSpeechLanguage] = useState('kn-IN');
  const [isListening, setIsListening] = useState(false);
  const recognitionRef = useRef(null);

  // ==========================================================
  // LOAD PUBLIC COMMUNITY FEED
  // ==========================================================

  const loadCommunityFeed = async (
    sortValue = feedSort,
    coordinates = userCoordinates
  ) => {
    setLoadingFeed(true);
    setFeedError('');

    try {
      const token = localStorage.getItem('civictrust_token');
      if (!token) throw new Error('Please log in again.');

      let url;

      if (sortValue === 'nearest' && coordinates) {
        const params = new URLSearchParams({
          latitude: String(coordinates.latitude),
          longitude: String(coordinates.longitude),
          radius_km: '3',
        });
        url = `http://127.0.0.1:8000/api/complaints/nearby?${params.toString()}`;
      } else {
        const safeSort = sortValue === 'supported' ? 'supported' : 'latest';
        url = `http://127.0.0.1:8000/api/complaints/community-feed?sort=${safeSort}`;
      }

      const response = await fetch(url, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || 'Could not load community complaints.');
      }

      const rows = Array.isArray(result)
        ? result
        : (result.complaints || result.items || []);

      setCommunityComplaints(rows);
    } catch (error) {
      setFeedError(error.message || 'Could not load community complaints.');
      setCommunityComplaints([]);
    } finally {
      setLoadingFeed(false);
    }
  };

  // GPS permission is requested only after the citizen clicks the button.
  const handleDetectLocation = () => {
    if (!navigator.geolocation) {
      setLocationStatus('unsupported');
      setUserCoordinates(null);
      setFeedSort('latest');
      return;
    }

    setLocationStatus('requesting');

    navigator.geolocation.getCurrentPosition(
      (position) => {
        const coordinates = {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        };
        setUserCoordinates(coordinates);
        setLocationStatus('enabled');
        setFeedSort('nearest');
        loadCommunityFeed('nearest', coordinates);
      },
      () => {
        setUserCoordinates(null);
        setLocationStatus('denied');
        setFeedSort('latest');
        loadCommunityFeed('latest', null);
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 }
    );
  };

  // Load newest public complaints without requesting GPS automatically.
  useEffect(() => {
    if (currentUser?.role === 'citizen') {
      loadCommunityFeed('latest', null);
    }
  }, [currentUser]);

  useEffect(() => {
    if (currentUser?.role === 'citizen') {
      loadCommunityFeed(feedSort, userCoordinates);
    }
  }, [feedSort, userCoordinates]);

  // ==========================================================
  // VOICE-TO-TEXT
  // ==========================================================

  const handleVoiceInput = () => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      alert('Voice typing is not supported in this browser. Please try Google Chrome.');
      return;
    }

    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
      setIsListening(false);
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = speechLanguage;
    recognition.continuous = true;
    recognition.interimResults = false;

    const descriptionBox = document.getElementById('report-description');

    recognition.onstart = () => setIsListening(true);

    recognition.onresult = (event) => {
      const spokenText = Array.from(event.results)
        .slice(event.resultIndex)
        .map((result) => result[0].transcript)
        .join(' ')
        .trim();

      if (descriptionBox && spokenText) {
        descriptionBox.value = [
          descriptionBox.value.trim(),
          spokenText,
        ].filter(Boolean).join(' ');
        descriptionBox.dispatchEvent(new Event('input', { bubbles: true }));
      }
    };

    recognition.onerror = () => {
      setIsListening(false);
      recognitionRef.current = null;
    };

    recognition.onend = () => {
      setIsListening(false);
      recognitionRef.current = null;
    };

    recognitionRef.current = recognition;
    recognition.start();
  };




  // ==========================================================
  // LOAD LOGGED-IN CITIZEN'S COMPLAINTS
  // ==========================================================

  const loadMyComplaints = async () => {
    setLoadingMyComplaints(true);
    setMyComplaintsError('');

    try {
      const token = localStorage.getItem('civictrust_token');

      if (!token) {
        throw new Error('Please log in again.');
      }

      const response = await fetch(
        'http://127.0.0.1:8000/api/complaints/my',
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || 'Could not load your complaints.');
      }

      setMyComplaints(result.complaints || []);
    } catch (error) {
      setMyComplaintsError(error.message || 'Could not load your complaints.');
    } finally {
      setLoadingMyComplaints(false);
    }
  };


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

  // Load complaint history after citizen authentication.
  useEffect(() => {
    if (currentUser?.role === 'citizen') {
      loadMyComplaints();
    }
  }, [currentUser]);


  // ==========================================================
  // LOGOUT
  // ==========================================================

  const handleLogout = () => {

    localStorage.removeItem('civictrust_token');

    localStorage.removeItem('civictrust_user');

    setCurrentUser(null);
    setMyComplaints([]);
    setActiveSection('nearby');
    setCommunityComplaints([]);
    setUserCoordinates(null);
    setLocationStatus('idle');
    setFeedSort('latest');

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
      await loadMyComplaints();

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
                  <div style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap', marginTop: '10px' }}>
                    <select
                      aria-label="Voice typing language"
                      value={speechLanguage}
                      onChange={(event) => setSpeechLanguage(event.target.value)}
                      style={{ padding: '9px 12px', border: '1px solid #d1d5db', borderRadius: '8px' }}
                    >
                      <option value="kn-IN">Kannada</option>
                      <option value="en-IN">English</option>
                      <option value="hi-IN">Hindi</option>
                    </select>
                    <button
                      type="button"
                      onClick={handleVoiceInput}
                      style={{
                        padding: '9px 14px',
                        border: 'none',
                        borderRadius: '8px',
                        background: isListening ? '#b91c1c' : '#0d9488',
                        color: '#fff',
                        cursor: 'pointer',
                        fontWeight: 600
                      }}
                    >
                      {isListening ? '■ Stop speaking' : '🎙 Speak'}
                    </button>
                  </div>
                  <small>Type manually or use voice typing. Review the text before submitting.</small>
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

          <a
            className={activeSection === 'nearby' ? 'active' : ''}
            href="#home"
            onClick={() => setActiveSection('nearby')}
          >
            🏠 <span>Nearby Issues</span>
          </a>

          <a href="#explore">
            🗺️ <span>Explore Map</span>
          </a>

          <a
            className={activeSection === 'my-complaints' ? 'active' : ''}
            href="#activity"
            onClick={() => setActiveSection('my-complaints')}
          >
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

            <h2>{activeSection === 'my-complaints' ? 'My Complaints' : 'Community Feed'}</h2>

            <p>
              {activeSection === 'my-complaints'
                ? 'View and track the civic issues you have reported.'
                : 'Discover and support issues around you.'}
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


          <button
            className="location-button"
            type="button"
            onClick={handleDetectLocation}
            disabled={locationStatus === 'requesting'}
          >
            {locationStatus === 'requesting'
              ? 'Detecting...'
              : locationStatus === 'enabled'
                ? 'Location Enabled'
                : 'Detect My Location'}
          </button>

        </section>


        {/* ==================================================
            FEED AND MAP
        ================================================== */}

        {activeSection === 'my-complaints' ? (
          <section style={{ width: '100%', padding: '8px 0 90px' }}>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '12px',
              flexWrap: 'wrap',
              marginBottom: '20px'
            }}>
              <div>
                <h2 style={{ margin: 0 }}>Your reported issues</h2>
                <p style={{ color: '#64748b', marginTop: '6px' }}>
                  {myComplaints.length} complaint(s) submitted by your account
                </p>
              </div>
              <button
                type="button"
                onClick={loadMyComplaints}
                disabled={loadingMyComplaints}
                style={{
                  border: 'none',
                  borderRadius: '8px',
                  padding: '10px 16px',
                  background: '#0d9b83',
                  color: '#fff',
                  fontWeight: 600,
                  cursor: loadingMyComplaints ? 'wait' : 'pointer'
                }}
              >
                {loadingMyComplaints ? 'Refreshing...' : '↻ Refresh'}
              </button>
            </div>

            {loadingMyComplaints && myComplaints.length === 0 && (
              <p style={{ padding: '24px', color: '#64748b' }}>
                Loading your complaints...
              </p>
            )}

            {myComplaintsError && (
              <div role="alert" style={{
                padding: '14px 16px',
                marginBottom: '16px',
                borderRadius: '8px',
                background: '#fff1f2',
                color: '#be123c'
              }}>
                {myComplaintsError}
              </div>
            )}

            {!loadingMyComplaints && !myComplaintsError && myComplaints.length === 0 && (
              <div style={{
                padding: '32px',
                textAlign: 'center',
                background: '#fff',
                borderRadius: '12px',
                color: '#64748b'
              }}>
                <h3 style={{ color: '#1e293b' }}>No complaints yet</h3>
                <p>Use “Report an Issue” to submit your first civic complaint.</p>
              </div>
            )}

            <div style={{ display: 'grid', gap: '16px' }}>
              {myComplaints.map((item) => (
                <article
                  key={item.public_id || item.id}
                  style={{
                    background: '#fff',
                    border: '1px solid #e5e7eb',
                    borderRadius: '12px',
                    padding: '18px',
                    boxShadow: '0 2px 8px rgba(15, 23, 42, 0.04)'
                  }}
                >
                  <div style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: '10px',
                    flexWrap: 'wrap',
                    marginBottom: '10px'
                  }}>
                    <div>
                      <span style={{
                        color: '#0d9488',
                        fontWeight: 700,
                        marginRight: '10px'
                      }}>
                        {item.category || 'Civic Issue'}
                      </span>
                      <span style={{ color: '#64748b', fontSize: '13px' }}>
                        {item.public_id || `Complaint #${item.id}`}
                      </span>
                    </div>
                    <span style={{
                      padding: '6px 10px',
                      borderRadius: '20px',
                      background: item.status === 'Resolved' ? '#dcfce7' :
                        item.status === 'In Progress' ? '#dbeafe' : '#fef3c7',
                      color: item.status === 'Resolved' ? '#166534' :
                        item.status === 'In Progress' ? '#1d4ed8' : '#92400e',
                      fontSize: '12px',
                      fontWeight: 700
                    }}>
                      {item.status || 'Pending'}
                    </span>
                  </div>

                  <h3 style={{ margin: '8px 0', color: '#1e293b' }}>
                    {item.description || `${item.category || 'Civic'} issue reported`}
                  </h3>

                  <p style={{ margin: '6px 0', color: '#64748b' }}>
                    📍 {item.location || 'Location not available'}
                  </p>

                  <div style={{
                    display: 'flex',
                    gap: '18px',
                    flexWrap: 'wrap',
                    marginTop: '12px',
                    color: '#64748b',
                    fontSize: '13px'
                  }}>
                    <span>📅 {item.created_at || 'Date unavailable'}</span>
                    {item.assigned_department && (
                      <span>🏢 {item.assigned_department}</span>
                    )}
                    {item.priority_score !== null && item.priority_score !== undefined && (
                      <span>⭐ Priority score: {item.priority_score}</span>
                    )}
                  </div>

                  {item.resolution_details && (
                    <div style={{
                      marginTop: '14px',
                      padding: '12px',
                      background: '#f0fdf4',
                      borderRadius: '8px',
                      color: '#166534'
                    }}>
                      <strong>Resolution update:</strong> {item.resolution_details}
                    </div>
                  )}
                </article>
              ))}
            </div>
          </section>
        ) : (
        <div className="content-grid">


          {/* COMPLAINT FEED */}

          <section className="feed-section">


            <div className="feed-heading">
              <div>
                <h2>
                  {feedSort === 'nearest'
                    ? 'Complaints Within 3 km'
                    : feedSort === 'supported'
                      ? 'Most Supported Issues'
                      : 'Newest Community Issues'}
                </h2>
                <p>
                  {feedSort === 'nearest'
                    ? 'Public complaints closest to your detected location.'
                    : 'Explore public civic complaints shared by the community.'}
                </p>
              </div>

              <select
                value={feedSort}
                onChange={(event) => setFeedSort(event.target.value)}
                aria-label="Sort community complaints"
              >
                {userCoordinates && <option value="nearest">Nearest First</option>}
                <option value="latest">Newest</option>
                <option value="supported">Most Supported</option>
              </select>
            </div>

            {locationStatus === 'denied' && (
              <p role="status" style={{ color: '#64748b', marginBottom: '14px' }}>
                Location permission was not granted. You can still browse the newest or most supported public complaints.
              </p>
            )}

            {locationStatus === 'unsupported' && (
              <p role="status" style={{ color: '#64748b', marginBottom: '14px' }}>
                This browser does not support location detection. You can still browse the community feed.
              </p>
            )}

            {loadingFeed && (
              <p style={{ padding: '18px', color: '#64748b' }}>Loading community complaints...</p>
            )}

            {feedError && (
              <div role="alert" style={{
                padding: '14px 16px',
                marginBottom: '16px',
                borderRadius: '8px',
                background: '#fff1f2',
                color: '#be123c'
              }}>
                {feedError}
              </div>
            )}

            {!loadingFeed && !feedError && communityComplaints.length === 0 && (
              <div style={{
                padding: '30px 20px',
                textAlign: 'center',
                background: '#fff',
                borderRadius: '12px',
                color: '#64748b'
              }}>
                <h3 style={{ color: '#1e293b' }}>
                  {feedSort === 'nearest' ? 'No public complaints found within 3 km' : 'No public complaints yet'}
                </h3>
                <p>
                  {feedSort === 'nearest'
                    ? 'Try Newest or Most Supported to explore complaints from other areas.'
                    : 'Community complaints will appear here when citizens report public issues.'}
                </p>
              </div>
            )}

            {communityComplaints.map((item) => {
              const imageUrl = getComplaintImageUrl(item.image_path);
              const distanceText = formatDistance(item.distance_km);
              const supportCount = item.support_count ?? item.supporters ?? 0;
              const commentCount = item.comment_count ?? item.comments ?? 0;

              return (
                <article className="complaint-card" key={item.public_id || item.id}>
                  <div className="complaint-image" style={{ overflow: 'hidden' }}>
                    {imageUrl ? (
                      <img
                        src={imageUrl}
                        alt={`${item.category || 'Civic issue'} complaint`}
                        style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                        onError={(event) => {
                          event.currentTarget.style.display = 'none';
                        }}
                      />
                    ) : (
                      <span aria-label="No image uploaded">📷</span>
                    )}
                  </div>

                  <div className="complaint-content">
                    <div className="complaint-top">
                      <span className="category">{item.category || 'Civic Issue'}</span>
                      <span className={`status ${
                        item.status === 'Pending' ? 'pending' : 'progress'
                      }`}>
                        {item.status || 'Pending'}
                      </span>
                    </div>

                    <h3>{item.description || `${item.category || 'Civic'} issue reported`}</h3>

                    <p className="complaint-location">
                      📍 {item.location || 'Location not available'}
                      {distanceText ? ` · ${distanceText}` : ''}
                    </p>

                    <p className="complaint-time">
                      {formatComplaintDate(item.created_at)}
                      {item.priority_score !== null && item.priority_score !== undefined
                        ? ` · Priority ${item.priority_score}`
                        : ''}
                    </p>

                    <div className="complaint-actions">
                      <span>♡ Support · {supportCount}</span>
                      <span>▢ Comments · {commentCount}</span>
                    </div>
                  </div>
                </article>
              );
            })}

          </section>


        </div>
        )}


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


        <a
          href="#activity"
          onClick={() => setActiveSection('my-complaints')}
        >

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