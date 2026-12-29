(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const state = {
    gateways: [],
    socket: null,
    intentionalClose: false,
    reconnectTimer: null,
    consoleEntries: 0,
    monitoredEvents: new Set(),
    toastTimer: null,
  };

  const elements = {
    status: $("connection-status"), gateway: $("gateway-select"), url: $("websocket-url"),
    authMode: $("auth-mode"), queryParams: $("query-params"), tokenKey: $("token-key"),
    tokenValue: $("token-value"), protocols: $("subprotocols"), eventList: $("event-list"),
    event: $("event-select"), payload: $("payload-editor"), feedback: $("json-feedback"),
    connect: $("connect-button"), disconnect: $("disconnect-button"), send: $("send-button"),
    console: $("console"), consoleCount: $("console-count"), toast: $("toast"),
  };

  function setStatus(label, mode = "idle") {
    elements.status.className = `status status-${mode}`;
    elements.status.replaceChildren(document.createElement("span"));
    const text = document.createElement("strong");
    text.textContent = label;
    elements.status.append(text);
    const connected = mode === "connected";
    elements.connect.disabled = connected || mode === "connecting";
    elements.disconnect.disabled = !connected && mode !== "connecting";
    elements.send.disabled = !connected || !elements.event.value;
    elements.gateway.disabled = connected || mode === "connecting";
  }

  function showToast(message) {
    elements.toast.textContent = message;
    elements.toast.classList.add("show");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => elements.toast.classList.remove("show"), 1900);
  }

  function pretty(value) {
    if (typeof value === "string") return value;
    try { return JSON.stringify(value, null, 2); } catch { return String(value); }
  }

  function addEntry(kind, label, payload) {
    const empty = elements.console.querySelector(".console-empty");
    if (empty) empty.remove();
    state.consoleEntries += 1;
    elements.consoleCount.textContent = `${state.consoleEntries} ${state.consoleEntries === 1 ? "entry" : "entries"}`;

    const row = document.createElement("article");
    row.className = "console-entry";
    const time = document.createElement("time");
    time.className = "entry-time";
    time.dateTime = new Date().toISOString();
    time.textContent = new Date().toLocaleTimeString([], { hour12: false });
    const kindNode = document.createElement("span");
    kindNode.className = `entry-kind kind-${kind}`;
    kindNode.textContent = kind;
    const content = document.createElement("div");
    content.className = "entry-content";
    const heading = document.createElement("div");
    heading.className = "entry-label";
    heading.textContent = label;
    content.append(heading);
    let copiedText = label;
    if (payload !== undefined) {
      const details = document.createElement("details");
      details.className = "entry-payload";
      const summary = document.createElement("summary");
      summary.textContent = "Payload";
      const pre = document.createElement("pre");
      pre.textContent = pretty(payload);
      details.append(summary, pre);
      content.append(details);
      copiedText += `\n${pretty(payload)}`;
    }
    const copy = document.createElement("button");
    copy.className = "copy-entry";
    copy.type = "button";
    copy.title = "Copy entry";
    copy.setAttribute("aria-label", "Copy entry");
    copy.textContent = "⧉";
    copy.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(copiedText); showToast("Copied to clipboard"); }
      catch { showToast("Clipboard access is unavailable"); }
    });
    row.append(time, kindNode, content, copy);
    elements.console.append(row);
    elements.console.scrollTop = elements.console.scrollHeight;
  }

  function selectedGateway() {
    return state.gateways.find((item) => item.path === elements.gateway.value);
  }

  function updateGatewaySelection() {
    const gateway = selectedGateway();
    const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
    if (gateway) {
      elements.url.value = `${scheme}//${window.location.host}${gateway.path}`;
      renderEvents();
      updateEventChoices();
    }
  }

  function renderEvents() {
    const gateway = selectedGateway();
    elements.eventList.replaceChildren();
    if (!gateway) {
      const empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = "No registered gateways were discovered.";
      elements.eventList.append(empty);
      return;
    }
    const card = document.createElement("div");
    card.className = "gateway-card";
    const title = document.createElement("p");
    title.className = "gateway-title";
    title.textContent = gateway.path;
    card.append(title);
    if (!gateway.events.length) {
      const empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = "This gateway has no subscribed events.";
      card.append(empty);
    }
    gateway.events.forEach((eventName) => {
      const label = document.createElement("label");
      label.className = "monitor-item";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.checked = !state.monitoredEvents.has(`${gateway.path}:${eventName}`);
      checkbox.setAttribute("aria-label", `Monitor ${eventName}`);
      checkbox.addEventListener("change", () => {
        const key = `${gateway.path}:${eventName}`;
        if (checkbox.checked) state.monitoredEvents.delete(key);
        else state.monitoredEvents.add(key);
      });
      const code = document.createElement("code");
      code.textContent = eventName;
      label.append(checkbox, code);
      card.append(label);
    });
    elements.eventList.append(card);
  }

  function updateEventChoices() {
    const gateway = selectedGateway();
    elements.event.replaceChildren();
    (gateway?.events || []).forEach((eventName) => {
      const option = document.createElement("option");
      option.value = eventName;
      option.textContent = eventName;
      elements.event.append(option);
    });
    elements.event.disabled = !gateway || gateway.events.length === 0;
    if (!gateway?.events.length) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "No subscribed events";
      elements.event.append(option);
    }
    elements.send.disabled = !state.socket || state.socket.readyState !== WebSocket.OPEN || !elements.event.value;
  }

  async function loadGateways() {
    elements.gateway.replaceChildren();
    const loading = document.createElement("option");
    loading.textContent = "Loading gateways…";
    elements.gateway.append(loading);
    const basePath = window.location.pathname.replace(/\/$/, "");
    try {
      const response = await fetch(`${basePath}/api/gateways`, { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error(`Metadata request failed (${response.status})`);
      const metadata = await response.json();
      if (!metadata || !Array.isArray(metadata.gateways)) throw new Error("Gateway metadata has an invalid shape.");
      state.gateways = metadata.gateways.filter((gateway) => gateway && typeof gateway.path === "string" && Array.isArray(gateway.events));
      elements.gatewayCount.textContent = `${state.gateways.length} ${state.gateways.length === 1 ? "gateway" : "gateways"}`;
      elements.gateway.replaceChildren();
      state.gateways.forEach((gateway) => {
        const option = document.createElement("option");
        option.value = gateway.path;
        option.textContent = gateway.path;
        elements.gateway.append(option);
      });
      if (!state.gateways.length) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "No gateways registered";
        elements.gateway.append(option);
      }
      updateGatewaySelection();
      addEntry("system", `Loaded ${state.gateways.length} gateway${state.gateways.length === 1 ? "" : "s"}`);
    } catch (error) {
      elements.gateway.replaceChildren();
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "Could not load gateways";
      elements.gateway.append(option);
      addEntry("error", "Gateway discovery failed", error.message);
    }
  }

  function buildConnection() {
    let url;
    try { url = new URL(elements.url.value); }
    catch { throw new Error("Enter a valid ws:// or wss:// URL."); }
    if (!["ws:", "wss:"].includes(url.protocol)) throw new Error("The connection URL must use ws:// or wss://.");

    let query;
    try { query = JSON.parse(elements.queryParams.value || "{}"); }
    catch (error) { throw new Error(`Query parameters must be valid JSON: ${error.message}`); }
    if (!query || Array.isArray(query) || typeof query !== "object") throw new Error("Query parameters must be a JSON object.");
    Object.entries(query).forEach(([key, value]) => {
      if (Array.isArray(value)) value.forEach((item) => url.searchParams.append(key, String(item)));
      else if (value !== null && value !== undefined && typeof value !== "object") url.searchParams.append(key, String(value));
      else if (value !== null && value !== undefined) throw new Error(`Query parameter '${key}' must be a scalar or array.`);
    });

    const protocols = [];
    if (elements.authMode.value === "query") {
      const key = elements.tokenKey.value.trim();
      const value = elements.tokenValue.value;
      if (!key || !value) throw new Error("Enter both the token parameter name and token value.");
      url.searchParams.set(key, value);
    } else if (elements.authMode.value === "subprotocol") {
      protocols.push(...elements.protocols.value.split(",").map((part) => part.trim()).filter(Boolean));
      if (!protocols.length) throw new Error("Enter at least one WebSocket subprotocol.");
    }
    return { url, protocols };
  }

  function safeConnectionLabel(url) {
    return `${url.origin}${url.pathname}`;
  }

  function connect() {
    if (state.socket && [WebSocket.CONNECTING, WebSocket.OPEN].includes(state.socket.readyState)) return;
    let connection;
    try { connection = buildConnection(); }
    catch (error) { addEntry("error", "Connection configuration", error.message); setStatus("Configuration error", "error"); return; }

    clearTimeout(state.reconnectTimer);
    state.intentionalClose = false;
    setStatus("Connecting…", "connecting");
    addEntry("system", `Connecting to ${safeConnectionLabel(connection.url)}`);
    try { state.socket = new WebSocket(connection.url.href, connection.protocols); }
    catch (error) { setStatus("Connection error", "error"); addEntry("error", "Could not create WebSocket", error.message); return; }

    const socket = state.socket;
    socket.addEventListener("open", () => {
      if (state.socket !== socket) return;
      setStatus("Connected", "connected");
      elements.send.disabled = !elements.event.value;
      addEntry("system", "Connected");
    });
    socket.addEventListener("message", (message) => {
      let frame;
      try { frame = JSON.parse(message.data); }
      catch { addEntry("in", "Raw server message", message.data); return; }
      if (!frame || typeof frame !== "object" || Array.isArray(frame)) { addEntry("in", "Server message", frame); return; }
      const eventName = typeof frame.event === "string" ? frame.event : "(no event)";
      const gateway = selectedGateway();
      const knownEvent = gateway?.events.includes(eventName);
      const monitored = !knownEvent || !state.monitoredEvents.has(`${gateway.path}:${eventName}`);
      if (eventName === "error" || monitored) addEntry(eventName === "error" ? "error" : "in", `← ${eventName}`, frame.data);
    });
    socket.addEventListener("error", () => {
      addEntry("error", "WebSocket connection error", "The browser does not expose handshake response details. Check the server logs and connection URL.");
    });
    socket.addEventListener("close", (event) => {
      if (state.socket !== socket) return;
      state.socket = null;
      setStatus("Disconnected", "idle");
      elements.send.disabled = true;
      addEntry(event.code === 1000 ? "system" : "error", `Connection closed · code ${event.code}${event.reason ? ` · ${event.reason}` : ""}`);
      if (!state.intentionalClose && $("auto-reconnect").checked) {
        setStatus("Reconnecting…", "connecting");
        state.reconnectTimer = setTimeout(connect, 1200);
      }
    });
  }

  function disconnect() {
    state.intentionalClose = true;
    clearTimeout(state.reconnectTimer);
    if (state.socket) state.socket.close(1000, "Disconnected from playground");
  }

  function sendMessage() {
    if (!state.socket || state.socket.readyState !== WebSocket.OPEN) return;
    let data;
    try { data = JSON.parse(elements.payload.value); }
    catch (error) { elements.feedback.textContent = `Invalid JSON: ${error.message}`; elements.feedback.className = "feedback invalid"; return; }
    const frame = { event: elements.event.value, data };
    try {
      state.socket.send(JSON.stringify(frame));
      addEntry("out", `→ ${frame.event}`, frame.data);
    } catch (error) { addEntry("error", "Message could not be sent", error.message); }
  }

  function validatePayload() {
    try {
      JSON.parse(elements.payload.value);
      elements.feedback.textContent = "Valid JSON · ready to send";
      elements.feedback.className = "feedback valid";
    } catch (error) {
      elements.feedback.textContent = `Invalid JSON: ${error.message}`;
      elements.feedback.className = "feedback invalid";
    }
  }

  elements.gatewayCount = $("gateway-count");
  elements.gateway.addEventListener("change", updateGatewaySelection);
  elements.event.addEventListener("change", () => { elements.send.disabled = !state.socket || state.socket.readyState !== WebSocket.OPEN || !elements.event.value; });
  elements.authMode.addEventListener("change", () => {
    document.querySelectorAll(".auth-dependent").forEach((item) => item.classList.remove("visible"));
    if (elements.authMode.value === "query") document.querySelectorAll(".token-key-field, .token-value-field").forEach((item) => item.classList.add("visible"));
    if (elements.authMode.value === "subprotocol") document.querySelector(".protocols-field").classList.add("visible");
  });
  elements.connect.addEventListener("click", connect);
  elements.disconnect.addEventListener("click", disconnect);
  elements.send.addEventListener("click", sendMessage);
  elements.payload.addEventListener("input", validatePayload);
  $("refresh-gateways").addEventListener("click", loadGateways);
  $("clear-console").addEventListener("click", () => {
    elements.console.replaceChildren();
    state.consoleEntries = 0;
    elements.consoleCount.textContent = "0 entries";
    const empty = document.createElement("p");
    empty.className = "console-empty";
    empty.textContent = "Console cleared.";
    elements.console.append(empty);
  });

  validatePayload();
  setStatus("Disconnected", "idle");
  loadGateways();
})();
