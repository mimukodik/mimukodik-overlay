// packages/story-node/src/compiler/syntax.ts
var id = (name) => ({ tag: "id", name });
var lit = (value, quote = "single") => ({ tag: "literal", value, quote });
var mem = (target, name) => ({
  tag: "member",
  target,
  name
});
var index = (target, index2) => ({
  tag: "index",
  target,
  index: index2
});
var invoke = (target, ...args) => ({ tag: "call", target, args });
var bin = (left, operator, right) => ({ tag: "binary", left, operator, right });
var group = (value) => ({
  tag: "paren",
  value
});
var awaitValue = (value, spaced = true) => ({
  tag: "unary",
  operator: "await",
  value,
  spaced
});
var expr = (value) => ({
  tag: "expression",
  value
});
var variable = (declaration, name, value) => ({ tag: "variable", declaration, name, value });
var block = (...statements) => ({
  tag: "block",
  statements
});
var returning = (value) => ({
  tag: "return",
  value
});
export {
  awaitValue,
  bin,
  block,
  expr,
  group,
  id,
  index,
  invoke,
  lit,
  mem,
  returning,
  variable
};
