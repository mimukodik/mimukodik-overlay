// packages/media-node/src/errors.ts
var UsageError = class extends Error {
  name = "UsageError";
};
var FfmpegError = class extends Error {
  name = "FfmpegError";
};
var SyncMissing = class extends Error {
  name = "SyncMissing";
};
function message(error) {
  return error instanceof Error ? error.message : String(error);
}
var UnhashableLine = class extends TypeError {
};
export {
  FfmpegError,
  SyncMissing,
  UnhashableLine,
  UsageError,
  message
};
