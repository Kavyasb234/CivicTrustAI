import { useCallback, useEffect, useRef, useState } from 'react';

import './App.css';

import OfficerDashboard from './OfficerDashboard';
import LocationPicker from './LocationPicker';
import AuthPage from './AuthPage';
import { API_BASE_URL } from './api';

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

  return `${API_BASE_URL}/${encodeURI(uploadsPath)}`;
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
  const [reportStep, setReportStep] = useState(1);
  const [reportCategory, setReportCategory] = useState('');
  const [reportDescription, setReportDescription] = useState('');
  const [reportImage, setReportImage] = useState(null);
  const [imageVerification, setImageVerification] = useState(null);
  const [verifyingImage, setVerifyingImage] = useState(false);
  const [reportVisibility, setReportVisibility] = useState('Public');
  const [notifications, setNotifications] = useState([]);
  const [commentTarget, setCommentTarget] = useState(null);
  const [commentDraft, setCommentDraft] = useState('');
  const [comments, setComments] = useState([]);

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
  const [showVoiceLanguagePicker, setShowVoiceLanguagePicker] = useState(false);
  const [voiceDraft, setVoiceDraft] = useState('');
  const recognitionRef = useRef(null);

  // ==========================================================
  // LOAD PUBLIC COMMUNITY FEED
  // ==========================================================

  const loadCommunityFeed = useCallback(async (
    sortValue = 'latest',
    coordinates = null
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
        url = `${API_BASE_URL}/api/complaints/nearby?${params.toString()}`;
      } else {
        const safeSort = sortValue === 'supported' ? 'supported' : 'latest';
        url = `${API_BASE_URL}/api/complaints/community-feed?sort=${safeSort}`;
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
  }, []);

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

  // Load the public feed when a citizen signs in or changes the feed filters.
  // Deferring the request avoids synchronous state updates inside the effect.
  useEffect(() => {
    if (currentUser?.role !== 'citizen') return undefined;

    const timeoutId = window.setTimeout(() => {
      void loadCommunityFeed(feedSort, userCoordinates);
    }, 0);

    return () => window.clearTimeout(timeoutId);
  }, [currentUser?.role, feedSort, userCoordinates, loadCommunityFeed]);

  // ==========================================================
  // VOICE-TO-TEXT
  // ==========================================================

  const startVoiceInput = (language = speechLanguage) => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      alert('Voice typing is not supported in this browser. Please try Google Chrome.');
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = language;
    recognition.continuous = true;
    recognition.interimResults = false;
    setSpeechLanguage(language);
    setVoiceDraft('');

    recognition.onstart = () => setIsListening(true);

    recognition.onresult = (event) => {
      const spokenText = Array.from(event.results)
        .map((result) => result[0].transcript)
        .join(' ')
        .trim();
      setVoiceDraft(spokenText);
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

  const appendVoiceDraft = () => {
    const transcript = voiceDraft.trim();
    if (!transcript) return;
    setReportDescription((description) => [description.trim(), transcript].filter(Boolean).join(' '));
    setVoiceDraft('');
  };

  const loadNotifications = useCallback(async () => {
    try {
      const token = localStorage.getItem('civictrust_token');
      const response = await fetch(`${API_BASE_URL}/api/notifications`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (response.ok) setNotifications((await response.json()).notifications || []);
    } catch { /* keep the dashboard usable if notifications are temporarily unavailable */ }
  }, []);

  useEffect(() => {
    if (currentUser) void loadNotifications();
  }, [currentUser, loadNotifications]);

  const handleImageSelection = async (event) => {
    const file = event.target.files?.[0] || null;
    setReportImage(file);
    setImageVerification(null);
    if (!file) return;
    setVerifyingImage(true);
    setReportMessage('');
    try {
      const body = new FormData();
      body.append('file', file);
      const token = localStorage.getItem('civictrust_token');
      const response = await fetch(`${API_BASE_URL}/api/complaints/verify-image`, {
        method: 'POST', headers: { Authorization: `Bearer ${token}` }, body,
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Could not verify this image.');
      setImageVerification(result);
    } catch (error) {
      setImageVerification({ verified: false, verdict: 'Could not verify', reasons: [error.message] });
    } finally {
      setVerifyingImage(false);
    }
  };

  const toggleComplaintSupport = async (complaintId) => {
    const token = localStorage.getItem('civictrust_token');
    const response = await fetch(`${API_BASE_URL}/api/complaints/${complaintId}/support`, {
      method: 'POST', headers: { Authorization: `Bearer ${token}` },
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not support this complaint.');
    setCommunityComplaints((items) => items.map((item) => item.id === complaintId
      ? { ...item, support_count: result.count, supported_by_me: result.supported } : item));
    void loadNotifications();
  };

  const openComplaintComments = async (item) => {
    setCommentTarget(item);
    const token = localStorage.getItem('civictrust_token');
    const response = await fetch(`${API_BASE_URL}/api/complaints/${item.id}/comments`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const result = await response.json();
    if (response.ok) setComments(result.comments || []);
  };

  const submitComplaintComment = async () => {
    if (!commentTarget || !commentDraft.trim()) return;
    const token = localStorage.getItem('civictrust_token');
    const response = await fetch(`${API_BASE_URL}/api/complaints/${commentTarget.id}/comments`, {
      method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: commentDraft }),
    });
    const result = await response.json();
    if (response.ok) {
      setComments(result.comments || []);
      setCommunityComplaints((items) => items.map((item) => item.id === commentTarget.id
        ? { ...item, comment_count: (result.comments || []).length } : item));
      setCommentDraft('');
      void loadNotifications();
    }
  };

  const reviewOfficerResolution = async (item, isResolved) => {
    const reason = isResolved ? '' : window.prompt('What still needs attention?');
    if (!isResolved && !reason?.trim()) return;
    const token = localStorage.getItem('civictrust_token');
    const response = await fetch(`${API_BASE_URL}/api/complaints/${item.id}/resolution-review`, {
      method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_resolved: isResolved, reason }),
    });
    const result = await response.json();
    if (!response.ok) { setMyComplaintsError(result.detail || 'Could not send your review.'); return; }
    await loadMyComplaints();
    void loadNotifications();
  };




  // ==========================================================
  // LOAD LOGGED-IN CITIZEN'S COMPLAINTS
  // ==========================================================

  const loadMyComplaints = useCallback(async () => {
    setLoadingMyComplaints(true);
    setMyComplaintsError('');

    try {
      const token = localStorage.getItem('civictrust_token');

      if (!token) {
        throw new Error('Please log in again.');
      }

      const response = await fetch(
        `${API_BASE_URL}/api/complaints/my`,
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
  }, []);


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
          `${API_BASE_URL}/api/auth/me`,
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

      } catch {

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
    if (currentUser?.role !== 'citizen') return undefined;

    const timeoutId = window.setTimeout(() => {
      void loadMyComplaints();
    }, 0);

    return () => window.clearTimeout(timeoutId);
  }, [currentUser?.role, loadMyComplaints]);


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
    setNotifications([]);
    setCommentTarget(null);
    setComments([]);
    setCommentDraft('');
    setUserCoordinates(null);
    setLocationStatus('idle');
    setFeedSort('latest');

  };
  // ==========================================================
  // SUBMIT CITIZEN COMPLAINT
  // ==========================================================

  const handleComplaintSubmit = async (event) => {

    event.preventDefault();

    if (reportStep === 1) {
      if (!reportCategory || !reportDescription.trim()) {
        setReportMessage('Choose a category and describe the issue to continue.');
        return;
      }
      if (!reportImage) {
        setReportMessage('Upload a complaint photo to continue.');
        return;
      }
      if (verifyingImage) return;
      if (!imageVerification?.allow_submission) {
        setReportMessage('This photo is not verified. Review the explanation and upload another original photo.');
        return;
      }
      setReportMessage('');
      setReportStep(2);
      return;
    }

    if (reportStep === 2) {
      if (!selectedLocation) {
        setReportMessage('Please select and confirm the issue location on the map.');
        return;
      }
      setReportMessage('');
      setReportStep(3);
      return;
    }

    setSubmitting(true);

    setReportMessage('');

    setReportSuccess(false);

    const form = event.target;

    if (!selectedLocation) {
      setSubmitting(false);
      setReportMessage('Please select and confirm the issue location on the map.');
      return;
    }

    const formData = new FormData();
    formData.set('category', reportCategory);
    formData.set('description', reportDescription.trim());
    formData.set('visibility', reportVisibility);
    formData.set('file', reportImage);
    formData.set('location', selectedLocation.location || 'Selected map location');
    formData.set('latitude', String(selectedLocation.latitude));
    formData.set('longitude', String(selectedLocation.longitude));

    try {

      const token = localStorage.getItem('civictrust_token');

      if (!token) {
        throw new Error('Please log in again.');
      }

      const response = await fetch(
        `${API_BASE_URL}/api/complaints/submit`,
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
      setReportCategory('');
      setReportDescription('');
      setReportImage(null);
      setImageVerification(null);
      setReportStep(1);
      setSelectedLocation(null);
      void loadMyComplaints();
      void loadNotifications();

    } catch (error) {

  setReportSuccess(false);

  setReportMessage(error.message || "Unable to submit complaint.");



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
              <span className={`report-progress-step ${reportStep >= 1 ? 'active' : ''}`}><b>1</b> Issue details</span>
              <span className="report-progress-line" />
              <span className={`report-progress-step ${reportStep >= 2 ? 'active' : ''}`}><b>2</b> Location</span>
              <span className="report-progress-line" />
              <span className={`report-progress-step ${reportStep >= 3 ? 'active' : ''}`}><b>3</b> Review & submit</span>
            </div>

            <form className="report-form-card" onSubmit={handleComplaintSubmit}>
              {reportStep === 1 && <div className="report-form-section">
                <div className="report-section-heading">
                  <span className="report-section-icon">01</span>
                  <div>
                    <h2>Issue information</h2>
                    <p>Tell us what happened.</p>
                  </div>
                </div>

                <div className="report-field">
                  <label htmlFor="report-category">Issue category <span>*</span></label>
                  <select id="report-category" required value={reportCategory} onChange={(event) => setReportCategory(event.target.value)}>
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
                  <div className="description-input-wrap">
                  <textarea
                    id="report-description"
                    name="description"
                    value={reportDescription}
                    onChange={(event) => setReportDescription(event.target.value)}
                    placeholder="Describe the issue, its exact condition, and how it affects the area..."
                    required
                    rows="5"
                  />
                  <div className="voice-controls">
                    <button
                      className={`voice-button ${isListening ? 'listening' : ''}`}
                      type="button"
                      aria-label={isListening ? 'Stop voice recording' : 'Record description'}
                      onClick={() => {
                        if (recognitionRef.current) recognitionRef.current.stop();
                        else setShowVoiceLanguagePicker(true);
                      }}
                    >
                      {isListening ? '■ Stop' : '🎙'}
                    </button>
                  </div>
                  </div>
                  {voiceDraft && <div className="voice-draft">
                    <label htmlFor="voice-draft">Recorded words — edit before adding</label>
                    <textarea id="voice-draft" value={voiceDraft} onChange={(event) => setVoiceDraft(event.target.value)} rows="3" />
                    <button type="button" onClick={appendVoiceDraft}>Add to description</button>
                  </div>}
                  <small>Type manually or use voice typing. Review the text before submitting.</small>
                </div>

                {showVoiceLanguagePicker && <div className="comments-backdrop voice-language-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setShowVoiceLanguagePicker(false); }}>
                  <div className="comments-dialog voice-language-dialog" role="dialog" aria-modal="true" aria-labelledby="voice-language-title">
                    <button type="button" className="comments-close" aria-label="Close" onClick={() => setShowVoiceLanguagePicker(false)}>×</button>
                    <h2 id="voice-language-title">Choose recording language</h2>
                    <p>Choose the language you will speak. Recording starts right after you select it.</p>
                    <div className="voice-language-options">
                      {[['kn-IN', 'ಕನ್ನಡ', 'Kannada'], ['hi-IN', 'हिन्दी', 'Hindi'], ['en-IN', 'English', 'English']].map(([code, label, english]) => <button key={code} type="button" onClick={() => { setShowVoiceLanguagePicker(false); startVoiceInput(code); }}><strong>{label}</strong><span>{english}</span></button>)}
                    </div>
                  </div>
                </div>}

                <div className="report-field">
                  <label htmlFor="report-image">Upload issue photograph <span>*</span></label>
                  <input
                    id="report-image"
                    type="file"
                    name="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={handleImageSelection}
                  />
                  <small>Accepted formats: JPG, PNG or WEBP. Maximum size: 5 MB.</small>
                  {verifyingImage && <div className="image-check-message">Checking whether this photo is original…</div>}
                  {imageVerification && <div className={`image-check-message ${imageVerification.verified ? 'verified' : imageVerification.allow_submission ? 'review' : 'rejected'}`} role="status"><strong>{imageVerification.verified ? '✓ Image verified as likely original' : imageVerification.allow_submission ? 'Image needs manual review' : `Image not accepted: ${imageVerification.verdict || 'Review needed'}`}</strong>{!imageVerification.verified && <p>{(imageVerification.reasons || []).join(' ') || 'The image could not be confirmed as original.'} {imageVerification.allow_submission ? 'You can continue; the officer will see this review status.' : 'Please upload another original photo.'}</p>}</div>}
                </div>
              </div>}

              <div className="report-form-divider" />

              {reportStep === 2 && <div className="report-form-section">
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
              </div>}

              <div className="report-form-divider" />

              {reportStep === 3 && <div className="report-form-section">
                <div className="report-section-heading">
                  <span className="report-section-icon">03</span>
                  <div>
                    <h2>Visibility</h2>
                    <p>Check the details before you send the complaint.</p>
                  </div>
                </div>
                <div className="report-field">
                  <div className="report-review-card"><p><strong>Category</strong><span>{reportCategory}</span></p><p><strong>Description</strong><span>{reportDescription}</span></p><p><strong>Location</strong><span>{selectedLocation?.location}</span></p><p><strong>Photo</strong><span>{reportImage?.name} · {imageVerification?.verdict}</span></p></div>
                  {reportImage && <img className="report-review-image" src={URL.createObjectURL(reportImage)} alt="Complaint photo preview" />}
                  <label htmlFor="report-visibility">Complaint visibility</label>
                  <select id="report-visibility" value={reportVisibility} onChange={(event) => setReportVisibility(event.target.value)}>
                    <option value="Public">Public — visible in the community feed</option>
                    <option value="Private">Private — visible only to you and authorised staff</option>
                  </select>
                </div>
              </div>}

              {reportMessage && (
                <div className={`report-feedback ${reportSuccess ? 'success' : 'error'}`} role="status">
                  {reportMessage}
                </div>
              )}

              <div className="report-form-footer">
                <p><span>*</span> Required fields</p>
                <div className="wizard-actions">
                {reportStep > 1 && <button type="button" className="wizard-back" disabled={submitting} onClick={() => { setReportMessage(''); setReportStep(reportStep - 1); }}>← Back</button>}
                <button type="submit" className="report-submit-button" disabled={submitting || verifyingImage || (reportStep === 1 && !imageVerification?.allow_submission)}>
                  {submitting ? 'Submitting...' : reportStep === 3 ? 'Submit complaint →' : 'Next →'}
                </button>
                </div>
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

          <a
            className={activeSection === 'my-complaints' ? 'active' : ''}
            href="#activity"
            onClick={() => setActiveSection('my-complaints')}
          >
            📋 <span>My Complaints</span>
          </a>

          <a href="#notifications" onClick={(event) => { event.preventDefault(); setActiveSection('notifications'); void loadNotifications(); }}>
            🔔 <span>Notifications {notifications.filter((item) => !item.is_read).length > 0 && `(${notifications.filter((item) => !item.is_read).length})`}</span>
          </a>

          <a href="#profile" onClick={(event) => { event.preventDefault(); setActiveSection('profile'); }}>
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

      <main className="main-content" data-section={activeSection}>


        {/* TOP BAR */}

        <header className="topbar">

          <div>

            <h2>{activeSection === 'my-complaints' ? 'My Complaints' : activeSection === 'notifications' ? 'Notifications' : activeSection === 'profile' ? 'My Profile' : 'Community Feed'}</h2>

            <p>
              {activeSection === 'my-complaints'
                ? 'View and track the civic issues you have reported.'
                : activeSection === 'notifications'
                  ? 'Stay updated on complaint activity and community feedback.'
                  : activeSection === 'profile'
                    ? 'Manage your account details.'
                    : 'Discover and support issues around you.'}
            </p>

          </div>


          <div className="topbar-right">

            <button className="icon-button" onClick={() => { setActiveSection('notifications'); void loadNotifications(); }} aria-label="Open notifications">

              🔔

            </button>


            <button className="profile-circle" onClick={() => setActiveSection('profile')} aria-label="Open profile">

              {currentUser.name?.charAt(0).toUpperCase() || 'C'}

            </button>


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

        {activeSection === 'profile' ? (
          <section className="account-page"><div className="account-card"><div className="account-avatar">{currentUser.name?.charAt(0).toUpperCase()}</div><span className="report-eyebrow">CITIZEN ACCOUNT</span><h2>{currentUser.name}</h2><p>{currentUser.email}</p><div className="account-details"><p><strong>Phone</strong><span>{currentUser.phone || 'Not added'}</span></p><p><strong>Account type</strong><span>Citizen</span></p><p><strong>Complaints submitted</strong><span>{myComplaints.length}</span></p></div><button type="button" onClick={handleLogout}>Sign out</button></div></section>
        ) : activeSection === 'notifications' ? (
          <section className="account-page"><div className="account-list"><h2>Notifications</h2><p>Complaint activity and community responses.</p>{notifications.length === 0 ? <div className="account-empty">No notifications yet. Updates about your complaints will appear here.</div> : notifications.map((notification) => <button key={notification.id} className={`notification-row ${notification.is_read ? '' : 'unread'}`} onClick={async () => { const token = localStorage.getItem('civictrust_token'); await fetch(`${API_BASE_URL}/api/notifications/${notification.id}/read`, { method: 'POST', headers: { Authorization: `Bearer ${token}` } }); setNotifications((items) => items.map((item) => item.id === notification.id ? { ...item, is_read: 1 } : item)); setActiveSection('my-complaints'); }}><span className="notification-mark">{notification.kind === 'comment' ? '▢' : notification.kind === 'support' ? '♡' : '🔔'}</span><span><strong>{notification.message}</strong><small>{notification.category || notification.public_id || 'CivicTrust update'} · {formatComplaintDate(notification.created_at)}</small></span>{!notification.is_read && <i>New</i>}</button>)}</div></section>
        ) : activeSection === 'my-complaints' ? (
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
                  {/* ORIGINAL COMPLAINT IMAGE */}
{item.image_path && (
  <div style={{ marginTop: '14px' }}>
    <strong style={{ color: '#1e293b' }}>
      Uploaded Complaint Image
    </strong>

    <img
      src={getComplaintImageUrl(item.image_path)}
      alt="Original complaint evidence"
      onError={(e) => {
        e.currentTarget.style.display = 'none';
      }}
      style={{
        display: 'block',
        width: '100%',
        maxWidth: '420px',
        maxHeight: '280px',
        objectFit: 'contain',
        marginTop: '8px',
        borderRadius: '10px',
        border: '1px solid #e5e7eb'
      }}
    />
  </div>
)}

{/* IMAGE AUTHENTICITY RESULT */}
{item.authenticity && (
  <div style={{
    marginTop: '14px',
    padding: '14px',
    background: '#f0fdfa',
    border: '1px solid #99f6e4',
    borderRadius: '10px'
  }}>
    <h4 style={{ margin: '0 0 8px', color: '#0f766e' }}>
      Image Authenticity Analysis
    </h4>

    <p style={{ margin: '5px 0', color: '#334155' }}>
      <strong>Verdict:</strong> {item.authenticity.verdict || 'Not available'}
    </p>

    <p style={{ margin: '5px 0', color: '#334155' }}>
      <strong>Confidence:</strong>{' '}
      {item.authenticity.confidence !== null &&
      item.authenticity.confidence !== undefined
        ? `${Math.round(
            Number(item.authenticity.confidence) <= 1
              ? Number(item.authenticity.confidence) * 100
              : Number(item.authenticity.confidence)
          )}%`
        : 'Not available'}
    </p>

    <p style={{ margin: '5px 0', color: '#334155' }}>
      <strong>Manual Review:</strong>{' '}
      {item.authenticity.needs_manual_review ? 'Required' : 'Not required'}
    </p>
  </div>
)}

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
                  {item.status === 'Awaiting Citizen Confirmation' && <div className="resolution-review-actions"><strong>The officer says this issue is fixed. Is it resolved?</strong><button type="button" onClick={() => void reviewOfficerResolution(item, true)}>Yes, resolved</button><button type="button" onClick={() => void reviewOfficerResolution(item, false)}>Needs more work</button></div>}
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
                      <button type="button" onClick={() => void toggleComplaintSupport(item.id)}>♡ {item.supported_by_me ? 'Supported' : 'Support'} · {supportCount}</button>
                      <button type="button" onClick={() => void openComplaintComments(item)}>▢ Comments · {commentCount}</button>
                    </div>
                  </div>
                </article>
              );
            })}

          </section>


        </div>
        )}


      </main>

      {commentTarget && <div className="comments-backdrop" role="presentation" onClick={() => setCommentTarget(null)}><section className="comments-dialog" role="dialog" aria-modal="true" aria-label="Complaint comments" onClick={(event) => event.stopPropagation()}><button className="comments-close" onClick={() => setCommentTarget(null)} aria-label="Close comments">×</button><h2>Community comments</h2><p>{commentTarget.description}</p><div className="comment-list">{comments.length ? comments.map((comment) => <article key={comment.id}><strong>{comment.citizen_name || 'Citizen'}</strong><p>{comment.message}</p><small>{formatComplaintDate(comment.created_at)}</small></article>) : <p>No comments yet. Add the first one.</p>}</div><div className="comment-composer"><input value={commentDraft} onChange={(event) => setCommentDraft(event.target.value)} placeholder="Write a helpful comment" /><button onClick={() => void submitComplaintComment()}>Post</button></div></section></div>}


      {/* ==================================================
          REPORT ISSUE BUTTON
      ================================================== */}

      <button
        className="report-button"
        onClick={() => {
          setReportMessage('');
          setReportSuccess(false);
          setSelectedLocation(null);
          setReportStep(1);
          setReportCategory('');
          setReportDescription('');
          setReportImage(null);
          setImageVerification(null);
          setReportVisibility('Public');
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


        <a
          href="#report"
          onClick={(event) => {
            event.preventDefault();
            setReportMessage('');
            setReportSuccess(false);
            setSelectedLocation(null);
            setReportStep(1);
            setReportCategory('');
            setReportDescription('');
            setReportImage(null);
            setImageVerification(null);
            setReportVisibility('Public');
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


        <a href="#profile" onClick={(event) => { event.preventDefault(); setActiveSection('profile'); }}>

          👤 <span>Profile</span>

        </a>


      </nav>


    </div>

  );

}


// ============================================================
// EXPORT APPLICATION
// ============================================================

export default App;
