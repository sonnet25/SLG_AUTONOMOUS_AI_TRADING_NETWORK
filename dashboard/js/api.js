(function () {
  const DEFAULT_BACKEND = localStorage.getItem("slg_backend_url") || "http://localhost:8000";

  class SLGApiClient {
    constructor() {
      this.baseUrl = DEFAULT_BACKEND.replace(/\/$/, "");
      this.token = localStorage.getItem("slg_admin_token") || "";
    }

    setBaseUrl(url) {
      this.baseUrl = url.replace(/\/$/, "");
      localStorage.setItem("slg_backend_url", this.baseUrl);
    }

    setToken(token) {
      this.token = token;
      if (token) {
        localStorage.setItem("slg_admin_token", token);
      } else {
        localStorage.removeItem("slg_admin_token");
      }
    }

    async request(path, options = {}) {
      const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
      if (this.token) {
        headers["Authorization"] = `Bearer ${this.token}`;
      }
      const res = await fetch(`${this.baseUrl}${path}`, { ...options, headers });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      return res.json();
    }

    wsUrl() {
      return this.baseUrl.replace(/^http/, "ws") + "/ws/telemetry";
    }
  }

  window.slgApi = new SLGApiClient();
})();
