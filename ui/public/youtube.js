const $ = (name) => document.getElementById(`youtube-${name}`);
const dialog = $("dialog");
const form = $("form");
const confirmation = $("confirmation");
const pendingVideo = "cinema.youtube.pendingVideo";
const visibility = {
  private: "Riêng tư", unlisted: "Không công khai", public: "Công khai", scheduled: "Hẹn giờ công khai",
};

let videoPath;
let channel;
let approvedReview;
let pollTimer;
let generation = 0;

async function api(route, body) {
  const response = await fetch(`/api/youtube/${route}`, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? "Không liên lạc được với Cinema Studio.");
  return data;
}

function showError(message = "") {
  $("error").textContent = message;
  $("error").hidden = !message;
}

function dateLabel(value) {
  return new Intl.DateTimeFormat("vi-VN", { dateStyle: "medium", timeStyle: "short" })
    .format(new Date(value));
}

function clearProgress() {
  if (pollTimer) clearTimeout(pollTimer);
  $("progress").hidden = true;
  $("studio").hidden = true;
}

function showStatus({ configured, configError, channel: currentChannel, connectionError, job }) {
  channel = currentChannel;
  const relevantJob = job && (job.running || job.video === videoPath);
  $("connect").hidden = !configured || !!channel || !!job?.running;
  $("account").hidden = !channel;
  $("channel").textContent = channel ? `Kênh YouTube ${channel.title} (${channel.id})` : "";
  $("disconnect").disabled = !!job?.running;
  if (!channel) {
    form.hidden = true;
    if (!configured) {
      $("status").textContent = configError ?? "Đặt tệp OAuth Desktop app tại .cache/youtube/client.json để kết nối kênh.";
    } else {
      $("status").textContent = "Đăng nhập Google và chọn kênh đích.";
    }
    if (connectionError) showError(connectionError);
    return;
  }

  if (!relevantJob) {
    form.hidden = !confirmation.hidden;
    $("status").textContent = "";
    return;
  }
  const stage = {
    uploading: "Đang tải video lên YouTube…",
    captions: "Đang thêm phụ đề…",
    thumbnail: "Đang đợi YouTube xử lý video để gắn thumbnail…",
    publishing: "Đang áp dụng chế độ hiển thị đã duyệt…",
  };
  $("progress").max = job.size;
  $("progress").value = job.bytes;
  $("progress").hidden = !job.running;
  form.hidden = job.running || Boolean(job.videoId);
  if (job.videoId) {
    $("studio").href = `https://studio.youtube.com/video/${job.videoId}/edit`;
    $("studio").hidden = false;
  }
  if (job.running) {
    $("status").textContent = stage[job.stage] ?? "Đang xử lý…";
    return;
  }
  if (job.error) {
    $("status").textContent = "";
    showError(job.error);
  } else {
    const schedule = job.publishAt ? ` vào ${dateLabel(job.publishAt)} (giờ trên máy này)` : "";
    $("status").textContent = `Đã tải lên · ${visibility[job.visibility] ?? job.visibility}${schedule}`;
    if (job.warnings.length) showError(job.warnings.join("\n"));
  }
}

async function poll(epoch) {
  if (epoch !== generation || !dialog.open) return;
  try {
    const data = await api("status");
    if (epoch !== generation || !dialog.open) return;
    showStatus(data);
    if (data.job?.running) pollTimer = setTimeout(() => poll(epoch), 1400);
  } catch (error) {
    showError(`${error.message} Đang thử kiểm tra lại trạng thái…`);
    pollTimer = setTimeout(() => poll(epoch), 4000);
  }
}

function setSelect(name, paths, selected) {
  const control = $(name);
  control.replaceChildren(new Option("Không đính kèm", ""), ...paths.map((path) => new Option(path.split("/").at(-1), path)));
  control.value = selected;
}

function thumbnailPreview() {
  const path = $("thumb").value;
  const image = $("thumb-preview");
  image.hidden = !path;
  if (path) image.src = `/media?path=${encodeURIComponent(path)}`;
  else image.removeAttribute("src");
}

function toggleDate() {
  const scheduled = $("privacy").value === "scheduled";
  $("date-field").hidden = !scheduled;
  $("date").required = scheduled;
}

