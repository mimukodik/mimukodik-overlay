// packages/browser-audit-node/src/cdp.ts
import { object, text, list, wait } from "./data.mjs";
async function connect(webSocketUrl, timeout = 2e4) {
  const socket = new WebSocket(webSocketUrl);
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      socket.close();
      reject(new Error("CDP open timeout"));
    }, timeout);
    socket.addEventListener(
      "open",
      () => {
        clearTimeout(timer);
        resolve();
      },
      { once: true }
    );
    socket.addEventListener(
      "error",
      () => {
        clearTimeout(timer);
        reject(new Error("CDP open failed"));
      },
      { once: true }
    );
  });
  let index = 0;
  const pending = /* @__PURE__ */ new Map();
  socket.addEventListener("message", (event) => {
    try {
      const value = JSON.parse(text(event.data));
      const response = object(value), id = response["id"];
      if (typeof id !== "number") return;
      const item = pending.get(id);
      if (item === void 0) return;
      pending.delete(id);
      clearTimeout(item.timer);
      if (response["error"] === void 0) item.resolve(response["result"]);
      else item.reject(new Error(text(object(response["error"])["message"])));
    } catch (error) {
      for (const item of pending.values()) {
        clearTimeout(item.timer);
        item.reject(error instanceof Error ? error : new Error(String(error)));
      }
      pending.clear();
    }
  });
  return {
    send: async (method, params = {}, sessionId) => new Promise((resolve, reject) => {
      const id = ++index, timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error("CDP timeout: " + method));
      }, timeout);
      pending.set(id, { resolve, reject, timer });
      socket.send(
        JSON.stringify({
          id,
          method,
          params,
          ...sessionId === void 0 ? {} : { sessionId }
        })
      );
    }),
    close: () => {
      for (const item of pending.values()) {
        clearTimeout(item.timer);
        item.reject(new Error("CDP connection closed"));
      }
      pending.clear();
      socket.close();
    }
  };
}
async function nestedClient(root, url, parent, attempts = 40, delay = 200) {
  for (let n = 0; n < attempts; n++) {
    let visit2 = function(raw) {
      const tree = object(raw);
      owned.add(text(object(tree["frame"])["id"]));
      for (const child of list(tree["childFrames"] ?? [])) visit2(child);
    };
    var visit = visit2;
    const owned = /* @__PURE__ */ new Set();
    visit2(object(await parent.send("Page.getFrameTree"))["frameTree"]);
    const targets = list(
      object(await root.send("Target.getTargets"))["targetInfos"]
    ).map(object);
    const target = targets.find(
      (row) => (owned.has(String(row["parentId"])) || owned.has(String(row["parentFrameId"]))) && row["type"] === "iframe" && text(row["url"]).split("#", 1)[0] === url.split("#", 1)[0]
    );
    if (target !== void 0) {
      const sessionId = text(
        object(
          await root.send("Target.attachToTarget", {
            targetId: text(target["targetId"]),
            flatten: true
          })
        )["sessionId"]
      );
      return {
        send: async (method, params) => root.send(method, params, sessionId),
        close: async () => root.send("Target.detachFromTarget", { sessionId })
      };
    }
    await wait(delay);
  }
  throw new Error("No matching nested iframe target; embed not verified");
}
async function evaluate(client, expression, awaitPromise = false) {
  const result = object(
    await client.send("Runtime.evaluate", {
      expression,
      returnByValue: true,
      awaitPromise
    })
  );
  if (result["exceptionDetails"] !== void 0)
    throw new Error("page evaluation failed");
  return object(result["result"])["value"];
}
export {
  connect,
  evaluate,
  nestedClient
};
