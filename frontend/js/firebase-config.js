/**
 * EduMind AI - Firebase Client Configuration Loader
 * Fetches safe public Firebase Web SDK configuration from /api/auth/client-config.
 * Never store private service account credentials or Gemini API keys here.
 */
(function (global) {
  let cachedConfig = null;
  let firebaseAuthInstance = null;

  async function loadClientConfig() {
    if (cachedConfig) return cachedConfig;
    cachedConfig = await global.EduMindAPI.request("/api/auth/client-config");
    return cachedConfig;
  }

  async function initFirebase() {
    const config = await loadClientConfig();
    if (!config.firebase_configured || !config.firebase_config || !config.firebase_config.apiKey) {
      return { config, auth: null };
    }

    if (typeof global.firebase === "undefined") {
      throw new Error("Firebase Web SDK failed to load.");
    }

    if (!global.firebase.apps.length) {
      global.firebase.initializeApp(config.firebase_config);
    }
    firebaseAuthInstance = global.firebase.auth();
    return { config, auth: firebaseAuthInstance };
  }

  function getFirebaseAuth() {
    return firebaseAuthInstance;
  }

  global.EduMindFirebase = {
    loadClientConfig,
    initFirebase,
    getFirebaseAuth,
  };
})(window);
