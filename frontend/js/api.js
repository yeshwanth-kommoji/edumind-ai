/**
 * EduMind AI - Shared API Client
 * Attaches active Firebase ID token (or local dev verification token) to backend requests.
 */
(function (global) {
  const TOKEN_STORAGE_KEY = "edumind_auth_token";
  const USER_STORAGE_KEY = "edumind_user_profile";

  function getStoredToken() {
    return sessionStorage.getItem(TOKEN_STORAGE_KEY) || "";
  }

  function setStoredSession(token, user) {
    if (token) {
      sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    }
    if (user) {
      sessionStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
    }
  }

  function clearStoredSession() {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    sessionStorage.removeItem(USER_STORAGE_KEY);
  }

  function getStoredUser() {
    const raw = sessionStorage.getItem(USER_STORAGE_KEY);
    if (!raw) return null;
    try {
      return JSON.parse(raw);
    } catch {
      return null;
    }
  }

  async function request(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
      headers.set("Content-Type", "application/json");
    }

    const token = options.token || getStoredToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const response = await fetch(path, {
      ...options,
      headers,
    });

    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json")
      ? await response.json()
      : await response.text();

    if (!response.ok) {
      const message =
        typeof data === "object" && data && data.detail
          ? data.detail
          : `Request failed (${response.status})`;
      const err = new Error(message);
      err.status = response.status;
      err.payload = data;
      throw err;
    }

    return data;
  }

  global.EduMindAPI = {
    request,
    getStoredToken,
    setStoredSession,
    clearStoredSession,
    getStoredUser,
  };
})(window);
