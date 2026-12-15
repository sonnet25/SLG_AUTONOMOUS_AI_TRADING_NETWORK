(function () {
  const api = window.slgApi;

  async function refreshAll() {
    try {
      const [health, overview, markets, agents, decisions, risk, positions, history, video] = await Promise.all([
        api.request("/health").catch(() => null),
        api.request("/api/overview").catch(() => null),
        api.request("/api/markets").catch(() => null),
        api.request("/api/agents").catch(() => null),
        api.request("/api/decisions").catch(() => null),
        api.request("/api/risk").catch(() => null),
        api.request("/api/positions").catch(() => null),
        api.request("/api/history").catch(() => null),
        api.request("/api/video").catch(() => null),
      ]);

      if (overview) renderOverview(overview, health);
      if (markets) renderMarkets(markets);
      if (agents) renderAgents(agents);
      if (decisions) renderDecisions(decisions);
      if (risk) renderRisk(risk);
      if (positions) renderPositions(positions);
      if (history) renderHistory(history);
      if (video) renderVideo(video);
      document.getElementById("last-updated").textContent = `Updated ${new Date().toLocaleTimeString()}`;
    } catch (err) {
      console.error("Refresh failed:", err);
    }
  }

  function renderOverview(ov, health) {
    const mode = (ov.account_mode?.active_mode || "unknown").toUpperCase();
    const badge = document.getElementById("mode-badge");
    badge.textContent = `MODE: ${mode}`;
    badge.className = mode === "LIVE" ? "badge badge-live" : "badge badge-demo";

    document.getElementById("kpi-mode").textContent = mode;
    document.getElementById("kpi-orders").textContent = ov.account_mode?.accepting_new_orders ? "ACTIVE" : "HALTED";
    document.getElementById("kpi-open").textContent = ov.metrics?.open_positions_count ?? 0;
    document.getElementById("kpi-closed").textContent = ov.metrics?.closed_trades_count ?? 0;
    document.getElementById("kpi-pnl").textContent = ov.metrics?.total_pnl ?? 0;
    document.getElementById("kpi-winrate").textContent = `${ov.metrics?.win_rate_pct ?? 0}%`;

    const dbBadge = document.getElementById("db-health-badge");
    if (health?.database) {
      dbBadge.textContent = `DB: ${health.database.status.toUpperCase()} (${health.database.backend || ""})`;
      dbBadge.className = health.database.status === "connected" ? "badge badge-ok" : "badge badge-warn";
    }

    const apiGrid = document.getElementById("api-monitor-grid");
    const apis = Object.values(ov.telemetry?.api_status || {});
    apiGrid.innerHTML = apis.length
      ? apis.map((a) => `<div class="mini-card"><strong>${a.provider}</strong><div class="muted">${a.status} ${a.latency_ms ? `(${a.latency_ms}ms)` : ""}</div><div class="muted">${a.detail || ""}</div></div>`).join("")
      : `<div class="muted">No external API probes recorded yet.</div>`;

    const acctDetails = document.getElementById("account-switch-details");
    acctDetails.innerHTML = `
      <div class="mini-card">
        <div><strong>cTrader:</strong> ${ov.config?.ctrader_environment || "--"} | <strong>Binance:</strong> ${ov.config?.binance_environment || "--"}</div>
        <div class="muted">Auto-Trade: ${ov.config?.auto_trading_enabled} | Approval Required: ${ov.config?.require_trade_approval}</div>
        <div class="muted">Emergency Shutdown: ${ov.account_mode?.emergency_shutdown}</div>
      </div>`;
  }

  function renderMarkets(data) {
    document.getElementById("market-scan-time").textContent = data.last_scan_at || "Not scanned yet";
    const tbody = document.getElementById("markets-tbody");
    tbody.innerHTML = (data.markets || []).map((m) => `
      <tr>
        <td><strong>${m.symbol}</strong></td>
        <td>${m.asset_class}</td>
        <td>${m.last ?? "--"}</td>
        <td>${m.spread_bps ?? "--"}</td>
        <td>${m.regime}</td>
        <td><span class="badge ${m.data_status === "live" ? "badge-ok" : "badge-warn"}">${m.data_status}</span></td>
        <td><button class="btn btn-ghost" onclick="window.evaluateSymbol('${m.symbol}')">Analyze</button></td>
      </tr>
    `).join("");
  }

  function renderAgents(data) {
    document.getElementById("ai-cost-total").textContent = `Est. Cost: $${data.costs?.total_estimated_cost_usd ?? 0}`;
    document.getElementById("agents-list").innerHTML = (data.agents || []).map((a) => `
      <div class="mini-card">
        <strong>${a.name}</strong>
        <div class="muted">${a.provider} | ${a.model}</div>
        <span class="badge ${a.configured ? "badge-ok" : "badge-muted"}">${a.status}</span>
      </div>
    `).join("");
  }

  function renderDecisions(data) {
    const list = document.getElementById("decisions-list");
    const items = data.decisions || [];
    list.innerHTML = items.length ? items.map((d) => `
      <div class="mini-card">
        <div class="card-header">
          <strong>${d.symbol} — ${d.direction}</strong>
          <span class="badge badge-muted">${d.status}</span>
        </div>
        <div class="muted">Entry: ${d.entry_price ?? "--"} | SL: ${d.stop_loss ?? "--"} | TP: ${d.take_profit ?? "--"} | Size: ${d.position_size ?? 0}</div>
        <div class="muted">${d.ai_analysis_summary || ""}</div>
        ${d.status === "awaiting_approval" ? `
          <div class="inline-row" style="margin-top:6px;">
            <button class="btn btn-primary" onclick="window.approveDecision('${d.decision_id}')">Approve</button>
            <button class="btn btn-danger" onclick="window.rejectDecision('${d.decision_id}')">Reject</button>
          </div>` : ""}
      </div>
    `).join("") : `<div class="muted">No decisions recorded yet.</div>`;
  }

  function renderRisk(data) {
    const badge = document.getElementById("risk-status-badge");
    badge.textContent = data.trading_suspended ? "SUSPENDED" : "ACTIVE";
    badge.className = data.trading_suspended ? "badge badge-live" : "badge badge-ok";
    const list = document.getElementById("risk-audits-list");
    const audits = data.audits || [];
    list.innerHTML = audits.length ? audits.map((a) => `
      <div class="mini-card">
        <strong>${a.symbol} — ${a.approved ? "APPROVED" : "REJECTED"} (Size: ${a.recommended_size})</strong>
        <div class="muted">Safety Layer: ${a.safety_passed ? "PASSED" : "BLOCKED"}</div>
        <div class="muted">${a.reason || ""}</div>
      </div>
    `).join("") : `<div class="muted">No risk audits logged yet.</div>`;
  }

  function renderPositions(data) {
    const tbody = document.getElementById("positions-tbody");
    tbody.innerHTML = (data.positions || []).map((p) => `
      <tr><td>${p.symbol}</td><td>${p.direction}</td><td>${p.quantity}</td><td>${p.entry_price}</td><td>${p.stop_loss ?? "--"}</td><td>${p.take_profit ?? "--"}</td><td>${p.pnl ?? 0}</td></tr>
    `).join("");
  }

  function renderHistory(data) {
    const tbody = document.getElementById("history-tbody");
    tbody.innerHTML = (data.trades || []).map((t) => `
      <tr><td>${t.symbol}</td><td>${t.account_mode}</td><td>${t.direction}</td><td>${t.entry_price}</td><td>${t.exit_price ?? "--"}</td><td>${t.pnl ?? 0}</td><td>${t.status}</td></tr>
    `).join("");
  }

  function renderVideo(v) {
    const badge = document.getElementById("video-state-badge");
    badge.textContent = (v.state || "disabled").toUpperCase();
    badge.className = v.state === "live" ? "badge badge-ok" : "badge badge-warn";
    const img = document.getElementById("video-preview-img");
    const ph = document.getElementById("video-placeholder");
    if (v.has_preview_frame) {
      img.src = `${api.baseUrl}/api/video/frame?t=${Date.now()}`;
      img.classList.remove("hidden");
      ph.classList.add("hidden");
    } else {
      img.classList.add("hidden");
      ph.classList.remove("hidden");
      ph.textContent = v.error_detail || "No active video frame";
    }
    document.getElementById("video-meta").innerHTML = `
      <div>Title: ${v.title} | Type: ${v.source_type} | FFmpeg: ${v.ffmpeg_available}</div>
      <div>AI Vision: ${v.last_ai_analysis || "Waiting for frame analysis"}</div>
    `;
  }

  function syncAuthUI() {
    const loggedIn = Boolean(api.token);
    document.getElementById("auth-status").textContent = loggedIn ? "ADMIN AUTHENTICATED" : "READ-ONLY";
    document.getElementById("auth-status").className = loggedIn ? "badge badge-ok" : "badge badge-muted";
    document.getElementById("btn-login").classList.toggle("hidden", loggedIn);
    document.getElementById("btn-logout").classList.toggle("hidden", !loggedIn);
  }

  window.evaluateSymbol = async (sym) => { try { await api.request(`/api/decisions/evaluate/${sym}`, { method: "POST" }); refreshAll(); } catch (e) { alert(e.message); } };
  window.approveDecision = async (id) => { try { await api.request(`/api/decisions/${id}/approve`, { method: "POST" }); refreshAll(); } catch (e) { alert(e.message); } };
  window.rejectDecision = async (id) => { try { await api.request(`/api/decisions/${id}/reject`, { method: "POST", body: JSON.stringify({ reason: "Admin rejected" }) }); refreshAll(); } catch (e) { alert(e.message); } };

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("backend-url-input").value = api.baseUrl;
    syncAuthUI();

    document.getElementById("btn-save-backend").onclick = () => {
      api.setBaseUrl(document.getElementById("backend-url-input").value.trim());
      window.slgRobotics.connect();
      refreshAll();
    };
    document.getElementById("btn-login").onclick = () => document.getElementById("login-modal").classList.remove("hidden");
    document.getElementById("btn-close-login").onclick = () => document.getElementById("login-modal").classList.add("hidden");
    document.getElementById("btn-logout").onclick = () => { api.setToken(""); syncAuthUI(); };

    document.getElementById("btn-submit-login").onclick = async () => {
      try {
        const username = document.getElementById("login-username").value.trim();
        const password = document.getElementById("login-password").value;
        const res = await api.request("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
        api.setToken(res.access_token);
        document.getElementById("login-modal").classList.add("hidden");
        document.getElementById("login-error").textContent = "";
        syncAuthUI();
      } catch (err) {
        document.getElementById("login-error").textContent = err.message;
      }
    };

    document.getElementById("btn-scan-markets").onclick = async () => { try { await api.request("/api/markets/scan", { method: "POST" }); refreshAll(); } catch (e) { alert(e.message); } };
    document.getElementById("btn-reload-env").onclick = async () => { try { await api.request("/api/admin/reload-env", { method: "POST" }); refreshAll(); } catch (e) { alert(e.message); } };
    document.getElementById("btn-auth-live").onclick = async () => {
      if (!confirm("Authorize LIVE trading mode using configured live credentials?")) return;
      try { await api.request("/api/admin/authorize-live", { method: "POST", body: JSON.stringify({ confirm_live: true }) }); refreshAll(); } catch (e) { alert(e.message); }
    };
    document.getElementById("btn-manage-pos").onclick = async () => { try { await api.request("/api/admin/manage-positions", { method: "POST" }); refreshAll(); } catch (e) { alert(e.message); } };
    document.getElementById("btn-shutdown").onclick = async () => { try { await api.request("/api/admin/emergency-shutdown", { method: "POST" }); refreshAll(); } catch (e) { alert(e.message); } };
    document.getElementById("btn-resume").onclick = async () => { try { await api.request("/api/admin/resume", { method: "POST" }); refreshAll(); } catch (e) { alert(e.message); } };
    document.getElementById("btn-refresh-video").onclick = async () => { try { await api.request("/api/video/refresh", { method: "POST" }); refreshAll(); } catch (e) { alert(e.message); } };

    window.slgRobotics.connect();
    refreshAll();
    setInterval(refreshAll, 15000);
  });
})();
