import { useState, useEffect, useRef } from "react";
import "./App.css";

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

function formatFileSize(bytes) {
  if (bytes == null) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

async function getErrorMessage(response, fallback) {
  if (response.status === 429) {
    return "Too many requests. Please wait a minute and try again.";
  }
  if (response.status === 503) {
    return "The AI service is temporarily busy. Please try again in a few seconds.";
  }
  if (response.status === 413) {
    return "File too large. Maximum allowed size is 10 MB.";
  }
  const data = await response.json().catch(() => ({}));
  return data.detail || data.error || fallback;
}

function App() {
  // --- Auth state ---
  const [token, setToken] = useState(() => localStorage.getItem("token") || "");
  const [username, setUsername] = useState(
    () => localStorage.getItem("username") || ""
  );
  const [isGuest, setIsGuest] = useState(false);

  // --- Login / Signup form state ---
  const [authMode, setAuthMode] = useState("login");
  const [formUsername, setFormUsername] = useState("");
  const [formPassword, setFormPassword] = useState("");
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  // --- Sidebar tab state ("chat" or "documents") ---
  const [activeTab, setActiveTab] = useState("chat");

  // --- Chat & conversation history state ---
  const [question, setQuestion] = useState("");
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [error, setError] = useState("");

  // --- Documents & upload state ---
  const [documents, setDocuments] = useState([]);
  const [docsLoading, setDocsLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const [urlInput, setUrlInput] = useState("");

  // --- Modals state ---
  const [viewingDoc, setViewingDoc] = useState(null);
  const [viewLoading, setViewLoading] = useState(false);
  const [docToDelete, setDocToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);

  // --- Guest cleanup effect ---
  useEffect(() => {
    if (!isGuest || !token) return;

    function sendCleanupBeacon() {
      const payload = new Blob([JSON.stringify({ token })], {
        type: "application/json",
      });
      navigator.sendBeacon(`${API_URL}/guest/cleanup`, payload);
    }

    function handleVisibilityChange() {
      if (document.visibilityState === "hidden") {
        sendCleanupBeacon();
      }
    }

    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("pagehide", sendCleanupBeacon);

    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("pagehide", sendCleanupBeacon);
    };
  }, [isGuest, token]);

  // --- Load documents when switching to Documents tab ---
  useEffect(() => {
    if (token && activeTab === "documents") {
      fetchDocuments();
    }
  }, [token, activeTab]);

  // --- Load conversations when logged in ---
  useEffect(() => {
    if (token) {
      fetchConversations();
    }
  }, [token]);

  // --- Auto-scroll chat thread to newest message ---
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function fetchConversations() {
    try {
      const response = await fetch(`${API_URL}/conversations`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (response.status === 401) {
        handleLogout();
        setAuthError("Your session expired. Please log in again.");
        return;
      }

      if (!response.ok) return;

      const data = await response.json();
      setConversations(data);
    } catch (err) {
      console.error("Could not load conversations:", err);
    }
  }

  async function handleSelectConversation(conversationId) {
    setActiveTab("chat");
    setActiveConversationId(conversationId);
    setMessagesLoading(true);
    setError("");

    try {
      const response = await fetch(
        `${API_URL}/conversations/${conversationId}/messages`,
        {
          headers: { Authorization: `Bearer ${token}` },
        }
      );

      if (response.status === 401) {
        handleLogout();
        setAuthError("Your session expired. Please log in again.");
        return;
      }

      if (!response.ok) {
        const message = await getErrorMessage(
          response,
          "Could not load messages."
        );
        setError(message);
        return;
      }

      const data = await response.json();
      setMessages(data);
    } catch (err) {
      setError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("Load conversation error:", err);
    } finally {
      setMessagesLoading(false);
    }
  }

  function handleNewChat() {
    setActiveTab("chat");
    setActiveConversationId(null);
    setMessages([]);
    setQuestion("");
    setError("");
  }

  async function handleDeleteConversation(conversationId) {
    try {
      const response = await fetch(
        `${API_URL}/conversations/${conversationId}`,
        {
          method: "DELETE",
          headers: { Authorization: `Bearer ${token}` },
        }
      );

      if (!response.ok) return;

      setConversations((prev) => prev.filter((c) => c.id !== conversationId));
      if (activeConversationId === conversationId) {
        handleNewChat();
      }
    } catch (err) {
      console.error("Could not delete conversation:", err);
    }
  }

  async function fetchDocuments() {
    setDocsLoading(true);
    setUploadError("");
    try {
      const response = await fetch(`${API_URL}/documents`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (response.status === 401) {
        handleLogout();
        setAuthError("Your session expired. Please log in again.");
        return;
      }

      if (!response.ok) {
        const message = await getErrorMessage(
          response,
          "Could not load documents."
        );
        setUploadError(message);
        return;
      }

      const data = await response.json();
      setDocuments(data);
    } catch (err) {
      setUploadError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("Fetch documents error:", err);
    } finally {
      setDocsLoading(false);
    }
  }

  // --- Auth handlers ---
  async function handleAuthSubmit(e) {
    e.preventDefault();
    setAuthError("");
    setAuthLoading(true);

    try {
      const response = await fetch(`${API_URL}/${authMode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: formUsername,
          password: formPassword,
        }),
      });

      if (!response.ok) {
        const message = await getErrorMessage(
          response,
          "Authentication failed."
        );
        setAuthError(message);
        return;
      }

      const data = await response.json();
      localStorage.setItem("token", data.access_token);
      localStorage.setItem("username", data.username);
      setToken(data.access_token);
      setUsername(data.username);
      setIsGuest(false);
      setFormUsername("");
      setFormPassword("");
      setActiveTab("chat");
    } catch (err) {
      setAuthError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("Auth error:", err);
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleGuestLogin() {
    setAuthError("");
    setAuthLoading(true);

    try {
      const response = await fetch(`${API_URL}/guest`, { method: "POST" });
      if (!response.ok) {
        const message = await getErrorMessage(
          response,
          "Could not start guest session."
        );
        setAuthError(message);
        return;
      }

      const data = await response.json();
      setToken(data.access_token);
      setUsername("Guest");
      setIsGuest(true);
      setActiveTab("chat");
    } catch (err) {
      setAuthError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("Guest login error:", err);
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleLogout() {
    if (isGuest && token) {
      await fetch(`${API_URL}/guest/cleanup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      }).catch(() => {});
    }

    localStorage.removeItem("token");
    localStorage.removeItem("username");
    setToken("");
    setUsername("");
    setIsGuest(false);
    setQuestion("");
    setConversations([]);
    setActiveConversationId(null);
    setMessages([]);
    setError("");
    setDocuments([]);
    setUploadMessage("");
    setUploadError("");
    setViewingDoc(null);
    setDocToDelete(null);
  }

  // --- Chat handler ---
  async function handleAskSubmit(e) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;

    setLoading(true);
    setError("");
    setQuestion("");

    // Show user message immediately for a responsive feel
    setMessages((prev) => [...prev, { role: "user", content: trimmed }]);

    try {
      const response = await fetch(`${API_URL}/ask`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          question: trimmed,
          conversation_id: activeConversationId,
        }),
      });

      if (response.status === 401) {
        handleLogout();
        setAuthError("Your session expired. Please log in again.");
        return;
      }

      if (!response.ok) {
        const message = await getErrorMessage(
          response,
          `Server error: ${response.status}`
        );
        setError(message);
        return;
      }

      const data = await response.json();
      const wasNewConversation = activeConversationId == null;

      setActiveConversationId(data.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.answer,
          sources: data.sources || [],
        },
      ]);

      if (wasNewConversation) {
        fetchConversations();
      }
    } catch (err) {
      setError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("Ask error:", err);
    } finally {
      setLoading(false);
    }
  }

  // --- Upload handlers ---
  async function uploadFile(file) {
    if (!file) return;

    setUploading(true);
    setUploadError("");
    setUploadMessage("");

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch(`${API_URL}/upload`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });

      if (!response.ok) {
        const message = await getErrorMessage(response, "Upload failed.");
        setUploadError(message);
        return;
      }

      const data = await response.json();
      setUploadMessage(
        `Uploaded "${data.title}" (${formatFileSize(data.file_size_bytes)}).`
      );
      await fetchDocuments();
    } catch (err) {
      setUploadError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("Upload error:", err);
    } finally {
      setUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  function handleFileChange(e) {
    const file = e.target.files?.[0];
    uploadFile(file);
  }

  function handleDragOver(e) {
    e.preventDefault();
    setIsDragging(true);
  }

  function handleDragLeave(e) {
    e.preventDefault();
    setIsDragging(false);
  }

  function handleDrop(e) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    uploadFile(file);
  }

  // --- Website URL upload handler ---
  async function handleUrlSubmit(e) {
    e.preventDefault();
    const trimmed = urlInput.trim();
    if (!trimmed) return;

    setUploading(true);
    setUploadError("");
    setUploadMessage("");

    try {
      const response = await fetch(`${API_URL}/upload-url`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ url: trimmed }),
      });

      if (!response.ok) {
        const message = await getErrorMessage(
          response,
          "Could not add webpage."
        );
        setUploadError(message);
        return;
      }

      const data = await response.json();
      setUploadMessage(
        `Added "${data.title}" (${formatFileSize(data.file_size_bytes)}).`
      );
      setUrlInput("");
      await fetchDocuments();
    } catch (err) {
      setUploadError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("URL upload error:", err);
    } finally {
      setUploading(false);
    }
  }

  // --- View document modal handler ---
  async function handleViewDocument(docId) {
    setViewLoading(true);
    setUploadError("");
    try {
      const response = await fetch(`${API_URL}/documents/${docId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        const message = await getErrorMessage(
          response,
          "Could not load document."
        );
        setUploadError(message);
        return;
      }

      const data = await response.json();
      setViewingDoc(data);
    } catch (err) {
      setUploadError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("View document error:", err);
    } finally {
      setViewLoading(false);
    }
  }

  // --- Delete confirmation handler ---
  async function confirmDeleteDocument() {
    if (!docToDelete) return;

    setDeleting(true);
    setUploadError("");
    try {
      const response = await fetch(`${API_URL}/documents/${docToDelete.id}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        const message = await getErrorMessage(
          response,
          "Could not delete document."
        );
        setUploadError(message);
        return;
      }

      setDocuments((prev) => prev.filter((d) => d.id !== docToDelete.id));
      setUploadMessage(`Deleted "${docToDelete.title}".`);
      setDocToDelete(null);
    } catch (err) {
      setUploadError("Could not reach the backend. Make sure FastAPI is running.");
      console.error("Delete document error:", err);
    } finally {
      setDeleting(false);
    }
  }

  // --- View 1: Logged-out screen ---
  if (!token) {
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

          <form onSubmit={handleAuthSubmit} className="auth-form">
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
            onClick={handleGuestLogin}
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

  // --- View 2: Main logged-in app with left sidebar ---
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">RAG Assistant</div>

        <nav className="sidebar-nav">
          <button
            type="button"
            className={activeTab === "chat" ? "nav-btn active" : "nav-btn"}
            onClick={() => setActiveTab("chat")}
          >
            Chat
          </button>
          <button
            type="button"
            className={activeTab === "documents" ? "nav-btn active" : "nav-btn"}
            onClick={() => setActiveTab("documents")}
          >
            Documents
          </button>
        </nav>

        <div className="conversations-section">
          <button
            type="button"
            className="new-chat-btn"
            onClick={handleNewChat}
          >
            + New Chat
          </button>

          <span className="conversations-label">History</span>

          {conversations.length === 0 ? (
            <p className="muted-text">No past chats yet.</p>
          ) : (
            <ul className="conversations-list">
              {conversations.map((convo) => (
                <li
                  key={convo.id}
                  className={`conversation-item ${
                    activeTab === "chat" && activeConversationId === convo.id
                      ? "active"
                      : ""
                  }`}
                >
                  <button
                    type="button"
                    className="conversation-select-btn"
                    onClick={() => handleSelectConversation(convo.id)}
                    title={convo.title}
                  >
                    {convo.title}
                  </button>
                  <button
                    type="button"
                    className="conversation-delete-btn"
                    onClick={() => handleDeleteConversation(convo.id)}
                    title="Delete chat"
                  >
                    &times;
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="sidebar-footer">
          <span className="user-badge">
            {isGuest ? "Guest (temporary)" : username}
          </span>
          <button type="button" className="logout-btn" onClick={handleLogout}>
            {isGuest ? "Exit Guest" : "Log Out"}
          </button>
        </div>
      </aside>

      <main className="main-content">
        {activeTab === "chat" ? (
          <section className="panel chat-panel">
            <h1 className="page-title">Ask a Question</h1>

            <div className="messages-container">
              {messagesLoading ? (
                <p className="muted-text">Loading conversation...</p>
              ) : messages.length === 0 ? (
                <div className="empty-chat-state">
                  Ask a question about your uploaded documents to start a
                  conversation.
                </div>
              ) : (
                messages.map((msg, idx) => (
                  <div
                    key={msg.id ?? idx}
                    className={`message-bubble ${
                      msg.role === "user" ? "message-user" : "message-assistant"
                    }`}
                  >
                    <p className="message-content">{msg.content}</p>

                    {msg.role === "assistant" && msg.sources?.length > 0 && (
                      <div className="sources-list">
                        <span className="sources-label">Sources:</span>
                        {msg.sources.map((src, sIdx) => (
                          <button
                            key={src.document_id ?? `${src.title}-${sIdx}`}
                            type="button"
                            className="source-pill"
                            onClick={() =>
                              src.document_id != null &&
                              handleViewDocument(src.document_id)
                            }
                            disabled={viewLoading || src.document_id == null}
                            title={
                              src.similarity != null
                                ? `View document (Similarity: ${Math.round(
                                    src.similarity * 100
                                  )}%)`
                                : "View document"
                            }
                          >
                            {src.title}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}

              {loading && (
                <div className="message-bubble message-assistant">
                  <p className="message-content muted-text">Thinking...</p>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>

            {error && <p className="error">{error}</p>}

            <form onSubmit={handleAskSubmit} className="ask-form">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a question about your docs..."
                disabled={loading}
              />
              <button type="submit" disabled={loading || !question.trim()}>
                {loading ? "Thinking..." : "Ask"}
              </button>
            </form>
          </section>
        ) : (
          <section className="panel">
            <h1 className="page-title">Your Documents</h1>

            <div
              className={`dropzone ${isDragging ? "dragging" : ""} ${
                uploading ? "disabled" : ""
              }`}
              onClick={() => !uploading && fileInputRef.current?.click()}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".txt, .md, .pdf, .csv, .png, .jpg, .jpeg, .webp"
                onChange={handleFileChange}
                hidden
              />
              <p className="dropzone-title">
                {uploading
                  ? "Uploading and embedding..."
                  : "Drag & drop a file here, or click to upload"}
              </p>
              <p className="dropzone-subtitle">
                Supported formats: .pdf, .csv, .md, .txt, .png, .jpg, .jpeg,
                .webp
              </p>
            </div>

            <form onSubmit={handleUrlSubmit} className="url-form">
              <input
                type="url"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="Or paste a website URL (https://...)"
                disabled={uploading}
              />
              <button type="submit" disabled={uploading || !urlInput.trim()}>
                {uploading ? "Adding..." : "Add URL"}
              </button>
            </form>

            {uploadMessage && <p className="success">{uploadMessage}</p>}
            {uploadError && <p className="error">{uploadError}</p>}

            <div className="docs-section">
              <h2>Uploaded Files</h2>

              {docsLoading ? (
                <p className="muted-text">Loading documents...</p>
              ) : documents.length === 0 ? (
                <p className="muted-text">
                  No documents uploaded yet. Upload one above to start searching
                  it!
                </p>
              ) : (
                <ul className="doc-list">
                  {documents.map((doc) => (
                    <li key={doc.id} className="doc-item">
                      <div className="doc-info">
                        <span className="doc-title">{doc.title}</span>
                        <span className="doc-meta">
                          {doc.source_type.toUpperCase()}
                          {doc.file_size_bytes != null && (
                            <> &middot; {formatFileSize(doc.file_size_bytes)}</>
                          )}
                        </span>
                      </div>

                      <div className="doc-actions">
                        <button
                          type="button"
                          className="view-btn"
                          onClick={() => handleViewDocument(doc.id)}
                          disabled={viewLoading}
                        >
                          View
                        </button>
                        <button
                          type="button"
                          className="delete-btn"
                          onClick={() => setDocToDelete(doc)}
                        >
                          Delete
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>
        )}
      </main>

      {/* Modal 1: View document contents */}
      {viewingDoc && (
        <div className="modal-overlay" onClick={() => setViewingDoc(null)}>
          <div
            className="modal-box modal-large"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <h2>{viewingDoc.title}</h2>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setViewingDoc(null)}
              >
                Close
              </button>
            </div>
            <pre className="doc-viewer-content">{viewingDoc.content}</pre>
          </div>
        </div>
      )}

      {/* Modal 2: Delete confirmation */}
      {docToDelete && (
        <div
          className="modal-overlay"
          onClick={() => !deleting && setDocToDelete(null)}
        >
          <div className="modal-box" onClick={(e) => e.stopPropagation()}>
            <h2>Delete Document?</h2>
            <p>
              Are you sure you want to delete{" "}
              <strong>{docToDelete.title}</strong>? This will permanently remove
              the file and all of its indexed data.
            </p>
            <div className="modal-actions">
              <button
                type="button"
                className="cancel-btn"
                onClick={() => setDocToDelete(null)}
                disabled={deleting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="confirm-delete-btn"
                onClick={confirmDeleteDocument}
                disabled={deleting}
              >
                {deleting ? "Deleting..." : "Yes, Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;