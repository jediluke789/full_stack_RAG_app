function AuthCard({
  authMode,
  setAuthMode,
  formUsername,
  setFormUsername,
  formPassword,
  setFormPassword,
  authError,
  setAuthError,
  authLoading,
  onAuthSubmit,
  onGuestLogin,
}) {
  return (
    <div className="container">
      <h1 className="auth-title">RAG Q&amp;A Assistant</h1>

      <div className="auth-card">
        <div className="auth-tabs">
          <button
            type="button"
            className={authMode === "login" ? "active" : ""}
            onClick={() => {
              setAuthMode("login");
              setAuthError("");
            }}
          >
            Log In
          </button>
          <button
            type="button"
            className={authMode === "signup" ? "active" : ""}
            onClick={() => {
              setAuthMode("signup");
              setAuthError("");
            }}
          >
            Sign Up
          </button>
        </div>

        <form onSubmit={onAuthSubmit} className="auth-form">
          <input
            type="text"
            value={formUsername}
            onChange={(e) => setFormUsername(e.target.value)}
            placeholder="Username (min 3 chars)"
            disabled={authLoading}
            required
          />
          <input
            type="password"
            value={formPassword}
            onChange={(e) => setFormPassword(e.target.value)}
            placeholder="Password (min 6 chars)"
            disabled={authLoading}
            required
          />
          <button type="submit" disabled={authLoading}>
            {authLoading
              ? "Please wait..."
              : authMode === "login"
              ? "Log In"
              : "Create Account"}
          </button>
        </form>

        {authError && <p className="error">{authError}</p>}

        <div className="divider">or</div>

        <button
          type="button"
          className="guest-btn"
          onClick={onGuestLogin}
          disabled={authLoading}
        >
          Continue as Guest
        </button>
        <p className="guest-note">
          Guest uploads and chat history are deleted when you leave.
        </p>
      </div>
    </div>
  );
}

export default AuthCard;