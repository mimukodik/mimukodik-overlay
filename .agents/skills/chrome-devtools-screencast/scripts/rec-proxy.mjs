/**
 * A stdio pass-through in front of one recorder MCP server.
 * Node >=26.10.0. No packages, network, browser or app mutation.
 *
 * CLI (any CWD):
 *   node rec-proxy.mjs --config FILE -- SERVER [ARGS...]
 * The wrapper owns FILE, the config file the recorder watches. It starts with
 * {"screencastFps":30}. The wrapper adds one tool, set_recording_fps, which
 * writes the frame rate ceiling of the next take (30 to 60 fps) into FILE,
 * and it names that ceiling in the screencast_start reply, so the take can be
 * checked. Every other message passes through unchanged.
 *
 * Exit codes: 2 for a usage error, the server's own code when the server
 * exits, 1 when the server ends by a signal, cannot start, or the config
 * cannot be written.
 *
 * API: parseArguments(argv), main(argv).
 */
// skill/recorder-node/src/rec-proxy.ts
import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";

// skill/recorder-node/src/relay.ts
var INITIAL_FPS = 30;
var MINIMUM_FPS = 30;
var MAXIMUM_FPS = 60;
var WATCHER_SETTLE_MS = 1e3;
var USAGE = "rec-proxy: usage: rec-proxy.mjs --config FILE -- SERVER [ARGS...]";
var SET_RECORDING_FPS_TOOL = {
  name: "set_recording_fps",
  description: "Sets the frame rate ceiling of the next screencast_start, from 30 to 60 fps. Only the prepared recording steps call it.",
  inputSchema: {
    type: "object",
    properties: { fps: { type: "integer", minimum: 30, maximum: 60 } },
    required: ["fps"],
    additionalProperties: false
  }
};
function isMessage(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function isList(value) {
  return Array.isArray(value);
}
function parseMessage(line) {
  let parsed;
  try {
    parsed = JSON.parse(line);
  } catch {
    return void 0;
  }
  return isMessage(parsed) ? parsed : void 0;
}
function createRelay(configPath, effects, outputs) {
  const listIds = /* @__PURE__ */ new Set();
  const startCeilings = /* @__PURE__ */ new Map();
  let ceiling = INITIAL_FPS;
  const queue = [];
  let draining = false;
  const drain = async () => {
    if (draining) {
      return;
    }
    draining = true;
    while (queue.length > 0) {
      const item = queue.shift();
      if (item !== void 0) {
        try {
          await item();
        } catch {
        }
      }
    }
    draining = false;
  };
  let heldStarts = 0;
  const forward = (line) => {
    if (heldStarts === 0) {
      outputs.toServer(line);
      return;
    }
    queue.push(() => {
      outputs.toServer(line);
      return Promise.resolve();
    });
    void drain().catch(() => {
    });
  };
  const reply = (id, result) => {
    outputs.toClient(JSON.stringify({ jsonrpc: "2.0", id, result }));
  };
  const setFrameRate = (id, argumentsValue) => {
    const fps = argumentsValue?.["fps"];
    queue.push(async () => {
      const accepted = typeof fps === "number" && Number.isInteger(fps) && fps >= MINIMUM_FPS && fps <= MAXIMUM_FPS;
      if (!accepted) {
        reply(id, {
          content: [
            {
              type: "text",
              text: "set_recording_fps: fps must be an integer from 30 to 60"
            }
          ],
          isError: true
        });
        return;
      }
      try {
        effects.writeConfig(`{"screencastFps":${String(fps)}}
`);
        await effects.wait(WATCHER_SETTLE_MS);
      } catch {
        reply(id, {
          content: [
            {
              type: "text",
              text: `set_recording_fps: the recorder config ${configPath} could not be updated.`
            }
          ],
          isError: true
        });
        return;
      }
      ceiling = fps;
      reply(id, {
        content: [
          {
            type: "text",
            text: `The next screencast_start records at up to ${String(fps)} fps.`
          }
        ]
      });
    });
    void drain().catch(() => {
    });
  };
  const fromClient = (line) => {
    const message = parseMessage(line);
    if (message === void 0) {
      forward(line);
      return;
    }
    const method = message["method"];
    const id = message["id"];
    if (method === "tools/list" && id !== void 0) {
      listIds.add(id);
      forward(line);
      return;
    }
    if (method === "tools/call") {
      const parameters = message["params"];
      const parameterObject = isMessage(parameters) ? parameters : void 0;
      const name = parameterObject?.["name"];
      if (name === "set_recording_fps") {
        if (id === void 0) {
          return;
        }
        const argumentsValue = parameterObject?.["arguments"];
        setFrameRate(
          id,
          isMessage(argumentsValue) ? argumentsValue : void 0
        );
        return;
      }
      if (name === "screencast_start" && id !== void 0) {
        heldStarts += 1;
        queue.push(() => {
          heldStarts -= 1;
          startCeilings.set(id, ceiling);
          outputs.toServer(line);
          return Promise.resolve();
        });
        void drain().catch(() => {
        });
        return;
      }
    }
    forward(line);
  };
  const fromServer = (line) => {
    const message = parseMessage(line);
    if (message === void 0) {
      outputs.toClient(line);
      return;
    }
    if (message["method"] !== void 0) {
      outputs.toClient(line);
      return;
    }
    const id = message["id"];
    if (listIds.has(id)) {
      listIds.delete(id);
      const result = message["result"];
      const resultObject = isMessage(result) ? result : void 0;
      const tools = resultObject?.["tools"];
      if (isList(tools) && resultObject?.["nextCursor"] === void 0) {
        tools.push(SET_RECORDING_FPS_TOOL);
        outputs.toClient(JSON.stringify(message));
        return;
      }
      outputs.toClient(line);
      return;
    }
    const startCeiling = startCeilings.get(id);
    if (startCeiling !== void 0) {
      startCeilings.delete(id);
      const result = message["result"];
      const resultObject = isMessage(result) ? result : void 0;
      const content = resultObject?.["content"];
      if (resultObject?.["isError"] !== true && isList(content) && content.length === 1) {
        const item = content[0];
        if (isMessage(item) && item["type"] === "text") {
          const text = item["text"];
          if (typeof text === "string") {
            item["text"] = `${text}
Recording frame rate: up to ${String(startCeiling)} fps.`;
            outputs.toClient(JSON.stringify(message));
            return;
          }
        }
      }
      outputs.toClient(line);
      return;
    }
    outputs.toClient(line);
  };
  return { fromClient, fromServer };
}

// skill/recorder-node/src/rec-proxy.ts
var UsageError = class extends Error {
  constructor() {
    super(USAGE);
    this.name = "UsageError";
  }
};
function parseArguments(argv) {
  const separator = argv.indexOf("--");
  if (separator === -1) {
    throw new UsageError();
  }
  const [server, ...args] = argv.slice(separator + 1);
  if (server === void 0) {
    throw new UsageError();
  }
  const before = argv.slice(0, separator);
  const configIndex = before.indexOf("--config");
  if (configIndex === -1) {
    throw new UsageError();
  }
  const config = before[configIndex + 1];
  if (config === void 0 || config.length === 0) {
    throw new UsageError();
  }
  return { config, server, args };
}
function readLines(source, onLine) {
  let buffer = "";
  source.setEncoding("utf8");
  source.on("data", (chunk) => {
    buffer += typeof chunk === "string" ? chunk : chunk.toString("utf8");
    let index = buffer.indexOf("\n");
    while (index >= 0) {
      const line = buffer.slice(0, index);
      buffer = buffer.slice(index + 1);
      onLine(line);
      index = buffer.indexOf("\n");
    }
  });
  source.on("end", () => {
    if (buffer.length === 0) {
      return;
    }
    const line = buffer;
    buffer = "";
    onLine(line);
  });
}
function fail(reason) {
  process.stderr.write(`rec-proxy: ${reason}
`);
  process.exitCode = 1;
}
function describe(error) {
  return error instanceof Error ? error.message : String(error);
}
function run(parsed) {
  const configPath = parsed.config;
  try {
    writeFileSync(configPath, `{"screencastFps":${String(INITIAL_FPS)}}
`);
  } catch (error) {
    fail(
      `the recorder config ${configPath} could not be written: ${describe(error)}`
    );
    return;
  }
  const server = spawn(
    parsed.server,
    [...parsed.args, `--config=${configPath}`, "--watchConfig"],
    { stdio: ["pipe", "pipe", "pipe"] }
  );
  server.stderr.pipe(process.stderr);
  server.stdin.on("error", () => {
  });
  const relay = createRelay(
    configPath,
    {
      writeConfig: (text) => {
        writeFileSync(configPath, text);
      },
      wait: (ms) => new Promise((resolve) => {
        setTimeout(resolve, ms);
      })
    },
    {
      toClient: (line) => {
        process.stdout.write(`${line}
`);
      },
      toServer: (line) => {
        server.stdin.write(`${line}
`);
      }
    }
  );
  readLines(process.stdin, relay.fromClient);
  readLines(server.stdout, relay.fromServer);
  const timers = [];
  let stopping = false;
  const stopRecorder = () => {
    if (stopping) {
      return;
    }
    stopping = true;
    timers.push(
      setTimeout(() => {
        server.kill("SIGTERM");
        timers.push(
          setTimeout(() => {
            server.kill("SIGKILL");
          }, 2e3)
        );
      }, 2e3)
    );
  };
  const clearTimers = () => {
    for (const timer of timers) {
      clearTimeout(timer);
    }
    timers.length = 0;
  };
  const shutDown = () => {
    server.stdin.end();
    stopRecorder();
  };
  process.stdin.on("end", shutDown);
  process.on("SIGINT", () => {
    server.kill("SIGINT");
    shutDown();
  });
  process.on("SIGTERM", () => {
    server.kill("SIGTERM");
    shutDown();
  });
  process.stdout.on("error", shutDown);
  server.on("error", (error) => {
    clearTimers();
    fail(`the recorder ${parsed.server} failed: ${error.message}`);
    process.stdin.pause();
    process.stdin.unref();
  });
  server.on("exit", (code) => {
    clearTimers();
    process.stdin.pause();
    process.stdin.unref();
    process.exitCode = code ?? 1;
  });
}
function main(argv) {
  run(parseArguments(argv));
}
if (import.meta.main) {
  try {
    main(process.argv.slice(2));
  } catch (error) {
    if (!(error instanceof UsageError)) {
      throw error;
    }
    process.stderr.write(`${USAGE}
`);
    process.exitCode = 2;
  }
}
export {
  UsageError,
  main,
  parseArguments
};
