// packages/browser-audit-node/src/links.ts
import { readFile, writeFile, mkdtemp, rm } from "node:fs/promises";
import path from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";
import { validate } from "../catalog-node/public-schema.mjs";
import { truthy, object, text, list, message, wait } from "./data.mjs";
import { connect } from "./cdp.mjs";
import { fetchJSON } from "./http.mjs";
import { inspect, inspectEmbed } from "./inspect.mjs";
import { auditBindings } from "./bindings.mjs";
import { page } from "./program.mjs";
import { argumentsOf, endpointOf, required } from "./arguments.mjs";
async function embedReport(rawCatalog, rawReport, values, root) {
  const catalog = object(rawCatalog), report = object(rawReport), html = await readFile(required(values, "html"), "utf8"), block = html.match(
    /(<script id="catalog-data" type="application\/json">)([\s\S]*?)(<\/script>)/u
  )?.[2];
  if (block === void 0)
    throw new Error("generated catalog data block missing");
  const payload = JSON.parse(block), jobs = list(report["results"]).map(object).filter(
    (row) => ["motion-primitives", "animate-css"].includes(
      text(row["source_id"])
    ) && ["demo", "picker"].includes(text(row["kind"])) && row["status"] === "verified"
  ).slice(0, Number(values.get("limit") ?? 1e3)), bindings = auditBindings(catalog, payload, jobs);
  const dir = await mkdtemp(path.join(tmpdir(), "catalog-embed-")), filename = path.join(dir, "index.html");
  await writeFile(filename, html);
  let target, client;
  try {
    target = object(
      await root.send("Target.createTarget", { url: "about:blank" })
    );
    const tabs = list(
      await fetchJSON(new URL("/json/list", required(values, "endpoint")))
    ).map(object), tab = tabs.find((row) => row["id"] === target?.["targetId"]);
    if (tab === void 0)
      throw new Error("owned audit target missing from /json/list");
    client = await connect(text(tab["webSocketDebuggerUrl"]));
    await client.send("Page.enable");
    await client.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 1100,
      deviceScaleFactor: 1,
      mobile: false
    });
    await client.send("Page.navigate", { url: pathToFileURL(filename).href });
    for (let n = 0; n < 50; n++) {
      if (truthy(await page(client, "loaded"))) break;
      await wait(100);
    }
    await page(client, "install-audit", bindings);
    for (const row of jobs) {
      const record = list(catalog["records"]).map(object).find((item) => item["id"] === row["id"]);
      try {
        row["embed"] = await inspectEmbed(client, root, record, row);
      } catch (error) {
        row["embed"] = {
          status: "unverified",
          method: "iframe",
          evidence: message(error)
        };
      }
    }
  } finally {
    try {
      await client?.close();
    } finally {
      try {
        if (target !== void 0)
          await root.send("Target.closeTarget", {
            targetId: target["targetId"]
          });
      } finally {
        await rm(dir, { recursive: true, force: true });
      }
    }
  }
  const verified = jobs.filter(
    (row) => object(row["embed"])["status"] === "verified"
  ).length;
  return { checked: jobs.length, verified, unverified: jobs.length - verified };
}
async function run(args) {
  const values = argumentsOf(
    args,
    [
      "--catalog",
      "--audit",
      "--endpoint",
      "--out",
      "--limit",
      "--status",
      "--mode",
      "--html"
    ],
    ["catalog", "audit", "endpoint", "out"]
  ), endpoint = endpointOf(required(values, "endpoint")), limit = Number(values.get("limit") ?? 1e3);
  if (!Number.isInteger(limit) || limit < 1 || limit > 1e3)
    throw new Error("limit must be 1..1000");
  const mode = values.get("mode"), status = values.get("status");
  if (mode !== void 0 && !["native", "embed"].includes(mode))
    throw new Error("mode must be native|embed");
  if (mode === "embed" && !values.has("html"))
    throw new Error("embed mode needs --html");
  const catalogValue = JSON.parse(
    await readFile(required(values, "catalog"), "utf8")
  ), reportValue = JSON.parse(
    await readFile(required(values, "audit"), "utf8")
  ), catalog = object(validate(catalogValue)), report = object(reportValue);
  if (status !== void 0 && !["all", "unverified"].includes(status))
    throw new Error("status must be all|unverified");
  const jobs = list(report["results"]).map(object).filter(
    (row) => row["source_id"] === "hyperframes" && row["kind"] === "demo" && row["http_status"] === 200 && (status === void 0 || status === "all" || row["status"] !== "verified")
  ).slice(0, limit);
  const browser = object(await fetchJSON(new URL("/json/version", endpoint))), root = await connect(text(browser["webSocketDebuggerUrl"]));
  if (mode === "embed") {
    let result;
    try {
      result = await embedReport(catalog, report, values, root);
    } finally {
      await root.close();
    }
    await writeFile(
      required(values, "out"),
      JSON.stringify(report, null, 2) + "\n"
    );
    return {
      schema_version: 1,
      command: "audit-links-embed",
      ...result,
      details: required(values, "out")
    };
  }
  let cursor = 0;
  async function worker() {
    const target = object(
      await root.send("Target.createTarget", { url: "about:blank" })
    );
    let client;
    try {
      const tabs = list(await fetchJSON(new URL("/json/list", endpoint))).map(
        object
      ), tab = tabs.find((row) => row["id"] === target["targetId"]);
      if (tab === void 0)
        throw new Error("owned audit target missing from /json/list");
      client = await connect(text(tab["webSocketDebuggerUrl"]));
      while (cursor < jobs.length) {
        const row = jobs[cursor++];
        if (row === void 0) throw new Error("Missing audit job");
        const record = list(catalog["records"]).map(object).find((item) => item["id"] === row["id"]);
        try {
          Object.assign(row, await inspect(client, record, text(row["url"])));
        } catch (error) {
          row["status"] = "unverified";
          row["evidence"] = "Browser verification failed: " + message(error);
        }
      }
    } finally {
      try {
        await client?.close();
      } finally {
        await root.send("Target.closeTarget", { targetId: target["targetId"] });
      }
    }
  }
  try {
    const outcomes = await Promise.allSettled([worker(), worker()]);
    const failure = outcomes.find((outcome) => outcome.status === "rejected");
    if (failure !== void 0) throw failure.reason;
  } finally {
    await root.close();
  }
  await writeFile(
    required(values, "out"),
    JSON.stringify(report, null, 2) + "\n"
  );
  return {
    schema_version: 1,
    command: "audit-links-browser",
    checked: jobs.length,
    verified: jobs.filter((row) => row["status"] === "verified").length,
    unverified: jobs.filter((row) => row["status"] !== "verified").length,
    details: required(values, "out")
  };
}
export {
  embedReport,
  run
};
