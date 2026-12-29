import { useState, useEffect } from "react";
import "./App.css";
import { API_URL, formatFileSize, getErrorMessage } from "./api";
import AuthCard from "./components/AuthCard";
import Sidebar from "./components/Sidebar";
import ChatPanel from "./components/ChatPanel";
import DocumentsPanel from "./components/DocumentsPanel";
import DocumentModals from "./components/DocumentModals";

function App() {
  // --- Theme state ---
  const [theme, setTheme] = useState(
    () => localStorage.getItem("theme") || "light"
  );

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
  const [urlInput, setUrlInput] = useState("");

  // --- Modals state ---
  const [viewingDoc, setViewingDoc] = useState(null);
  const [viewLoading, setViewLoading] = useState(false);
  const [docToDelete, setDocToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);

  // --- Sync theme with <html> and localStorage ---
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("theme", theme);
  }, [theme]);

  function toggleTheme() {
    setTheme((prev) => (prev === "light" ? "dark" : "light"));
  }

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
      setUploadError(
        "Could not reach the backend. Make sure FastAPI is running."
      );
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
      setAuthError(
        "Could not reach the backend. Make sure FastAPI is running."
      );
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
      setAuthError(
        "Could not reach the backend. Make sure FastAPI is running."
      );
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
      setUploadError(
        "Could not reach the backend. Make sure FastAPI is running."
      );
      console.error("Upload error:", err);
    } finally {
      setUploading(false);
    }
  }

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
      setUploadError(
        "Could not reach the backend. Make sure FastAPI is running."
      );
      console.error("URL upload error:", err);
    } finally {
      setUploading(false);
    }
  }

  // --- Document modal handlers ---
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
      setUploadError(
        "Could not reach the backend. Make sure FastAPI is running."
      );
      console.error("View document error:", err);
    } finally {
      setViewLoading(false);
    }
  }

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
      setUploadError(
        "Could not reach the backend. Make sure FastAPI is running."
      );
      console.error("Delete document error:", err);
    } finally {
      setDeleting(false);
    }
  }

  if (!token) {
    return (
      <AuthCard
        authMode={authMode}
        setAuthMode={setAuthMode}
        formUsername={formUsername}
        setFormUsername={setFormUsername}
        formPassword={formPassword}
        setFormPassword={setFormPassword}
        authError={authError}
        setAuthError={setAuthError}
        authLoading={authLoading}
        onAuthSubmit={handleAuthSubmit}
        onGuestLogin={handleGuestLogin}
      />
    );
  }

  return (
    <div className="app-shell">
      <Sidebar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        conversations={conversations}
        activeConversationId={activeConversationId}
        onNewChat={handleNewChat}
        onSelectConversation={handleSelectConversation}
        onDeleteConversation={handleDeleteConversation}
        isGuest={isGuest}
        username={username}
        theme={theme}
        onToggleTheme={toggleTheme}
        onLogout={handleLogout}
      />

      <main className="main-content">
        {activeTab === "chat" ? (
          <ChatPanel
            messages={messages}
            messagesLoading={messagesLoading}
            loading={loading}
            error={error}
            question={question}
            setQuestion={setQuestion}
            viewLoading={viewLoading}
            onAskSubmit={handleAskSubmit}
            onViewDocument={handleViewDocument}
          />
        ) : (
          <DocumentsPanel
            documents={documents}
            docsLoading={docsLoading}
            uploading={uploading}
            uploadMessage={uploadMessage}
            uploadError={uploadError}
            urlInput={urlInput}
            setUrlInput={setUrlInput}
            viewLoading={viewLoading}
            onUploadFile={uploadFile}
            onUrlSubmit={handleUrlSubmit}
            onViewDocument={handleViewDocument}
            onRequestDelete={setDocToDelete}
          />
        )}
      </main>

      <DocumentModals
        viewingDoc={viewingDoc}
        onCloseView={() => setViewingDoc(null)}
        docToDelete={docToDelete}
        deleting={deleting}
        onCancelDelete={() => setDocToDelete(null)}
        onConfirmDelete={confirmDeleteDocument}
      />
    </div>
  );
}

export default App;