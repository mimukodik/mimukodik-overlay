// packages/media-node/src/compare-text.ts
function compareText(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

// packages/media-node/src/serve.ts
import { createServer } from "node:http";
import { createReadStream } from "node:fs";
import { stat, readdir } from "node:fs/promises";
import path from "node:path";
import { UsageError, message } from "./errors.mjs";
var { resolve, join, extname } = path;
function status(response, code, body = "") {
  response.writeHead(code, { "Content-Length": Buffer.byteLength(body) });
  response.end(body);
}
async function makeServer(root, host, port) {
  const server = createServer((request, response) => {
    response.setHeader("Access-Control-Allow-Origin", "*");
    response.setHeader("Access-Control-Allow-Private-Network", "true");
    response.setHeader("Cache-Control", "no-store");
    if (request.method === "OPTIONS") {
      response.setHeader("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS");
      response.setHeader("Access-Control-Allow-Headers", "*");
      status(response, 204);
      return;
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      response.setHeader("Allow", "GET, HEAD, OPTIONS");
      status(response, 405);
      return;
    }
    void (async () => {
      let parts;
      try {
        parts = decodeURIComponent(
          (request.url ?? "/").split(/[?#]/, 1)[0] ?? "/"
        ).split("/").filter((x) => x !== "" && x !== "." && x !== "..");
      } catch {
        status(response, 400);
        return;
      }
      let path2 = join(resolve(root), ...parts);
      let info = await stat(path2).catch(() => null);
      if (info === null) {
        status(response, 404);
        return;
      }
      if (info.isDirectory()) {
        if (!(request.url ?? "").endsWith("/")) {
          response.setHeader("Location", (request.url ?? "/") + "/");
          status(response, 301);
          return;
        }
        const index = join(path2, "index.html");
        const candidate = await stat(index).catch(() => null);
        if (candidate?.isFile() === true) {
          path2 = index;
          info = candidate;
        } else {
          const names = await readdir(path2);
          const body = `<!DOCTYPE HTML>
<html><body><ul>${names.toSorted(compareText).map(
            (name) => `<li><a href="${encodeURIComponent(name)}">${name.replaceAll("&", "&amp;").replaceAll("<", "&lt;")}</a></li>`
          ).join("")}</ul></body></html>
`;
          response.setHeader("Content-Type", "text/html; charset=utf-8");
          status(response, 200, request.method === "HEAD" ? "" : body);
          return;
        }
      }
      const extension = extname(path2);
      response.setHeader(
        "Content-Type",
        extension === ".js" || extension === ".mjs" ? "text/javascript; charset=utf-8" : extension === ".json" ? "application/json" : extension === ".html" ? "text/html" : extension === ".css" ? "text/css" : "application/octet-stream"
      );
      response.setHeader("Content-Length", info.size);
      if (request.method === "HEAD") {
        response.writeHead(200);
        response.end();
        return;
      }
      const file = createReadStream(path2);
      file.once("error", () => {
        if (response.headersSent) {
          response.destroy();
        } else {
          status(response, 404);
        }
      });
      response.once("close", () => file.destroy());
      file.pipe(response);
    })().catch(() => {
      if (response.headersSent) {
        response.destroy();
      } else {
        status(response, 500);
      }
    });
  });
  await new Promise((resolveReady, reject) => {
    server.once("error", reject);
    server.listen(port, host, () => {
      server.removeListener("error", reject);
      resolveReady();
    });
  }).catch((error) => {
    throw new UsageError(
      `cannot listen on ${host}:${String(port)}: ${message(error)}`
    );
  });
  const address = server.address();
  if (address === null || typeof address === "string")
    throw new UsageError("server address unavailable");
  return {
    server,
    port: address.port,
    close: () => new Promise((resolveClosed, reject) => {
      server.close((error) => {
        if (error === void 0) resolveClosed();
        else reject(error);
      });
      server.closeAllConnections();
    })
  };
}
async function serve(root, host, port, timeout, print = console.log) {
  const bound = await makeServer(root, host, port);
  try {
    print(
      JSON.stringify({
        serving: `http://${host}:${String(bound.port)}/`,
        root: resolve(root),
        timeout
      })
    );
    await new Promise(
      (resolveTimeout) => setTimeout(resolveTimeout, timeout * 1e3)
    );
  } finally {
    await bound.close();
  }
  return 0;
}
export {
  makeServer,
  serve
};
