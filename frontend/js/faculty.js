/**
 * EduMind AI - Faculty Dashboard & Multi-Page Controller
 */
(function (global) {
  const { escapeHtml, masteryBadgeClass, renderConceptBarChart } = global.EduMindCharts;

  function setupShellNavigation() {
    const sidebar = document.getElementById("sidebar");
    const menuToggle = document.getElementById("menu-toggle");
    if (menuToggle && sidebar) {
      menuToggle.addEventListener("click", () => sidebar.classList.toggle("open"));
    }
    const signOutBtn = document.getElementById("signout-btn");
    if (signOutBtn) {
      signOutBtn.addEventListener("click", () => global.EduMindAuth.signOut());
    }
  }

  async function populateAssessmentSelector(selectEl, initialId) {
    const assessments = await global.EduMindAPI.request("/api/assessments");
    if (!assessments.length) {
      selectEl.innerHTML = '<option value="">No assessments uploaded yet</option>';
      return [];
    }
    selectEl.innerHTML = assessments
      .map(
        (a) =>
          `<option value="${escapeHtml(a.assessment_id)}">${escapeHtml(a.title)} (${escapeHtml(
            a.assessment_id
          )} · ${a.total_students} students)</option>`
      )
      .join("");
    if (initialId && assessments.some((a) => a.assessment_id === initialId)) {
      selectEl.value = initialId;
    }
    return assessments;
  }

  async function initOverviewPage() {
    const overview = await global.EduMindAPI.request("/api/analytics/overview");
    document.getElementById("kpi-students").textContent = String(overview.total_students);
    document.getElementById("kpi-assessments").textContent = String(overview.total_assessments);
    document.getElementById("kpi-accuracy").textContent =
      overview.overall_class_accuracy !== null ? `${overview.overall_class_accuracy}%` : "--%";
    document.getElementById("kpi-weak").textContent = String(overview.weak_concepts_count);

    renderConceptBarChart(document.getElementById("overview-concept-chart"), overview.concept_metrics);

    const tbody = document.getElementById("recent-assessments-body");
    if (!overview.recent_assessments.length) {
      tbody.innerHTML =
        '<tr><td colspan="5" class="empty-state">No assessments uploaded yet. Go to Assessment Upload to load the DBMS dataset.</td></tr>';
      return;
    }
    tbody.innerHTML = overview.recent_assessments
      .map(
        (a) => `
        <tr>
          <td><strong>${escapeHtml(a.title)}</strong><br><small style="color:var(--text-muted)">${escapeHtml(a.assessment_id)}</small></td>
          <td>${escapeHtml(a.class_id)}</td>
          <td>${a.total_students}</td>
          <td><strong>${a.overall_accuracy}%</strong></td>
          <td><a class="btn btn-secondary btn-sm" href="/faculty/analytics.html?assessment=${encodeURIComponent(
            a.assessment_id
          )}">Inspect</a></td>
        </tr>
      `
      )
      .join("");
  }

  async function renderHistoryTable() {
    const tbody = document.getElementById("history-table-body");
    if (!tbody) return;
    const list = await global.EduMindAPI.request("/api/assessments");
    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-state">No assessments uploaded yet.</td></tr>';
      return;
    }
    tbody.innerHTML = list
      .map(
        (a) => `
        <tr>
          <td><strong>${escapeHtml(a.assessment_id)}</strong></td>
          <td>${escapeHtml(a.title)}</td>
          <td>${escapeHtml(a.class_id)}</td>
          <td>${a.total_students}</td>
          <td>${a.total_questions}</td>
          <td><strong>${a.overall_accuracy}%</strong></td>
          <td>
            <a class="btn btn-secondary btn-sm" href="/faculty/analytics.html?assessment=${encodeURIComponent(
              a.assessment_id
            )}">Analytics</a>
            <a class="btn btn-secondary btn-sm" href="/faculty/learning-gaps.html?assessment=${encodeURIComponent(
              a.assessment_id
            )}">Gaps</a>
          </td>
        </tr>
      `
      )
      .join("");
  }

  async function initUploadPage() {
    const form = document.getElementById("csv-upload-form");
    const statusBox = document.getElementById("upload-status");
    const sampleBtn = document.getElementById("upload-sample-btn");
    const submitBtn = document.getElementById("upload-submit-btn");

    function showStatus(msg, type) {
      statusBox.textContent = msg;
      statusBox.className = `alert alert-${type}`;
      statusBox.classList.remove("hidden");
    }

    async function performUpload(formData) {
      submitBtn.disabled = true;
      sampleBtn.disabled = true;
      try {
        const summary = await global.EduMindAPI.request("/api/assessments/upload", {
          method: "POST",
          body: formData,
        });
        showStatus(
          `Uploaded '${summary.title}' (${summary.assessment_id}): ${summary.total_rows} rows across ${summary.total_students} students. Overall accuracy: ${summary.overall_accuracy}%. Weak concepts detected: ${summary.weak_concept_count}. Stored at ${summary.file_path}.`,
          "success"
        );
        await renderHistoryTable();
      } catch (err) {
        showStatus(err.message || "CSV upload failed.", "error");
      } finally {
        submitBtn.disabled = false;
        sampleBtn.disabled = false;
      }
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fileInput = document.getElementById("csv-file-input");
      if (!fileInput.files || !fileInput.files[0]) {
        showStatus("Please select a .csv file first.", "warn");
        return;
      }
      const fd = new FormData();
      fd.append("file", fileInput.files[0]);
      fd.append("title", document.getElementById("assessment-title").value.trim() || "DBMS Assessment");
      fd.append("class_id", document.getElementById("assessment-class").value.trim() || "DBMS-101");
      const customId = document.getElementById("assessment-id-input").value.trim();
      if (customId) fd.append("assessment_id", customId);
      await performUpload(fd);
    });

    sampleBtn.addEventListener("click", async () => {
      showStatus("Fetching synthetic DBMS dataset (25 students, 6 concepts)...", "info");
      try {
        const token = global.EduMindAPI.getStoredToken();
        const resp = await fetch("/api/assessments/sample-csv", {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!resp.ok) throw new Error("Unable to fetch sample DBMS CSV.");
        const blob = await resp.blob();
        const fd = new FormData();
        fd.append("file", new File([blob], "dbms_assessment.csv", { type: "text/csv" }));
        fd.append("title", "DBMS Mid-Term Assessment (Synthetic Demo)");
        fd.append("class_id", "DBMS-101");
        await performUpload(fd);
      } catch (err) {
        showStatus(err.message, "error");
      }
    });

    await renderHistoryTable();
  }

  async function initAnalyticsPage() {
    const select = document.getElementById("assessment-select");
    const params = new URLSearchParams(global.location.search);
    const assessments = await populateAssessmentSelector(select, params.get("assessment"));

    async function load(id) {
      if (!id) return;
      const data = await global.EduMindAPI.request(`/api/analytics/class/${encodeURIComponent(id)}`);
      document.getElementById("cls-accuracy").textContent = `${data.overall_accuracy}%`;
      document.getElementById("cls-students").textContent = String(data.assessment.total_students);
      document.getElementById("cls-strong").textContent = String(data.strong_concepts.length);
      document.getElementById("cls-weak").textContent = String(data.weak_concepts.length);

      renderConceptBarChart(document.getElementById("concept-chart"), data.concept_metrics);

      const stuBody = document.getElementById("student-metrics-body");
      stuBody.innerHTML = data.student_metrics
        .map(
          (s) => `
          <tr>
            <td><strong>${escapeHtml(s.student_id)}</strong></td>
            <td>${s.correct_attempts} / ${s.total_attempts}</td>
            <td><strong>${s.accuracy}%</strong></td>
            <td><span class="badge ${masteryBadgeClass(s.mastery_level)}">${escapeHtml(
            s.mastery_level
          )}</span></td>
            <td>${
              s.weak_concepts.length
                ? s.weak_concepts
                    .map((c) => `<span class="badge badge-weak">${escapeHtml(c)}</span>`)
                    .join(" ")
                : '<span style="color:var(--text-muted)">None</span>'
            }</td>
          </tr>
        `
        )
        .join("");
    }

    select.addEventListener("change", () => load(select.value));
    if (assessments.length) await load(select.value);
  }

  async function initLearningGapsPage() {
    const select = document.getElementById("assessment-select");
    const params = new URLSearchParams(global.location.search);
    const assessments = await populateAssessmentSelector(select, params.get("assessment"));

    async function load(id) {
      if (!id) return;
      const data = await global.EduMindAPI.request(`/api/analytics/gaps/${encodeURIComponent(id)}`);

      renderConceptBarChart(document.getElementById("weak-concepts-chart"), data.weak_concepts);
      renderConceptBarChart(
        document.getElementById("needs-concepts-chart"),
        data.needs_improvement_concepts
      );

      const supportBody = document.getElementById("support-students-body");
      if (!data.students_needing_support.length) {
        supportBody.innerHTML =
          '<tr><td colspan="4" class="empty-state">No students fall below the 70% threshold.</td></tr>';
        return;
      }
      supportBody.innerHTML = data.students_needing_support
        .map(
          (s) => `
          <tr>
            <td><strong>${escapeHtml(s.student_id)}</strong></td>
            <td><strong>${s.accuracy}%</strong></td>
            <td><span class="badge ${masteryBadgeClass(s.mastery_level)}">${escapeHtml(
            s.mastery_level
          )}</span></td>
            <td>${s.weak_concepts
              .map((c) => `<span class="badge badge-weak">${escapeHtml(c)}</span>`)
              .join(" ")}</td>
          </tr>
        `
        )
        .join("");
    }

    select.addEventListener("change", () => load(select.value));
    if (assessments.length) await load(select.value);
  }

  async function initErrorAnalysisPage() {
    const select = document.getElementById("assessment-select");
    const params = new URLSearchParams(global.location.search);
    const assessments = await populateAssessmentSelector(select, params.get("assessment"));

    async function load(id) {
      if (!id) return;
      const data = await global.EduMindAPI.request(`/api/analytics/errors/${encodeURIComponent(id)}`);
      const tbody = document.getElementById("error-patterns-body");
      if (!data.patterns.length) {
        tbody.innerHTML =
          '<tr><td colspan="6" class="empty-state">No recurring incorrect answers detected.</td></tr>';
        return;
      }
      tbody.innerHTML = data.patterns
        .map(
          (p) => `
          <tr>
            <td><strong>${escapeHtml(p.question_id)}</strong><br><span class="badge badge-weak">${escapeHtml(
            p.concept
          )}</span></td>
            <td>${escapeHtml(p.question_text)}</td>
            <td><span class="badge badge-weak">${escapeHtml(p.incorrect_answer)}</span></td>
            <td><span class="badge badge-strong">${escapeHtml(p.correct_answer)}</span></td>
            <td><strong>${p.incorrect_count}</strong> / ${p.total_question_attempts} (${p.error_rate}%)</td>
            <td>
              <a class="btn btn-primary btn-sm" href="/faculty/ai-insights.html?assessment=${encodeURIComponent(
                id
              )}&concept=${encodeURIComponent(p.concept)}">Analyse with Gemini</a>
            </td>
          </tr>
        `
        )
        .join("");
    }

    select.addEventListener("change", () => load(select.value));
    if (assessments.length) await load(select.value);
  }

  async function initAiInsightsPage() {
    const select = document.getElementById("assessment-select");
    const conceptSelect = document.getElementById("concept-select");
    const generateBtn = document.getElementById("generate-insight-btn");
    const alertBox = document.getElementById("ai-status-alert");
    const container = document.getElementById("insights-container");
    const params = new URLSearchParams(global.location.search);
    const assessments = await populateAssessmentSelector(select, params.get("assessment"));

    function showAlert(msg, type) {
      alertBox.textContent = msg;
      alertBox.className = `alert alert-${type}`;
      alertBox.classList.remove("hidden");
    }

    async function loadAssessmentContext(id) {
      if (!id) return;
      const cls = await global.EduMindAPI.request(`/api/analytics/class/${encodeURIComponent(id)}`);
      conceptSelect.innerHTML = cls.concept_metrics
        .map(
          (c) =>
            `<option value="${escapeHtml(c.concept)}">${escapeHtml(c.concept)} (${c.accuracy}% · ${
              c.mastery_level
            })</option>`
        )
        .join("");
      const preConcept = params.get("concept");
      if (preConcept && cls.concept_metrics.some((c) => c.concept === preConcept)) {
        conceptSelect.value = preConcept;
      }

      const saved = await global.EduMindAPI.request(`/api/ai/insights/${encodeURIComponent(id)}`);
      if (!saved.length) {
        container.innerHTML =
          '<div class="empty-state">No Gemini insights generated for this assessment yet. Choose a concept above and click "Generate Misconception Analysis".</div>';
        return;
      }
      container.innerHTML = `<div class="insight-grid">${saved
        .map(
          (ins) => `
          <article class="card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.6rem;">
              <h3 class="card-title" style="margin:0;">${escapeHtml(ins.concept)}</h3>
              <span class="badge ${ins.accuracy < 50 ? "badge-weak" : "badge-needs"}">${ins.accuracy}% Accuracy</span>
            </div>
            <p style="font-size:0.86rem; margin:0 0 0.5rem;"><strong>Possible Misconception:</strong> ${escapeHtml(ins.possible_misconception)}</p>
            <p style="font-size:0.86rem; margin:0 0 0.5rem;"><strong>Supporting Evidence:</strong> ${escapeHtml(ins.supporting_evidence)}</p>
            <p style="font-size:0.86rem; margin:0 0 0.5rem;"><strong>Teaching Recommendation:</strong> ${escapeHtml(ins.teaching_recommendation)}</p>
            <p style="font-size:0.86rem; margin:0 0 0.5rem;"><strong>Classroom Activity:</strong> ${escapeHtml(ins.classroom_activity)}</p>
            <p style="font-size:0.86rem; margin:0;"><strong>Follow-Up Exercise:</strong> ${escapeHtml(ins.follow_up_exercise)}</p>
          </article>
        `
        )
        .join("")}</div>`;
    }

    generateBtn.addEventListener("click", async () => {
      const assessmentId = select.value;
      const concept = conceptSelect.value;
      if (!assessmentId || !concept) return;
      generateBtn.disabled = true;
      showAlert(`Sending verified statistics for '${concept}' to Gemini AI...`, "info");
      try {
        await global.EduMindAPI.request("/api/ai/analyse", {
          method: "POST",
          body: JSON.stringify({ assessment_id: assessmentId, concept }),
        });
        showAlert(`Gemini misconception analysis saved for '${concept}'.`, "success");
        await loadAssessmentContext(assessmentId);
      } catch (err) {
        showAlert(err.message || "Gemini analysis failed.", err.status === 503 ? "warn" : "error");
      } finally {
        generateBtn.disabled = false;
      }
    });

    select.addEventListener("change", () => loadAssessmentContext(select.value));
    if (assessments.length) await loadAssessmentContext(select.value);
  }

  async function init() {
    setupShellNavigation();
    const session = await global.EduMindAuth.requireAuthRole("faculty");
    if (!session) return;

    document.getElementById("user-name").textContent = session.user.name;
    document.getElementById("user-email").textContent = session.user.email;
    const badge = document.getElementById("auth-mode-badge");
    if (badge) {
      badge.textContent = session.auth_mode === "firebase" ? "Firebase Auth" : "Local Dev Mode";
    }

    const page = document.body.dataset.page || "overview";
    if (page === "overview") await initOverviewPage();
    else if (page === "upload") await initUploadPage();
    else if (page === "analytics") await initAnalyticsPage();
    else if (page === "learning-gaps") await initLearningGapsPage();
    else if (page === "error-analysis") await initErrorAnalysisPage();
    else if (page === "ai-insights") await initAiInsightsPage();
  }

  document.addEventListener("DOMContentLoaded", init);
})(window);
