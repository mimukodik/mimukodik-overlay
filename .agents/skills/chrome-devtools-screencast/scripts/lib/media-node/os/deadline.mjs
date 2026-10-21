// packages/media-node/src/os/deadline.ts
import { performance } from "node:perf_hooks";
var Deadline = class _Deadline {
  #at;
  get at() {
    return this.#at;
  }
  constructor(at) {
    if (!Number.isFinite(at))
      throw new RangeError("expected finite monotonic deadline");
    this.#at = at;
    Object.freeze(this);
  }
  static seconds(seconds) {
    return new _Deadline(performance.now() + seconds * 1e3);
  }
  remaining() {
    const left = this.#at - performance.now();
    if (left <= 0) throw new Error("operation deadline expired");
    return left;
  }
};
export {
  Deadline
};
