import { spawn } from "node:child_process";

const isWindows = process.platform === "win32";

export const AGENTS = {
  codex: {
    label: "Codex CLI",
    names: ["codex"],
    envVar: "CODEX_BIN",
    helpArgs: ["exec", "--help"],
  },
  cursor: {
    label: "Cursor CLI",
    names: ["cursor-agent", "agent"],
    envVar: "CURSOR_AGENT_BIN",
    helpArgs: ["--help"],
    // `agent` is a generic name, so only accept it when its help mentions Cursor.
    verify: /cursor/i,
  },
  copilot: {
    label: "GitHub Copilot CLI",
    names: ["copilot"],
    envVar: "COPILOT_BIN",
    helpArgs: ["--help"],
  },
};

// cmd.exe expands % and treats " as a delimiter even inside quotes, so arguments
// that reach a .cmd shim are restricted to text that survives quoting verbatim.
function quoteForCmd(value) {
  const text = String(value);
  if (/["%\r\n]/.test(text)) {
    throw new Error(`Argument cannot be passed safely through cmd.exe: ${text}`);
  }
  return `"${text.replace(/(\\+)$/, "$1$1")}"`;
}

export function spawnCommand(bin, args, options = {}) {
  if (isWindows && /\.(cmd|bat)$/i.test(bin)) {
    const line = [bin, ...args].map(quoteForCmd).join(" ");
    return spawn(process.env.ComSpec || "cmd.exe", ["/d", "/s", "/c", `"${line}"`], {
      ...options,
      windowsVerbatimArguments: true,
      windowsHide: true,
    });
  }
  return spawn(bin, args, { ...options, windowsHide: true });
}

export function capture(bin, args, { timeoutMs = 20000, cwd } = {}) {
  return new Promise((resolve) => {
    let output = "";
    let child;
    try {
      child = spawnCommand(bin, args, { cwd, stdio: ["ignore", "pipe", "pipe"] });
    } catch (error) {
      resolve({ code: -1, output: String(error.message) });
      return;
    }
    const timer = setTimeout(() => killTree(child), timeoutMs);
    child.stdout.on("data", (chunk) => (output += chunk));
    child.stderr.on("data", (chunk) => (output += chunk));
    child.on("error", (error) => {
      clearTimeout(timer);
      resolve({ code: -1, output: String(error.message) });
    });
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({ code, output: stripAnsi(output) });
    });
  });
}

export function killTree(child) {
  if (!child || child.exitCode !== null || child.pid === undefined) return;
  if (isWindows) {
    spawn("taskkill", ["/pid", String(child.pid), "/T", "/F"], { windowsHide: true, stdio: "ignore" });
    return;
  }
  try {
    process.kill(-child.pid, "SIGTERM");
  } catch {
    child.kill("SIGTERM");
  }
}

async function whichAll(name) {
  const result = isWindows
    ? await capture("where.exe", [name], { timeoutMs: 5000 })
    : await capture("which", ["-a", name], { timeoutMs: 5000 });
  if (result.code !== 0) return [];
  const paths = result.output.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  // On Windows, npm installs extensionless shell scripts and .ps1 shims next to the .cmd shim.
  return isWindows ? paths.filter((candidate) => /\.(exe|cmd|bat)$/i.test(candidate)) : paths;
}

async function detectAgent(id) {
  const spec = AGENTS[id];
  const override = process.env[spec.envVar];
  const candidates = override ? [override] : (await Promise.all(spec.names.map(whichAll))).flat();
  for (const bin of candidates) {
    const help = await capture(bin, spec.helpArgs);
    if (help.code !== 0 && !help.output.trim()) continue;
    if (!override && spec.verify && !spec.verify.test(help.output)) continue;
    const version = await capture(bin, ["--version"], { timeoutMs: 10000 });
    return {
      id,
      label: spec.label,
      available: true,
      bin,
      version: version.output.split(/\r?\n/).find((line) => line.trim())?.trim() ?? "",
      help: help.output,
    };
  }
  return { id, label: spec.label, available: false, bin: null, version: "", help: "" };
}

