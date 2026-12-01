import crypto from "node:crypto";
import { open } from "node:fs/promises";
import { setTimeout as wait } from "node:timers/promises";

const API = "https://www.googleapis.com";
const TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token";
const SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl";
const CHUNK_SIZE = 8 * 1024 * 1024;

export const failure = (status, message) => Object.assign(new Error(message), { status });

export function fileVersion(stat) {
  return `${stat.dev}:${stat.ino}:${stat.size}:${stat.mtimeNs}:${stat.ctimeNs}`;
}

async function readApproved(asset) {
  const file = await open(asset.full, "r");
  try {
    if (fileVersion(await file.stat({ bigint: true })) !== asset.version) {
      throw failure(409, "Tệp đính kèm đã thay đổi sau khi duyệt.");
    }
    return await file.readFile();
  } finally {
    await file.close();
  }
}

export function oauthRequest(client, redirect) {
  const verifier = crypto.randomBytes(48).toString("base64url");
  const state = crypto.randomBytes(32).toString("base64url");
  const url = new URL("https://accounts.google.com/o/oauth2/v2/auth");
  url.search = new URLSearchParams({
    client_id: client.client_id, redirect_uri: redirect, response_type: "code",
    scope: SCOPE, state, code_challenge: crypto.createHash("sha256").update(verifier).digest("base64url"),
    code_challenge_method: "S256", access_type: "offline", prompt: "consent select_account",
  });
  return { verifier, state, url: url.href };
}

