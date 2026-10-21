// packages/story-node/src/compiler/page-program.ts
var name = (value) => ({ kind: "name", name: value });
var literal = (value) => ({
  kind: "literal",
  value,
  quote: "single"
});
var member = (target, key, optional = false) => ({
  kind: "member",
  target,
  name: key,
  optional
});
var call = (target, ...args) => ({
  kind: "call",
  target,
  args
});
var binary = (left, operator, right) => ({ kind: "binary", left, operator, right });
var unary = (operator, value) => ({
  kind: "unary",
  operator,
  value
});
var paren = (value) => ({ kind: "paren", value });
var choose = (condition, yes, no) => ({
  kind: "conditional",
  condition,
  yes,
  no
});
var property = (key, value) => ({
  kind: "property",
  name: key,
  value
});
var object = (...fields) => ({
  kind: "object",
  fields
});
var c = name("c");
var el = name("el");
var error = name("e");
var present = paren(
  choose(
    binary(member(c, "present"), "===", literal(false)),
    unary("!", el),
    unary("!!", el)
  )
);
function assertion(key, observed) {
  return paren(
    binary(unary("!", paren(binary(literal(key), "in", c))), "||", observed)
  );
}
var ok = binary(
  binary(
    binary(
      present,
      "&&",
      assertion(
        "text",
        binary(member(el, "textContent", true), "===", member(c, "text"))
      )
    ),
    "&&",
    assertion(
      "value",
      binary(member(el, "value", true), "===", member(c, "value"))
    )
  ),
  "&&",
  assertion(
    "contains",
    call(
      member(member(el, "textContent", true), "includes", true),
      member(c, "contains")
    )
  )
);
var result = object(
  property("index", name("i")),
  { kind: "shorthand", name: "ok" },
  {
    kind: "spread",
    value: paren(
      choose(
        name("ok"),
        object(),
        object(property("error", literal("DOM assertion failed")))
      )
    )
  }
);
var failure = object(
  property("index", name("i")),
  property("ok", literal(false)),
  property(
    "error",
    call(
      member(
        call(name("String"), binary(member(error, "message"), "||", error)),
        "slice"
      ),
      literal(0),
      literal(240)
    )
  )
);
var observeProgram = {
  kind: "function",
  name: "observe",
  parameters: ["checks"],
  body: [
    {
      kind: "return",
      indent: "  ",
      newline: true,
      value: call(member(name("checks"), "map"), {
        kind: "arrow",
        parameters: ["c", "i"],
        body: [
          {
            kind: "try",
            indent: " ".repeat(4),
            error: "e",
            body: [
              {
                kind: "const",
                indent: " ".repeat(6),
                newline: true,
                name: "el",
                value: call(
                  member(name("document"), "querySelector"),
                  member(c, "selector")
                )
              },
              {
                kind: "const",
                indent: " ".repeat(6),
                newline: true,
                name: "ok",
                value: ok
              },
              {
                kind: "return",
                indent: " ".repeat(6),
                newline: true,
                value: result
              }
            ],
            recovery: [
              { kind: "return", indent: "", newline: false, value: failure }
            ]
          }
        ]
      })
    }
  ]
};
export {
  binary,
  call,
  choose,
  literal,
  member,
  name,
  object,
  observeProgram,
  paren,
  property,
  unary
};
