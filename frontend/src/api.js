export const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

export function formatFileSize(bytes) {
  if (bytes == null) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export async function getErrorMessage(response, fallback) {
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