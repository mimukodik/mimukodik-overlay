// packages/media-node/src/random.ts
var PythonRandom = class {
  #state = new Uint32Array(624);
  #index = 624;
  #get(i) {
    const x = this.#state[i];
    if (x === void 0) throw new RangeError("MT state index");
    return x;
  }
  constructor(seed) {
    const key = [];
    let n = seed < 0n ? -seed : seed;
    do {
      key.push(Number(n & 0xffffffffn));
      n >>= 32n;
    } while (n !== 0n);
    this.#state[0] = 19650218;
    for (let i2 = 1; i2 < 624; i2++) {
      const previous = this.#get(i2 - 1);
      this.#state[i2] = Math.imul(1812433253, previous ^ previous >>> 30) + i2 >>> 0;
    }
    let i = 1, j = 0;
    for (let k = Math.max(624, key.length); k > 0; k--) {
      const prev = this.#get(i - 1);
      const item = key[j];
      if (item === void 0) throw new RangeError("MT seed index");
      this.#state[i] = (this.#get(i) ^ Math.imul(prev ^ prev >>> 30, 1664525)) + item + j >>> 0;
      i++;
      j++;
      if (i >= 624) {
        this.#state[0] = this.#get(623);
        i = 1;
      }
      if (j >= key.length) j = 0;
    }
    for (let k = 623; k > 0; k--) {
      const prev = this.#get(i - 1);
      this.#state[i] = (this.#get(i) ^ Math.imul(prev ^ prev >>> 30, 1566083941)) - i >>> 0;
      i++;
      if (i >= 624) {
        this.#state[0] = this.#get(623);
        i = 1;
      }
    }
    this.#state[0] = 2147483648;
  }
  uint32() {
    if (this.#index >= 624) {
      for (let i = 0; i < 624; i++) {
        const y2 = this.#get(i) & 2147483648 | this.#get((i + 1) % 624) & 2147483647;
        this.#state[i] = (this.#get((i + 397) % 624) ^ y2 >>> 1 ^ ((y2 & 1) === 0 ? 0 : 2567483615)) >>> 0;
      }
      this.#index = 0;
    }
    let y = this.#get(this.#index++);
    y ^= y >>> 11;
    y ^= y << 7 & 2636928640;
    y ^= y << 15 & 4022730752;
    y ^= y >>> 18;
    return y >>> 0;
  }
  random() {
    const a = this.uint32() >>> 5;
    const b = this.uint32() >>> 6;
    return (a * 67108864 + b) * (1 / 9007199254740992);
  }
  uniform(a, b) {
    return a + (b - a) * this.random();
  }
};
export {
  PythonRandom
};
