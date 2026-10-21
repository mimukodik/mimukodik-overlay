// packages/browser-audit-node/src/http.ts
async function fetchJSON(url, {
  fetchImpl = fetch,
  timeout = 2e4,
  setTimer = setTimeout,
  clearTimer = clearTimeout
} = {}) {
  const controller = new AbortController();
  let timer;
  const deadline = new Promise((_, reject) => {
    timer = setTimer(() => {
      const error = new Error("HTTP JSON timeout: " + String(url));
      reject(error);
      controller.abort(error);
    }, timeout);
  });
  try {
    return await Promise.race([
      deadline,
      (async () => {
        const response = await fetchImpl(url, { signal: controller.signal });
        controller.signal.throwIfAborted();
        if (!response.ok)
          throw new Error(
            "HTTP " + String(response.status) + ": " + String(url)
          );
        const value = await response.json();
        controller.signal.throwIfAborted();
        return value;
      })()
    ]);
  } finally {
    clearTimer(timer);
    if (!controller.signal.aborted) controller.abort();
  }
}
export {
  fetchJSON
};
