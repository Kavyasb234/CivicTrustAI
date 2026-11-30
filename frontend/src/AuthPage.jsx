import { useState } from "react";
import { apiRequest } from "./api";
import "./AuthPage.css";

function AuthPage({ onAuthSuccess }) {
  const [mode, setMode] = useState("citizen-login");
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    phone: "",
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const updateForm = (event) => {
    setForm({
      ...form,
      [event.target.name]: event.target.value,
    });
  };

  const handleSubmit = async (event) => {
    event.preventDefault();

    setError("");
    setMessage("");
    setLoading(true);

    try {
      if (mode === "register") {
        const result = await apiRequest("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            name: form.name,
            email: form.email,
            password: form.password,
            phone: form.phone || null,
          }),
        });

        setMessage(result.message || "Registration successful. Please log in.");
        setMode("citizen-login");
        setForm({
          name: "",
          email: form.email,
          password: "",
          phone: "",
        });
        return;
      }

      const endpoint =
        mode === "officer-login"
          ? "/api/auth/officer/login"
          : "/api/auth/citizen/login";

      const result = await apiRequest(endpoint, {
        method: "POST",
        body: JSON.stringify({
          email: form.email,
          password: form.password,
        }),
      });

      localStorage.setItem("civictrust_token", result.access_token);
      localStorage.setItem("civictrust_user", JSON.stringify(result.user));

      onAuthSuccess(result.user);
    } catch (err) {
      setError(err.message || "Unable to connect to the server.");
    } finally {
      setLoading(false);
    }
  };

  const changeMode = (newMode) => {
    setMode(newMode);
    setError("");
    setMessage("");
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          CivicTrust <span>AI</span>
        </div>

        <p className="auth-tagline">
          Building cleaner, safer and better communities.
        </p>

        <div className="auth-heading">
          <h2>
            {mode === "register"
              ? "Create Citizen Account"
              : mode === "officer-login"
              ? "Officer Login"
              : "Welcome Back"}
          </h2>

          <p>
            {mode === "register"
              ? "Join your community and report civic issues."
              : mode === "officer-login"
              ? "Sign in to manage your assigned complaints."
              : "Sign in to continue to CivicTrust AI."}
          </p>
        </div>

        <form onSubmit={handleSubmit}>
          {mode === "register" && (
            <>
              <label>Full Name</label>
              <input
                type="text"
                name="name"
                placeholder="Enter your full name"
                value={form.name}
                onChange={updateForm}
                required
              />

              <label>Phone Number</label>
              <input
                type="tel"
                name="phone"
                placeholder="Enter your phone number"
                value={form.phone}
                onChange={updateForm}
              />
            </>
          )}

          <label>Email Address</label>
          <input
            type="email"
            name="email"
            placeholder="Enter your email"
            value={form.email}
            onChange={updateForm}
            required
          />

          <label>Password</label>
          <input
            type="password"
            name="password"
            placeholder="Enter your password"
            value={form.password}
            onChange={updateForm}
            minLength={8}
            required
          />

          {error && <div className="auth-error">{error}</div>}
          {message && <div className="auth-success">{message}</div>}

          <button
            type="submit"
            className="auth-submit"
            disabled={loading}
          >
            {loading
              ? "Please wait..."
              : mode === "register"
              ? "Create Account"
              : "Sign In"}
          </button>
        </form>

        <div className="auth-switch">
          {mode === "register" ? (
            <p>
              Already registered?{" "}
              <button onClick={() => changeMode("citizen-login")}>
                Sign In
              </button>
            </p>
          ) : mode === "officer-login" ? (
            <p>
              Citizen?{" "}
              <button onClick={() => changeMode("citizen-login")}>
                Citizen Login
              </button>
            </p>
          ) : (
            <>
              <p>
                New citizen?{" "}
                <button onClick={() => changeMode("register")}>
                  Create Account
                </button>
              </p>

              <p>
                Government officer?{" "}
                <button onClick={() => changeMode("officer-login")}>
                  Officer Login
                </button>
              </p>
            </>
          )}
        </div>

        <p className="auth-footer">CivicTrust AI · 2026</p>
      </div>
    </div>
  );
}

export default AuthPage;