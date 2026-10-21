// packages/catalog-node/src/http.ts
import { SourceError, message } from "./errors.mjs";
var MAX_BYTES = 8 * 1024 * 1024;
async function httpRead(link, maximum, timeout, headers, request = globalThis.fetch) {
  const response = await request(link, {
    headers,
    signal: AbortSignal.timeout(timeout)
  });
  const chunks = [];
  let size = 0;
  let bounded = false;
  if (response.body !== null) {
    const reader = response.body.getReader();
    try {
      for (let part = await reader.read(); !part.done; part = await reader.read()) {
        const chunk = part.value;
        if (!(chunk instanceof Uint8Array))
          throw new TypeError("HTTP body chunk must be bytes");
        const remaining = maximum + 1 - size;
        const bytes = chunk.subarray(0, remaining);
        chunks.push(bytes);
        size += bytes.byteLength;
        if (size > maximum) {
          bounded = true;
          await reader.cancel();
          break;
        }
      }
    } finally {
      reader.releaseLock();
    }
  }
  const body = new Uint8Array(Math.min(size, maximum));
  let offset = 0;
  for (const chunk of chunks) {
    const bytes = chunk.subarray(0, body.length - offset);
    body.set(bytes, offset);
    offset += bytes.length;
  }
  return {
    status: response.status,
    url: fallbackUrl(response.url, link),
    contentType: response.headers.get("content-type") ?? "",
    body,
    bounded
  };
}
async function fetchText(link, maximum = MAX_BYTES, request = globalThis.fetch) {
  try {
    const response = await httpRead(
      link,
      maximum,
      3e4,
      {
        "User-Agent": "screencast-catalog/1",
        Accept: "application/json,text/plain"
      },
      request
    );
    if (response.status < 200 || response.status >= 300)
      throw new Error(`HTTP Error ${String(response.status)}`);
    if (response.bounded)
      throw new SourceError("response exceeds metadata byte limit: " + link);
    return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(
      response.body
    );
  } catch (error) {
    if (error instanceof SourceError) throw error;
    throw new SourceError(
      `metadata fetch failed for ${link}: ${message(error)}`
    );
  }
}
async function concurrentMap(values, limit, operation) {
  const result = /* @__PURE__ */ new Map();
  let next = 0;
  async function worker() {
    while (next < values.length) {
      const index = next++;
      const value = values[index];
      if (value !== void 0) result.set(index, await operation(value));
    }
  }
  const completed = await Promise.allSettled(
    Array.from({ length: Math.min(limit, values.length) }, () => worker())
  );
  for (const entry of completed)
    if (entry.status === "rejected") throw entry.reason;
  return Array.from(result).toSorted(([a], [b]) => a - b).map(([, value]) => value);
}
function fallbackUrl(value, fallback) {
  return value === "" ? fallback : value;
}
export {
  MAX_BYTES,
  concurrentMap,
  fetchText,
  httpRead
};
