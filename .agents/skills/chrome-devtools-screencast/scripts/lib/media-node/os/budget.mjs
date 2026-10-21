// packages/media-node/src/os/budget.ts
var Budget = class {
  #used = 0n;
  #peak = 0n;
  #closed = false;
  #maximum;
  get maximum() {
    return this.#maximum;
  }
  constructor(maximum) {
    if (maximum <= 0n) throw new RangeError("budget must be positive");
    this.#maximum = maximum;
    Object.freeze(this);
  }
  get used() {
    return this.#used;
  }
  get peak() {
    return this.#peak;
  }
  reserve(bytes) {
    if (this.#closed || bytes < 0n || this.#used + bytes > this.#maximum)
      throw new RangeError("allocation budget exceeded or closed");
    this.#used += bytes;
    if (this.#used > this.#peak) this.#peak = this.#used;
    return new Lease(bytes, () => {
      this.#used -= bytes;
    });
  }
  close() {
    this.#closed = true;
  }
};
var Lease = class {
  constructor(bytes, release) {
    this.bytes = bytes;
    this.#release = release;
  }
  bytes;
  #release;
  release() {
    const release = this.#release;
    this.#release = void 0;
    release?.();
  }
};
export {
  Budget,
  Lease
};
