/* Main application controller for Wingspan AI Web Dashboard */

(() => {
  const SECTION_TITLES = {
    overview: "Overview",
    devices: "Device Health",
    live: "Live Monitoring",
    diagnosis: "AI Diagnosis",
    alerts: "Alerts",
    history: "Device History",
    privacy: "Privacy Information",
  };

  let devices = [];
  let selectedDeviceId = "";
  let refreshTimer = null;

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtTime(iso) {
    if (!iso) return "—";
    return String(iso).replace("T", " ").split(".")[0];
  }

  function fmtShortTime(iso) {
    if (!iso) return "";
    const parts = String(iso).split("T");
    return parts.length > 1 ? parts[1].split(".")[0].slice(0, 8) : iso;
  }

  function fmtUptime(secs) {
    if (secs == null || secs < 0) return "—";
    const d = Math.floor(secs / 86400);
    const h = Math.floor((secs % 86400) / 3600);
    const m = Math.floor((secs % 3600) / 60);
    return d > 0 ? `${d}d ${h}h ${m}m` : h > 0 ? `${h}h ${m}m` : `${m}m`;
  }

  function statusPill(status) {
    const low = String(status || "unknown").toLowerCase();
    const cls = ["healthy", "warning", "critical", "low", "medium", "high"].includes(low)
      ? `pill-${low}`
      : "pill-muted";
    return `<span class="pill ${cls}">${esc(low)}</span>`;
  }

  function showShell() {
    $("login-overlay").hidden = true;
    $("app-shell").hidden = false;
    const u = WingspanAPI.getUser();
    $("signed-user").textContent = u ? `${u.username} (${u.role})` : "Authenticated";
    loadAll();
    if (refreshTimer) clearInterval(refreshTimer);
    refreshTimer = setInterval(loadAll, 5000);
  }

  function showLogin() {
    if (refreshTimer) {
      clearInterval(refreshTimer);
      refreshTimer = null;
    }
    $("app-shell").hidden = true;
    $("login-overlay").hidden = false;
  }

  function switchSection(sectionKey) {
    document.querySelectorAll(".nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.section === sectionKey);
    });
    document.querySelectorAll(".page-section").forEach((s) => {
      s.classList.toggle("active", s.id === `sec-${sectionKey}`);
    });
    $("section-title").textContent = SECTION_TITLES[sectionKey] || sectionKey;
    if (sectionKey === "privacy") loadPrivacyAndAudit();
    if (sectionKey === "diagnosis") loadDiagnosisSection();
  }

  async function loadAll() {
    if (!WingspanAPI.isAuthenticated()) return;
    try {
      const [overview, deviceList, alerts, aiStatus] = await Promise.all([
        WingspanAPI.overview(),
        WingspanAPI.devices(),
        WingspanAPI.alerts($("alert-filter").value),
        WingspanAPI.aiStatus(),
      ]);

      devices = deviceList || [];
      syncDeviceSelector();
      renderOverview(overview);
      renderDevicesTable();
      renderAlertsTable(alerts);
      renderAiStatusPill(aiStatus);

      if (selectedDeviceId) {
        const hist = await WingspanAPI.metrics(selectedDeviceId, 60);
        renderLiveCharts(hist);
        renderHistoryTable(hist);
      }

      const openCount = overview.total_open_alerts || 0;
      const badge = $("nav-alert-badge");
      badge.hidden = openCount === 0;
      badge.textContent = String(openCount);
    } catch (err) {
      if (err.status === 401) {
        WingspanAPI.logout();
        showLogin();
      }
    }
  }

  function syncDeviceSelector() {
    const sel = $("device-select");
    const prev = selectedDeviceId;
    if (!devices.length) {
      sel.innerHTML = `<option value="">No devices registered</option>`;
      selectedDeviceId = "";
      return;
    }
    sel.innerHTML = devices
      .map((d) => {
        const tag = d.is_simulated ? " [SIMULATED]" : "";
        return `<option value="${esc(d.device_id)}">${esc(d.hostname)}${tag}</option>`;
      })
      .join("");
    if (prev && devices.some((d) => d.device_id === prev)) {
      selectedDeviceId = prev;
    } else {
      selectedDeviceId = devices[0].device_id;
    }
    sel.value = selectedDeviceId;
  }

  function renderAiStatusPill(st) {
    const pill = $("ai-pill");
    if (st && st.configured) {
      pill.textContent = `AI: ${st.provider} (${st.model})`;
      pill.className = "pill pill-healthy";
    } else {
      pill.textContent = "AI: Not Configured";
      pill.className = "pill pill-warning";
    }
    $("ai-status-msg").textContent = (st && st.message) || "";
  }

  function renderOverview(ov) {
    $("ov-total-devices").textContent = ov.total_devices ?? 0;
    $("ov-device-split").textContent = `${ov.real_devices ?? 0} real • ${ov.simulated_devices ?? 0} simulated`;
    const st = ov.device_statuses || {};
    $("ov-healthy").textContent = st.healthy ?? 0;
    $("ov-warn-crit").textContent = `${st.warning ?? 0} warning • ${st.critical ?? 0} critical`;
    $("ov-open-alerts").textContent = ov.total_open_alerts ?? 0;
    const al = ov.open_alerts || {};
    $("ov-alert-split").textContent = `${al.critical ?? 0} critical • ${al.warning ?? 0} warning`;
    $("ov-total-metrics").textContent = ov.total_metrics_stored ?? 0;
    $("ov-total-reports").textContent = `${ov.total_diagnostic_reports ?? 0} diagnostic reports`;

    WingspanCharts.renderDoughnut("chart-fleet-status", st);

    const dev = devices.find((d) => d.device_id === selectedDeviceId);
    const snap = $("ov-selected-body");
    if (!dev || !dev.latest_metric) {
      $("ov-selected-badge").textContent = "No Data";
      snap.innerHTML = `<div class="muted">Waiting for telemetry from a registered monitoring agent.</div>`;
      return;
    }
    const m = dev.latest_metric;
    $("ov-selected-badge").textContent = String(dev.status || "unknown").toUpperCase();
    $("ov-selected-badge").className = `pill pill-${esc(dev.status || "muted")}`;
    snap.innerHTML = `
      <div class="snap-item"><span>Device</span><strong>${esc(dev.hostname)}${dev.is_simulated ? " [SIM]" : ""}</strong></div>
      <div class="snap-item"><span>CPU Usage</span><strong>${m.cpu_percent.toFixed(1)}%</strong></div>
      <div class="snap-item"><span>RAM Usage</span><strong>${m.ram_percent.toFixed(1)}%</strong></div>
      <div class="snap-item"><span>Disk Usage</span><strong>${m.disk_percent.toFixed(1)}%</strong></div>
      <div class="snap-item"><span>Network</span><strong>${m.network_connected ? "Online" : "Offline"}</strong></div>
      <div class="snap-item"><span>System Uptime</span><strong>${fmtUptime(m.uptime_seconds)}</strong></div>
    `;
  }

  function renderDevicesTable() {
    const tbody = $("devices-tbody");
    if (!devices.length) {
      tbody.innerHTML = `<tr><td colspan="10" class="muted">No devices registered yet. Start the monitoring agent or load simulated demo data.</td></tr>`;
      return;
    }
    tbody.innerHTML = devices
      .map((d) => {
        const m = d.latest_metric || {};
        const srcBadge = d.is_simulated
          ? `<span class="pill pill-sim">Simulated</span>`
          : `<span class="pill pill-real">Real</span>`;
        return `
          <tr>
            <td><strong>${esc(d.hostname)}</strong></td>
            <td>${srcBadge}</td>
            <td>${esc(d.os_name)} ${esc(d.os_release)}</td>
            <td>${statusPill(d.status)}</td>
            <td>${m.cpu_percent != null ? m.cpu_percent.toFixed(1) + "%" : "—"}</td>
            <td>${m.ram_percent != null ? m.ram_percent.toFixed(1) + "%" : "—"}</td>
            <td>${m.disk_percent != null ? m.disk_percent.toFixed(1) + "%" : "—"}</td>
            <td>${m.network_connected == null ? "—" : m.network_connected ? "Online" : "Offline"}</td>
            <td>${d.open_alerts || 0}</td>
            <td>${fmtTime(d.last_seen_at)}</td>
          </tr>`;
      })
      .join("");
  }

  function renderLiveCharts(history) {
    const labels = history.map((m) => fmtShortTime(m.timestamp));
    WingspanCharts.renderLine("chart-cpu", labels, [
      {
        label: "CPU %",
        data: history.map((m) => m.cpu_percent),
        borderColor: "#2563eb",
        backgroundColor: "rgba(37, 99, 235, 0.12)",
        fill: true,
        tension: 0.25,
      },
    ], 100);
    WingspanCharts.renderLine("chart-ram", labels, [
      {
        label: "RAM %",
        data: history.map((m) => m.ram_percent),
        borderColor: "#0d9488",
        backgroundColor: "rgba(13, 148, 136, 0.12)",
        fill: true,
        tension: 0.25,
      },
    ], 100);
    WingspanCharts.renderLine("chart-disk", labels, [
      {
        label: "Disk %",
        data: history.map((m) => m.disk_percent),
        borderColor: "#ea7b2d",
        backgroundColor: "rgba(234, 123, 45, 0.12)",
        fill: true,
        tension: 0.25,
      },
    ], 100);
    WingspanCharts.renderLine("chart-net", labels, [
      {
        label: "Download KB/s",
        data: history.map((m) => m.net_recv_kbps),
        borderColor: "#06b6d4",
        fill: false,
        tension: 0.25,
      },
      {
        label: "Upload KB/s",
        data: history.map((m) => m.net_send_kbps),
        borderColor: "#ea7b2d",
        fill: false,
        tension: 0.25,
      },
    ], null);

    const latest = history[history.length - 1];
    if (latest) {
      $("live-battery").textContent =
        latest.battery_supported && latest.battery_percent != null
          ? `${latest.battery_percent.toFixed(1)}% (${latest.battery_plugged ? "Plugged in" : "On battery"})`
          : "Not supported on this device/OS.";
      $("live-temp").textContent =
        latest.temperature_supported && latest.temperature_celsius != null
          ? `${latest.temperature_celsius.toFixed(1)} °C`
          : "Not supported via psutil on this device/OS.";
    }
  }

  function renderHistoryTable(history) {
    const tbody = $("history-tbody");
    if (!history.length) {
      tbody.innerHTML = `<tr><td colspan="8" class="muted">No stored metrics yet for this device.</td></tr>`;
      return;
    }
    tbody.innerHTML = [...history]
      .reverse()
      .map((m) => `
        <tr>
          <td>${fmtTime(m.timestamp)}</td>
          <td>${m.is_simulated ? `<span class="pill pill-sim">Sim</span>` : `<span class="pill pill-real">Real</span>`}</td>
          <td>${m.cpu_percent.toFixed(1)}%</td>
          <td>${m.ram_percent.toFixed(1)}%</td>
          <td>${m.disk_percent.toFixed(1)}%</td>
          <td>${m.network_connected ? "Online" : "Offline"}</td>
          <td>${fmtUptime(m.uptime_seconds)}</td>
          <td>${statusPill(m.status)}</td>
        </tr>`)
      .join("");
  }

  function renderAlertsTable(alerts) {
    const tbody = $("alerts-tbody");
    if (!alerts || !alerts.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="muted">No alerts matching the current filter.</td></tr>`;
      return;
    }
    tbody.innerHTML = alerts
      .map((a) => `
        <tr>
          <td>${fmtTime(a.created_at)}</td>
          <td>${esc(a.hostname || a.device_id)}${a.is_simulated ? " [SIM]" : ""}</td>
          <td>${statusPill(a.severity)}</td>
          <td>${esc(a.metric_name)}</td>
          <td>${esc(a.message)}</td>
          <td>${a.acknowledged ? `Acked (${esc(a.acknowledged_by)})` : "Open"}</td>
          <td>${
            a.acknowledged
              ? `<span class="pill pill-healthy">Done</span>`
              : `<button class="btn btn-success" data-ack="${a.id}">Acknowledge</button>`
          }</td>
        </tr>`)
      .join("");
    tbody.querySelectorAll("[data-ack]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await WingspanAPI.acknowledgeAlert(Number(btn.dataset.ack));
        loadAll();
      });
    });
  }

  async function loadDiagnosisSection() {
    if (!WingspanAPI.isAuthenticated()) return;
    const reports = await WingspanAPI.reports();
    const tbody = $("reports-tbody");
    if (!reports.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="muted">No diagnostic reports generated yet.</td></tr>`;
      return;
    }
    renderReportPanel(reports[0]);
    tbody.innerHTML = reports
      .map(
        (r) => `
        <tr>
          <td>${fmtTime(r.created_at)}</td>
          <td>${esc(r.hostname)}</td>
          <td>${statusPill(r.severity)}</td>
          <td>${r.ai_connected ? `AI API (${esc(r.ai_provider)})` : "Rule Fallback"}</td>
          <td>${esc(r.summary)}</td>
        </tr>`
      )
      .join("");
  }

  function renderReportPanel(r) {
    const list = (arr) =>
      arr && arr.length ? `<ul>${arr.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="muted">None.</p>`;
    $("latest-diagnosis").innerHTML = `
      <div class="diag-meta">
        <strong>${esc(r.hostname || r.device_id)}</strong>
        ${statusPill(r.severity)}
        <span class="pill ${r.ai_connected ? "pill-healthy" : "pill-warning"}">
          ${r.ai_connected ? `AI API: ${esc(r.ai_provider)}` : "Rule-Based Fallback (AI Unavailable)"}
        </span>
      </div>
      <p><strong>${esc(r.summary)}</strong></p>
      <h4>Detected Abnormal Readings</h4>${list(r.abnormal_readings)}
      <h4>Possible Reasons</h4>${list(r.possible_reasons)}
      <h4>Recommended Troubleshooting Actions</h4>${list(r.recommendations)}
      <h4>Explanation</h4><p class="muted">${esc(r.explanation)}</p>
    `;
  }

  async function loadPrivacyAndAudit() {
    const policy = await WingspanAPI.privacyPolicy();
    $("privacy-approved-list").innerHTML = policy.approved_categories
      .map(
        (c) => `
        <div class="privacy-cat">
          <strong>${esc(c.category)}</strong>
          <div><code>${esc(c.fields)}</code></div>
          <small class="muted">${esc(c.purpose)}</small>
        </div>`
      )
      .join("");
    $("privacy-prohibited-list").innerHTML = policy.prohibited_categories
      .map((p) => `<li>${esc(p)}</li>`)
      .join("");
    $("privacy-note").textContent = policy.least_privilege_note;

    const logs = await WingspanAPI.auditLogs(50);
    $("audit-tbody").innerHTML = logs.length
      ? logs
          .map(
            (l) => `
            <tr>
              <td>${fmtTime(l.created_at)}</td>
              <td><code>${esc(l.event_type)}</code></td>
              <td>${esc(l.actor)}</td>
              <td>${statusPill(l.severity)}</td>
              <td><small class="muted">${esc(JSON.stringify(l.details))}</small></td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="5" class="muted">No audit events recorded yet.</td></tr>`;
  }

  // Event wiring
  document.addEventListener("DOMContentLoaded", () => {
    $("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("login-error").hidden = true;
      try {
        await WingspanAPI.login($("login-username").value.trim(), $("login-password").value);
        showShell();
      } catch (err) {
        $("login-error").textContent = err.message;
        $("login-error").hidden = false;
      }
    });

    $("logout-btn").addEventListener("click", () => {
      WingspanAPI.logout();
      showLogin();
    });

    $("refresh-btn").addEventListener("click", loadAll);

    $("device-select").addEventListener("change", (e) => {
      selectedDeviceId = e.target.value;
      loadAll();
    });

    $("alert-filter").addEventListener("change", loadAll);

    $("run-diagnosis-btn").addEventListener("click", async () => {
      if (!selectedDeviceId) return;
      const btn = $("run-diagnosis-btn");
      btn.disabled = true;
      try {
        const rep = await WingspanAPI.analyzeDevice(selectedDeviceId);
        renderReportPanel(rep);
        loadDiagnosisSection();
      } catch (err) {
        alert(`Diagnosis failed: ${err.message}`);
      } finally {
        btn.disabled = false;
      }
    });

    $("seed-demo-btn").addEventListener("click", async () => {
      if (!confirm("Add 3 clearly labeled SIMULATED lab PCs for demonstration?")) return;
      try {
        await WingspanAPI.seedSimulatedDemo();
        loadAll();
      } catch (err) {
        alert(`Could not load simulated fleet: ${err.message}`);
      }
    });

    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchSection(btn.dataset.section));
    });

    if (WingspanAPI.isAuthenticated()) {
      showShell();
    } else {
      showLogin();
    }
  });
})();
