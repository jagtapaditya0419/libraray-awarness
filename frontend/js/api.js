/**
 * Shared HTTP client and HTML/URL sanitization helpers.
 */

export function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function safeUrl(url) {
  if (!url) return "#";
  try {
    const parsed = new URL(String(url), window.location.origin);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
  } catch {
    return "#";
  }
  return "#";
}

export async function apiRequest(path, options = {}) {
  const token = sessionStorage.getItem("vidyasetu_token");
  const authHeader = token ? { Authorization: `Bearer ${token}` } : {};
  const config = {
    headers: {
      "Content-Type": "application/json",
      ...authHeader,
      ...(options.headers || {}),
    },
    ...options,
  };

  const response = await fetch(path, config);
  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!response.ok) {
    const message = (data && (data.detail || data.message)) || `HTTP ${response.status}`;
    throw new Error(message);
  }
  return data;
}
