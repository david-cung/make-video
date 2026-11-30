const $ = (selector) => document.querySelector(selector);

const els = {
  form: $("#job-form"),
  agentList: $("#agent-list"),
  refreshAgents: $("#refresh-agents"),
  prompt: $("#prompt"),
  examples: $("#examples"),
  model: $("#model"),
  fullAccess: $("#full-access"),
  autoApprove: $("#auto-approve"),
  run: $("#run"),
  cancel: $("#cancel"),
  formError: $("#form-error"),
  jobList: $("#job-list"),
  videoList: $("#video-list"),
  refreshVideos: $("#refresh-videos"),
  player: $("#player"),
  playerEmpty: $("#player-empty"),
  previewName: $("#preview-name"),
  download: $("#download"),
  jobVideos: $("#job-videos"),
  status: $("#status"),
  elapsed: $("#elapsed"),
  autoscroll: $("#autoscroll"),
  jobPrompt: $("#job-prompt"),
  log: $("#log"),
};

const EXAMPLES = [
  "Làm phim tài liệu tiếng Anh 60 giây giải thích vì sao có thuỷ triều, giọng bm_george.",
  "Render mẫu Titanic 20 giây từ storyboards/titanic-sample.json với giọng am_michael.",
  "Render tập hoạt hình từ animation-studio/episodes/pilot.json.",
];

const STATUS_TEXT = {
  running: "Đang chạy",
  succeeded: "Hoàn tất",
  failed: "Lỗi",
  cancelled: "Đã dừng",
  interrupted: "Bị gián đoạn",
};

const MAX_DOM_LINES = 4000;
const state = { agents: [], currentJob: null, events: null, timer: null, previewPath: null };

