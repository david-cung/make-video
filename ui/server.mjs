#!/usr/bin/env node
import crypto from "node:crypto";
import fs from "node:fs";
import fsp from "node:fs/promises";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  buildAgentArgs,
  detectAgents,
  findVideoMarkers,
  formatCursorLine,
  killTree,
  spawnCommand,
  stripAnsi,
  supportsImages,
  validateModel,
} from "./agents.mjs";
import { createUploadStore, describeAttachments, visionImages } from "./uploads.mjs";
import { createYouTubeRoutes } from "./youtube.mjs";

const ROOT = path.resolve(fileURLToPath(new URL("..", import.meta.url)));
const OUTPUT_DIR = path.join(ROOT, "output");
const JOBS_DIR = path.join(ROOT, ".cache", "ui-jobs");
const UPLOADS_DIR = path.join(ROOT, ".cache", "ui-uploads");
const PUBLIC_DIR = path.join(ROOT, "ui", "public");
const HOST = "127.0.0.1";
const cliPort = process.argv.indexOf("--port");
const PORT = Number(cliPort >= 0 ? process.argv[cliPort + 1] : process.env.CINEMA_UI_PORT || 4318);
const MAX_LINES = 5000;
const MAX_ATTACHMENTS = 10;
const VIDEO_EXT = /\.(mp4|mov|webm)$/i;
const MEDIA_TYPES = {
  ".mp4": "video/mp4",
  ".m4v": "video/mp4",
  ".mov": "video/quicktime",
  ".webm": "video/webm",
  ".mkv": "video/x-matroska",
  ".avi": "video/x-msvideo",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".gif": "image/gif",
};
const STATIC_FILES = {
  "/": ["index.html", "text/html; charset=utf-8"],
  "/index.html": ["index.html", "text/html; charset=utf-8"],
  "/app.js": ["app.js", "text/javascript; charset=utf-8"],
  "/youtube.js": ["youtube.js", "text/javascript; charset=utf-8"],
  "/styles.css": ["styles.css", "text/css; charset=utf-8"],
};

const jobs = new Map();
let activeJob = null;
let agentsPromise = null;
const uploads = createUploadStore({ root: ROOT, dir: UPLOADS_DIR });
const youtube = createYouTubeRoutes({
  root: ROOT, output: OUTPUT_DIR, readJson, sendJson,
  clientFile: process.env.YOUTUBE_OAUTH_CLIENT_FILE || path.join(ROOT, ".cache", "youtube", "client.json"),
});

function getAgents(refresh = false) {
  if (!agentsPromise || refresh) agentsPromise = detectAgents();
  return agentsPromise;
}

function httpError(status, message) {
  return Object.assign(new Error(message), { status });
}

const toRel = (full) => path.relative(ROOT, full).split(path.sep).join("/");

function resolveInsideRoot(candidate) {
  const full = path.resolve(ROOT, candidate);
  const relative = path.relative(ROOT, full);
  if (!relative || relative.startsWith("..") || path.isAbsolute(relative)) return null;
  return full;
}

async function scanVideos() {
  const videos = [];
  async function walk(dir, depth) {
    const entries = await fsp.readdir(dir, { withFileTypes: true }).catch(() => []);
    for (const entry of entries) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        // output/work holds intermediate render files, not deliverables.
        if (depth < 3 && entry.name !== "work") await walk(full, depth + 1);
      } else if (VIDEO_EXT.test(entry.name)) {
        const stat = await fsp.stat(full).catch(() => null);
        if (stat) videos.push({ path: toRel(full), size: stat.size, mtimeMs: stat.mtimeMs });
      }
    }
  }
  await walk(OUTPUT_DIR, 0);
  return videos.sort((a, b) => b.mtimeMs - a.mtimeMs);
}

