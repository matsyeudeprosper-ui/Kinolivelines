"use strict";
(() => {
  const el = id => document.getElementById(id);
  let token = "", busy = false;
  const status = text => { el("status").textContent = text; };
  async function request(path, message) {
    const headers = {Authorization: "Bearer " + token};
    const options = {headers, cache: "no-store", credentials: "omit", redirect: "error"};
    if (message !== undefined) {
      options.method = "POST";
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify({message});
    }
    const response = await fetch(path, options);
    if (!response.ok) throw new Error("Request failed");
    return response.json();
  }
  function bubble(text, role) {
    const node = document.createElement("div");
    node.className = "bubble " + role;
    node.dir = "auto";
    node.textContent = text;
    el("messages").append(node);
    el("messages").scrollTop = el("messages").scrollHeight;
  }
  el("unlock").addEventListener("submit", async event => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    token = el("token").value;
    el("token").value = "";
    try {
      const result = await request("/health");
      if (result.mode !== "lab_dialogue" || result.production_actions !== false) throw new Error();
      el("unlock").hidden = true; el("chat").hidden = false;
      status("Connected. Dialogue only.");
    } catch { token = ""; status("Connection failed. Check your Lab access token."); }
    finally { busy = false; }
  });
  el("send").addEventListener("submit", async event => {
    event.preventDefault();
    if (busy || !token) return;
    const message = el("message").value;
    if (!message.trim()) return;
    busy = true;
    el("send").querySelector("button").disabled = true;
    status("Kino is responding…");
    try {
      const result = await request("/api/chat", message);
      if (typeof result.reply !== "string" || result.external_actions !== 0) throw new Error();
      bubble(message, "user"); bubble(result.reply, "assistant");
      el("message").value = ""; status("Connected. Dialogue only.");
    } catch { status("No confirmed reply. Request was not automatically retried."); }
    finally { busy = false; el("send").querySelector("button").disabled = false; }
  });
  el("lock").addEventListener("click", () => {
    if (busy) return;
    token = ""; el("messages").replaceChildren(); el("message").value = "";
    el("chat").hidden = true; el("unlock").hidden = false;
    status("Disconnected. Server test history remains until reset or restart.");
  });
})();