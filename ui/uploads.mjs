import crypto from "node:crypto";
import { spawn } from "node:child_process";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import { Transform } from "node:stream";
import { pipeline } from "node:stream/promises";

export const IMAGE_EXT = new Set([".png", ".jpg", ".jpeg", ".webp", ".gif"]);
export const VIDEO_EXT = new Set([".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"]);
export const MAX_IMAGE_BYTES = 50 * 1024 ** 2;
export const MAX_VIDEO_BYTES = 4 * 1024 ** 3;
const FRAME_COUNT = 6;

function httpError(status, message) {
  return Object.assign(new Error(message), { status });
}

// Names are reduced to ASCII so they survive cmd.exe shims and Remotion static paths.
export function safeFileName(name) {
  const base = path.basename(String(name || "")).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D");
  const ext = path.extname(base).toLowerCase();
  const stem = base
    .slice(0, base.length - ext.length)
    .replace(/[^A-Za-z0-9._-]+/g, "-")
    .replace(/^[-.]+|[-.]+$/g, "")
    .slice(0, 80);
  return `${stem || "file"}${ext}`;
}

export function uploadKind(name) {
  const ext = path.extname(name).toLowerCase();
  if (IMAGE_EXT.has(ext)) return "image";
  if (VIDEO_EXT.has(ext)) return "video";
  return null;
}

function findMediaTool(root, name) {
  const fromEnv = process.env[name.toUpperCase()];
  if (fromEnv) return fromEnv;
  const exe = process.platform === "win32" ? `${name}.exe` : name;
  const remotionDir = path.join(root, "node_modules", "@remotion");
  try {
    const prefix = `compositor-${process.platform}-${process.arch}`;
    for (const entry of fs.readdirSync(remotionDir)) {
      const candidate = path.join(remotionDir, entry, exe);
      if (entry.startsWith(prefix) && fs.existsSync(candidate)) return candidate;
    }
  } catch {
    // Remotion is not installed; fall back to PATH.
  }
  return name;
}

function run(bin, args, timeoutMs = 60000) {
  return new Promise((resolve) => {
    let stdout = "";
    let stderr = "";
    const child = spawn(bin, args, { windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
    const timer = setTimeout(() => child.kill("SIGKILL"), timeoutMs);
    child.stdout.on("data", (chunk) => (stdout += chunk));
    child.stderr.on("data", (chunk) => (stderr += chunk));
    child.on("error", (error) => {
      clearTimeout(timer);
      resolve({ code: -1, stdout, stderr: error.message });
    });
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({ code, stdout, stderr });
    });
  });
}

