import { useRef, useState } from "react";
import { formatFileSize } from "../api";

function DocumentsPanel({
  documents,
  docsLoading,
  uploading,
  uploadMessage,
  uploadError,
  urlInput,
  setUrlInput,
  viewLoading,
  onUploadFile,
  onUrlSubmit,
  onViewDocument,
  onRequestDelete,
}) {
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef(null);

  async function handleFileChange(e) {
    const file = e.target.files?.[0];
    await onUploadFile(file);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  function handleDragOver(e) {
    e.preventDefault();
    setIsDragging(true);
  }

  function handleDragLeave(e) {
    e.preventDefault();
    setIsDragging(false);
  }

  async function handleDrop(e) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    await onUploadFile(file);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  return (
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
          Supported formats: .pdf, .csv, .md, .txt, .png, .jpg, .jpeg, .webp
        </p>
      </div>

      <form onSubmit={onUrlSubmit} className="url-form">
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
            No documents uploaded yet. Upload one above to start searching it!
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
                    onClick={() => onViewDocument(doc.id)}
                    disabled={viewLoading}
                  >
                    View
                  </button>
                  <button
                    type="button"
                    className="delete-btn"
                    onClick={() => onRequestDelete(doc)}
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
  );
}

export default DocumentsPanel;