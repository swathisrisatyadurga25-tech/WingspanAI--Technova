/* API client for Wingspan AI Web Dashboard (same-origin FastAPI backend) */

const WingspanAPI = (() => {
  const TOKEN_KEY = "wingspan_token";
  const USER_KEY = "wingspan_user";

  let token = sessionStorage.getItem(TOKEN_KEY) || "";
  let user = null;
  try {
    user = JSON.parse(sessionStorage.getItem(USER_KEY) || "null");
  } catch {
    user = null;
  }

  async function request(path, options = {}) {
    const headers = Object.assign({ Accept: "application/json" }, options.headers || {});
    if (options.body && typeof options.body !== "string") {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(options.body);
    }
    if (token && options.auth !== false) {
      headers["Authorization"] = `Bearer ${token}`;
    }
    const resp = await fetch(path, { ...options, headers });
    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }
    if (!resp.ok) {
      const msg = (data && data.detail) || `Request failed (HTTP ${resp.status})`;
      const err = new Error(msg);
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  return {
    isAuthenticated: () => Boolean(token),
    getUser: () => user,
    async login(username, password) {
      const data = await request("/api/auth/login", {
        method: "POST",
        auth: false,
        body: { username, password },
      });
      token = data.access_token;
      user = { username: data.username, role: data.role };
      sessionStorage.setItem(TOKEN_KEY, token);
      sessionStorage.setItem(USER_KEY, JSON.stringify(user));
      return data;
    },
    logout() {
      token = "";
      user = null;
      sessionStorage.removeItem(TOKEN_KEY);
      sessionStorage.removeItem(USER_KEY);
    },
    health: () => request("/api/health", { auth: false }),
    overview: () => request("/api/overview"),
    devices: () => request("/api/devices"),
    metrics: (deviceId, limit = 60) =>
      request(`/api/metrics/${encodeURIComponent(deviceId)}?limit=${limit}`),
    alerts: (severity = "") =>
      request(`/api/alerts${severity ? `?severity=${encodeURIComponent(severity)}` : ""}`),
    acknowledgeAlert: (id) => request(`/api/alerts/${id}/acknowledge`, { method: "POST" }),
    aiStatus: () => request("/api/diagnosis/status"),
    analyzeDevice: (deviceId) =>
      request("/api/diagnosis/analyze", {
        method: "POST",
        body: { device_id: deviceId, history_limit: 20 },
      }),
    reports: (deviceId = "") =>
      request(`/api/diagnosis/reports${deviceId ? `?device_id=${encodeURIComponent(deviceId)}` : ""}`),
    privacyPolicy: () => request("/api/privacy/policy", { auth: false }),
    auditLogs: (limit = 60) => request(`/api/audit/logs?limit=${limit}`),
    seedSimulatedDemo: () => request("/api/demo/simulate", { method: "POST" }),
  };
})();
