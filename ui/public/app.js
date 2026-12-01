import { setupYouTube } from "./youtube.js";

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
  youtube: $("#youtube-open"),
  jobVideos: $("#job-videos"),
  status: $("#status"),
  elapsed: $("#elapsed"),
  autoscroll: $("#autoscroll"),
  jobPrompt: $("#job-prompt"),
  jobAttachments: $("#job-attachments"),
  log: $("#log"),
  dropzone: $("#dropzone"),
  fileInput: $("#file-input"),
  pickFiles: $("#pick-files"),
  attachments: $("#attachments"),
};

const IMAGE_EXT = [".png", ".jpg", ".jpeg", ".webp", ".gif"];
const VIDEO_EXT = [".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"];
const MAX_ATTACHMENTS = 10;
const MAX_IMAGE_BYTES = 50 * 1024 ** 2;
const MAX_VIDEO_BYTES = 4 * 1024 ** 3;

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
const state = { agents: [], currentJob: null, events: null, timer: null, previewPath: null, attachments: [] };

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

const formatBytes = (bytes) =>
  bytes >= 1e9 ? `${(bytes / 1e9).toFixed(2)} GB` : bytes >= 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1e3))} KB`;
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

// Attachments
const mediaUrl = (relPath) => `/media?path=${encodeURIComponent(relPath)}`;
const extensionOf = (name) => (/\.[^.]+$/.exec(name.toLowerCase()) ?? [""])[0];

function fileKind(name) {
  const ext = extensionOf(name);
  if (IMAGE_EXT.includes(ext)) return "image";
  if (VIDEO_EXT.includes(ext)) return "video";
  return null;
}

function isUploading() {
  return state.attachments.some((item) => item.status === "uploading");
}

function persistAttachments() {
  const ids = state.attachments.filter((item) => item.status === "ready").map((item) => item.upload.id);
  localStorage.setItem("cinema.attachments", JSON.stringify(ids));
}

function attachmentThumb(kind, poster) {
  if (poster) return el("img", { class: "thumb", src: mediaUrl(poster), alt: "", loading: "lazy" });
  return el("span", { class: "thumb placeholder", "aria-hidden": "true" }, kind === "video" ? "▶" : "▣");
}

function attachmentMeta(item) {
  if (item.status === "uploading") {
    return item.progress >= 1 ? "Đang phân tích…" : `Đang tải lên ${Math.round(item.progress * 100)}%`;
  }
  if (item.status === "error") return item.error;
  const upload = item.upload;
  const parts = [upload.kind === "image" ? "Ảnh" : "Video", formatBytes(upload.size)];
  if (upload.width) parts.push(`${upload.width}×${upload.height}`);
  if (upload.duration) parts.push(formatDuration(upload.duration * 1000));
  if (upload.kind === "video") parts.push(`${upload.frames.length} khung hình cho AI`);
  return parts.join(" · ");
}

function renderAttachments() {
  els.attachments.replaceChildren(
    ...state.attachments.map((item) =>
      el(
        "li",
        { class: `attachment ${item.status}` },
        attachmentThumb(item.kind, item.upload?.poster),
        el(
          "div",
          { class: "attachment-body" },
          el("span", { class: "attachment-name", title: item.name }, item.name),
          el("span", { class: "attachment-meta" }, attachmentMeta(item)),
          item.status === "uploading"
            ? el("progress", { max: "1", value: String(item.progress), "aria-label": `Tiến độ tải ${item.name}` })
            : null,
        ),
        el(
          "button",
          { type: "button", class: "remove", "aria-label": `Bỏ ${item.name}`, onclick: () => removeAttachment(item) },
          "×",
        ),
      ),
    ),
  );
  updateControls();
}

function uploadFile(item) {
  const xhr = new XMLHttpRequest();
  item.xhr = xhr;
  xhr.open("POST", `/api/uploads?name=${encodeURIComponent(item.name)}`);
  xhr.setRequestHeader("Content-Type", "application/octet-stream");
  xhr.upload.addEventListener("progress", (event) => {
    if (!event.lengthComputable) return;
    item.progress = event.loaded / event.total;
    renderAttachments();
  });
  xhr.addEventListener("load", () => {
    let data = {};
    try {
      data = JSON.parse(xhr.responseText);
    } catch {
      // Non-JSON error bodies fall through to the status message below.
    }
    if (xhr.status === 201 && data.upload) {
      item.status = "ready";
      item.upload = data.upload;
      item.kind = data.upload.kind;
    } else {
      item.status = "error";
      item.error = data.error || `Lỗi ${xhr.status}`;
    }
    item.xhr = null;
    persistAttachments();
    renderAttachments();
  });
  xhr.addEventListener("error", () => {
    item.status = "error";
    item.error = "Mất kết nối khi tải lên.";
    item.xhr = null;
    renderAttachments();
  });
  xhr.send(item.file);
}

function addFiles(fileList) {
  showError("");
  const problems = [];
  for (const file of fileList) {
    const kind = fileKind(file.name) ?? (file.type.startsWith("image/") && IMAGE_EXT.includes(`.${file.type.split("/")[1]}`) ? "image" : null);
    if (!kind) {
      problems.push(`${file.name}: định dạng không hỗ trợ`);
      continue;
    }
    if (file.size > (kind === "image" ? MAX_IMAGE_BYTES : MAX_VIDEO_BYTES)) {
      problems.push(`${file.name}: quá lớn`);
      continue;
    }
    if (state.attachments.length >= MAX_ATTACHMENTS) {
      problems.push(`Chỉ đính kèm tối đa ${MAX_ATTACHMENTS} tệp`);
      break;
    }
    // Pasted screenshots have no extension; give them one so the server accepts them.
    const name = fileKind(file.name) ? file.name : `${file.name || "pasted"}.${file.type.split("/")[1]}`;
    const item = { key: crypto.randomUUID(), file, name, kind, status: "uploading", progress: 0 };
    state.attachments.push(item);
    uploadFile(item);
  }
  if (problems.length) showError(problems.join(". "));
  renderAttachments();
}

async function removeAttachment(item) {
  state.attachments = state.attachments.filter((other) => other !== item);
  item.xhr?.abort();
  persistAttachments();
  renderAttachments();
  if (item.status === "ready") {
    await api(`/api/uploads/${encodeURIComponent(item.upload.id)}`, { method: "DELETE" }).catch(() => {});
  }
}

async function restoreAttachments() {
  let ids = [];
  try {
    ids = JSON.parse(localStorage.getItem("cinema.attachments") ?? "[]");
  } catch {
    ids = [];
  }
  const restored = await Promise.all(
    ids.map((id) => api(`/api/uploads/${encodeURIComponent(id)}`).then((data) => data.upload).catch(() => null)),
  );
  state.attachments = restored
    .filter(Boolean)
    .map((upload) => ({ key: upload.id, name: upload.name, kind: upload.kind, status: "ready", progress: 1, upload }));
  persistAttachments();
  renderAttachments();
}

function setupAttachments() {
  els.pickFiles.addEventListener("click", () => els.fileInput.click());
  els.fileInput.addEventListener("change", () => {
    addFiles([...els.fileInput.files]);
    els.fileInput.value = "";
  });
  let depth = 0;
  const hasFiles = (event) => [...(event.dataTransfer?.types ?? [])].includes("Files");
  els.form.addEventListener("dragenter", (event) => {
    if (!hasFiles(event)) return;
    depth += 1;
    els.dropzone.classList.add("dragging");
  });
  els.form.addEventListener("dragleave", () => {
    depth = Math.max(0, depth - 1);
    if (!depth) els.dropzone.classList.remove("dragging");
  });
  els.form.addEventListener("dragover", (event) => {
    if (hasFiles(event)) event.preventDefault();
  });
  els.form.addEventListener("drop", (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    depth = 0;
    els.dropzone.classList.remove("dragging");
    addFiles([...event.dataTransfer.files]);
  });
  els.prompt.addEventListener("paste", (event) => {
    const files = [...(event.clipboardData?.files ?? [])];
    if (!files.length) return;
    event.preventDefault();
    addFiles(files);
  });
}

function renderJobAttachments(job) {
  const items = job.attachments ?? [];
  els.jobAttachments.hidden = !items.length;
  els.jobAttachments.replaceChildren(
    ...items.map((item) =>
      el(
        "li",
        { class: "attachment" },
        el(
          "a",
          { href: mediaUrl(item.path), target: "_blank", rel: "noopener", title: item.name },
          attachmentThumb(item.kind, item.poster),
        ),
        el("span", { class: "attachment-name", title: item.name }, item.name),
      ),
    ),
  );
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
  els.youtube.hidden = !/\.(mp4|mov|webm)$/i.test(video.path);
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
                `${STATUS_TEXT[job.status] ?? job.status} · ${job.agentLabel}${job.attachments?.length ? ` · ${job.attachments.length} tệp` : ""} · ${formatTime(job.startedAt)}`,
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
  const uploading = isUploading();
  els.run.disabled = running || uploading || !selectedAgent();
  els.run.textContent = running ? "Đang chạy…" : uploading ? "Đang tải tệp…" : "Chạy";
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
  renderJobAttachments(job);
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
  if (isUploading()) {
    showError("Hãy chờ tải tệp xong.");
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
        attachments: state.attachments.filter((item) => item.status === "ready").map((item) => item.upload.id),
      }),
    });
    // The run now owns these uploads; start the next request with an empty tray.
    state.attachments = [];
    persistAttachments();
    renderAttachments();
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
  setupAttachments();
  els.cancel.addEventListener("click", cancel);
  els.refreshAgents.addEventListener("click", () => loadAgents(true));
  els.refreshVideos.addEventListener("click", loadVideos);
}

async function init() {
  setupForm();
  setupYouTube(() => state.previewPath);
  loadVideos();
  restoreAttachments();
  const [, jobsData] = await Promise.all([loadAgents(), loadJobs().catch(() => null)]);
  const resume = jobsData?.activeJobId ?? jobsData?.jobs[0]?.id;
  if (resume) await openJob(resume).catch(() => {});
}

init();