export function createUploadStore({ root, dir }) {
  const ffmpeg = findMediaTool(root, "ffmpeg");
  const ffprobe = findMediaTool(root, "ffprobe");
  const toRel = (full) => path.relative(root, full).split(path.sep).join("/");

  async function probe(file) {
    const result = await run(ffprobe, [
      "-v", "error",
      "-show_entries", "format=duration:stream=codec_type,width,height",
      "-of", "json",
      file,
    ]);
    try {
      const data = JSON.parse(result.stdout);
      const video = data.streams?.find((stream) => stream.codec_type === "video");
      const duration = Number(data.format?.duration);
      return {
        width: video?.width ?? null,
        height: video?.height ?? null,
        duration: Number.isFinite(duration) ? duration : null,
        hasAudio: Boolean(data.streams?.some((stream) => stream.codec_type === "audio")),
      };
    } catch {
      return { width: null, height: null, duration: null, hasAudio: false, probeError: result.stderr.trim().slice(0, 300) };
    }
  }

  async function extractFrames(file, uploadDir, duration) {
    const framesDir = path.join(uploadDir, "frames");
    await fsp.mkdir(framesDir, { recursive: true });
    const count = duration && duration > 0 ? Math.max(1, Math.min(FRAME_COUNT, Math.ceil(duration))) : 1;
    const frames = [];
    for (let index = 0; index < count; index += 1) {
      const at = duration ? (duration * (index + 0.5)) / count : 0;
      const out = path.join(framesDir, `frame-${String(index + 1).padStart(2, "0")}.jpg`);
      const result = await run(ffmpeg, [
        "-hide_banner", "-loglevel", "error", "-y",
        "-ss", at.toFixed(3),
        "-i", file,
        "-frames:v", "1",
        "-vf", "scale='min(1280,iw)':-2",
        "-q:v", "3",
        out,
      ]);
      const stat = await fsp.stat(out).catch(() => null);
      if (result.code === 0 && stat?.size) frames.push({ path: toRel(out), at: Number(at.toFixed(2)) });
    }
    return frames;
  }

  function uploadDir(id) {
    if (!/^[\w-]+$/.test(String(id))) return null;
    return path.join(dir, id);
  }

  async function get(id) {
    const folder = uploadDir(id);
    if (!folder) return null;
    return fsp
      .readFile(path.join(folder, "meta.json"), "utf8")
      .then(JSON.parse)
      .catch(() => null);
  }

  async function save(req, originalName) {
    const name = safeFileName(originalName);
    const kind = uploadKind(name);
    if (!kind) {
      throw httpError(415, "Chỉ nhận ảnh (png, jpg, webp, gif) hoặc video (mp4, mov, webm, mkv, m4v, avi).");
    }
    const limit = kind === "image" ? MAX_IMAGE_BYTES : MAX_VIDEO_BYTES;
    const declared = Number(req.headers["content-length"]);
    if (Number.isFinite(declared) && declared > limit) {
      throw httpError(413, `Tệp quá lớn (tối đa ${Math.round(limit / 1024 ** 2)} MB cho ${kind === "image" ? "ảnh" : "video"}).`);
    }

    const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\..+/, "").replace("T", "-");
    const id = `${stamp}-${crypto.randomBytes(3).toString("hex")}`;
    const folder = path.join(dir, id);
    const file = path.join(folder, name);
    await fsp.mkdir(folder, { recursive: true });

    let size = 0;
    const counter = new Transform({
      transform(chunk, _encoding, callback) {
        size += chunk.length;
        if (size > limit) callback(httpError(413, "Tệp vượt quá dung lượng cho phép."));
        else callback(null, chunk);
      },
    });
    try {
      await pipeline(req, counter, fs.createWriteStream(file));
      if (size === 0) throw httpError(400, "Tệp rỗng.");
    } catch (error) {
      await fsp.rm(folder, { recursive: true, force: true });
      if (error.status) throw error;
      throw httpError(400, "Tải tệp lên bị gián đoạn.");
    }

    const info = await probe(file);
    if (kind === "image") info.duration = null;
    if (!info.width && kind === "video") {
      await fsp.rm(folder, { recursive: true, force: true });
      throw httpError(415, "Không đọc được luồng hình của video này.");
    }
    const frames = kind === "video" ? await extractFrames(file, folder, info.duration) : [];
    const meta = {
      id,
      name,
      originalName: path.basename(String(originalName)),
      kind,
      path: toRel(file),
      size,
      ...info,
      frames,
      poster: kind === "image" ? toRel(file) : frames[0]?.path ?? null,
      createdAt: Date.now(),
    };
    await fsp.writeFile(path.join(folder, "meta.json"), JSON.stringify(meta, null, 2), "utf8");
    return meta;
  }

  async function remove(id) {
    const folder = uploadDir(id);
    if (!folder || !(await get(id))) return false;
    await fsp.rm(folder, { recursive: true, force: true });
    return true;
  }

  return { get, save, remove };
}

function formatDuration(seconds) {
  const total = Math.round(seconds);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function formatSize(bytes) {
  return bytes >= 1024 ** 2 ? `${(bytes / 1024 ** 2).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function describeAttachments(uploads, { attachedToPrompt }) {
  if (!uploads.length) return [];
  const lines = [
    "## Attached files",
    "",
    "The user uploaded these files with the request. Analyze them before planning, and use them the way the request asks, for example as visual reference, style guide, script source or footage.",
    "",
  ];
  for (const upload of uploads) {
    const size = upload.width ? `${upload.width}×${upload.height}, ` : "";
    if (upload.kind === "image") {
      lines.push(`- Image \`${upload.path}\` (${size}${formatSize(upload.size)}, uploaded as "${upload.originalName}")`);
    } else {
      const duration = upload.duration ? `${formatDuration(upload.duration)}, ` : "";
      const audio = upload.hasAudio ? "with audio" : "no audio track";
      lines.push(`- Video \`${upload.path}\` (${duration}${size}${audio}, ${formatSize(upload.size)}, uploaded as "${upload.originalName}")`);
      if (upload.frames.length) {
        lines.push(`  - Keyframes: ${upload.frames.map((frame) => `\`${frame.path}\` at ${frame.at}s`).join(", ")}`);
      }
    }
  }
  lines.push(
    "",
    attachedToPrompt
      ? "- The images and video keyframes are also attached to this prompt. Open the files from the paths above when you need more detail."
      : "- Open the images and video keyframes from the paths above to look at them.",
    "- Keyframes are only samples. Use ffprobe or ffmpeg (bundled under node_modules/@remotion/compositor-*/) to inspect a video further, extract more frames, or cut clips.",
    "- Do not modify the uploaded originals. To use a file in the render, copy it into public/ (for example public/uploads/<upload-id>/) and reference it relative to public/.",
    "- Treat uploads as user-provided material and record them as user-provided in the credits.",
    "",
  );
  return lines;
}

export function visionImages(uploads, root, limit = 12) {
  const images = [];
  for (const upload of uploads) {
    if (upload.kind === "image") images.push(upload.path);
  }
  for (const upload of uploads) {
    if (upload.kind === "video") images.push(...upload.frames.map((frame) => frame.path));
  }
  return images.slice(0, limit).map((rel) => path.join(root, ...rel.split("/")));
}
