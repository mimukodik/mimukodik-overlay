#!/usr/bin/env node
/**
 * harvest-corrections.mjs
 *
 * Emits one JSONL row per user message from local Claude Code and Codex
 * transcripts, each carrying the pattern keys the friction report's regexes
 * match on it. That per-message labelling is what the friction report does not
 * print: it reports weekly totals, and a backtest needs the individual labels
 * to agree or disagree with.
 *
 * The regexes are read out of `agent-native/scripts/agent-friction-report.mjs`
 * rather than copied, so the two cannot drift into disagreeing about what a
 * label means. Nothing in agent-native is modified or imported — importing
 * would run its report.
 *
 * Usage:
 *   node scripts/harvest-corrections.mjs --weeks 4 --out /tmp/corrections.jsonl
 *
 * Reads only local transcript files and makes no network calls.
 */

import { readdirSync, statSync, createReadStream, writeFileSync, readFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { createInterface } from "node:readline";

const REPORT = path.join(
  os.homedir(),
  "dev/px/mimukodik/agent-native/scripts/agent-friction-report.mjs",
);

// Transcript directories are named after the working directory the session ran
// in. Portal and Dhamma work belongs to another organisation and is out of
// scope for anything that leaves this machine.
const IN_SCOPE = [
  "-Users-greg-dev-px-mimukodik",
  "-Users-greg-dev-px-mimukodik-agent-native",
];

/**
 * Work belonging to another organisation, or to a sales conversation about
 * one. Dropped whole rather than redacted: the subject is the sensitive part,
 * not a token inside it.
 */
const OUT_OF_SCOPE =
  /\b(yettel|telekom|vodafone|dhamma|dhammaorg|portal-v2|DO-Portal|DO-Resources)\b/i;

/**
 * Applied to every message that survives. These are incidental details in
 * text that is otherwise ours to send: a third party's address has no bearing
 * on whether a message is a correction, and a vault path names our own
 * structure. Neither is needed for the question being asked.
 */
const REDACTIONS = [
  [/-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----/g, "<private-key>"],
  [/\b(?:sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{12,})\b/g, "<credential>"],
  [/op:\/\/[^\s`'")\]]*/g, "<secret-ref>"],
  [/\b[\w.+-]+@[\w-]+\.(?:com|hu|org|net|io|dev|ai|co|uk)\b/gi, "<email>"],
];

function redact(text) {
  let out = text;
  for (const [pattern, replacement] of REDACTIONS) out = out.replace(pattern, replacement);
  return out;
}

function fail(message) {
  process.stderr.write(`[harvest] ${message}\n`);
  process.exit(1);
}

function valueOf(flag) {
  const index = process.argv.indexOf(flag);
  return index === -1 ? undefined : process.argv[index + 1];
}

/**
 * Lift the regex table out of the report's source without executing it.
 *
 * Evaluating a slice of another file is worth the ugliness only because the
 * alternative is a second copy of eighteen regexes that would quietly stop
 * matching the ones the report actually counts.
 */
function loadPatterns() {
  let source;
  try {
    source = readFileSync(REPORT, "utf8");
  } catch (error) {
    fail(`cannot read the friction report at ${REPORT}: ${error.message}`);
  }
  const helpersAt = source.indexOf("const FOLLOWUP_ACTION");
  const patternsAt = source.indexOf("const PATTERNS = [");
  const patternsEnd = source.indexOf("\n];", patternsAt);
  const attachedAt = source.indexOf("const AUTHORED_BY_AGENT");
  const attachedEnd = source.indexOf("\n\n", source.indexOf("const ATTACHED_BLOCK"));
  if (helpersAt < 0 || patternsAt < 0 || patternsEnd < 0 || attachedAt < 0 || attachedEnd < 0)
    fail("the friction report's shape changed; update the extraction offsets");

  const slice =
    source.slice(helpersAt, patternsEnd + 3) + "\n" + source.slice(attachedAt, attachedEnd);
  let lifted;
  try {
    lifted = new Function(
      `${slice}\nreturn { PATTERNS, AUTHORED_BY_AGENT, ATTACHED_BLOCK };`,
    )();
  } catch (error) {
    fail(`could not evaluate the extracted regex table: ${error.message}`);
  }
  if (!Array.isArray(lifted.PATTERNS) || lifted.PATTERNS.length === 0)
    fail("extracted an empty pattern table");
  for (const pattern of lifted.PATTERNS)
    if (!pattern?.key || !(pattern.re instanceof RegExp))
      fail(`pattern ${pattern?.key ?? "?"} has no usable regex`);
  return lifted;
}

function walk(root) {
  let entries;
  try {
    entries = readdirSync(root, { withFileTypes: true });
  } catch {
    return [];
  }
  const found = [];
  for (const entry of entries) {
    const full = path.join(root, entry.name);
    if (entry.isDirectory()) found.push(...walk(full));
    else found.push(full);
  }
  return found;
}

function mtime(file) {
  try {
    return statSync(file).mtimeMs;
  } catch {
    return 0;
  }
}

const { PATTERNS, AUTHORED_BY_AGENT, ATTACHED_BLOCK } = loadPatterns();

function humanText(raw) {
  const raw_ = String(raw ?? "");
  if (AUTHORED_BY_AGENT.test(raw_)) return null;
  const text = raw_.replace(ATTACHED_BLOCK, " ").replace(/\s+/g, " ").trim();
  if (!text || text.startsWith("<")) return null;
  return text.length > 2 ? text : null;
}

function claudeMessage(entry) {
  const at = Date.parse(entry?.timestamp ?? "");
  if (entry?.type === "queue-operation" && entry.operation === "enqueue") {
    const text = humanText(entry.content);
    return text ? { text, at } : null;
  }
  if (entry?.type !== "user" || entry.isSidechain) return null;
  const content = entry?.message?.content;
  if (typeof content === "string") {
    const text = humanText(content);
    return text ? { text, at } : null;
  }
  if (!Array.isArray(content)) return null;
  const text = humanText(
    content
      .filter((part) => part?.type === "text")
      .map((part) => part.text ?? "")
      .join("\n"),
  );
  return text ? { text, at } : null;
}

function codexMessage(entry) {
  if (entry?.type !== "event_msg" || entry?.payload?.type !== "user_message") return null;
  const text = humanText(entry.payload.message);
  return text ? { text, at: Date.parse(entry?.timestamp ?? "") } : null;
}

const weeks = Number(valueOf("--weeks") ?? 4);
if (!Number.isInteger(weeks) || weeks <= 0) fail("--weeks must be a positive integer");
const out = valueOf("--out") ?? "/tmp/corrections.jsonl";
const cutoff = Date.now() - weeks * 7 * 24 * 60 * 60 * 1000;

const claudeRoot = path.join(os.homedir(), ".claude", "projects");
const files = [];
for (const project of IN_SCOPE) {
  const scoped = walk(path.join(claudeRoot, project)).filter(
    (f) => f.endsWith(".jsonl") && mtime(f) >= cutoff,
  );
  for (const file of scoped) files.push({ file, read: claudeMessage, project });
}
// Codex sessions are not grouped by working directory, so there is no way to
// scope them the way the Claude directories can be scoped. Left out rather
// than swept in: a wrongly included session is another organisation's text.
const codexRoot = path.join(os.homedir(), ".codex", "sessions");
const codexCount = walk(codexRoot).filter(
  (f) => f.endsWith(".jsonl") && mtime(f) >= cutoff,
).length;

if (files.length === 0) fail(`no in-scope transcripts newer than ${weeks}w under ${claudeRoot}`);

const rows = [];
const counts = new Map(PATTERNS.map((p) => [p.key, 0]));
let messages = 0;
let dropped = 0;
let redacted = 0;

for (const { file, read, project } of files) {
  for await (const line of createInterface({
    input: createReadStream(file, { encoding: "utf8" }),
    crlfDelay: Infinity,
  })) {
    let entry;
    try {
      entry = JSON.parse(line);
    } catch {
      continue;
    }
    const found = read(entry);
    if (!found) continue;
    const { text, at } = found;
    if (!at || at < cutoff) continue;
    messages += 1;
    if (OUT_OF_SCOPE.test(text)) {
      dropped += 1;
      continue;
    }
    // Label from the original text, send the redacted one: a redaction must
    // not silently change which pattern the regexes would have matched.
    const keys = PATTERNS.filter((p) => p.re.test(text)).map((p) => p.key);
    const safe = redact(text);
    if (safe !== text) redacted += 1;
    for (const key of keys) counts.set(key, counts.get(key) + 1);
    rows.push({
      id: `${path.basename(file, ".jsonl")}:${messages}`,
      at: new Date(at).toISOString(),
      project,
      session: path.basename(file, ".jsonl"),
      chars: safe.length,
      regex_keys: keys,
      redacted: safe !== text,
      text: safe,
    });
  }
}

writeFileSync(out, rows.map((r) => JSON.stringify(r)).join("\n") + "\n");

process.stderr.write(
  `[harvest] ${files.length} in-scope transcripts, ${messages} user messages\n` +
    `[harvest] ${dropped} dropped as another organisation's or a sales subject\n` +
    `[harvest] ${redacted} redacted in place (address, vault path, credential shape)\n` +
    `[harvest] ${rows.length} written -> ${out}\n` +
    `[harvest] ${codexCount} Codex transcripts skipped: not scopable by working directory\n` +
    `[harvest] labelled by regex: ${rows.filter((r) => r.regex_keys.length).length}\n`,
);
for (const [key, n] of [...counts].filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]))
  process.stderr.write(`[harvest]   ${key.padEnd(30)} ${n}\n`);
