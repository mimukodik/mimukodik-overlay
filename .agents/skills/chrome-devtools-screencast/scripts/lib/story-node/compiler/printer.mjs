// packages/story-node/src/compiler/printer.ts
function field(node) {
  if (node.kind === "shorthand") return node.name;
  return (node.kind === "spread" ? "..." : node.name + ":") + expression(node.value);
}
function expression(node) {
  switch (node.kind) {
    case "name":
      return node.name;
    case "literal":
      return typeof node.value === "string" && node.quote === "single" ? "'" + node.value.replaceAll("\\", "\\\\").replaceAll("'", String.raw`\'`) + "'" : JSON.stringify(node.value);
    case "member":
      return expression(node.target) + (node.optional ?? false ? "?." : ".") + node.name;
    case "call":
      return expression(node.target) + "(" + node.args.map(expression).join(",") + ")";
    case "binary":
      return expression(node.left) + (node.operator === "in" ? "in " : node.operator) + expression(node.right);
    case "unary":
      return node.operator + expression(node.value);
    case "conditional":
      return expression(node.condition) + "?" + expression(node.yes) + ":" + expression(node.no);
    case "paren":
      return "(" + expression(node.value) + ")";
    case "object":
      return "{" + node.fields.map(field).join(",") + "}";
    case "arrow":
      return "(" + node.parameters.join(",") + ")=>{\n" + node.body.map(statement).join("") + "  }";
  }
}
function statement(node) {
  if (node.kind === "try")
    return node.indent + "try{\n" + node.body.map(statement).join("") + node.indent + "}catch(" + node.error + "){" + node.recovery.map(statement).join("") + "}\n";
  return node.indent + (node.kind === "const" ? "const " + node.name + "=" : "return ") + expression(node.value) + ";" + (node.newline ? "\n" : "");
}
function print(program) {
  return "function " + program.name + "(" + program.parameters.join(",") + "){\n" + program.body.map(statement).join("") + "}";
}
export {
  expression,
  print
};
