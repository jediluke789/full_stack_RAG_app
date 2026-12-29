function DocumentModals({
  viewingDoc,
  onCloseView,
  docToDelete,
  deleting,
  onCancelDelete,
  onConfirmDelete,
}) {
  return (
    <>
      {viewingDoc && (
        <div className="modal-overlay" onClick={onCloseView}>
          <div
            className="modal-box modal-large"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <h2>{viewingDoc.title}</h2>
              <button
                type="button"
                className="modal-close-btn"
                onClick={onCloseView}
              >
                Close
              </button>
            </div>
            <pre className="doc-viewer-content">{viewingDoc.content}</pre>
          </div>
        </div>
      )}

      {docToDelete && (
        <div
          className="modal-overlay"
          onClick={() => !deleting && onCancelDelete()}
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
                onClick={onCancelDelete}
                disabled={deleting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="confirm-delete-btn"
                onClick={onConfirmDelete}
                disabled={deleting}
              >
                {deleting ? "Deleting..." : "Yes, Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export default DocumentModals;