async function api(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: options.body ? { "Content-Type": "application/json" } : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Lỗi ${response.status}`);
  return data;
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null && value !== false) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

const formatBytes = (bytes) => (bytes >= 1e9 ? `${(bytes / 1e9).toFixed(2)} GB` : `${(bytes / 1e6).toFixed(1)} MB`);
const formatTime = (ms) => new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" }).format(ms);

function formatDuration(ms) {
  const total = Math.max(0, Math.round(ms / 1000));
  const minutes = Math.floor(total / 60);
  const seconds = String(total % 60).padStart(2, "0");
  return minutes >= 60 ? `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}:${seconds}` : `${minutes}:${seconds}`;
}

function showError(message) {
  els.formError.textContent = message;
  els.formError.hidden = !message;
}

// Agents
function selectedAgent() {
  return els.agentList.querySelector("input[name=agent]:checked")?.value ?? null;
}

function renderAgents() {
  const saved = localStorage.getItem("cinema.agent");
  const firstAvailable = state.agents.find((agent) => agent.available)?.id;
  const chosen = state.agents.some((agent) => agent.id === saved && agent.available) ? saved : firstAvailable;
  els.agentList.replaceChildren(
    ...state.agents.map((agent) =>
      el(
        "label",
        { class: `agent-card${agent.available ? "" : " unavailable"}`, title: agent.bin ?? "Không tìm thấy trên PATH" },
        el("input", {
          type: "radio",
          name: "agent",
          value: agent.id,
          checked: agent.id === chosen,
          disabled: !agent.available,
          onchange: () => localStorage.setItem("cinema.agent", agent.id),
        }),
        el("span", { class: "agent-name" }, agent.label),
        el("span", { class: "agent-meta" }, agent.available ? agent.version || "Sẵn sàng" : "Không tìm thấy"),
      ),
    ),
  );
  if (!firstAvailable) {
    els.agentList.append(
      el("p", { class: "error" }, "Không tìm thấy Codex CLI, Cursor CLI (cursor-agent/agent) hoặc Copilot CLI trên PATH."),
    );
  }
  updateControls();
}

async function loadAgents(refresh = false) {
  els.refreshAgents.disabled = true;
  if (refresh) els.agentList.replaceChildren(el("p", { class: "muted" }, "Đang dò các CLI trên máy…"));
  try {
    const data = await api(`/api/agents${refresh ? "?refresh=1" : ""}`);
    state.agents = data.agents;
    renderAgents();
  } catch (error) {
    els.agentList.replaceChildren(el("p", { class: "error" }, error.message));
  } finally {
    els.refreshAgents.disabled = false;
  }
}

// Preview
function previewVideo(video, { autoplay = false } = {}) {
  if (!video) return;
  const query = `path=${encodeURIComponent(video.path)}&v=${Math.round(video.mtimeMs)}`;
  state.previewPath = video.path;
  els.player.hidden = false;
  els.playerEmpty.hidden = true;
  els.player.src = `/media?${query}`;
  els.previewName.textContent = `${video.path} · ${formatBytes(video.size)}`;
  els.download.href = `/media?${query}&download=1`;
  els.download.hidden = false;
  for (const chip of document.querySelectorAll("[data-video-path]")) {
    chip.classList.toggle("active", chip.dataset.videoPath === video.path);
  }
  if (autoplay) els.player.play().catch(() => {});
}

function renderJobVideos(job) {
  const videos = job?.videos ?? [];
  els.jobVideos.replaceChildren(
    ...videos.map((video) =>
      el(
        "button",
        {
          type: "button",
          class: `chip${video.path === state.previewPath ? " active" : ""}`,
          dataset: { videoPath: video.path },
          onclick: () => previewVideo(video),
        },
        video.path.split("/").pop(),
      ),
    ),
  );
}

async function loadVideos() {
  try {
    const { videos } = await api("/api/videos");
    els.videoList.replaceChildren(
      ...(videos.length
        ? videos.map((video) =>
            el(
              "li",
              {},
              el(
                "button",
                {
                  type: "button",
                  class: `item${video.path === state.previewPath ? " active" : ""}`,
                  dataset: { videoPath: video.path },
                  onclick: () => previewVideo(video, { autoplay: true }),
                },
                el("span", { class: "item-title" }, video.path.replace(/^output\//, "")),
                el("span", { class: "item-meta" }, `${formatBytes(video.size)} · ${formatTime(video.mtimeMs)}`),
              ),
            ),
          )
        : [el("li", { class: "muted" }, "Chưa có video trong output/.")]),
    );
  } catch (error) {
    els.videoList.replaceChildren(el("li", { class: "error" }, error.message));
  }
}

// Jobs
async function loadJobs() {
  const data = await api("/api/jobs");
  els.jobList.replaceChildren(
    ...(data.jobs.length
      ? data.jobs.map((job) =>
          el(
            "li",
            {},
            el(
              "button",
              {
                type: "button",
                class: `item${job.id === state.currentJob?.id ? " active" : ""}`,
                onclick: () => openJob(job.id),
              },
              el("span", { class: "item-title" }, job.prompt),
              el(
                "span",
                { class: "item-meta" },
                el("span", { class: `dot ${job.status}` }),
                `${STATUS_TEXT[job.status] ?? job.status} · ${job.agentLabel} · ${formatTime(job.startedAt)}`,
              ),
            ),
          ),
        )
      : [el("li", { class: "muted" }, "Chưa có lượt chạy nào.")]),
  );
  return data;
}

function isRunning() {
  return state.currentJob?.status === "running";
}

function updateControls() {
  const running = isRunning();
  els.run.disabled = running || !selectedAgent();
  els.run.textContent = running ? "Đang chạy…" : "Chạy";
  els.cancel.hidden = !running;
}

function updateElapsed() {
  const job = state.currentJob;
  els.elapsed.textContent = job ? formatDuration((job.endedAt ?? Date.now()) - job.startedAt) : "";
}

function applyJob(job) {
  const wasRunning = isRunning() && state.currentJob?.id === job.id;
  const previousFinal = state.currentJob?.id === job.id ? state.currentJob.finalVideo?.path : undefined;
  state.currentJob = job;
  els.status.textContent = STATUS_TEXT[job.status] ?? job.status;
  els.status.className = `badge ${job.status}`;
  els.jobPrompt.textContent = `${job.agentLabel}${job.model ? ` (${job.model})` : ""}: ${job.prompt}`;
  els.jobPrompt.hidden = false;
  renderJobVideos(job);
  updateElapsed();
  clearInterval(state.timer);
  if (job.status === "running") state.timer = setInterval(updateElapsed, 1000);
  updateControls();

  const finished = job.status !== "running";
  if (finished && job.finalVideo && (wasRunning || previousFinal === undefined)) {
    previewVideo(job.finalVideo, { autoplay: wasRunning });
    if (wasRunning) els.player.scrollIntoView({ behavior: "smooth", block: "center" });
  } else if (!state.previewPath && job.videos.length) {
    previewVideo(job.videos.at(-1));
  }
  if (finished && wasRunning) {
    loadJobs().catch(() => {});
    loadVideos();
  }
}

function appendLog(entries, { replace = false } = {}) {
  const nearBottom = els.log.scrollHeight - els.log.scrollTop - els.log.clientHeight < 40;
  const fragment = document.createDocumentFragment();
  for (const entry of entries) {
    fragment.append(el("div", { class: `line ${entry.stream}` }, entry.text || "\u00a0"));
  }
  if (replace) els.log.replaceChildren(fragment);
  else els.log.append(fragment);
  while (els.log.childElementCount > MAX_DOM_LINES) els.log.firstElementChild.remove();
  if (els.autoscroll.checked && (replace || nearBottom || isRunning())) els.log.scrollTop = els.log.scrollHeight;
}

function closeEvents() {
  state.events?.close();
  state.events = null;
}

function followJob(id) {
  closeEvents();
  const events = new EventSource(`/api/jobs/${encodeURIComponent(id)}/events`);
  state.events = events;
  events.addEventListener("snapshot", (event) => {
    const data = JSON.parse(event.data);
    appendLog(data.lines, { replace: true });
    applyJob(data.job);
    if (data.job.status !== "running") closeEvents();
  });
  events.addEventListener("log", (event) => appendLog([JSON.parse(event.data)]));
  events.addEventListener("job", (event) => {
    const job = JSON.parse(event.data);
    applyJob(job);
    if (job.status !== "running") closeEvents();
  });
}

async function openJob(id) {
  closeEvents();
  const data = await api(`/api/jobs/${encodeURIComponent(id)}`);
  state.currentJob = null;
  state.previewPath = null;
  appendLog(data.lines, { replace: true });
  applyJob(data.job);
  if (data.job.status === "running") followJob(id);
  loadJobs().catch(() => {});
}

async function submit(event) {
  event?.preventDefault();
  showError("");
  const prompt = els.prompt.value.trim();
  if (!prompt) {
    showError("Hãy nhập prompt.");
    els.prompt.focus();
    return;
  }
  const agent = selectedAgent();
  if (!agent) {
    showError("Chưa có agent nào khả dụng.");
    return;
  }
  els.run.disabled = true;
  try {
    const { job } = await api("/api/jobs", {
      method: "POST",
      body: JSON.stringify({
        agent,
        prompt,
        model: els.model.value.trim(),
        fullAccess: els.fullAccess.checked,
        autoApprove: els.autoApprove.checked,
      }),
    });
    state.currentJob = null;
    els.log.replaceChildren();
    applyJob(job);
    followJob(job.id);
    loadJobs().catch(() => {});
  } catch (error) {
    showError(error.message);
  } finally {
    updateControls();
  }
}

async function cancel() {
  if (!state.currentJob) return;
  els.cancel.disabled = true;
  try {
    await api(`/api/jobs/${encodeURIComponent(state.currentJob.id)}/cancel`, { method: "POST", body: "{}" });
  } catch (error) {
    showError(error.message);
  } finally {
    els.cancel.disabled = false;
  }
}

function setupForm() {
  els.prompt.value = localStorage.getItem("cinema.prompt") ?? "";
  els.model.value = localStorage.getItem("cinema.model") ?? "";
  els.fullAccess.checked = localStorage.getItem("cinema.fullAccess") !== "false";
  els.autoApprove.checked = localStorage.getItem("cinema.autoApprove") !== "false";
  els.prompt.addEventListener("input", () => localStorage.setItem("cinema.prompt", els.prompt.value));
  els.model.addEventListener("input", () => localStorage.setItem("cinema.model", els.model.value));
  els.fullAccess.addEventListener("change", () => localStorage.setItem("cinema.fullAccess", els.fullAccess.checked));
  els.autoApprove.addEventListener("change", () => localStorage.setItem("cinema.autoApprove", els.autoApprove.checked));
  els.prompt.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) submit(event);
  });
  els.examples.replaceChildren(
    ...EXAMPLES.map((text) =>
      el(
        "button",
        {
          type: "button",
          class: "chip",
          onclick: () => {
            els.prompt.value = text;
            localStorage.setItem("cinema.prompt", text);
            els.prompt.focus();
          },
        },
        text,
      ),
    ),
  );
  els.form.addEventListener("submit", submit);
  els.cancel.addEventListener("click", cancel);
  els.refreshAgents.addEventListener("click", () => loadAgents(true));
  els.refreshVideos.addEventListener("click", loadVideos);
}

async function init() {
  setupForm();
  loadVideos();
  const [, jobsData] = await Promise.all([loadAgents(), loadJobs().catch(() => null)]);
  const resume = jobsData?.activeJobId ?? jobsData?.jobs[0]?.id;
  if (resume) await openJob(resume).catch(() => {});
}

init();