function buildRequestFile({ prompt, autoApprove, attachments, attachedToPrompt }) {
  const review = autoApprove
    ? "- The user pre-approved the preview gate for this run. Inspect the preview yourself, fix any problems you find, then render and verify the final MP4."
    : "- Render only a short preview MP4 that covers the opener and a typical shot, then stop. Do not render the full film; report the preview as FINAL_VIDEO.";
  return [
    "# Video request from the Cinema UI",
    "",
    prompt,
    "",
    ...describeAttachments(attachments, { attachedToPrompt }),
    "## Execution requirements",
    "",
    "- You are running non-interactively from the local Cinema UI. Nobody can answer questions, so make reasonable decisions and keep going until the video exists.",
    "- Follow AGENTS.md and the relevant project skills in .agents/skills/.",
    "- Write the video under output/ with a new descriptive file name, such as output/<topic-slug>.mp4. Do not overwrite an existing video unless the request asks for it. Do not publish or upload anything.",
    review,
    "- When the video is rendered and verified, print a final line exactly in this form: FINAL_VIDEO: output/<file>.mp4",
    "- If the video cannot be produced, or the request only asks for analysis or another result that is not a video, print FINAL_VIDEO: none and explain the result.",
    "",
  ].join("\n");
}

function summary(job) {
  return {
    id: job.id,
    agent: job.agent,
    agentLabel: job.agentLabel,
    prompt: job.prompt,
    model: job.model,
    fullAccess: job.fullAccess,
    autoApprove: job.autoApprove,
    status: job.status,
    exitCode: job.exitCode,
    startedAt: job.startedAt,
    endedAt: job.endedAt,
    videos: job.videos,
    finalVideo: job.finalVideo,
    attachments: job.attachments ?? [],
    error: job.error,
  };
}

async function saveJob(job) {
  await fsp.writeFile(path.join(job.dir, "job.json"), JSON.stringify(summary(job), null, 2), "utf8");
}

function sendEvent(res, event, data) {
  res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
}

function broadcast(job, event, data) {
  for (const client of job.clients) sendEvent(client, event, data);
}

function appendLine(job, stream, text) {
  const entry = { seq: ++job.seq, stream, text };
  job.lines.push(entry);
  if (job.lines.length > MAX_LINES) job.lines.shift();
  job.logStream?.write(`${text}\n`);
  job.markers.push(...findVideoMarkers(text));
  broadcast(job, "log", entry);
}

function pipeLines(job, stream, name, transform) {
  let buffer = "";
  const emit = (raw) => {
    // Progress bars redraw with \r; keep only the latest redraw of each line.
    const cleaned = stripAnsi(raw).split("\r").filter(Boolean).pop() ?? "";
    const text = transform ? transform(cleaned) : cleaned;
    if (text === null || text === undefined) return;
    for (const line of String(text).split(/\r?\n/)) appendLine(job, name, line);
  };
  stream.setEncoding("utf8");
  stream.on("data", (chunk) => {
    buffer += chunk;
    const parts = buffer.split("\n");
    buffer = parts.pop();
    parts.forEach(emit);
    if (buffer.length > 65536) buffer = buffer.slice(buffer.lastIndexOf("\r") + 1).slice(-65536);
  });
  stream.on("end", () => {
    if (buffer) emit(buffer);
    buffer = "";
  });
}

async function pollVideos(job, final = false) {
  let changed = false;
  for (const video of await scanVideos()) {
    const before = job.before.get(video.path);
    if (before !== undefined && before >= video.mtimeMs) continue;
    const lastSize = job.pendingSizes.get(video.path);
    job.pendingSizes.set(video.path, video.size);
    // A file still being encoded changes size between polls.
    if (video.size === 0 || (!final && lastSize !== video.size)) continue;
    const known = job.videos.find((item) => item.path === video.path);
    if (!known) {
      job.videos.push(video);
      changed = true;
    } else if (known.mtimeMs !== video.mtimeMs || known.size !== video.size) {
      Object.assign(known, video);
      changed = true;
    }
  }
  if (changed) broadcast(job, "job", summary(job));
}