export function createYouTubeApi(request = fetch, pause = wait) {
  async function fetchGoogle(url, options = {}) {
    try {
      return await request(url, { ...options, redirect: "manual", signal: AbortSignal.timeout(90_000) });
    } catch {
      throw failure(502, "Không kết nối được với Google. Hãy thử lại.");
    }
  }

  async function json(response) {
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const reason = result.error?.errors?.[0]?.reason;
      const message = {
        quotaExceeded: "Dự án Google Cloud đã hết hạn mức YouTube API.",
        uploadLimitExceeded: "Kênh đã đạt giới hạn tải video lên của YouTube.",
        forbidden: "Google chưa cấp đủ quyền cho thao tác này.",
        invalidPublishAt: "YouTube từ chối giờ công khai. Kiểm tra lại lịch đã chọn.",
      }[reason];
      throw failure(response.status === 401 ? 401 : 502, message ?? `YouTube trả về lỗi HTTP ${response.status}.`);
    }
    return result;
  }

  async function token(client, params) {
    const response = await fetchGoogle(TOKEN_ENDPOINT, {
      method: "POST",
      body: new URLSearchParams({ client_id: client.client_id, client_secret: client.client_secret, ...params }),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok || typeof result.access_token !== "string") {
      throw failure(401, "Không xác thực được với Google. Hãy kết nối lại kênh YouTube.");
    }
    if (result.scope && !result.scope.split(" ").includes(SCOPE)) {
      throw failure(403, "Hãy cấp quyền YouTube được yêu cầu khi đăng nhập Google.");
    }
    return { access: result.access_token, refresh: result.refresh_token, expires: Date.now() + Number(result.expires_in || 3600) * 1000 };
  }

  async function send(session, url, options = {}) {
    if (session.tokens.expires < Date.now() + 30_000) {
      if (!session.tokens.refresh) throw failure(401, "Phiên YouTube đã hết hạn. Hãy kết nối lại.");
      const updated = await token(session.client, { grant_type: "refresh_token", refresh_token: session.tokens.refresh });
      session.tokens = { ...updated, refresh: updated.refresh || session.tokens.refresh };
    }
    return fetchGoogle(url, { ...options, headers: { ...options.headers, Authorization: `Bearer ${session.tokens.access}` } });
  }

  const get = (session, endpoint) => send(session, API + endpoint).then(json);

  async function connect(client, code, verifier, redirect) {
    const tokens = await token(client, { code, code_verifier: verifier, redirect_uri: redirect, grant_type: "authorization_code" });
    const session = { client, tokens };
    const response = await get(session, "/youtube/v3/channels?part=snippet&mine=true&maxResults=2");
    if (response.items?.length !== 1 || !response.items[0].id) {
      throw failure(400, "Hãy kết nối tài khoản Google với đúng một kênh YouTube.");
    }
    const { id, snippet } = response.items[0];
    return { ...session, channel: { id, title: snippet.title } };
  }

  async function confirmChannel(session) {
    const response = await get(session, "/youtube/v3/channels?part=id&mine=true&maxResults=2");
    if (response.items?.length !== 1 || response.items[0].id !== session.channel.id) {
      throw failure(409, "Kênh đăng nhập đã thay đổi. Hãy kết nối lại và duyệt video.");
    }
  }

  async function upload(session, job, progress) {
    await confirmChannel(session);
    const { video, snippet, status } = job;
    const file = await open(video.full, "r");
    try {
      const stat = await file.stat({ bigint: true });
      if (!stat.isFile() || fileVersion(stat) !== video.version) {
        throw failure(409, "Video đã thay đổi. Hãy mở lại màn hình duyệt.");
      }
      const { size, mime } = video;
      const start = await send(session, API + "/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Upload-Content-Length": String(size), "X-Upload-Content-Type": mime },
        body: JSON.stringify({ snippet, status: { ...status, privacyStatus: "private" } }),
      });
      if (!start.ok) return json(start);
      let location;
      try { location = new URL(start.headers.get("location")); } catch { /* Missing upload session. */ }
      if (location?.origin !== API) throw failure(502, "Google không trả về phiên tải lên hợp lệ.");
      await start.body?.cancel();
      let offset = 0;
      let retries = 0;
      let recovering = false;
      while (offset < size || recovering) {
        let options;
        if (recovering) {
          options = { method: "PUT", headers: { "Content-Length": "0", "Content-Range": `bytes */${size}` } };
        } else {
          const data = Buffer.allocUnsafe(Math.min(CHUNK_SIZE, size - offset));
          let read = 0;
          while (read < data.length) {
            const { bytesRead } = await file.read(data, read, data.length - read, offset + read);
            if (!bytesRead) throw failure(409, "Video đã thay đổi trong lúc tải lên.");
            read += bytesRead;
          }
          options = { method: "PUT", body: data, headers: {
            "Content-Type": mime, "Content-Length": String(data.length),
            "Content-Range": `bytes ${offset}-${offset + data.length - 1}/${size}`,
          } };
        }
        if (fileVersion(await file.stat({ bigint: true })) !== video.version) {
          throw failure(409, "Video đã thay đổi trong lúc tải lên.");
        }
        const response = await send(session, location.href, options).catch((error) => {
          if (error.status !== 502) throw error;
          return null;
        });
        if (response?.ok) return json(response);
        if (response?.status === 308) {
          const range = /^bytes=0-(\d+)$/.exec(response.headers.get("range") || "");
          const next = range ? Number(range[1]) + 1 : 0;
          await response.body?.cancel();
          if (next < offset || next > size) throw failure(502, "YouTube trả về vị trí tải lên không hợp lệ.");
          if (next > offset && next < size) retries = 0;
          else if (++retries > 4) break;
          offset = next;
          progress(offset);
          recovering = offset === size;
          continue;
        }
        if (response && response.status < 500 && response.status !== 429) return json(response);
        await response?.body?.cancel();
        if (++retries > 4) break;
        await pause(1000 * 2 ** (retries - 1));
        recovering = true;
      }
      throw failure(502, "Không xác nhận được tải lên. Kiểm tra YouTube Studio để tránh tải trùng.");
    } finally {
      await file.close();
    }
  }

  async function waitForVideo(session, id) {
    for (let attempt = 0; attempt < 120; attempt++) {
      const result = await get(session, `/youtube/v3/videos?part=processingDetails,status&id=${encodeURIComponent(id)}`);
      const video = result.items?.[0];
      if (video?.processingDetails?.processingStatus === "succeeded") return;
      if (["failed", "terminated"].includes(video?.processingDetails?.processingStatus)
          || ["failed", "rejected", "deleted"].includes(video?.status?.uploadStatus)) {
        throw failure(502, "YouTube không xử lý được video. Xem chi tiết trong Studio.");
      }
      await pause(6000);
    }
    throw failure(502, "YouTube vẫn đang xử lý video. Bạn có thể kiểm tra thumbnail trong Studio.");
  }

  async function thumbnail(session, id, image) {
    await waitForVideo(session, id);
    const response = await send(session, API + `/upload/youtube/v3/thumbnails/set?videoId=${encodeURIComponent(id)}`, {
      method: "POST", headers: { "Content-Type": image.mime }, body: await readApproved(image),
    });
    await json(response);
  }

  async function captions(session, id, caption, language) {
    const boundary = `cinema_${crypto.randomBytes(18).toString("hex")}`;
    const metadata = { snippet: { videoId: id, language, name: "", isDraft: false } };
    const head = `--${boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n${JSON.stringify(metadata)}\r\n`
      + `--${boundary}\r\nContent-Type: application/octet-stream\r\n\r\n`;
    const body = Buffer.concat([Buffer.from(head), await readApproved(caption), Buffer.from(`\r\n--${boundary}--\r\n`)]);
    const response = await send(session, API + "/upload/youtube/v3/captions?uploadType=multipart&part=snippet", {
      method: "POST", headers: { "Content-Type": `multipart/related; boundary=${boundary}` }, body,
    });
    await json(response);
  }

  async function publish(session, id, status, privacy, publishAt) {
    if (privacy === "private") return "private";
    if (publishAt && Date.parse(publishAt) <= Date.now()) {
      throw failure(400, "Giờ đã hẹn đã qua. Video đang ở chế độ Riêng tư.");
    }
    const videoStatus = { ...status, privacyStatus: publishAt ? "private" : privacy, ...(publishAt && { publishAt }) };
    const response = await send(session, API + "/youtube/v3/videos?part=status", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id, status: videoStatus }),
    });
    const result = await json(response);
    if (publishAt && !result.status?.publishAt) throw failure(502, "YouTube chưa xác nhận giờ đã hẹn.");
    if (result.status?.privacyStatus !== videoStatus.privacyStatus) {
      throw failure(502, "YouTube trả về chế độ hiển thị khác với lựa chọn đã duyệt.");
    }
    return publishAt ? "scheduled" : result.status.privacyStatus;
  }

  return { connect, upload, captions, thumbnail, publish };
}
