// packages/story-node/test/fixtures/runtime-proof.ts
var receipt = {
  node: process.versions.node,
  bun: process.versions["bun"] ?? null,
  argv0: process.argv0,
  execPath: process.execPath
};
process.stdout.write(JSON.stringify(receipt) + "\n");
if (receipt.node !== "26.10.0" || receipt.bun !== null) process.exitCode = 2;