async function chooseFinalVideo(job) {
  for (const marker of [...job.markers].reverse()) {
    const full = resolveInsideRoot(marker);
    if (!full || !VIDEO_EXT.test(full)) continue;
    const stat = await fsp.stat(full).catch(() => null);
    if (stat?.isFile()) return { path: toRel(full), size: stat.size, mtimeMs: stat.mtimeMs };
  }
  return [...job.videos].sort((a, b) => b.mtimeMs - a.mtimeMs)[0] ?? null;
}

async function finishJob(job, code) {
  if (job.finished) return;
  job.finished = true;
  clearInterval(job.poll);
  await pollVideos(job, true).catch(() => {});
  job.exitCode = code;
  job.endedAt = Date.now();
  job.status = job.cancelRequested ? "cancelled" : code === 0 && !job.error ? "succeeded" : "failed";
  job.finalVideo = await chooseFinalVideo(job);
  appendLine(job, "system", `— Kết thúc: ${job.status} (mã thoát ${code ?? "?"})`);
  appendLine(job, "system", job.finalVideo ? `— Video: ${job.finalVideo.path}` : "— Không tìm thấy video mới trong output/");
  job.logStream.end();
  job.child = null;
  if (activeJob === job) activeJob = null;
  await saveJob(job).catch(() => {});
  broadcast(job, "job", summary(job));
  for (const client of job.clients) client.end();
  job.clients.clear();
}

async function startJob(body) {
  if (activeJob) throw httpError(409, "Đang có một lượt chạy. Hãy chờ hoặc dừng nó trước.");
  const prompt = typeof body.prompt === "string" ? body.prompt.trim() : "";
  if (!prompt) throw httpError(400, "Hãy nhập prompt.");
  if (prompt.length > 20000) throw httpError(400, "Prompt quá dài (tối đa 20.000 ký tự).");
  const agent = (await getAgents()).find((item) => item.id === body.agent && item.available);
  if (!agent) throw httpError(400, "Agent đã chọn không có trên máy này.");
  let model;
  try {
    model = validateModel(String(body.model ?? "").trim());
  } catch (error) {
    throw httpError(400, error.message);
  }
  const fullAccess = body.fullAccess !== false;
  const autoApprove = body.autoApprove !== false;
  const attachmentIds = Array.isArray(body.attachments) ? [...new Set(body.attachments.map(String))] : [];
  if (attachmentIds.length > MAX_ATTACHMENTS) throw httpError(400, `Tối đa ${MAX_ATTACHMENTS} tệp đính kèm.`);
  const attachments = [];
  for (const uploadId of attachmentIds) {
    const upload = await uploads.get(uploadId);
    if (!upload) throw httpError(400, "Một tệp đính kèm không còn tồn tại. Hãy tải lại tệp đó.");
    attachments.push(upload);
  }
  const images = visionImages(attachments, ROOT);
  const attachedToPrompt = images.length > 0 && supportsImages(agent);

  const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\..+/, "").replace("T", "-");
  const id = `${stamp}-${crypto.randomBytes(2).toString("hex")}`;
  const dir = path.join(JOBS_DIR, id);
  await fsp.mkdir(dir, { recursive: true });
  const requestFile = path.join(dir, "request.md");
  await fsp.writeFile(requestFile, buildRequestFile({ prompt, autoApprove, attachments, attachedToPrompt }), "utf8");
  // The prompt travels in a file so arbitrary text never passes through a shell.
  const instruction = `Read ${toRel(requestFile)} in this repository and carry out the video request it contains, following its execution requirements.`;
  const args = buildAgentArgs(agent, { instruction, model, fullAccess, root: ROOT, images });

  const job = {
    id,
    agent: agent.id,
    agentLabel: agent.label,
    prompt,
    model,
    fullAccess,
    autoApprove,
    attachments: attachments.map(({ id: uploadId, name, kind, path: uploadPath, poster, size }) => ({
      id: uploadId,
      name,
      kind,
      path: uploadPath,
      poster,
      size,
    })),
    status: "running",
    exitCode: null,
    startedAt: Date.now(),
    endedAt: null,
    videos: [],
    finalVideo: null,
    error: null,
    dir,
    seq: 0,
    lines: [],
    markers: [],
    clients: new Set(),
    pendingSizes: new Map(),
    before: new Map((await scanVideos()).map((video) => [video.path, video.mtimeMs])),
    logStream: fs.createWriteStream(path.join(dir, "run.log")),
  };
  jobs.set(id, job);
  activeJob = job;
  appendLine(job, "system", `$ ${path.basename(agent.bin)} ${args.map((arg) => (/\s/.test(arg) ? JSON.stringify(arg) : arg)).join(" ")}`);
  await saveJob(job);

  try {
    job.child = spawnCommand(agent.bin, args, {
      cwd: ROOT,
      env: { ...process.env, NO_COLOR: "1", FORCE_COLOR: "0" },
      stdio: ["ignore", "pipe", "pipe"],
      detached: process.platform !== "win32",
    });
  } catch (error) {
    job.error = error.message;
    appendLine(job, "system", `Không chạy được agent: ${error.message}`);
    await finishJob(job, null);
    return job;
  }
  pipeLines(job, job.child.stdout, "stdout", agent.id === "cursor" ? formatCursorLine : null);
  pipeLines(job, job.child.stderr, "stderr", null);
  job.poll = setInterval(() => pollVideos(job).catch(() => {}), 4000);
  job.child.on("error", (error) => {
    job.error = error.message;
    appendLine(job, "system", `Không chạy được agent: ${error.message}`);
    setTimeout(() => finishJob(job, null), 500);
  });
  job.child.on("close", (code) => finishJob(job, code).catch((error) => console.error(error)));
  return job;
}

