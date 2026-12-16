/**
 * EduMind AI - Authentication, Registration, and Role-Based Navigation
 */
(function (global) {
  function redirectToDashboard(role) {
    const target = role === "faculty" ? "/faculty/dashboard.html" : "/student/dashboard.html";
    global.location.replace(target);
  }

  async function refreshFirebaseTokenIfAvailable() {
    try {
      const { auth } = await global.EduMindFirebase.initFirebase();
      if (auth && auth.currentUser) {
        const freshToken = await auth.currentUser.getIdToken();
        const existingUser = global.EduMindAPI.getStoredUser();
        global.EduMindAPI.setStoredSession(freshToken, existingUser);
        return freshToken;
      }
    } catch {
      // Fallback to stored token when Firebase SDK isn't active
    }
    return global.EduMindAPI.getStoredToken();
  }

  async function signOut() {
    global.EduMindAPI.clearStoredSession();
    try {
      const { auth } = await global.EduMindFirebase.initFirebase();
      if (auth && auth.currentUser) {
        await auth.signOut();
      }
    } catch {
      // Ignore if Firebase SDK wasn't initialized
    }
    global.location.replace("/login.html");
  }

  async function requireAuthRole(expectedRole) {
    await refreshFirebaseTokenIfAvailable();
    const token = global.EduMindAPI.getStoredToken();
    if (!token) {
      global.location.replace("/login.html");
      return null;
    }

    try {
      const session = await global.EduMindAPI.request("/api/auth/session", {
        method: "POST",
      });
      global.EduMindAPI.setStoredSession(token, session.user);

      if (expectedRole && session.user.role !== expectedRole) {
        redirectToDashboard(session.user.role);
        return null;
      }
      return session;
    } catch {
      global.EduMindAPI.clearStoredSession();
      global.location.replace("/login.html");
      return null;
    }
  }

  async function exchangeTokenForSession(idToken, registrationPayload) {
    try {
      const session = await global.EduMindAPI.request("/api/auth/session", {
        method: "POST",
        token: idToken,
      });
      global.EduMindAPI.setStoredSession(idToken, session.user);
      return { status: "ok", session };
    } catch (err) {
      if (err.status === 404 && registrationPayload) {
        const session = await global.EduMindAPI.request("/api/auth/register", {
          method: "POST",
          token: idToken,
          body: JSON.stringify(registrationPayload),
        });
        global.EduMindAPI.setStoredSession(idToken, session.user);
        return { status: "ok", session };
      }
      if (err.status === 404) {
        return { status: "needs_profile", idToken };
      }
      throw err;
    }
  }

  function initLoginPage() {
    const statusAlert = document.getElementById("auth-status-alert");
    const tabSignIn = document.getElementById("tab-signin");
    const tabSignUp = document.getElementById("tab-signup");
    const authForm = document.getElementById("auth-form");
    const nameGroup = document.getElementById("name-group");
    const roleGroup = document.getElementById("role-group");
    const studentIdGroup = document.getElementById("student-id-group");
    const submitBtn = document.getElementById("auth-submit-btn");
    const googleBtn = document.getElementById("google-signin-btn");
    const firebasePanel = document.getElementById("firebase-auth-panel");
    const devPanel = document.getElementById("dev-auth-panel");
    const devForm = document.getElementById("dev-login-form");
    const devFacultyPreset = document.getElementById("dev-preset-faculty");
    const devStudentPreset = document.getElementById("dev-preset-student");
    const profileModal = document.getElementById("profile-completion-panel");
    const profileForm = document.getElementById("profile-completion-form");

    let mode = "signin";
    let pendingGoogleToken = null;
    let firebaseAuth = null;

    function showAlert(message, type = "info") {
      statusAlert.textContent = message;
      statusAlert.className = `alert alert-${type}`;
      statusAlert.classList.remove("hidden");
    }

    function hideAlert() {
      statusAlert.classList.add("hidden");
    }

    function selectedRole(container) {
      const checked = container.querySelector('input[name="role"]:checked');
      return checked ? checked.value : "student";
    }

    function bindRoleCards(container, studentFieldWrap) {
      const options = container.querySelectorAll(".role-option");
      options.forEach((opt) => {
        opt.addEventListener("click", () => {
          options.forEach((o) => o.classList.remove("selected"));
          opt.classList.add("selected");
          const input = opt.querySelector("input");
          if (input) input.checked = true;
          if (studentFieldWrap) {
            studentFieldWrap.classList.toggle("hidden", input.value !== "student");
          }
        });
      });
    }

    bindRoleCards(roleGroup, studentIdGroup);
    if (profileForm) {
      bindRoleCards(
        document.getElementById("profile-role-group"),
        document.getElementById("profile-student-id-group")
      );
    }

    function setMode(nextMode) {
      mode = nextMode;
      hideAlert();
      const isSignUp = mode === "signup";
      tabSignIn.classList.toggle("active", !isSignUp);
      tabSignUp.classList.toggle("active", isSignUp);
      nameGroup.classList.toggle("hidden", !isSignUp);
      roleGroup.classList.toggle("hidden", !isSignUp);
      if (isSignUp) {
        studentIdGroup.classList.toggle("hidden", selectedRole(roleGroup) !== "student");
      } else {
        studentIdGroup.classList.add("hidden");
      }
      submitBtn.textContent = isSignUp ? "Create Account" : "Sign In with Email";
    }

    tabSignIn.addEventListener("click", () => setMode("signin"));
    tabSignUp.addEventListener("click", () => setMode("signup"));
    setMode("signin");

    // Check existing session first
    const existingToken = global.EduMindAPI.getStoredToken();
    if (existingToken) {
      global.EduMindAPI.request("/api/auth/session", { method: "POST" })
        .then((session) => redirectToDashboard(session.user.role))
        .catch(() => global.EduMindAPI.clearStoredSession());
    }

    global.EduMindFirebase.initFirebase()
      .then(({ config, auth }) => {
        firebaseAuth = auth;
        if (config.firebase_configured && auth) {
          firebasePanel.classList.remove("hidden");
          devPanel.classList.add("hidden");
        } else if (config.dev_auth_enabled) {
          firebasePanel.classList.add("hidden");
          devPanel.classList.remove("hidden");
          showAlert(
            "Firebase credentials are not configured yet. Local Dev Verification Mode is active so you can test Faculty and Student authentication flows.",
            "warn"
          );
        } else {
          firebasePanel.classList.remove("hidden");
          submitBtn.disabled = true;
          googleBtn.disabled = true;
          showAlert(
            "Firebase Authentication is not configured. Populate .env with your Firebase project settings to enable login.",
            "warn"
          );
        }
      })
      .catch((err) => {
        showAlert(err.message || "Unable to load authentication configuration.", "error");
      });

    authForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      hideAlert();
      if (!firebaseAuth) {
        showAlert("Firebase Authentication is not initialized.", "error");
        return;
      }

      const email = document.getElementById("auth-email").value.trim();
      const password = document.getElementById("auth-password").value;
      const name = document.getElementById("auth-name").value.trim();
      const role = selectedRole(roleGroup);
      const studentId = document.getElementById("auth-student-id").value.trim();

      submitBtn.disabled = true;
      try {
        let cred;
        if (mode === "signup") {
          if (name.length < 2) {
            throw new Error("Please enter your full name (at least 2 characters).");
          }
          cred = await firebaseAuth.createUserWithEmailAndPassword(email, password);
          await cred.user.updateProfile({ displayName: name });
        } else {
          cred = await firebaseAuth.signInWithEmailAndPassword(email, password);
        }

        const idToken = await cred.user.getIdToken();
        const regPayload =
          mode === "signup"
            ? { name, role, student_id: role === "student" ? studentId || null : null }
            : null;

        const result = await exchangeTokenForSession(idToken, regPayload);
        if (result.status === "needs_profile") {
          pendingGoogleToken = idToken;
          document.getElementById("profile-name").value = cred.user.displayName || "";
          firebasePanel.classList.add("hidden");
          profileModal.classList.remove("hidden");
          showAlert("Account verified. Select your role to finish setup.", "info");
          return;
        }
        redirectToDashboard(result.session.user.role);
      } catch (err) {
        showAlert(err.message || "Authentication failed.", "error");
      } finally {
        submitBtn.disabled = false;
      }
    });

    googleBtn.addEventListener("click", async () => {
      hideAlert();
      if (!firebaseAuth) return;
      googleBtn.disabled = true;
      try {
        const provider = new global.firebase.auth.GoogleAuthProvider();
        const cred = await firebaseAuth.signInWithPopup(provider);
        const idToken = await cred.user.getIdToken();
        const result = await exchangeTokenForSession(idToken, null);
        if (result.status === "needs_profile") {
          pendingGoogleToken = idToken;
          document.getElementById("profile-name").value = cred.user.displayName || "";
          firebasePanel.classList.add("hidden");
          profileModal.classList.remove("hidden");
          showAlert("Select your role to complete your EduMind AI profile.", "info");
          return;
        }
        redirectToDashboard(result.session.user.role);
      } catch (err) {
        showAlert(err.message || "Google Sign-In failed.", "error");
      } finally {
        googleBtn.disabled = false;
      }
    });

    if (profileForm) {
      profileForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!pendingGoogleToken) return;
        const name = document.getElementById("profile-name").value.trim();
        const role = selectedRole(document.getElementById("profile-role-group"));
        const studentId = document.getElementById("profile-student-id").value.trim();

        const session = await global.EduMindAPI.request("/api/auth/register", {
          method: "POST",
          token: pendingGoogleToken,
          body: JSON.stringify({
            name,
            role,
            student_id: role === "student" ? studentId || null : null,
          }),
        });
        global.EduMindAPI.setStoredSession(pendingGoogleToken, session.user);
        redirectToDashboard(session.user.role);
      });
    }

    async function runDevLogin(payload) {
      hideAlert();
      const data = await global.EduMindAPI.request("/api/auth/dev-login", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      global.EduMindAPI.setStoredSession(data.token, data.user);
      redirectToDashboard(data.user.role);
    }

    if (devForm) {
      bindRoleCards(
        document.getElementById("dev-role-group"),
        document.getElementById("dev-student-id-group")
      );
      devForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          const role = selectedRole(document.getElementById("dev-role-group"));
          await runDevLogin({
            name: document.getElementById("dev-name").value.trim(),
            email: document.getElementById("dev-email").value.trim(),
            role,
            student_id:
              role === "student" ? document.getElementById("dev-student-id").value.trim() || null : null,
          });
        } catch (err) {
          showAlert(err.message || "Dev login failed.", "error");
        }
      });
    }

    if (devFacultyPreset) {
      devFacultyPreset.addEventListener("click", () =>
        runDevLogin({
          name: "Prof. Ananya Rao",
          email: "ananya.rao@edumind.demo",
          role: "faculty",
        }).catch((err) => showAlert(err.message, "error"))
      );
    }

    if (devStudentPreset) {
      devStudentPreset.addEventListener("click", () =>
        runDevLogin({
          name: "Aarav Sharma",
          email: "aarav.s001@edumind.demo",
          role: "student",
          student_id: "S001",
        }).catch((err) => showAlert(err.message, "error"))
      );
    }
  }

  global.EduMindAuth = {
    requireAuthRole,
    signOut,
    initLoginPage,
  };
})(window);
