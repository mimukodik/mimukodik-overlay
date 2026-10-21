// packages/story-node/src/used/transfer.ts
import path from "node:path";
import { transferProgram } from "../compiler/transfer-program.mjs";
import { syntaxExpression } from "../compiler/syntax-printer.mjs";
import { HERE } from "../paths.mjs";
import { record, str } from "../data.mjs";
async function transferUsedResult(tools, callId, snapshot, scriptPath = path.join(HERE, "story-build.mjs")) {
  const quote = (s) => "'" + s.replaceAll("'", String.raw`'\''`) + "'";
  const base64 = (s) => {
    const arr = [];
    for (const ch of s) {
      const c2 = ch.codePointAt(0);
      if (c2 === void 0) throw new Error("invalid code point");
      if (c2 < 128) arr.push(c2);
      else if (c2 < 2048) arr.push(192 | c2 >> 6, 128 | c2 & 63);
      else if (c2 < 65536)
        arr.push(224 | c2 >> 12, 128 | c2 >> 6 & 63, 128 | c2 & 63);
      else
        arr.push(
          240 | c2 >> 18,
          128 | c2 >> 12 & 63,
          128 | c2 >> 6 & 63,
          128 | c2 & 63
        );
    }
    const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let out = "";
    for (let i = 0; i < arr.length; i += 3) {
      const n = (arr[i] ?? 0) << 16 | (arr[i + 1] ?? 0) << 8 | (arr[i + 2] ?? 0);
      out += (alphabet[n >>> 18] ?? "") + (alphabet[n >>> 12 & 63] ?? "") + (i + 1 < arr.length ? alphabet[n >>> 6 & 63] ?? "" : "=") + (i + 2 < arr.length ? alphabet[n & 63] ?? "" : "=");
    }
    return out;
  };
  const shell = async (cmd) => {
    const r = record(
      await tools.exec_command({ cmd, max_output_tokens: 1e5 }),
      "shell result"
    );
    if (r["exit_code"] !== 0)
      throw new Error(
        "used-story shell adapter failed: " + String(r["output"]).slice(0, 1e3)
      );
    const parsed = JSON.parse(str(r["output"], "shell output"));
    return record(parsed, "shell JSON");
  };
  const prefix = "node " + quote(scriptPath), c = await shell(
    prefix + " call --snapshot " + quote(snapshot) + " --call " + quote(callId)
  ), tool = str(c["tool"], "tool"), invoke = tools[tool];
  if (typeof invoke !== "function")
    throw new Error("prepared tool unavailable: " + tool);
  const actual = await invoke(record(c["args"], "args"));
  return shell(
    "printf '%s' " + quote(base64(JSON.stringify(actual))) + " | " + prefix + " ingest --base64 --snapshot " + quote(snapshot) + " --call " + quote(callId)
  );
}
function transferFunction(scriptPath) {
  return syntaxExpression({
    tag: "arrow",
    async: true,
    parameters: ["tools", "callId", "snapshot"],
    spaced: true,
    body: {
      tag: "call",
      target: {
        tag: "paren",
        value: { tag: "function", program: transferProgram }
      },
      args: [
        { tag: "id", name: "tools" },
        { tag: "id", name: "callId" },
        { tag: "id", name: "snapshot" },
        { tag: "json", value: scriptPath }
      ]
    }
  });
}
export {
  transferFunction,
  transferUsedResult
};
