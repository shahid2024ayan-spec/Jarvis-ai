"use strict";
const $ = (id) => document.getElementById(id);
const token = location.hash.slice(1) || sessionStorage.getItem("t") || "";
sessionStorage.setItem("t", token);
history.replaceState(null, "", "/");
let conv = 0;
let wakeSet = false;

async function api(path, body) {
  const res = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "X-Jarvis-Token": token },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error((await res.json()).error);
  return res.json();
}

function setState(state, label) {
  $("orb").dataset.state = state;
  $("status").textContent = label;
}

// All dynamic text goes through textContent, never innerHTML.
function el(tag, text, cls) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function button(label, action) {
  const b = el("button", label);
  b.type = "button";
  b.onclick = () => action().catch(showError);
  return b;
}

function fill(id, items, render, empty) {
  $(id).replaceChildren(...(items.length ? items.map(render) : [el("li", empty, "muted")]));
}

function showError(err) {
  setState("idle", "Error: " + err.message);
}

async function refresh() {
  const q = new URLSearchParams({ conv, q: $("search").value, mq: $("msearch").value });
  const s = await api("/api/state?" + q);
  fill("convs", s.conversations, (c) => {
    const li = el("li", "");
    const b = button(c.title, async () => { conv = c.id; await refresh(); });
    if (c.id === conv) b.setAttribute("aria-current", "true");
    li.append(b);
    return li;
  }, "No chats yet");
  $("log").replaceChildren(...s.messages.map((m) => el("p", m.content, m.role)));
  $("log").scrollTop = $("log").scrollHeight;
  fill("tasks", s.tasks, (t) => {
    const due = t.due ? " (" + new Date(t.due * 1000).toLocaleString() + ")" : "";
    const li = el("li", t.title + due);
    li.append(button("Done", async () => { await api("/api/task/done", { id: t.id }); await refresh(); }));
    return li;
  }, "No open tasks");
  fill("events", s.events, (e) => el("li", new Date(e.start * 1000).toLocaleString() + " " + e.title), "No upcoming events");
  $("quick").replaceChildren(...["briefing", "progress", "projects", "workflows", "insights", ...s.workflows]
    .map((name) => button(name, () => send(name))));
  if (!wakeSet) { $("word").value = s.wake; wakeSet = true; }
  fill("memories", s.memories, (m) => {
    const li = el("li", m.text);
    li.append(button("Edit", async () => {
      const text = prompt("Edit memory", m.text);
      if (text && text.trim()) { await api("/api/memory/edit", { id: m.id, text }); await refresh(); }
    }), button("Delete", async () => {
      if (confirm("Delete this memory?")) { await api("/api/memory/delete", { id: m.id }); await refresh(); }
    }));
    return li;
  }, "Nothing saved");
  $("device").textContent = s.device;
  fill("providers", s.providers, (p) => el("li", `${p.name}: ${p.model} (${p.local ? "local" : "cloud"})`), "None enabled");
  fill("audit", s.audit, (a) => el("li", `${a.action}: ${a.outcome}`), "Nothing yet");
  fill("caps", s.capabilities, (c) => el("li", `${c.feature}: ${c.status}${c.note ? ". " + c.note : ""}`), "");
}

function speak(text) {
  if (!$("speak").checked || !window.speechSynthesis) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text.slice(0, 600));
  u.lang = $("lang").value;
  u.voice = speechSynthesis.getVoices().find((v) => v.name === $("voice").value) || null;
  u.onstart = () => setState("speaking", "Speaking");
  u.onend = () => setState("idle", "Ready");
  speechSynthesis.speak(u);
}

function showApproval(a) {
  const card = el("div", "", "approval");
  card.append(el("strong", "Allow " + a.tool + "?"), el("pre", JSON.stringify(a.args, null, 2)));
  if (a.sends_to) card.append(el("p", "The result will be sent to " + a.sends_to + " (cloud)."));
  const answer = async (allow) => {
    card.remove();
    await handle(await api("/api/approve", { token: a.token, allow }));
  };
  card.append(button("Allow", () => answer(true)), button("Deny", () => answer(false)));
  $("approvals").append(card);
}

async function handle(result) {
  setState("idle", "Ready");
  if (result.approval) showApproval(result.approval);
  await refresh();
  speak(result.reply);
}

async function send(text) {
  setState("processing", "Thinking");
  const result = await api("/api/chat", { conv, text });
  conv = result.conv;
  await handle(result);
}

$("form").onsubmit = (e) => {
  e.preventDefault();
  const text = $("text").value.trim();
  if (!text) return;
  $("text").value = "";
  send(text).catch(showError);
};
$("new").onclick = () => { conv = 0; $("approvals").replaceChildren(); refresh().catch(showError); };
$("search").oninput = $("msearch").oninput = () => refresh().catch(showError);
const saved = (() => { try { return localStorage.getItem("theme"); } catch { return null; } })();
document.body.classList.toggle("light", saved === "light");
$("theme").onclick = () => {
  const light = document.body.classList.toggle("light");
  try { localStorage.setItem("theme", light ? "light" : "dark"); } catch { /* not saved */ }
};
$("notify").onclick = () => window.Notification && Notification.requestPermission();

// The browser asks which screen or window to share; one frame is taken, then sharing stops.
$("screen").onclick = async () => {
  let stream;
  try {
    stream = await navigator.mediaDevices.getDisplayMedia({ video: true });
    const video = document.createElement("video");
    video.srcObject = stream;
    await video.play();
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    stream.getTracks().forEach((t) => t.stop());
    setState("processing", "Reading screen");
    const result = await api("/api/capture", { conv, image: canvas.toDataURL("image/png") });
    conv = result.conv;
    await handle(result);
  } catch (err) {
    showError(err);
  } finally {
    if (stream) stream.getTracks().forEach((t) => t.stop());
  }
};

// Voice input. The microphone is used only while the Mic button is active.
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
if (!Recognition) {
  $("mic").disabled = true;
  $("mic").title = "This browser has no speech recognition";
}
$("mic").onclick = () => {
  if (rec) { const r = rec; rec = null; r.stop(); setState("idle", "Ready"); return; }
  rec = new Recognition();
  rec.lang = $("lang").value;
  rec.continuous = true;
  rec.onresult = (e) => {
    let said = e.results[e.results.length - 1][0].transcript.trim();
    if ($("wake").checked) {
      const word = $("word").value.trim().toLowerCase();
      const at = said.toLowerCase().indexOf(word);
      if (!word || at < 0) return;
      said = said.slice(at + word.length).replace(/^[\s,.!]+/, "");
    }
    if (said && !(window.speechSynthesis && speechSynthesis.speaking)) send(said).catch(showError);
  };
  rec.onerror = (e) => { rec = null; setState("idle", "Microphone error: " + e.error); };
  rec.onend = () => { if (rec) rec.start(); };
  rec.start();
  setState("listening", "Listening");
};

function loadVoices() {
  $("voice").replaceChildren(el("option", "Default voice"),
    ...speechSynthesis.getVoices().map((v) => el("option", v.name)));
}
if (window.speechSynthesis) { loadVoices(); speechSynthesis.onvoiceschanged = loadVoices; }

setInterval(async () => {
  try {
    const { due } = await api("/api/due", {});
    for (const t of due) {
      $("approvals").append(el("div", "Reminder: " + t.title, "approval"));
      speak("Reminder: " + t.title);
      if (window.Notification && Notification.permission === "granted") new Notification("JARVIS", { body: t.title });
    }
  } catch (err) { showError(err); }
}, 5000);

refresh().catch(showError);