async function loadHistory() {
  const entries = await fsp.readdir(JOBS_DIR, { withFileTypes: true }).catch(() => []);
  for (const entry of entries) {
    if (!entry.isDirectory()) continue;
    const dir = path.join(JOBS_DIR, entry.name);
    const saved = await fsp
      .readFile(path.join(dir, "job.json"), "utf8")
      .then(JSON.parse)
      .catch(() => null);
    if (!saved?.id) continue;
    if (saved.status === "running") saved.status = "interrupted";
    jobs.set(saved.id, { ...saved, dir, lines: [], clients: new Set(), finished: true });
  }
}

async function jobLines(job) {
  if (job.lines.length) return job.lines;
  const text = await fsp.readFile(path.join(job.dir, "run.log"), "utf8").catch(() => "");
  return text
    .split(/\r?\n/)
    .slice(-MAX_LINES)
    .map((line, index) => ({ seq: index + 1, stream: "stdout", text: line }));
}

function sendJson(res, status, data) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(JSON.stringify(data));
}

async function readJson(req) {
  if (!String(req.headers["content-type"] ?? "").startsWith("application/json")) {
    throw httpError(415, "Content-Type phải là application/json.");
  }
  let size = 0;
  const chunks = [];
  for await (const chunk of req) {
    size += chunk.length;
    if (size > 200_000) throw httpError(413, "Dữ liệu gửi lên quá lớn.");
    chunks.push(chunk);
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8").replace(/^\uFEFF/, "") || "{}");
  } catch {
    throw httpError(400, "JSON không hợp lệ.");
  }
}

// The server can launch agents with full tool access, so it only answers requests
// addressed to the loopback host (blocks DNS rebinding) from its own origin (blocks CSRF).
function allowedOrigins() {
  return [`127.0.0.1:${PORT}`, `localhost:${PORT}`];
}

