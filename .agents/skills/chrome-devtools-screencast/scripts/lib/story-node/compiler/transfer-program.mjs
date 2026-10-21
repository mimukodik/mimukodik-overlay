// packages/story-node/src/compiler/transfer-program.ts
import {
  id,
  lit,
  mem,
  index,
  invoke,
  bin,
  group,
  awaitValue,
  expr,
  variable,
  block,
  returning
} from "./syntax.mjs";
var quote = {
  tag: "arrow",
  parameters: ["s"],
  body: bin(
    bin(
      lit("'", "double"),
      "+",
      invoke(
        mem(invoke(id("String"), id("s")), "replace"),
        { tag: "regex", pattern: "'", flags: "g" },
        lit(String.raw`'\''`, "double")
      )
    ),
    "+",
    lit("'", "double")
  )
};
var c = id("c");
var i = id("i");
var arr = id("arr");
var alphabet = id("alphabet");
var n = id("n");
var shift = (bits) => group(bin(c, ">>", lit(bits)));
var mask = (value) => group(bin(value, "&", lit(63)));
var continuation = (value) => bin(lit(128), "|", value);
var push = (...values) => expr(invoke(mem(arr, "push"), ...values));
var byteConditions = {
  tag: "if",
  condition: bin(c, "<", lit(128)),
  yes: push(c),
  no: {
    tag: "if",
    condition: bin(c, "<", lit(2048)),
    yes: push(bin(lit(192), "|", shift(6)), continuation(mask(c))),
    no: {
      tag: "if",
      condition: bin(c, "<", lit(65536)),
      yes: push(
        bin(lit(224), "|", shift(12)),
        continuation(mask(shift(6))),
        continuation(mask(c))
      ),
      no: push(
        bin(lit(240), "|", shift(18)),
        continuation(mask(shift(12))),
        continuation(mask(shift(6))),
        continuation(mask(c))
      )
    }
  }
};
var at = (offset) => index(arr, offset === 0 ? i : bin(i, "+", lit(offset)));
var b64at = (value) => index(alphabet, value);
var masked = (bits) => bin(group(bin(n, ">>>", lit(bits))), "&", lit(63));
var tail = (offset, value) => group({
  tag: "conditional",
  condition: bin(bin(i, "+", lit(offset)), "<", mem(arr, "length")),
  yes: b64at(value),
  no: lit("=")
});
var packed = bin(
  bin(
    group(bin(at(0), "<<", lit(16))),
    "|",
    group(bin(group(bin(at(1), "||", lit(0))), "<<", lit(8)))
  ),
  "|",
  group(bin(at(2), "||", lit(0)))
);
var append = bin(
  id("out"),
  "+=",
  bin(
    bin(
      bin(b64at(bin(n, ">>>", lit(18))), "+", b64at(masked(12))),
      "+",
      tail(1, masked(6))
    ),
    "+",
    tail(2, bin(n, "&", lit(63)))
  )
);
var base64 = {
  tag: "arrow",
  parameters: ["s"],
  body: [
    variable("const", "arr", { tag: "array", values: [] }),
    {
      tag: "forOf",
      name: "ch",
      iterable: id("s"),
      body: block(
        variable("let", "c", invoke(mem(id("ch"), "codePointAt"), lit(0))),
        byteConditions
      )
    },
    variable(
      "const",
      "alphabet",
      lit("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")
    ),
    variable("let", "out", lit("")),
    {
      tag: "for",
      init: variable("let", "i", lit(0)),
      condition: bin(i, "<", mem(arr, "length")),
      increment: bin(i, "+=", lit(3)),
      body: block(variable("const", "n", packed), expr(append))
    },
    returning(id("out"))
  ]
};
var shell = {
  tag: "arrow",
  async: true,
  parameters: ["cmd"],
  body: [
    variable(
      "const",
      "r",
      awaitValue(
        invoke(mem(id("tools"), "exec_command"), {
          tag: "object",
          fields: [
            { name: "cmd" },
            { name: "max_output_tokens", value: lit(1e5) }
          ]
        })
      )
    ),
    {
      tag: "if",
      condition: bin(mem(id("r"), "exit_code"), "!==", lit(0)),
      yes: {
        tag: "throw",
        value: {
          tag: "call",
          construct: true,
          target: id("Error"),
          args: [
            bin(
              lit("used-story shell adapter failed: "),
              "+",
              invoke(
                mem(invoke(id("String"), mem(id("r"), "output")), "slice"),
                lit(0),
                lit(1e3)
              )
            )
          ]
        }
      }
    },
    returning(invoke(mem(id("JSON"), "parse"), mem(id("r"), "output")))
  ]
};
var q = (name) => invoke(id("quote"), id(name));
var add = (...values) => {
  const first = values.shift();
  if (first === void 0) throw new Error("empty expression");
  return values.reduce((a, b) => bin(a, "+", b), first);
};
var statement = (s) => ({
  ...s,
  indent: " ",
  newline: true
});
var transferProgram = {
  kind: "syntax-function",
  async: true,
  name: "transferUsedResult",
  parameters: [
    { name: "tools" },
    { name: "callId" },
    { name: "snapshot" },
    {
      name: "scriptPath",
      value: invoke(
        mem(id("path"), "join"),
        id("HERE"),
        lit("story-build.mjs")
      )
    }
  ],
  body: [
    statement(variable("const", "quote", quote)),
    statement(variable("const", "base64", base64)),
    statement(variable("const", "shell", shell)),
    statement(
      variable("const", "prefix", bin(lit("node "), "+", q("scriptPath")))
    ),
    statement(
      variable(
        "const",
        "c",
        awaitValue(
          invoke(
            id("shell"),
            add(
              id("prefix"),
              lit(" call --snapshot "),
              q("snapshot"),
              lit(" --call "),
              q("callId")
            )
          )
        )
      )
    ),
    statement({
      tag: "if",
      condition: bin(
        {
          tag: "unary",
          operator: "typeof",
          value: index(id("tools"), mem(id("c"), "tool"))
        },
        "!==",
        lit("function")
      ),
      yes: {
        tag: "throw",
        value: {
          tag: "call",
          construct: true,
          target: id("Error"),
          args: [
            bin(lit("prepared tool unavailable: "), "+", mem(id("c"), "tool"))
          ]
        }
      }
    }),
    statement(
      variable(
        "const",
        "actual",
        awaitValue(
          invoke(
            index(id("tools"), mem(id("c"), "tool")),
            mem(id("c"), "args")
          )
        )
      )
    ),
    statement(
      returning(
        invoke(
          id("shell"),
          add(
            lit("printf '%s' ", "double"),
            invoke(
              id("quote"),
              invoke(
                id("base64"),
                invoke(mem(id("JSON"), "stringify"), id("actual"))
              )
            ),
            lit(" | "),
            id("prefix"),
            lit(" ingest --base64 --snapshot "),
            q("snapshot"),
            lit(" --call "),
            q("callId")
          )
        )
      )
    )
  ]
};
export {
  transferProgram
};
