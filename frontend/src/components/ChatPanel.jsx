import { useEffect, useRef } from "react";

function ChatPanel({
  messages,
  messagesLoading,
  loading,
  error,
  question,
  setQuestion,
  viewLoading,
  onAskSubmit,
  onViewDocument,
}) {
  const messagesEndRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  return (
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
                        onViewDocument(src.document_id)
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

      <form onSubmit={onAskSubmit} className="ask-form">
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
  );
}

export default ChatPanel;