function isAllowedRequest(req) {
  if (!allowedOrigins().includes(String(req.headers.host ?? "").toLowerCase())) return false;
  if (req.method === "GET" || req.method === "HEAD") return true;
  const origin = req.headers.origin;
  return !origin || allowedOrigins().some((host) => origin === `http://${host}`);
}

async function serveStatic(res, file, type) {
  const body = await fsp.readFile(path.join(PUBLIC_DIR, file));
  res.writeHead(200, {
    "Content-Type": type,
    "Cache-Control": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy":
      "default-src 'self'; script-src 'self'; style-src 'self'; media-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'",
  });
  res.end(body);
}

async function serveMedia(req, res, url) {
  const full = resolveInsideRoot(url.searchParams.get("path") ?? "");
  const type = full && MEDIA_TYPES[path.extname(full).toLowerCase()];
  if (!type) return sendJson(res, 400, { error: "Đường dẫn tệp không hợp lệ." });
  const stat = await fsp.stat(full).catch(() => null);
  if (!stat?.isFile()) return sendJson(res, 404, { error: "Không tìm thấy tệp." });
  const headers = {
    "Content-Type": type,
    "Accept-Ranges": "bytes",
    "Cache-Control": "no-cache",
    "Last-Modified": stat.mtime.toUTCString(),
    "X-Content-Type-Options": "nosniff",
  };
  if (url.searchParams.has("download")) {
    headers["Content-Disposition"] = `attachment; filename*=UTF-8''${encodeURIComponent(path.basename(full))}`;
  }
  let start = 0;
  let end = stat.size - 1;
  let status = 200;
  const range = req.headers.range;
  if (range) {
    const match = /^bytes=(\d*)-(\d*)$/.exec(range.trim());
    if (match && (match[1] || match[2])) {
      if (match[1]) {
        start = Number(match[1]);
        if (match[2]) end = Math.min(Number(match[2]), stat.size - 1);
      } else {
        start = Math.max(0, stat.size - Number(match[2]));
      }
    }
    if (!match || start > end || start >= stat.size) {
      res.writeHead(416, { "Content-Range": `bytes */${stat.size}` });
      return res.end();
    }
    status = 206;
    headers["Content-Range"] = `bytes ${start}-${end}/${stat.size}`;
  }
  headers["Content-Length"] = stat.size === 0 ? 0 : end - start + 1;
  res.writeHead(status, headers);
  if (req.method === "HEAD" || stat.size === 0) return res.end();
  const stream = fs.createReadStream(full, { start, end });
  stream.on("error", () => res.destroy());
  res.on("close", () => stream.destroy());
  stream.pipe(res);
}

async function openEvents(req, res, job) {
  res.writeHead(200, {
    "Content-Type": "text/event-stream; charset=utf-8",
    "Cache-Control": "no-cache, no-transform",
    Connection: "keep-alive",
    "X-Accel-Buffering": "no",
  });
  sendEvent(res, "snapshot", { job: summary(job), lines: await jobLines(job) });
  if (job.finished) return res.end();
  job.clients.add(res);
  const ping = setInterval(() => res.write(": ping\n\n"), 15000);
  req.on("close", () => {
    clearInterval(ping);
    job.clients.delete(res);
  });
}