export async function detectAgents() {
  return Promise.all(Object.keys(AGENTS).map(detectAgent));
}

const MODEL_PATTERN = /^[A-Za-z0-9._:/-]{1,80}$/;

export function validateModel(model) {
  if (!model) return "";
  if (!MODEL_PATTERN.test(model)) throw new Error("Tên model chỉ được chứa chữ, số và . _ : / -");
  return model;
}

export function supportsImages(agent) {
  if (agent.id === "codex") return agent.help.includes("--image");
  if (agent.id === "copilot") return agent.help.includes("--attachment");
  return false;
}

export function buildAgentArgs(agent, { instruction, model, fullAccess, root, images = [] }) {
  const supports = (flag) => agent.help.includes(flag);
  const attach = supportsImages(agent) ? images : [];
  const args = [];
  switch (agent.id) {
    case "codex":
      args.push("exec");
      // --image takes several values, so each one is followed by a flag rather than the prompt.
      for (const image of attach) args.push("-i", image);
      args.push("--skip-git-repo-check", "-C", root);
      if (supports("--color")) args.push("--color", "never");
      if (fullAccess) args.push("--dangerously-bypass-approvals-and-sandbox");
      else args.push("-s", "workspace-write");
      if (model) args.push("-m", model);
      args.push(instruction);
      break;
    case "copilot":
      args.push("-p", instruction);
      for (const image of attach) args.push("--attachment", image);
      args.push(fullAccess && supports("--yolo") ? "--yolo" : "--allow-all-tools");
      if (supports("--no-ask-user")) args.push("--no-ask-user");
      if (supports("--no-color")) args.push("--no-color");
      if (model) args.push("--model", model);
      break;
    case "cursor":
      args.push("-p");
      if (fullAccess) args.push("--force");
      if (supports("stream-json")) args.push("--output-format", "stream-json");
      if (supports("--trust")) args.push("--trust");
      if (model) args.push("--model", model);
      args.push(instruction);
      break;
    default:
      throw new Error(`Unknown agent ${agent.id}`);
  }
  return args;
}

const ANSI_PATTERN = /\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]/g;

export function stripAnsi(text) {
  return String(text).replace(ANSI_PATTERN, "");
}

function textFromContent(content) {
  if (typeof content === "string") return content;
  if (!Array.isArray(content)) return "";
  return content
    .filter((part) => part && part.type === "text" && typeof part.text === "string")
    .map((part) => part.text)
    .join("");
}

// Cursor's stream-json emits one event per line; reduce it to readable log text.
export function formatCursorLine(line) {
  let event;
  try {
    event = JSON.parse(line);
  } catch {
    return line;
  }
  if (!event || typeof event !== "object") return line;
  switch (event.type) {
    case "system":
      return event.subtype === "init" ? `[cursor] model ${event.model ?? "mặc định"}` : null;
    case "user":
      return null;
    case "assistant":
      return textFromContent(event.message?.content) || null;
    case "tool_call": {
      const call = event.tool_call ?? {};
      const kind = Object.keys(call)[0] ?? "tool";
      const name = kind.replace(/ToolCall$/, "");
      const toolArgs = call[kind]?.args ?? {};
      const detail = toolArgs.command ?? toolArgs.path ?? toolArgs.pattern ?? "";
      if (event.subtype === "started") return `▶ ${name} ${detail}`.trim();
      if (event.subtype === "completed") return `✓ ${name}`;
      return null;
    }
    case "result":
      return event.is_error ? `[lỗi] ${event.result ?? ""}` : null;
    default:
      return line;
  }
}

const MARKER_PATTERN = /(?:FINAL_VIDEO:|\[FINAL\])\s*`?([^\s`·"']+\.(?:mp4|mov|webm))/gi;

export function findVideoMarkers(text) {
  return [...String(text).matchAll(MARKER_PATTERN)].map((match) => match[1]);
}
