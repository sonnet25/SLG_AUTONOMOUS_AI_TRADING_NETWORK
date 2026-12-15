(function () {
  class RoboticsVisualizer {
    constructor() {
      this.ws = null;
      this.wsBadge = document.getElementById("ws-badge");
      this.logFeed = document.getElementById("telemetry-log");
    }

    connect() {
      if (this.ws) {
        try { this.ws.close(); } catch (_) {}
      }
      const url = window.slgApi.wsUrl();
      this.ws = new WebSocket(url);

      this.ws.onopen = () => {
        this.wsBadge.textContent = "WS: LIVE";
        this.wsBadge.className = "badge badge-ok";
      };

      this.ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "snapshot") {
            Object.values(msg.stages || {}).forEach((st) => this.updateNode(st));
          } else if (msg.type === "stage_update") {
            this.updateNode(msg);
            this.appendLog(`${msg.stage} -> [${msg.status}] ${msg.detail}`);
          } else if (msg.type === "api_status") {
            this.appendLog(`API ${msg.provider}: ${msg.status} ${msg.detail || ""}`);
          }
        } catch (_) {}
      };

      this.ws.onclose = () => {
        this.wsBadge.textContent = "WS: DISCONNECTED";
        this.wsBadge.className = "badge badge-warn";
        setTimeout(() => this.connect(), 4000);
      };
    }

    updateNode(stageInfo) {
      const node = document.querySelector(`.robo-node[data-stage="${stageInfo.stage}"]`);
      if (!node) return;
      const status = (stageInfo.status || "idle").toLowerCase();
      node.setAttribute("class", `robo-node ${status}`);
      const stateText = node.querySelector(".node-state");
      if (stateText) stateText.textContent = status;
    }

    appendLog(text) {
      if (!this.logFeed) return;
      const line = document.createElement("div");
      line.textContent = `${new Date().toLocaleTimeString()} | ${text}`;
      this.logFeed.prepend(line);
      while (this.logFeed.children.length > 25) {
        this.logFeed.removeChild(this.logFeed.lastChild);
      }
    }
  }

  window.slgRobotics = new RoboticsVisualizer();
})();
