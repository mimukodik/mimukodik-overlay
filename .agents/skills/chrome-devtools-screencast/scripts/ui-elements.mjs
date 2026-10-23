/** Generate own-element Markdown from JSON: [--input PATH] [--out PATH] [--skill-root PATH] [--check].
 * Defaults travel with this script: assets/ui-elements.json -> references/ui-elements.md.
 * Validate exact schema1 fields, distinct IDs/parameters/references and available/planned calls before atomic replacement.
 * --check compares exact UTF-8 bytes without writing. JSON stdout; exit0generated/current,1stale/missing,2invalid/IO.
 * --help and argument syntax errors use human output. Element IDs never contain recording-time text values.
 */
import {
  CatalogError,
  ELEMENTS_HELP,
  ELEMENTS_USAGE,
  argumentsFor,
  integer,
  jsonText,
  message,
  option,
  readStrictJson,
  text,
  writeAtomic
} from "./lib/chunks/chunk-KJLOEYC2.mjs";
import "./lib/chunks/chunk-4QLN7LVI.mjs";
import {
  isRecord
} from "./lib/chunks/chunk-VLJG4HCQ.mjs";

// skill/catalog-node/src/entries/elements.ts
import { fileURLToPath } from "node:url";

// skill/catalog-node/src/elements/cli.ts
import { existsSync as existsSync2, readFileSync } from "node:fs";
import nodePath4 from "node:path";

// skill/catalog-node/src/path-safety.ts
import { existsSync, realpathSync } from "node:fs";
import nodePath from "node:path";
function resolved(path) {
  const absolute = nodePath.resolve(path);
  if (existsSync(absolute)) return realpathSync(absolute);
  const parent = nodePath.dirname(absolute);
  return parent === absolute ? absolute : nodePath.resolve(resolved(parent), nodePath.relative(parent, absolute));
}
function inside(root, path) {
  const suffix = nodePath.relative(root, path);
  return suffix !== "" && !suffix.startsWith("../") && suffix !== ".." && !nodePath.isAbsolute(suffix);
}

// skill/catalog-node/src/elements/schema.ts
import { statSync } from "node:fs";
import nodePath2 from "node:path";
var FIELDS = [
  "id",
  "name",
  "category",
  "variant",
  "status",
  "description",
  "content_fields",
  "call",
  "sources"
];
function exactFields(value, fields) {
  return isRecord(value) && Object.keys(value).length === fields.length && fields.every((key) => Object.hasOwn(value, key));
}
function stringList(value, context) {
  if (!Array.isArray(value))
    throw new CatalogError(context + " must be a list");
  const result = value.map((item) => text(item, context + " item"));
  if (result.length !== new Set(result).size)
    throw new CatalogError(context + " must contain unique values");
  return result;
}
function isElement(value, index, root) {
  const context = "element " + String(index);
  if (!exactFields(value, FIELDS))
    throw new CatalogError(context + " has missing or unknown fields");
  for (const key of ["id", "name", "category", "variant", "description"])
    text(value[key], `${context}.${key}`);
  if (typeof value["id"] !== "string" || !/^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+$/.test(value["id"]))
    throw new CatalogError(
      context + ".id must be a lowercase dotted identifier"
    );
  if (!["available", "planned"].includes(
    typeof value["status"] === "string" ? value["status"] : ""
  ))
    throw new CatalogError(context + ".status must be available or planned");
  const fields = stringList(
    value["content_fields"],
    context + ".content_fields"
  );
  if (fields.some((field) => !/^[A-Za-z_][A-Za-z0-9_]*$/.test(field)))
    throw new CatalogError(
      context + ".content_fields must contain parameter names"
    );
  const sources = stringList(value["sources"], context + ".sources");
  for (const source of sources) {
    if (nodePath2.posix.isAbsolute(source) || source.split("/").includes("..") || source.includes("\\"))
      throw new CatalogError(context + ".sources must stay within the skill");
    const path = resolved(nodePath2.resolve(root, source));
    let file = false;
    try {
      file = statSync(path).isFile();
    } catch {
    }
    if (!inside(root, path) || !file)
      throw new CatalogError(
        context + ".sources file is missing or outside the skill: " + source
      );
  }
  if (value["status"] === "available") {
    text(value["call"], context + ".call");
    if (sources.length === 0)
      throw new CatalogError(context + ": available elements need a source");
  } else if (value["call"] !== null)
    throw new CatalogError(
      context + ": planned elements cannot claim a current call"
    );
  return true;
}
function validateElements(data, skillRoot) {
  if (!exactFields(data, ["schema_version", "elements"]))
    throw new CatalogError("root fields must be schema_version and elements");
  if (integer(data["schema_version"]) !== 1n)
    throw new CatalogError("schema_version must be integer 1");
  const values = data["elements"];
  if (!Array.isArray(values) || values.length === 0)
    throw new CatalogError("elements must be a nonempty list");
  const elements = [];
  const seen = /* @__PURE__ */ new Set();
  const root = resolved(skillRoot);
  for (const [index, item] of values.entries()) {
    if (!isElement(item, index, root))
      throw new CatalogError("invalid element");
    if (seen.has(item.id))
      throw new CatalogError("duplicate element id: " + item.id);
    seen.add(item.id);
    elements.push(item);
  }
  return elements;
}