async function handle(req, res) {
  if (!isAllowedRequest(req)) return sendJson(res, 403, { error: "Yêu cầu bị từ chối." });
  const url = new URL(req.url, `http://${req.headers.host}`);
  const { pathname } = url;
  const method = req.method;

  if ((method === "GET" || method === "HEAD") && STATIC_FILES[pathname]) {
    return serveStatic(res, ...STATIC_FILES[pathname]);
  }
  if ((method === "GET" || method === "HEAD") && pathname === "/media") return serveMedia(req, res, url);
  if (pathname.startsWith("/api/youtube/")) return youtube(req, res, url);

  if (method === "GET" && pathname === "/api/agents") {
    const agents = await getAgents(url.searchParams.has("refresh"));
    return sendJson(res, 200, { agents: agents.map(({ help, ...agent }) => agent), root: ROOT });
  }
  if (method === "GET" && pathname === "/api/videos") {
    return sendJson(res, 200, { videos: (await scanVideos()).slice(0, 200) });
  }
  if (method === "GET" && pathname === "/api/jobs") {
    const list = [...jobs.values()].map(summary).sort((a, b) => b.startedAt - a.startedAt);
    return sendJson(res, 200, { jobs: list.slice(0, 50), activeJobId: activeJob?.id ?? null });
  }
  if (method === "POST" && pathname === "/api/jobs") {
    const job = await startJob(await readJson(req));
    return sendJson(res, 201, { job: summary(job) });
  }
  if (method === "POST" && pathname === "/api/uploads") {
    return sendJson(res, 201, { upload: await uploads.save(req, url.searchParams.get("name")) });
  }
  const uploadMatch = /^\/api\/uploads\/([\w-]+)$/.exec(pathname);
  if (uploadMatch && method === "GET") {
    const upload = await uploads.get(uploadMatch[1]);
    return upload ? sendJson(res, 200, { upload }) : sendJson(res, 404, { error: "Không tìm thấy tệp." });
  }
  if (uploadMatch && method === "DELETE") {
    if (activeJob?.attachments.some((item) => item.id === uploadMatch[1])) {
      return sendJson(res, 409, { error: "Tệp đang được agent sử dụng." });
    }
    const removed = await uploads.remove(uploadMatch[1]);
    return removed ? sendJson(res, 200, { ok: true }) : sendJson(res, 404, { error: "Không tìm thấy tệp." });
  }

  const match = /^\/api\/jobs\/([\w-]+)(\/events|\/cancel)?$/.exec(pathname);
  const job = match && jobs.get(match[1]);
  if (match && !job) return sendJson(res, 404, { error: "Không tìm thấy lượt chạy." });
  if (job && method === "GET" && !match[2]) {
    return sendJson(res, 200, { job: summary(job), lines: await jobLines(job) });
  }
  if (job && method === "GET" && match[2] === "/events") return openEvents(req, res, job);
  if (job && method === "POST" && match[2] === "/cancel") {
    await readJson(req);
    if (job.finished) return sendJson(res, 409, { error: "Lượt chạy đã kết thúc." });
    job.cancelRequested = true;
    appendLine(job, "system", "— Đang dừng agent…");
    killTree(job.child);
    return sendJson(res, 202, { job: summary(job) });
  }
  sendJson(res, 404, { error: "Không tìm thấy." });
}

const server = http.createServer((req, res) => {
  handle(req, res).catch((error) => {
    if (!error.status) console.error(error);
    if (res.headersSent) return res.destroy();
    sendJson(res, error.status ?? 500, { error: error.message });
  });
});
// Large video uploads can exceed Node's 5-minute default.
server.requestTimeout = 30 * 60 * 1000;

server.on("error", (error) => {
  console.error(error.code === "EADDRINUSE" ? `Cổng ${PORT} đang được dùng. Thử --port <số khác>.` : error);
  process.exit(1);
});

function shutdown() {
  if (activeJob) killTree(activeJob.child);
  server.close();
  setTimeout(() => process.exit(0), 300);
}
process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);

await fsp.mkdir(JOBS_DIR, { recursive: true });
await fsp.mkdir(UPLOADS_DIR, { recursive: true });
await loadHistory();
getAgents().then((agents) => {
  for (const agent of agents) {
    console.log(`  ${agent.available ? "✓" : "✗"} ${agent.label}${agent.available ? ` · ${agent.version} · ${agent.bin}` : " (không tìm thấy)"}`);
  }
});
server.listen(PORT, HOST, () => {
  console.log(`Cinema Studio UI: http://localhost:${PORT}`);
});
