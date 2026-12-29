function Sidebar({
  activeTab,
  setActiveTab,
  conversations,
  activeConversationId,
  onNewChat,
  onSelectConversation,
  onDeleteConversation,
  isGuest,
  username,
  theme,
  onToggleTheme,
  onLogout,
}) {
  return (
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
        <button type="button" className="new-chat-btn" onClick={onNewChat}>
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
                  onClick={() => onSelectConversation(convo.id)}
                  title={convo.title}
                >
                  {convo.title}
                </button>
                <button
                  type="button"
                  className="conversation-delete-btn"
                  onClick={() => onDeleteConversation(convo.id)}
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
        <button type="button" className="logout-btn" onClick={onToggleTheme}>
          {theme === "dark" ? "Light Mode" : "Dark Mode"}
        </button>
        <button type="button" className="logout-btn" onClick={onLogout}>
          {isGuest ? "Exit Guest" : "Log Out"}
        </button>
      </div>
    </aside>
  );
}

export default Sidebar;