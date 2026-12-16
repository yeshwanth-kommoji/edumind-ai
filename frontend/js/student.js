/**
 * EduMind AI - Student Dashboard & Multi-Page Controller
 */
(function (global) {
  const {
    escapeHtml,
    masteryBadgeClass,
    renderConceptBarChart,
    renderProgressComparisonChart,
  } = global.EduMindCharts;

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

  async function populateConceptSelect(selectEl, initialConcept) {
    const data = await global.EduMindAPI.request("/api/student/gaps");
    const concepts = data.concepts || [];
    if (!concepts.length) {
      selectEl.innerHTML = '<option value="SQL Joins">SQL Joins (Default DBMS Topic)</option>';
      return [];
    }
    selectEl.innerHTML = concepts
      .map(
        (c) =>
          `<option value="${escapeHtml(c.concept)}">${escapeHtml(c.concept)} (${c.accuracy}% · ${
            c.mastery_level
          })</option>`
      )
      .join("");
    if (initialConcept && concepts.some((c) => c.concept === initialConcept)) {
      selectEl.value = initialConcept;
    }
    return concepts;
  }

  async function initOverviewPage() {
    const data = await global.EduMindAPI.request("/api/student/gaps");
    document.getElementById("stu-overall").textContent =
      data.overall_accuracy !== null ? `${data.overall_accuracy}%` : "--%";
    document.getElementById("stu-strong").textContent = String(data.strong_concepts.length);
    document.getElementById("stu-weak").textContent = String(data.weak_concepts.length);
    document.getElementById("stu-quizzes").textContent = String(data.recent_attempts.length);

    renderConceptBarChart(document.getElementById("student-concept-chart"), data.concepts);

    const tbody = document.getElementById("recent-attempts-body");
    if (!data.recent_attempts.length) {
      tbody.innerHTML =
        '<tr><td colspan="4" class="empty-state">No practice quizzes attempted yet. Open Practice Module to begin!</td></tr>';
      return;
    }
    tbody.innerHTML = data.recent_attempts
      .map(
        (a) => `
        <tr>
          <td><strong>${escapeHtml(a.concept)}</strong></td>
          <td>${a.correct_count} / ${a.total_questions}</td>
          <td><strong>${a.score}%</strong></td>
          <td>${escapeHtml(new Date(a.submitted_at).toLocaleString())}</td>
        </tr>
      `
      )
      .join("");
  }

  async function initLearningGapsPage() {
    const data = await global.EduMindAPI.request("/api/student/gaps");
    renderConceptBarChart(document.getElementById("gaps-chart"), data.concepts);

    const container = document.getElementById("gap-cards-container");
    const priorityConcepts = [...data.weak_concepts, ...data.needs_improvement_concepts];
    if (!priorityConcepts.length) {
      container.innerHTML =
        '<div class="card empty-state">No weak concepts detected yet. Ask your faculty to upload an assessment CSV, or explore Learn &amp; Practice directly.</div>';
      return;
    }

    container.innerHTML = `<div class="insight-grid">${priorityConcepts
      .map(
        (c) => `
        <article class="card">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.5rem;">
            <h3 class="card-title" style="margin:0;">${escapeHtml(c.concept)}</h3>
            <span class="badge ${masteryBadgeClass(c.mastery_level)}">${c.accuracy}% · ${escapeHtml(
          c.mastery_level
        )}</span>
          </div>
          <p class="card-subtitle">
            You answered ${c.correct_attempts} out of ${c.total_attempts} questions correctly. Focusing on
            this concept will close your learning gap.
          </p>
          <div class="cta-row">
            <a class="btn btn-primary btn-sm" href="/student/learn.html?concept=${encodeURIComponent(
              c.concept
            )}">Learn Concept</a>
            <a class="btn btn-accent btn-sm" href="/student/practice.html?concept=${encodeURIComponent(
              c.concept
            )}">Practise Quiz</a>
          </div>
        </article>
      `
      )
      .join("")}</div>`;
  }

  async function initLearnPage() {
    const select = document.getElementById("learn-concept-select");
    const btn = document.getElementById("explain-btn");
    const alertBox = document.getElementById("learn-alert");
    const output = document.getElementById("learn-output");

    const params = new URLSearchParams(global.location.search);
    await populateConceptSelect(select, params.get("concept"));

    function showAlert(msg, type) {
      alertBox.textContent = msg;
      alertBox.className = `alert alert-${type}`;
      alertBox.classList.remove("hidden");
    }

    btn.addEventListener("click", async () => {
      const concept = select.value;
      btn.disabled = true;
      showAlert(`Generating Gemini explanation for '${concept}'...`, "info");
      try {
        const exp = await global.EduMindAPI.request("/api/ai/explain", {
          method: "POST",
          body: JSON.stringify({ concept }),
        });
        alertBox.classList.add("hidden");
        output.innerHTML = `
          <article class="card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.75rem;">
              <h2 class="card-title" style="margin:0;">${escapeHtml(exp.concept)}</h2>
              <a class="btn btn-accent btn-sm" href="/student/practice.html?concept=${encodeURIComponent(
                exp.concept
              )}">Practise This Concept</a>
            </div>
            <p>${escapeHtml(exp.simple_explanation)}</p>

            <h3>Step-by-Step Guide</h3>
            <ol>${exp.step_by_step.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ol>

            <h3>Practical Examples</h3>
            <ul>${exp.practical_examples.map((ex) => `<li>${escapeHtml(ex)}</li>`).join("")}</ul>

            <h3>Solved Problems</h3>
            ${exp.solved_problems
              .map(
                (sp) => `
                <div class="quiz-question-card">
                  <strong>Problem:</strong> ${escapeHtml(sp.problem)}
                  <ol style="margin:0.5rem 0;">${sp.solution_steps
                    .map((st) => `<li>${escapeHtml(st)}</li>`)
                    .join("")}</ol>
                  <strong>Answer:</strong> <code>${escapeHtml(sp.final_answer)}</code>
                </div>
              `
              )
              .join("")}

            <h3>Common Mistakes to Avoid</h3>
            <ul>${exp.common_mistakes.map((m) => `<li>${escapeHtml(m)}</li>`).join("")}</ul>
          </article>
        `;
      } catch (err) {
        showAlert(err.message || "Unable to generate concept explanation.", err.status === 503 ? "warn" : "error");
      } finally {
        btn.disabled = false;
      }
    });
  }

  async function initPracticePage() {
    const select = document.getElementById("practice-concept-select");
    const countSelect = document.getElementById("practice-count");
    const diffSelect = document.getElementById("practice-difficulty");
    const genBtn = document.getElementById("generate-quiz-btn");
    const alertBox = document.getElementById("practice-alert");
    const quizContainer = document.getElementById("quiz-container");
    const resultContainer = document.getElementById("quiz-result-container");

    const params = new URLSearchParams(global.location.search);
    await populateConceptSelect(select, params.get("concept"));

    let activeQuiz = null;

    function showAlert(msg, type) {
      alertBox.textContent = msg;
      alertBox.className = `alert alert-${type}`;
      alertBox.classList.remove("hidden");
    }

    genBtn.addEventListener("click", async () => {
      genBtn.disabled = true;
      resultContainer.innerHTML = "";
      showAlert(`Generating ${countSelect.value} targeted questions for '${select.value}' with Gemini...`, "info");
      try {
        activeQuiz = await global.EduMindAPI.request("/api/practice/generate", {
          method: "POST",
          body: JSON.stringify({
            concept: select.value,
            num_questions: Number(countSelect.value),
            difficulty: diffSelect.value,
          }),
        });
        alertBox.classList.add("hidden");
        quizContainer.innerHTML = `
          <form id="active-quiz-form" class="card">
            <h2 class="card-title">${escapeHtml(activeQuiz.concept)} – Targeted Practice (${escapeHtml(
          activeQuiz.difficulty
        )})</h2>
            <p class="card-subtitle">Answer all ${activeQuiz.questions.length} questions and submit for immediate feedback.</p>
            ${activeQuiz.questions
              .map(
                (q) => `
                <div class="quiz-question-card">
                  <strong>Q${q.question_index + 1}. ${escapeHtml(q.question)}</strong>
                  <div class="quiz-options">
                    ${q.options
                      .map(
                        (opt) => `
                        <label class="quiz-option-label">
                          <input type="radio" name="q_${q.question_index}" value="${escapeHtml(opt)}" required />
                          <span>${escapeHtml(opt)}</span>
                        </label>
                      `
                      )
                      .join("")}
                  </div>
                </div>
              `
              )
              .join("")}
            <button type="submit" class="btn btn-accent">Submit Quiz Answers</button>
          </form>
        `;

        document.getElementById("active-quiz-form").addEventListener("submit", async (e) => {
          e.preventDefault();
          const answers = activeQuiz.questions.map((q) => {
            const chosen = document.querySelector(`input[name="q_${q.question_index}"]:checked`);
            return {
              question_index: q.question_index,
              selected_answer: chosen ? chosen.value : "",
            };
          });

          const res = await global.EduMindAPI.request("/api/practice/submit", {
            method: "POST",
            body: JSON.stringify({ quiz_id: activeQuiz.quiz_id, answers }),
          });

          const deltaText =
            res.improvement_delta !== null
              ? ` · Improvement vs baseline: ${res.improvement_delta >= 0 ? "+" : ""}${res.improvement_delta}%`
              : "";

          resultContainer.innerHTML = `
            <article class="card" style="margin-top: 1rem;">
              <h2 class="card-title">Quiz Result: ${res.score}% (${res.correct_count}/${res.total_questions})</h2>
              <p class="card-subtitle">Progress updated for ${escapeHtml(res.concept)}${deltaText}</p>
              ${res.feedback
                .map(
                  (fb) => `
                  <div class="alert ${fb.is_correct ? "alert-success" : "alert-error"}">
                    <strong>Q${fb.question_index + 1}: ${fb.is_correct ? "Correct" : "Incorrect"}</strong> – ${escapeHtml(
                    fb.question
                  )}<br>
                    Your answer: <strong>${escapeHtml(fb.selected_answer)}</strong> · Correct answer: <strong>${escapeHtml(
                    fb.correct_answer
                  )}</strong><br>
                    <span>${escapeHtml(fb.explanation)}</span>
                    ${fb.ai_coaching_tip ? `<br><em>${escapeHtml(fb.ai_coaching_tip)}</em>` : ""}
                  </div>
                `
                )
                .join("")}
              <a class="btn btn-primary" href="/student/progress.html">View Updated Progress</a>
            </article>
          `;
        });
      } catch (err) {
        showAlert(err.message || "Quiz generation failed.", err.status === 503 ? "warn" : "error");
      } finally {
        genBtn.disabled = false;
      }
    });
  }

  async function initMistakesPage() {
    const data = await global.EduMindAPI.request("/api/student/mistakes");
    document.getElementById("total-mistakes-badge").textContent = `${data.total_mistakes} Recorded Mistakes`;

    const recurringEl = document.getElementById("recurring-mistakes-list");
    if (!data.recurring_concepts.length) {
      recurringEl.innerHTML = '<div class="empty-state">No recurring mistakes recorded yet.</div>';
    } else {
      recurringEl.innerHTML = data.recurring_concepts
        .map(
          (rc) => `
          <div class="status-row">
            <span><strong>${escapeHtml(rc.concept)}</strong> (${rc.mistake_count} mistakes)</span>
            <span class="cta-row">
              <a class="btn btn-secondary btn-sm" href="/student/learn.html?concept=${encodeURIComponent(
                rc.concept
              )}">Explain</a>
              <a class="btn btn-accent btn-sm" href="/student/practice.html?concept=${encodeURIComponent(
                rc.concept
              )}">Practise</a>
            </span>
          </div>
        `
        )
        .join("");
    }

    const tbody = document.getElementById("mistakes-table-body");
    if (!data.mistakes.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty-state">No mistakes to review.</td></tr>';
      return;
    }
    tbody.innerHTML = data.mistakes
      .map(
        (m) => `
        <tr>
          <td><span class="badge badge-phase">${escapeHtml(m.source)}</span></td>
          <td><strong>${escapeHtml(m.concept)}</strong></td>
          <td>${escapeHtml(m.question)}</td>
          <td><span class="badge badge-weak">${escapeHtml(m.submitted_answer)}</span></td>
          <td><span class="badge badge-strong">${escapeHtml(m.correct_answer)}</span></td>
        </tr>
      `
      )
      .join("");
  }

  async function initProgressPage() {
    const data = await global.EduMindAPI.request("/api/student/progress");
    document.getElementById("prog-baseline").textContent =
      data.average_baseline !== null ? `${data.average_baseline}%` : "--%";
    document.getElementById("prog-latest").textContent =
      data.average_latest !== null ? `${data.average_latest}%` : "--%";
    document.getElementById("prog-need-practice").textContent = String(
      data.concepts_needing_practice.length
    );

    renderProgressComparisonChart(document.getElementById("progress-comparison-chart"), data.concepts);

    const tbody = document.getElementById("progress-table-body");
    if (!data.concepts.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No concept progress recorded yet.</td></tr>';
      return;
    }
    tbody.innerHTML = data.concepts
      .map((c) => {
        const sign = c.improvement_delta >= 0 ? "+" : "";
        return `
          <tr>
            <td><strong>${escapeHtml(c.concept)}</strong></td>
            <td>${c.baseline_accuracy}%</td>
            <td><strong>${c.latest_accuracy}%</strong></td>
            <td><strong>${sign}${c.improvement_delta}%</strong></td>
            <td><span class="badge ${masteryBadgeClass(c.mastery_level)}">${escapeHtml(
          c.mastery_level
        )}</span></td>
            <td>${c.practice_attempts}</td>
          </tr>
        `;
      })
      .join("");
  }

  async function init() {
    setupShellNavigation();
    const session = await global.EduMindAuth.requireAuthRole("student");
    if (!session) return;

    document.getElementById("user-name").textContent = session.user.name;
    document.getElementById("user-email").textContent = session.user.student_id
      ? `${session.user.student_id} · ${session.user.email}`
      : session.user.email;
    const badge = document.getElementById("auth-mode-badge");
    if (badge) {
      badge.textContent = session.auth_mode === "firebase" ? "Firebase Auth" : "Local Dev Mode";
    }

    const page = document.body.dataset.page || "overview";
    if (page === "overview") await initOverviewPage();
    else if (page === "learning-gaps") await initLearningGapsPage();
    else if (page === "learn") await initLearnPage();
    else if (page === "practice") await initPracticePage();
    else if (page === "mistakes") await initMistakesPage();
    else if (page === "progress") await initProgressPage();
  }

  document.addEventListener("DOMContentLoaded", init);
})(window);
