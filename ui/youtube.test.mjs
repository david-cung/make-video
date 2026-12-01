import assert from "node:assert/strict";
import crypto from "node:crypto";
import { mkdtemp, mkdir, rm, stat, symlink, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { setImmediate as tick } from "node:timers/promises";
import { createYouTubeApi, fileVersion } from "./youtube-api.mjs";
import { createYouTubeRoutes, uploadMetadata } from "./youtube.mjs";

const ORIGIN = "http://127.0.0.1:4318";
const VIDEO = "output/shorts/clip.mp4";
const THUMB = "output/shorts/thumbnails/clip.jpg";
const SRT = "output/shorts/clip.srt";
const VIDEO_ID = "abcdefghijk";
const CHANNEL = { id: "test-channel", title: "Test Channel" };

const draft = {
  video: VIDEO, thumbnail: THUMB, caption: SRT, title: "¿Te conozco?",
  description: "Un encuentro incómodo", privacy: "private", kids: false,
  language: "es-ES", channelId: CHANNEL.id,
};

async function fixture(t) {
  const root = await mkdtemp(path.join(os.tmpdir(), "cinema-youtube-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  await mkdir(path.join(root, "output/shorts/thumbnails"), { recursive: true });
  for (const file of [VIDEO, THUMB, SRT]) await writeFile(path.join(root, file), "fixture");
  const clientFile = path.join(root, "oauth.json");
  await writeFile(clientFile, JSON.stringify({ installed: { client_id: "dummy", client_secret: "dummy" } }));
  return { root, clientFile, output: path.join(root, "output") };
}

function routeClient(options) {
  const handler = createYouTubeRoutes({
    ...options,
    readJson: async (req) => req.body,
    sendJson: (res, status, data) => { res.status = status; res.payload = structuredClone(data); },
  });
  let cookie;
  return async (route, body, { origin = ORIGIN, method = body === undefined ? "GET" : "POST" } = {}) => {
    const res = {
      headers: {},
      setHeader(name, value) { this.headers[name] = value; },
      writeHead(status, headers) { this.status = status; Object.assign(this.headers, headers); },
      end() {},
    };
    try {
      await handler({ method, headers: { origin, cookie }, body }, res, new URL(`/api/youtube/${route}`, ORIGIN));
    } catch (error) {
      if (!error.status) throw error;
      res.status = error.status;
      res.payload = { error: error.message };
    }
    if (res.headers["Set-Cookie"]) cookie = res.headers["Set-Cookie"].split(";")[0];
    return res;
  };
}

test("review only prepares the chosen video, requires confirmation, and consumes approval once", async (t) => {
  const calls = [];
  const client = routeClient({ ...await fixture(t), api: {
    connect: async () => ({ channel: CHANNEL }),
    upload: async (session, review, update) => {
      calls.push(["upload", review.snippet.title, review.privacy]);
      update(review.video.size);
      return { id: VIDEO_ID, status: { privacyStatus: "private" } };
    },
    captions: async () => { calls.push(["captions"]); },
    thumbnail: async () => { calls.push(["thumbnail"]); },
    publish: async () => { assert.fail("A private upload cannot be published."); },
  } });
  assert.equal((await client("review", draft)).status, 401);
  const files = await client(`files?video=${encodeURIComponent(VIDEO)}`);
  assert.equal(files.payload.defaultThumbnail, THUMB);
  assert.equal(files.payload.defaultCaption, SRT);
  const start = await client("connect", {});
  assert.equal(start.status, 200);
  const url = new URL(start.payload.url);
  assert.equal(url.searchParams.get("code_challenge_method"), "S256");
  const state = url.searchParams.get("state");
  assert.equal((await client("callback?code=mock&state=wrong")).status, 400);
  assert.equal((await client(`callback?code=mock&state=${state}`)).status, 303);
  assert.equal((await client("review", { ...draft, channelId: "different-channel" })).status, 409);
  const review = await client("review", draft);
  assert.equal(review.status, 200);
  const { key } = review.payload;
  assert.deepEqual(calls, []);
  assert.equal((await client("upload", { key, approved: false })).status, 409);
  assert.equal((await client("upload", { key, approved: true }, { origin: "https://example.invalid" })).status, 403);
  assert.equal((await client("upload", { key, approved: true })).status, 202);
  assert.equal((await client("upload", { key, approved: true })).status, 409);
  await tick();
  assert.deepEqual(calls, [["upload", draft.title, "private"], ["captions"], ["thumbnail"]]);
  const result = await client("status");
  assert.equal(result.payload.job.videoId, VIDEO_ID);
  assert.equal(result.payload.job.visibility, "private");
  assert.equal((await client("review", draft)).status, 409);
});

test("rejects paths that resolve outside output", async (t) => {
  const config = await fixture(t);
  await writeFile(path.join(config.root, "outside.mp4"), "not an export");
  await symlink("../../outside.mp4", path.join(config.root, "output/shorts/linked.mp4"));
  const client = routeClient(config);
  const status = await client("files?video=output%2Fshorts%2Flinked.mp4");
  assert.equal(status.status, 400);
});

test("normalizes valid scheduling and rejects invalid visibility and elapsed times", () => {
  assert.ok(uploadMetadata(draft).snippet.defaultLanguage === "es-ES");
  const now = Date.parse("2026-12-01T00:00:00.000Z");
  const request = { ...draft, privacy: "scheduled", publishAt: "2026-12-02T00:00:00.000Z" };
  assert.equal(uploadMetadata(request, now).publishAt, request.publishAt);
  assert.throws(() => uploadMetadata({ ...request, publishAt: "2026-11-30T00:00:00.000Z" }, now), /tương lai/);
  assert.throws(() => uploadMetadata({ ...draft, title: "A < B" }), /Tiêu đề/);
});

test("retries a failed resumable chunk by querying the session and keeps initial visibility private", async (t) => {
  const base = await fixture(t);
  const file = path.join(base.root, VIDEO);
  const bytes = 8 * 1024 * 1024 + 4;
  await writeFile(file, Buffer.alloc(bytes, 6));
  const video = { full: file, version: fileVersion(await stat(file, { bigint: true })), size: bytes, mime: "video/mp4" };
  const session = { tokens: { access: "dummy", expires: Date.now() + 3600_000 }, channel: CHANNEL };
  const location = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=test";
  const seen = [];
  const firstChunk = "bytes 0-8388607/8388612";
  const mock = async (url, options) => {
    assert.equal(options.headers.Authorization, "Bearer dummy");
    if (url.includes("/channels?")) return Response.json({ items: [{ id: CHANNEL.id }] });
    if (url.includes("uploadType=resumable")) {
      assert.equal(JSON.parse(options.body).status.privacyStatus, "private");
      return new Response(null, { status: 200, headers: { Location: location } });
    }
    assert.equal(url, location);
    const range = options.headers["Content-Range"];
    seen.push(range);
    if (range === firstChunk) {
      if (seen.length === 1) return new Response(null, { status: 503 });
      return new Response(null, { status: 308, headers: { Range: "bytes=0-8388607" } });
    }
    if (range === "bytes */8388612") return new Response(null, { status: 308 });
    assert.equal(range, "bytes 8388608-8388611/8388612");
    assert.equal(options.body.length, 4);
    return Response.json({ id: VIDEO_ID, status: { privacyStatus: "private" } }, { status: 201 });
  };
  const youtube = createYouTubeApi(mock, async () => {});
  const report = await youtube.upload(session, { video, ...uploadMetadata({ ...draft, privacy: "public" }) }, () => {});
  assert.equal(report.id, VIDEO_ID);
  assert.deepEqual(seen, [firstChunk, "bytes */8388612", firstChunk, "bytes 8388608-8388611/8388612"]);
});

test("waits for YouTube processing before uploading artwork", async (t) => {
  const { root } = await fixture(t);
  const full = path.join(root, THUMB);
  const image = { full, version: fileVersion(await stat(full, { bigint: true })), mime: "image/jpeg" };
  const actions = [];
  const youtube = createYouTubeApi(async (url) => {
    if (url.includes("processingDetails")) {
      actions.push("status");
      return Response.json({ items: [{ processingDetails: {
        processingStatus: actions.length === 1 ? "processing" : "succeeded",
      } }] });
    }
    assert.match(url, /thumbnails\/set/);
    actions.push("thumbnail");
    return Response.json({});
  }, async () => {});
  await youtube.thumbnail({ tokens: { access: "dummy", expires: Date.now() + 60_000 } }, VIDEO_ID, image);
  assert.deepEqual(actions, ["status", "status", "thumbnail"]);
});

test("keeps the uploaded video private when an approved attachment fails", async (t) => {
  const client = routeClient({ ...await fixture(t), api: {
    connect: async () => ({ channel: CHANNEL }),
    upload: async () => ({ id: VIDEO_ID, status: { privacyStatus: "private" } }),
    captions: async () => {},
    thumbnail: async () => { throw new Error("Test thumbnail failure"); },
    publish: async () => { assert.fail("Visibility cannot change when a selected attachment fails."); },
  } });
  const start = await client("connect", {});
  const state = new URL(start.payload.url).searchParams.get("state");
  assert.equal((await client(`callback?code=mock&state=${state}`)).status, 303);
  const review = await client("review", { ...draft, privacy: "public" });
  assert.equal((await client("upload", { key: review.payload.key, approved: true })).status, 202);
  await tick();
  const { job } = (await client("status")).payload;
  assert.equal(job.visibility, "private");
  assert.equal(job.videoId, VIDEO_ID);
  assert.equal(job.warnings.length, 1);
});

test("passes a future time with private visibility when the user approved scheduling", async () => {
  const publishAt = new Date(Date.now() + 60000).toISOString();
  const youtube = createYouTubeApi(async (url, options) => {
    assert.match(url, /videos\?part=status/);
    const body = JSON.parse(options.body);
    assert.equal(body.id, VIDEO_ID);
    assert.deepEqual(body.status, { selfDeclaredMadeForKids: false, privacyStatus: "private", publishAt });
    return Response.json({ status: body.status });
  });
  const result = await youtube.publish({ tokens: { access: "dummy", expires: Date.now() + 60000 } },
    VIDEO_ID, { selfDeclaredMadeForKids: false }, "scheduled", publishAt);
  assert.equal(result, "scheduled");
});
