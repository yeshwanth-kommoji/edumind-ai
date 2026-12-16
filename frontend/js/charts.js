/**
 * EduMind AI - Deterministic Visual Chart Helpers
 */
(function (global) {
  function masteryBadgeClass(level) {
    if (level === "Weak") return "badge-weak";
    if (level === "Needs Improvement") return "badge-needs";
    if (level === "Good") return "badge-good";
    return "badge-strong";
  }

  function barClass(accuracy) {
    if (accuracy < 50) return "bar-weak";
    if (accuracy < 70) return "bar-needs";
    if (accuracy < 85) return "bar-good";
    return "bar-strong";
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderConceptBarChart(container, conceptMetrics) {
    if (!container) return;
    if (!conceptMetrics || !conceptMetrics.length) {
      container.innerHTML = '<div class="empty-state">No concept analytics available yet.</div>';
      return;
    }

    container.innerHTML = `<div class="chart-list">${conceptMetrics
      .map((item) => {
        const acc = Number(item.accuracy || 0);
        const attemptsText =
          item.total_attempts !== undefined
            ? `${item.correct_attempts}/${item.total_attempts} correct`
            : "";
        return `
          <div>
            <div class="chart-row-head">
              <strong>${escapeHtml(item.concept)}</strong>
              <span>
                <span class="badge ${masteryBadgeClass(item.mastery_level)}">${escapeHtml(
          item.mastery_level
        )}</span>
                <strong style="margin-left: 0.45rem;">${acc.toFixed(1)}%</strong>
                ${attemptsText ? `<span style="color: var(--text-muted); font-size:0.78rem;"> (${attemptsText})</span>` : ""}
              </span>
            </div>
            <div class="bar-track">
              <div class="bar-fill ${barClass(acc)}" style="width: ${Math.min(100, Math.max(0, acc))}%"></div>
            </div>
          </div>
        `;
      })
      .join("")}</div>`;
  }

  function renderProgressComparisonChart(container, progressItems) {
    if (!container) return;
    if (!progressItems || !progressItems.length) {
      container.innerHTML = '<div class="empty-state">No baseline or practice progress recorded yet.</div>';
      return;
    }

    container.innerHTML = `<div class="chart-list">${progressItems
      .map((item) => {
        const base = Number(item.baseline_accuracy || 0);
        const latest = Number(item.latest_accuracy || 0);
        const delta = Number(item.improvement_delta || 0);
        const deltaLabel = delta >= 0 ? `+${delta.toFixed(1)}%` : `${delta.toFixed(1)}%`;
        const deltaBadge = delta > 0 ? "badge-strong" : delta < 0 ? "badge-weak" : "badge-phase";

        return `
          <div style="padding-bottom: 0.5rem; border-bottom: 1px solid var(--border-color);">
            <div class="chart-row-head">
              <strong>${escapeHtml(item.concept)}</strong>
              <span class="badge ${deltaBadge}">Change: ${deltaLabel}</span>
            </div>
            <div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 0.25rem;">
              Baseline: ${base.toFixed(1)}%
            </div>
            <div class="bar-track" style="margin-bottom: 0.4rem;">
              <div class="bar-fill bar-needs" style="width: ${Math.min(100, Math.max(0, base))}%"></div>
            </div>
            <div style="font-size: 0.78rem; color: var(--text-primary); margin-bottom: 0.25rem;">
              Latest: <strong>${latest.toFixed(1)}%</strong> (${escapeHtml(item.mastery_level)})
            </div>
            <div class="bar-track">
              <div class="bar-fill ${barClass(latest)}" style="width: ${Math.min(100, Math.max(0, latest))}%"></div>
            </div>
          </div>
        `;
      })
      .join("")}</div>`;
  }

  global.EduMindCharts = {
    masteryBadgeClass,
    barClass,
    escapeHtml,
    renderConceptBarChart,
    renderProgressComparisonChart,
  };
})(window);