// skill/catalog-node/src/elements/markdown.ts
import nodePath3 from "node:path";
function cell(value) {
  const lines = value.split(
    /\r\n|[\n\r\v\f\u{1C}-\u{1E}\u{85}\u{2028}\u{2029}]/u
  );
  if (lines.at(-1) === "") lines.pop();
  return lines.join(" ").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll("\\", "\\\\").replaceAll("|", "&#124;").replaceAll(/([`*_~[\]])/g, String.raw`\$1`);
}
function relativeLink(path, output) {
  return encodeURIComponent(
    nodePath3.relative(nodePath3.dirname(output), path).replaceAll("\\", "/")
  ).replaceAll("%2F", "/").replaceAll(
    /[!'()*]/g,
    (ch) => `%${(ch.codePointAt(0) ?? 0).toString(16).toUpperCase()}`
  );
}
function renderElements(elements, source, output, skillRoot) {
  const rows = [
    "# Saj\xE1t elemjegyz\xE9k",
    "",
    "<!-- Generated by scripts/ui-elements.mjs. Edit the JSON source and regenerate. -->",
    "",
    "- [Haszn\xE1lat](#haszn\xE1lat)",
    "- [Elemek](#elemek)",
    "- [Friss\xEDt\xE9s](#friss\xEDt\xE9s)",
    "",
    "## Haszn\xE1lat",
    "",
    "Az elem-ID a t\xEDpus vagy v\xE1ltozat neve. A c\xEDm \xE9s a konkr\xE9t sz\xF6veg felv\xE9telenk\xE9nt",
    "k\xFCl\xF6n ker\xFCl a storyboardba; a sz\xF6vegmez\u0151k oszlopa a param\xE9terneveket sorolja fel.",
    "P\xE9ld\xE1ul `opening.problem` a piros probl\xE9ma-nyit\xF3k\xE1rtya: `title` a fejl\xE9c c\xEDme,",
    "`problem` a g\xE9pelt probl\xE9masz\xF6veg. Az `issue` kulcs is sz\xFCks\xE9ges az introhoz.",
    "Az ID nem \xFAj fut\xE1sidej\u0171 API; a h\xEDv\xE1s oszlop a mai storyboard-/oldal-API-t vagy",
    "befejez\u0151 parancsot mutatja. A tervezett elemekhez m\xE9g nincs haszn\xE1lhat\xF3 h\xEDv\xE1s.",
    "",
    "Minden vizu\xE1lis elem \xE9l\u0151ben, az oldalon k\xE9sz\xFCl. A hangot az esem\xE9nynapl\xF3b\xF3l",
    "keveri hozz\xE1 a befejez\u0151 script. A scriptfejl\xE9cek dokument\xE1lj\xE1k a teljes API-t.",
    "Az upstream anim\xE1ci\xF3katal\xF3gus k\xFCl\xF6n jegyz\xE9k; egy referencia nem jelent k\xE9sz",
    "helyi k\xE9pess\xE9get. Az el\xE9rhet\u0151s\xE9g nem helyettes\xEDti egy fejleszt\xE9s j\xF3v\xE1hagy\xE1s\xE1t.",
    "",
    "## Elemek",
    "",
    "| ID | Elem | Kateg\xF3ria | V\xE1ltozat | \xC1llapot | Le\xEDr\xE1s | Sz\xF6vegmez\u0151k | Jelenlegi h\xEDv\xE1s | Forr\xE1s |",
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"
  ];
  for (const item of elements) {
    const sources = item.sources.map(
      (path) => `[${cell(nodePath3.basename(path))}](${relativeLink(nodePath3.resolve(skillRoot, path), output)})`
    ).join(", ");
    const status = item.status === "available" ? "El\xE9rhet\u0151" : "Tervezett";
    const values = [
      cell(item.id),
      cell(item.name),
      cell(item.category),
      cell(item.variant),
      status,
      cell(item.description),
      placeholder(
        item.content_fields.map((name) => "`" + name + "`").join(", ")
      ),
      item.call === null ? "M\xE9g nincs" : cell(item.call),
      placeholder(sources)
    ];
    rows.push("| " + values.join(" | ") + " |");
  }
  rows.push(
    "",
    "## Friss\xEDt\xE9s",
    "",
    "Az elemadatok egyetlen szerkesztend\u0151 forr\xE1sa a [JSON](" + relativeLink(source, output) + "). A Markdown-t ne szerkeszd k\xE9zzel.",
    "",
    "A skill mapp\xE1j\xE1b\xF3l:",
    "",
    "```sh",
    "node scripts/ui-elements.mjs",
    "node scripts/ui-elements.mjs --check",
    "```",
    "",
    "A norm\xE1l fut\xE1s valid\xE1l, majd gener\xE1l; `--check` csak ellen\u0151riz, \xE9s elt\xE9r\xE9sn\xE9l",
    "1-es k\xF3ddal kil\xE9p. A CI a gener\xE1lt Markdown \xE9s a JSON egyez\xE9s\xE9t is ellen\u0151rzi.",
    "Hib\xE1s adat nem \xEDrja fel\xFCl a megl\xE9v\u0151 Markdown-t.",
    "",
    "JSON-mez\u0151k: `schema_version: 1`, `elements` t\xF6mb; minden elemhez `id`, `name`,",
    "`category`, `variant`, `status`, `description`, `content_fields`, `call`, `sources`.",
    "`status`: `available` vagy `planned`; tervezettn\xE9l `call: null`.",
    "`sources`: a skillhez k\xE9pest relat\xEDv, l\xE9tez\u0151 f\xE1jlok. A script modulfejl\xE9ce",
    "tartalmazza a teljes adat- \xE9s parancsszerz\u0151d\xE9st.",
    ""
  );
  return rows.join("\n");
}
function placeholder(value) {
  return value === "" ? "-" : value;
}

// skill/catalog-node/src/elements/cli.ts
function elementsMain(argv, scriptsRoot, stdout = (text2) => process.stdout.write(text2 + "\n"), operations, stderr = (text2) => process.stderr.write(text2 + "\n")) {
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
      option(values, "skill-root", nodePath4.resolve(scriptsRoot, ".."))
    );
    const source = resolved(
      option(
        values,
        "input",
        nodePath4.resolve(scriptsRoot, "../assets/ui-elements.json")
      )
    );
    const output = resolved(
      option(
        values,
        "out",
        nodePath4.resolve(scriptsRoot, "../references/ui-elements.md")
      )
    );
    if (source === output)
      throw new CatalogError("input and output must be different files");
    const elements = validateElements(readStrictJson(source), skillRoot);
    const content = renderElements(elements, source, output, skillRoot);
    const changed = !existsSync2(output) || !readFileSync(output).equals(Buffer.from(content, "utf8"));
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

// skill/catalog-node/src/entries/elements.ts
process.exitCode = elementsMain(
  process.argv.slice(2),
  fileURLToPath(new URL(".", import.meta.url))
);
