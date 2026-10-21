// packages/catalog-node/src/elements/cli.ts
import { existsSync, readFileSync } from "node:fs";
import nodePath from "node:path";
import { argumentsFor, option } from "../arguments.mjs";
import { CatalogError, message } from "../errors.mjs";
import { readStrictJson, writeAtomic } from "../io.mjs";
import { jsonText } from "../json.mjs";
import { resolved } from "../usage.mjs";
import { validateElements } from "./schema.mjs";
import { renderElements } from "./markdown.mjs";
import { ELEMENTS_HELP, ELEMENTS_USAGE } from "../help.mjs";
function elementsMain(argv, scriptsRoot, stdout = (text) => process.stdout.write(text + "\n"), operations, stderr = (text) => process.stderr.write(text + "\n")) {
  if (argv.includes("--help") || argv.includes("-h")) {
    stdout(ELEMENTS_HELP);
    return 0;
  }
  let parsed;
  try {
    parsed = argumentsFor(argv, {
      strings: ["input", "out", "skill-root"],
      booleans: ["check"]
    });
    if (parsed.positionals.length !== 0)
      throw new CatalogError("unrecognized arguments");
  } catch (error) {
    stderr(ELEMENTS_USAGE + "\nui-elements.mjs: error: " + message(error));
    return 2;
  }
  try {
    const { values } = parsed;
    const skillRoot = resolved(
      option(values, "skill-root", nodePath.resolve(scriptsRoot, ".."))
    );
    const source = resolved(
      option(
        values,
        "input",
        nodePath.resolve(scriptsRoot, "../assets/ui-elements.json")
      )
    );
    const output = resolved(
      option(
        values,
        "out",
        nodePath.resolve(scriptsRoot, "../references/ui-elements.md")
      )
    );
    if (source === output)
      throw new CatalogError("input and output must be different files");
    const elements = validateElements(readStrictJson(source), skillRoot);
    const content = renderElements(elements, source, output, skillRoot);
    const changed = !existsSync(output) || !readFileSync(output).equals(Buffer.from(content, "utf8"));
    const check = values["check"] === true;
    if (!check && changed)
      writeAtomic(output, content, ".ui-elements-", 420, operations);
    const report = {
      ok: !check || !changed,
      command: check ? "check" : "generate",
      elements: elements.length,
      input: source,
      output,
      ...check ? { stale: changed } : { changed }
    };
    stdout(jsonText(report));
    return check && changed ? 1 : 0;
  } catch (error) {
    stdout(
      jsonText({
        ok: false,
        error: Array.from(message(error)).slice(0, 1e3).join("")
      })
    );
    return 2;
  }
}
export {
  elementsMain
};
