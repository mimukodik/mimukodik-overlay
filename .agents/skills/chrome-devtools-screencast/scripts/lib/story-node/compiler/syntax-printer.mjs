// packages/story-node/src/compiler/syntax-printer.ts
import { encoded } from "../data.mjs";
import { observeProgram } from "./page-program.mjs";
import { print } from "./printer.mjs";
function syntaxExpression(e) {
  switch (e.tag) {
    case "id":
      return e.name;
    case "json":
      return e.canonical === false ? JSON.stringify(e.value) : encoded(e.value);
    case "supplied":
      return e.source;
    case "observe":
      return print(observeProgram);
    case "function":
      return printSyntax(e.program);
    case "literal": {
      if (typeof e.value !== "string") return String(e.value);
      const q = e.quote === "double" ? '"' : "'";
      return q + e.value.replaceAll("\\", "\\\\").replaceAll(q, "\\" + q) + q;
    }
    case "regex":
      return "/" + e.pattern + "/" + e.flags;
    case "array":
      return "[" + e.values.map(syntaxExpression).join(",") + "]";
    case "object":
      return "{" + e.fields.map(
        (f) => "spread" in f ? "..." + syntaxExpression(f.spread) : f.name + (f.value === void 0 ? "" : ":" + syntaxExpression(f.value))
      ).join(",") + "}";
    case "member":
      return syntaxExpression(e.target) + "." + e.name;
    case "index":
      return syntaxExpression(e.target) + "[" + syntaxExpression(e.index) + "]";
    case "call":
      return (e.construct ?? false ? "new " : "") + syntaxExpression(e.target) + "(" + e.args.map(syntaxExpression).join(e.spacedArgs ?? false ? ", " : ",") + ")";
    case "binary":
      return syntaxExpression(e.left) + (e.spaced ?? false ? " " + e.operator + " " : e.operator) + syntaxExpression(e.right);
    case "unary":
      return e.operator + (e.operator === "!" || e.spaced === false ? "" : " ") + syntaxExpression(e.value);
    case "paren":
      return "(" + syntaxExpression(e.value) + ")";
    case "conditional":
      return syntaxExpression(e.condition) + "?" + syntaxExpression(e.yes) + ":" + syntaxExpression(e.no);
    case "arrow":
      return (e.async ?? false ? "async " : "") + (e.parameters.length === 1 ? e.parameters[0] ?? "" : "(" + e.parameters.join(",") + ")") + (e.spaced ?? false ? " => " : "=>") + (Array.isArray(e.body) ? "{" + e.body.map(syntaxStatement).join("") + (e.spaced ?? false ? " }" : "}") : syntaxExpression(e.body));
  }
}
function syntaxStatement(s) {
  let value;
  switch (s.tag) {
    case "variable":
      value = s.declaration + " " + s.name + (s.spaced ?? false ? " = " : "=") + syntaxExpression(s.value) + ";";
      break;
    case "declare":
      value = "let " + s.names.join(",") + ";";
      break;
    case "try":
      value = "try {" + s.body.map(syntaxStatement).join("") + " } catch(" + s.error + ") {" + s.recovery.map(syntaxStatement).join("") + " }";
      break;
    case "expression":
      value = syntaxExpression(s.value) + ";";
      break;
    case "return":
    case "throw":
      value = s.tag + " " + syntaxExpression(s.value) + ";";
      break;
    case "if":
      value = (s.spaced ?? false ? "if (" : "if(") + syntaxExpression(s.condition) + ")" + (s.spaced ?? false ? " " : "") + syntaxStatement(s.yes) + (s.no === void 0 ? "" : "else " + syntaxStatement(s.no));
      break;
    case "block":
      value = "{" + s.statements.map(syntaxStatement).join("") + "}";
      break;
    case "forOf":
      value = "for(const " + s.name + " of " + syntaxExpression(s.iterable) + ")" + syntaxStatement(s.body);
      break;
    case "for":
      value = "for(" + syntaxStatement(s.init) + syntaxExpression(s.condition) + ";" + syntaxExpression(s.increment) + ")" + syntaxStatement(s.body);
      break;
  }
  return (s.indent ?? "") + value + (s.newline ?? false ? "\n" : "");
}
function printSyntax(f) {
  return (f.async ? "async " : "") + "function " + f.name + "(" + f.parameters.map(
    (p) => p.name + (p.value === void 0 ? "" : "=" + syntaxExpression(p.value))
  ).join(",") + "){\n" + f.body.map(syntaxStatement).join("") + "}";
}
export {
  printSyntax,
  syntaxExpression,
  syntaxStatement
};
