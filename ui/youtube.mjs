import crypto from "node:crypto";
import fsp from "node:fs/promises";
import path from "node:path";
import { createYouTubeApi, failure, oauthRequest, fileVersion } from "./youtube-api.mjs";

const PREFIX = "/api/youtube/";
const COOKIE = "cinema_youtube";
const MEDIA = { ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm" };
const IMAGES = { ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png" };
const CAPTIONS = { ".srt": "application/octet-stream" };
const SESSION_MAX_AGE = 24 * 60 * 60_000;
const REVIEW_LIFETIME = 15 * 60_000;
const id = () => crypto.randomBytes(32).toString("base64url");

function acceptsLanguage(value) {
  if (typeof value !== "string" || value.length > 35) return false;
  try { return Intl.getCanonicalLocales(value).length === 1; } catch { return false; }
}

export function uploadMetadata(data, now = Date.now()) {
  const title = typeof data?.title === "string" ? data.title.trim() : "";
  const description = typeof data?.description === "string" ? data.description.trim() : "";
  if (!title || [...title].length > 100 || /[<>\r\n]/.test(title)) {
    throw failure(400, "Tiêu đề phải có từ 1 đến 100 ký tự, trên một dòng và không có dấu < hoặc >.");
  }
  if (Buffer.byteLength(description, "utf8") > 5000 || /[<>]/.test(description)) {
    throw failure(400, "Mô tả tối đa 5.000 byte UTF-8 và không có dấu < hoặc >.");
  }
  if (!["private", "unlisted", "public", "scheduled"].includes(data.privacy)) {
    throw failure(400, "Chọn chế độ hiển thị.");
  }
  if (typeof data.kids !== "boolean") throw failure(400, "Chọn đối tượng dành cho trẻ em hoặc không.");
  if (!acceptsLanguage(data.language)) throw failure(400, "Mã ngôn ngữ chưa hợp lệ. Ví dụ es-ES.");
  const snippet = {
    title, description, categoryId: "24", defaultLanguage: data.language,
  };
  const status = { selfDeclaredMadeForKids: data.kids };
  if (typeof data.synthetic === "boolean") status.containsSyntheticMedia = data.synthetic;
  let publishAt;
  if (data.privacy === "scheduled") {
    if (typeof data.publishAt !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(data.publishAt)
        || !(Date.parse(data.publishAt) > now)) {
      throw failure(400, "Chọn ngày giờ công khai trong tương lai.");
    }
    publishAt = data.publishAt;
  }
  return { snippet, status, privacy: data.privacy, publishAt };
}

export function createYouTubeRoutes({ root, output, clientFile, readJson, sendJson, api = createYouTubeApi() }) {
  const browsers = new Map();

  function browser(req) {
    const key = req.headers.cookie?.match(/(?:^|;\s*)cinema_youtube=([\w-]+)(?:;|$)/)?.[1];
    const session = browsers.get(key);
    return session?.expires > Date.now() || session?.job?.running ? session : null;
  }

  function connected(req) {
    const session = browser(req);
    if (!session?.youtube) throw failure(401, "Hãy kết nối kênh YouTube trước.");
    return session;
  }

  async function config() {
    const data = await fsp.readFile(clientFile, "utf8").catch((error) => {
      if (error.code === "ENOENT") return null;
      throw failure(503, "Không đọc được tệp cấu hình OAuth của YouTube.");
    });
    if (!data) return null;
    let client;
    try { client = JSON.parse(data).installed; } catch { /* Report the invalid config below. */ }
    if (!client || typeof client.client_id !== "string" || typeof client.client_secret !== "string") {
      throw failure(503, "Tệp OAuth phải là JSON dành cho OAuth Client loại Desktop app.");
    }
    return client;
  }

  async function asset(relative, formats, maximum = Infinity) {
    if (typeof relative !== "string" || !relative.startsWith("output/") || !formats[path.extname(relative).toLowerCase()]) {
      throw failure(400, "Chọn tệp đúng định dạng trong thư mục output.");
    }
    const base = await fsp.realpath(output).catch(() => null);
    if (!base || base !== path.resolve(await fsp.realpath(root), "output")) {
      throw failure(400, "Không tìm thấy thư mục output hợp lệ.");
    }
    const full = await fsp.realpath(path.resolve(root, relative)).catch(() => null);
    const inside = full && path.relative(base, full);
    if (!inside || inside === ".." || inside.startsWith(`..${path.sep}`) || path.isAbsolute(inside)
        || !formats[path.extname(full).toLowerCase()]) {
      throw failure(400, "Tệp đã chọn phải nằm trong thư mục output.");
    }
    const stat = await fsp.stat(full, { bigint: true }).catch(() => null);
    if (!stat?.isFile() || !stat.size) throw failure(404, "Không tìm thấy tệp đã chọn hoặc tệp đang trống.");
    const size = Number(stat.size);
    if (size > maximum) throw failure(413, "Tệp đính kèm vượt kích thước YouTube cho phép.");
    return { full, relative, size, mime: formats[path.extname(full).toLowerCase()], version: fileVersion(stat) };
  }

  async function sidecars(video) {
    const dir = path.dirname(video.relative);
    const thumbDir = `${dir}/thumbnails`;
    const photos = [];
    const captions = [];
    for (const directory of [dir, thumbDir]) {
      const entries = await fsp.readdir(path.join(root, directory), { withFileTypes: true }).catch(() => []);
      for (const entry of entries) {
        if (!entry.isFile()) continue;
        const extension = path.extname(entry.name).toLowerCase();
        if (IMAGES[extension]) photos.push(`${directory}/${entry.name}`);
        if (directory === dir && CAPTIONS[extension]) captions.push(`${directory}/${entry.name}`);
      }
    }
    const stem = path.basename(video.relative, path.extname(video.relative));
    const matches = (entry) => path.basename(entry, path.extname(entry)) === stem;
    const captionMatch = captions.find(matches) ?? captions.find((entry) =>
      path.basename(entry, path.extname(entry)) === stem.replace(/[-.]\d+p$/i, ""));
    return { thumbnails: photos.sort(), captions: captions.sort(),
      defaultThumbnail: photos.find(matches) ?? "", defaultCaption: captionMatch ?? "" };
  }

  async function uploadAndFinish(session, job, review) {
    const youtube = session.youtube;
    try {
      const result = await api.upload(youtube, review, (bytes) => { job.bytes = bytes; });
      if (!/^[\w-]{11}$/.test(result.id ?? "")) {
        throw failure(502, "YouTube chưa trả về mã video. Kiểm tra Studio trước khi thử lại.");
      }
      job.bytes = job.size;
      job.videoId = result.id;
      job.visibility = result.status?.privacyStatus ?? "private";
      if (review.caption) {
        job.stage = "captions";
        try {
          await api.captions(youtube, job.videoId, review.caption, review.snippet.defaultLanguage);
        } catch (error) {
          job.warnings.push(`Phụ đề: ${error.message}`);
        }
      }
      if (review.thumbnail) {
        job.stage = "thumbnail";
        try {
          await api.thumbnail(youtube, job.videoId, review.thumbnail);
        } catch (error) {
          job.warnings.push(`Thumbnail: ${error.message}`);
        }
      }
      if (review.privacy !== "private" && !job.warnings.length) {
        job.stage = "publishing";
        job.visibility = await api.publish(youtube, job.videoId, review.status, review.privacy, review.publishAt);
        if (job.visibility === "scheduled") job.publishAt = review.publishAt;
      }
      job.stage = "complete";
    } catch (error) {
      job.stage = job.videoId ? "complete" : "failed";
      if (job.videoId) job.warnings.push(error.message);
      else job.error = error.message;
    } finally {
      job.running = false;
    }
  }

  return async function youtubeRoute(req, res, url) {
    const route = url.pathname.slice(PREFIX.length);
    const method = req.method;
    if (method === "POST" && req.headers.origin !== url.origin) {
      return sendJson(res, 403, { error: "Tác vụ YouTube phải bắt đầu từ Cinema Studio." });
    }
    if (method === "GET" && route === "status") {
      const session = browser(req);
      let configured = false;
      let configError;
      try { configured = Boolean(await config()); } catch (error) { configError = error.message; }
      return sendJson(res, 200, { configured, configError, channel: session?.youtube?.channel,
        connectionError: session?.connectionError, job: session?.job });
    }
    if (method === "GET" && route === "files") {
      const video = await asset(url.searchParams.get("video"), MEDIA);
      return sendJson(res, 200, await sidecars(video));
    }
    if (method === "POST" && route === "connect") {
      const client = await config();
      if (!client) throw failure(503, "Chưa có tệp cấu hình Google OAuth.");
      const previous = browser(req);
      if (previous?.job?.running) throw failure(409, "Hãy chờ tải lên xong trước khi đổi kênh.");
      for (const [key, session] of browsers) {
        if (session.expires <= Date.now() && !session.job?.running) browsers.delete(key);
      }
      const browserId = id();
      const redirect = url.origin + PREFIX + "callback";
      const oauth = oauthRequest(client, redirect);
      if (previous) browsers.delete(previous.id);
      browsers.set(browserId, { id: browserId, expires: Date.now() + SESSION_MAX_AGE,
        pending: { ...oauth, client, redirect, expires: Date.now() + 10 * 60_000 } });
      res.setHeader("Set-Cookie", `${COOKIE}=${browserId}; Path=${PREFIX}; HttpOnly; SameSite=Lax; Max-Age=86400`);
      return sendJson(res, 200, { url: oauth.url });
    }
    if (method === "GET" && route === "callback") {
      const session = browser(req);
      const pending = session?.pending;
      const code = url.searchParams.get("code");
      if (!pending || pending.redirect !== url.origin + url.pathname || pending.expires <= Date.now()
          || pending.state !== url.searchParams.get("state")) {
        throw failure(400, "Phiên kết nối Google không hợp lệ. Hãy mở Cinema Studio và kết nối lại.");
      }
      delete session.pending;
      try {
        if (!code) throw failure(401, "Chưa cấp quyền cho Cinema Studio trên Google.");
        session.youtube = await api.connect(pending.client, code, pending.verifier, pending.redirect);
      } catch (error) {
        session.connectionError = error.message;
      }
      res.writeHead(303, { Location: "/?youtube=1", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer" });
      return res.end();
    }
    if (method === "POST" && route === "disconnect") {
      const session = browser(req);
      if (session?.job?.running) throw failure(409, "Hãy chờ tải lên xong trước khi ngắt kết nối.");
      if (session) browsers.delete(session.id);
      res.setHeader("Set-Cookie", `${COOKIE}=; Path=${PREFIX}; HttpOnly; SameSite=Lax; Max-Age=0`);
      return sendJson(res, 200, { ok: true });
    }
    if (method === "POST" && route === "review") {
      const session = connected(req);
      if (session.job?.running) throw failure(409, "Đang có video tải lên YouTube.");
      const form = await readJson(req);
      if (form?.channelId !== session.youtube.channel.id) throw failure(409, "Kênh đã thay đổi. Mở lại cửa sổ duyệt.");
      const details = uploadMetadata(form);
      const video = await asset(form.video, MEDIA, 256 * 1024 ** 3);
      const thumbnail = form.thumbnail ? await asset(form.thumbnail, IMAGES, 50e6) : null;
      const caption = form.caption ? await asset(form.caption, CAPTIONS, 100e6) : null;
      if (browsers.get(session.id) !== session || session.job?.running) throw failure(409, "Hãy mở lại cửa sổ duyệt.");
      if (session.job?.videoId && session.job.videoVersion === video.version) {
        throw failure(409, "Phiên này đã tải video đó lên. Kiểm tra trong YouTube Studio.");
      }
      const review = { ...details, video, thumbnail, caption, key: id(), expires: Date.now() + REVIEW_LIFETIME };
      session.review = review;
      return sendJson(res, 200, { key: review.key, channel: session.youtube.channel, ...details,
        video: video.relative, thumbnail: thumbnail?.relative, caption: caption?.relative });
    }
    if (method === "POST" && route === "upload") {
      const session = connected(req);
      const form = await readJson(req);
      const review = session.review;
      if (session.job?.running) throw failure(409, "Đang có video tải lên YouTube.");
      if (form?.approved !== true || !review || review.key !== form.key || review.expires <= Date.now()) {
        throw failure(409, "Hãy duyệt và xác nhận nội dung trước khi tải lên.");
      }
      if (review.publishAt && Date.parse(review.publishAt) <= Date.now()) throw failure(400, "Giờ đã hẹn đã qua.");
      delete session.review;
      const job = { stage: "uploading", running: true, bytes: 0, size: review.video.size,
        videoVersion: review.video.version, video: review.video.relative, warnings: [] };
      session.job = job;
      void uploadAndFinish(session, job, review);
      return sendJson(res, 202, { job });
    }
    return sendJson(res, 404, { error: "Không tìm thấy tác vụ YouTube." });
  };
}
