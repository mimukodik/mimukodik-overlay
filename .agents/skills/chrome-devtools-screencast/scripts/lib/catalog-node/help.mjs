// packages/catalog-node/src/help.ts
function catalogHelp(command) {
  const usage = {
    search: "[--query QUERY] [--source SOURCE] [--kind KIND] [--tag TAG] [--used USED] [--license-access LICENSE_ACCESS] [--compatibility COMPATIBILITY] [--limit LIMIT] [--role ROLE]",
    show: "id",
    sources: "",
    validate: "",
    refresh: "[--source SOURCE]",
    "check-usage": "[--root ROOT]",
    html: "--out OUT [--source SOURCE]",
    "import-translations": "--file FILE",
    "mark-used": "id --file FILE --function FUNCTION --relationship RELATIONSHIP --detail DETAIL [--root ROOT]"
  };
  return command !== void 0 && command !== "" && Object.hasOwn(usage, command) ? `usage: catalog.mjs ${command} [-h] ${usage[command] ?? ""}

options:
  -h, --help  show this help message and exit
` : "usage: catalog.mjs [-h] [--catalog CATALOG] {search,show,import-translations,mark-used,sources,validate,html,check-usage,refresh} ...\n\nMetadata-only animation catalog. Refresh reads metadata pinned to one Git commit; search is bounded and offline.\n\noptions:\n  -h, --help         show this help message and exit\n  --catalog CATALOG catalog snapshot path\n";
}
var ELEMENTS_USAGE = "usage: ui-elements.mjs [-h] [--input INPUT] [--out OUT] [--skill-root SKILL_ROOT] [--check]";
var ELEMENTS_HELP = ELEMENTS_USAGE + "\n\nGenerate the own-element Markdown inventory from JSON.\n\noptions:\n  -h, --help            show this help message and exit\n  --input INPUT         JSON inventory\n  --out OUT             Markdown output\n  --skill-root SKILL_ROOT\n  --check               compare exact bytes without writing\n";
var LINKS_HELP = "usage: catalog-links.mjs [-h] [--catalog CATALOG] [--source SOURCE] --out OUT [--apply] [--import-report IMPORT_REPORT]\n\nAudit every saved human visual target. Full evidence goes to --out; --apply saves validated revision-bound findings.\n\noptions:\n  -h, --help  show this help message and exit\n";
export {
  ELEMENTS_HELP,
  ELEMENTS_USAGE,
  LINKS_HELP,
  catalogHelp
};
