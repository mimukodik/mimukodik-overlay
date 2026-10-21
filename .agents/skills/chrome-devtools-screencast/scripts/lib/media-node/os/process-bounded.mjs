// packages/media-node/src/os/process-bounded.ts
import { createHash } from "node:crypto";
import { performance } from "node:perf_hooks";
function bytes(value) {
  return value instanceof Uint8Array;
}
var BoundedCollector = class {
  constructor(stdoutCap, stderrCap, reserve) {
    this.stdoutCap = stdoutCap;
    this.stderrCap = stderrCap;
    this.reserve = reserve;
  }
  stdoutCap;
  stderrCap;
  reserve;
  #leases = [];
  #out = [];
  #err = [];
  #outHash = createHash("sha256");
  #errHash = createHash("sha256");
  #outCount = 0n;
  #errCount = 0n;
  bootstrap() {
    this.#leases.push(this.reserve(2n * 65536n + 2n * 4096n + 1024n));
  }
  copyInput(input) {
    if (input === void 0) return void 0;
    this.#leases.push(this.reserve(BigInt(input.length)));
    return Uint8Array.from(input);
  }
  accept(value, kind, remaining) {
    if (!bytes(value)) throw new Error("non-byte child stream");
    remaining();
    const count = BigInt(value.length);
    const next = (kind === "stdout" ? this.#outCount : this.#errCount) + count;
    if (next > (kind === "stdout" ? this.stdoutCap : this.stderrCap))
      throw new Error(`bounded ${kind} cap exceeded`);
    this.#leases.push(this.reserve(count * 2n + 64n));
    const copy = Uint8Array.from(value);
    if (kind === "stdout") {
      this.#outCount = next;
      this.#outHash.update(copy);
      this.#out.push(copy);
    } else {
      this.#errCount = next;
      this.#errHash.update(copy);
      this.#err.push(copy);
    }
  }
  result(owned, request, passedFds, started) {
    const outputLease = this.reserve(this.#outCount + this.#errCount);
    const stdout = Buffer.concat(this.#out);
    const stderr = Buffer.concat(this.#err);
    return {
      stdout,
      stderr,
      release() {
        outputLease.release();
      },
      receipt: {
        elapsedMs: performance.now() - started,
        stderrTail: stderr.subarray(-4096).toString("utf8"),
        argv: request,
        pid: owned.pid,
        exit: owned.exitCode,
        signal: owned.signalCode,
        stdoutBytes: this.#outCount,
        stderrBytes: this.#errCount,
        stdoutSha256: this.#outHash.digest("hex"),
        stderrSha256: this.#errHash.digest("hex"),
        passedFds: [...passedFds],
        waited: true,
        streamsClosed: true
      }
    };
  }
  release() {
    for (const lease of this.#leases) lease.release();
  }
};
export {
  BoundedCollector
};
