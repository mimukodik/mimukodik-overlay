/** Usage: node tooling/changelog-guard.mjs <git-range> <release-please-install-dir>. */

// packages/repository-tooling/src/changelog/cli.ts
import { loadParser } from "../lib/repository-tooling/changelog/parser.mjs";
import { guard } from "../lib/repository-tooling/changelog/runtime.mjs";
async function main(argv, cwd, output, errorOutput) {
  const range = argv[0], directory = argv[1];
  if (range === void 0 || range === "" || directory === void 0 || directory === "") {
    output(
      `::error title=changelog-guard setup failed::argument check: missing ${range === void 0 || range === "" ? "<git-range>" : "<release-please-install-dir>"} argument`
    );
    return 1;
  }
  try {
    let parser;
    try {
      parser = loadParser(directory);
    } catch (error) {
      output(
        `::error title=changelog-guard setup failed::loading release-please: ${error instanceof Error ? error.message : String(error)}`
      );
      return 1;
    }
    return await guard(range, parser, cwd, output);
  } catch (error) {
    errorOutput(
      error instanceof Error ? error.stack ?? error.message : String(error)
    );
    return 1;
  }
}
process.exitCode = await main(
  process.argv.slice(2),
  process.cwd(),
  console.log,
  console.error
);
export {
  main
};
