// packages/browser-audit-node/src/contrast.ts
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { argumentsOf, endpointOf, required } from "./arguments.mjs";
import { connect } from "./cdp.mjs";
import { fetchJSON } from "./http.mjs";
import { truthy, object, text, list, wait } from "./data.mjs";
import { exercise } from "./exercise.mjs";
import { page } from "./program.mjs";
async function run(args, { fetchImpl, connectImpl = connect, httpTimeout = 2e4 } = {}) {
  const values = argumentsOf(
    args,
    ["--endpoint", "--url", "--out"],
    ["endpoint", "url", "out"]
  ), endpoint = endpointOf(required(values, "endpoint")), url = new URL(required(values, "url"));
  if (url.protocol !== "file:")
    throw new Error("generated file:// catalog required");
  let root, target, client;
  const states = [];
  let skipped;
  const getJSON = async (location) => fetchJSON(location, {
    ...fetchImpl === void 0 ? {} : { fetchImpl },
    timeout: httpTimeout
  });
  try {
    const browser = object(await getJSON(new URL("/json/version", endpoint)));
    root = await connectImpl(text(browser["webSocketDebuggerUrl"]));
    target = object(
      await root.send("Target.createTarget", { url: "about:blank" })
    );
    const pages = list(await getJSON(new URL("/json/list", endpoint))).map(
      object
    ), owned = pages.find((row) => row["id"] === target?.["targetId"]);
    if (owned === void 0 || typeof owned["webSocketDebuggerUrl"] !== "string")
      throw new Error("owned audit target missing from /json/list");
    client = await connectImpl(owned["webSocketDebuggerUrl"]);
    await client.send("Page.enable");
    await client.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 1100,
      deviceScaleFactor: 1,
      mobile: false
    });
    await client.send("Page.navigate", { url: required(values, "url") });
    const active = client;
    for (let n = 0; n < 50; n++) {
      if (truthy(await page(active, "loaded"))) break;
      await wait(100);
    }
    skipped = await exercise(
      async (operation, data) => page(active, operation, data),
      async (method, params) => active.send(method, params),
      async (state, observation) => {
        states.push({
          state,
          ...observation === void 0 ? {} : { observation },
          results: list(await page(active, "probe"))
        });
      }
    );
  } finally {
    try {
      await client?.close();
    } finally {
      try {
        if (target !== void 0 && root !== void 0)
          await root.send("Target.closeTarget", {
            targetId: target["targetId"]
          });
      } finally {
        await root?.close();
      }
    }
  }
  const failures = states.flatMap(
    (state) => state.results.map(object).filter((result) => !truthy(result["pass"])).map((result) => ({ state: state.state, ...result }))
  );
  const digest = (value) => createHash("sha256").update(value).digest("hex");
  await writeFile(
    required(values, "out"),
    JSON.stringify(
      {
        schema_version: 1,
        scope: "Local UI enhanced text targets 7/4.5 and necessary non-text 3; colors only",
        targets: { normal_text: 7, large_text: 4.5, non_text: 3 },
        html_sha256: digest(await readFile(fileURLToPath(url))),
        audit_sha256: digest(await readFile(fileURLToPath(import.meta.url))),
        states,
        skipped,
        failures
      },
      null,
      2
    ) + "\n"
  );
  return {
    schema_version: 1,
    command: "contrast",
    states: states.length,
    checks: states.reduce((n, state) => n + state.results.length, 0),
    failures: failures.length,
    skipped: skipped.length,
    details: required(values, "out")
  };
}
export {
  run
};