async function openReview(path) {
  const epoch = ++generation;
  if (!dialog.open) dialog.showModal();
  videoPath = path;
  channel = null;
  approvedReview = null;
  form.reset();
  form.hidden = true;
  confirmation.hidden = true;
  $("connect").hidden = true;
  $("account").hidden = true;
  $("approved").checked = false;
  $("upload").disabled = true;
  $("review").disabled = false;
  $("status").textContent = "Đang tải thông tin…";
  $("video").textContent = path;
  $("player").src = `/media?path=${encodeURIComponent(path)}`;
  $("player").parentElement.open = false;
  $("name").value = path.split("/").at(-1).replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ").slice(0, 100);
  $("language").value = /es-es/i.test(path) || path.includes("sout1dc-shorts/") ? "es-ES" : "";
  showError();
  clearProgress();
  setSelect("thumb", [], "");
  setSelect("caption", [], "");
  toggleDate();
  thumbnailPreview();
  try {
    const [status, files] = await Promise.all([
      api("status"), api(`files?video=${encodeURIComponent(path)}`),
    ]);
    if (epoch !== generation || !dialog.open) return;
    setSelect("thumb", files.thumbnails, files.defaultThumbnail);
    setSelect("caption", files.captions, files.defaultCaption);
    thumbnailPreview();
    showStatus(status);
    if (status.job?.running) pollTimer = setTimeout(() => poll(epoch), 1400);
  } catch (error) {
    if (epoch === generation) showError(error.message);
  }
}

export function setupYouTube(currentVideo) {
  $("open").addEventListener("click", () => {
    const selected = currentVideo();
    if (selected) void openReview(selected);
  });
  $("close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {
    generation++;
    clearProgress();
    $("player").pause();
    $("player").removeAttribute("src");
    $("player").load();
  });
  $("connect").addEventListener("click", async () => {
    $("connect").disabled = true;
    try {
      const { url } = await api("connect", {});
      sessionStorage.setItem(pendingVideo, videoPath);
      location.assign(url);
    } catch (error) {
      showError(error.message);
    } finally {
      $("connect").disabled = false;
    }
  });
  $("disconnect").addEventListener("click", async () => {
    try {
      await api("disconnect", {});
      confirmation.hidden = true;
      showError();
      await poll(generation);
    } catch (error) {
      showError(error.message);
    }
  });
  $("privacy").addEventListener("change", toggleDate);
  $("thumb").addEventListener("change", thumbnailPreview);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!channel) return;
    showError();
    $("review").disabled = true;
    const epoch = generation;
    try {
      const privacy = $("privacy").value;
      const publishAt = privacy === "scheduled" ? new Date($("date").value).toISOString() : undefined;
      const synthetic = $("synthetic").value;
      const reviewed = await api("review", {
        channelId: channel.id, video: videoPath, title: $("name").value, description: $("description").value,
        privacy, publishAt, kids: $("kids").value === "yes", language: $("language").value.trim(),
        synthetic: synthetic ? synthetic === "yes" : undefined,
        thumbnail: $("thumb").value, caption: $("caption").value,
      });
      if (epoch !== generation) return;
      approvedReview = reviewed;
      const lines = [
        ["Kênh", reviewed.channel.title], ["Video", reviewed.video], ["Tiêu đề", reviewed.snippet.title],
        ["Mô tả", reviewed.snippet.description || "Để trống"],
        ["Hiển thị", visibility[reviewed.privacy] + (reviewed.publishAt ? ` · ${dateLabel(reviewed.publishAt)}` : "")],
        ["Dành cho trẻ em", reviewed.status.selfDeclaredMadeForKids ? "Có" : "Không"],
        ["Ngôn ngữ", reviewed.snippet.defaultLanguage], ["Thumbnail", reviewed.thumbnail?.split("/").at(-1) ?? "Không"],
        ["SRT", reviewed.caption?.split("/").at(-1) ?? "Không"],
      ];
      if (reviewed.status.containsSyntheticMedia !== undefined) {
        lines.push(["Nội dung biến đổi hoặc tổng hợp", reviewed.status.containsSyntheticMedia ? "Có" : "Không"]);
      }
      $("review-details").replaceChildren(...lines.flatMap(([label, text]) => {
        const term = document.createElement("dt");
        const value = document.createElement("dd");
        term.textContent = label;
        value.textContent = text;
        return [term, value];
      }));
      $("approved").checked = false;
      $("upload").disabled = true;
      confirmation.hidden = false;
      form.hidden = true;
      $("approved").focus();
    } catch (error) {
      if (epoch === generation) showError(error.message);
    } finally {
      $("review").disabled = false;
    }
  });
  $("back").addEventListener("click", () => {
    approvedReview = null;
    confirmation.hidden = true;
    form.hidden = false;
    $("name").focus();
  });
  $("approved").addEventListener("change", () => { $("upload").disabled = !$("approved").checked; });
  $("upload").addEventListener("click", async () => {
    if (!$("approved").checked || !approvedReview) return;
    $("upload").disabled = true;
    showError();
    const epoch = generation;
    try {
      await api("upload", { approved: true, key: approvedReview.key });
      if (epoch !== generation) return;
      confirmation.hidden = true;
      await poll(epoch);
    } catch (error) {
      if (epoch === generation) {
        showError(error.message);
        $("upload").disabled = false;
      }
    }
  });

  if (new URLSearchParams(location.search).has("youtube")) {
    const path = sessionStorage.getItem(pendingVideo);
    sessionStorage.removeItem(pendingVideo);
    history.replaceState(null, "", location.pathname);
    if (path) void openReview(path);
  }
}
