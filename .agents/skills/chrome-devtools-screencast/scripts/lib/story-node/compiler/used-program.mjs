// packages/story-node/src/compiler/used-program.ts
import { hasText } from "../data.mjs";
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
  returning
} from "./syntax.mjs";
var json = (value, canonical = true) => ({
  tag: "json",
  value,
  canonical
});
var object = (...fields) => ({
  tag: "object",
  fields
});
var property = (name, value) => value === void 0 ? { name } : { name, value };
var arrow = (parameters, body, async = false, spaced2 = false) => ({ tag: "arrow", parameters, body, async, spaced: spaced2 });
var spaced = (s) => ({ ...s, indent: " " });
var assign = (target, value) => expr(bin(target, "=", value));
var not = (value) => ({
  tag: "unary",
  operator: "!",
  value
});
var conditional = (condition, yes, no) => ({ tag: "conditional", condition, yes, no });
var v = id("v");
var error = bin(mem(id("e"), "message"), "||", id("e"));
var mapped = invoke(
  mem(invoke(mem(invoke(mem(id("Object"), "keys"), v), "sort")), "map"),
  arrow(["k"], {
    tag: "array",
    values: [id("k"), invoke(id("c"), index(v, id("k")))]
  })
);
var canonicalValue = conditional(
  invoke(mem(id("Array"), "isArray"), v),
  invoke(mem(v, "map"), id("c")),
  conditional(
    bin(
      v,
      "&&",
      bin({ tag: "unary", operator: "typeof", value: v }, "===", lit("object"))
    ),
    invoke(mem(id("Object"), "fromEntries"), mapped),
    v
  )
);
var left = invoke(mem(id("JSON"), "stringify"), invoke(id("c"), id("a")));
var right = invoke(mem(id("JSON"), "stringify"), invoke(id("c"), id("b")));
var equivalent = arrow(
  ["a", "b"],
  [
    variable("const", "c", arrow(["v"], canonicalValue)),
    returning(bin(left, "===", right))
  ]
);
function pageProgram(b) {
  const pendingRaw = id("pendingRaw"), ok = bin(
    bin(
      bin(
        bin(
          bin(mem(id("location"), "origin"), "===", json(b.origin)),
          "&&",
          Boolean(b.destination) ? bin(mem(id("location"), "href"), "===", json(b.destination)) : lit(true)
        ),
        "&&",
        not(id("error"))
      ),
      "&&",
      Boolean(b.segmentStart) ? lit(true) : bin(pendingRaw, "===", lit(null))
    ),
    "&&",
    invoke(id("eq"), id("pending"), json(b.pending))
  );
  return arrow(
    [],
    [
      spaced(
        variable(
          "const",
          "pendingRaw",
          invoke(mem(id("sessionStorage"), "getItem"), lit("__demoStory"))
        )
      ),
      spaced({ tag: "declare", names: ["pending", "error"] }),
      spaced({
        tag: "try",
        error: "e",
        body: [
          spaced(
            assign(
              id("pending"),
              invoke(
                mem(id("JSON"), "parse"),
                bin(pendingRaw, "||", lit("null"))
              )
            )
          )
        ],
        recovery: [spaced(assign(id("error"), invoke(id("String"), error)))]
      }),
      spaced(variable("const", "eq", equivalent)),
      spaced(
        returning(
          object(
            property("schema_version", lit(1)),
            property("takeId", json(b.takeId)),
            property("contentId", json(b.contentId)),
            property("pageId", lit(b.pageId)),
            property("rawPath", json(b.rawPath)),
            property("segmentStart", lit(b.segmentStart)),
            property("origin", mem(id("location"), "origin")),
            property("url", mem(id("location"), "href")),
            property("pendingRaw"),
            property("pending"),
            property("ok", ok),
            {
              spread: group(
                conditional(id("error"), object(property("error")), object())
              )
            }
          )
        )
      )
    ],
    false,
    true
  );
}
var load = (file) => awaitValue(invoke(id("load"), lit(file)));
function installation(base) {
  const fetched = group(
    awaitValue(
      invoke(
        id("fetch"),
        bin(id("base"), "+", id("f")),
        object(property("cache", lit("no-store")))
      )
    )
  );
  const source = bin(
    bin(lit("("), "+", awaitValue(invoke(mem(fetched, "text")), false)),
    "+",
    lit(")")
  );
  const call = invoke(
    invoke(group(bin(lit(0), ",", id("eval"))), source),
    object(property("base"))
  );
  return [
    variable("const", "base", json(base)),
    variable("const", "load", arrow(["f"], call, true)),
    variable(
      "const",
      "installed",
      object(
        property("overlay", load("overlay.js")),
        property("intro", load("intro.js")),
        property("story", load("storyboard.js")),
        property("panels", load("panels.js"))
      )
    )
  ];
}
function envelopeProgram(b) {
  const story = mem(id("window"), "__demoStory"), envelope = id("envelope");
  const run = Boolean(b.start) ? conditional(
    invoke(mem(story, "pending")),
    awaitValue(invoke(mem(story, "resume"))),
    object(
      property("done", lit(true)),
      property("steps", lit(0)),
      property("ms", lit(0)),
      property("clicks", lit(0)),
      property("keys", lit(0))
    )
  ) : awaitValue(
    invoke(
      mem(story, "run"),
      json(b.steps, false),
      json(b.originalOptions, false)
    )
  );
  const operation = b.trusted ? {
    tag: "throw",
    value: {
      tag: "call",
      construct: true,
      target: id("Error"),
      args: [
        lit(
          "requires verified trusted-event packet; generated run is blocked"
        )
      ]
    }
  } : assign(mem(envelope, "result"), run);
  const installs = hasText(b.scriptBase) ? installation(b.scriptBase) : [];
  const body = installs.length > 0 ? [...installs.map(spaced), spaced(operation)] : [{ ...operation, indent: "  " }];
  const failure = assign(
    mem(envelope, "error"),
    object(
      property(
        "name",
        invoke(id("String"), bin(mem(id("e"), "name"), "||", lit("Error")))
      ),
      property("message", invoke(id("String"), error))
    )
  );
  return arrow(
    [],
    [
      spaced(variable("const", "envelope", json(b.context))),
      spaced(assign(mem(envelope, "origin"), mem(id("location"), "origin"))),
      spaced(assign(mem(envelope, "url"), mem(id("location"), "href"))),
      spaced({ tag: "try", body, error: "e", recovery: [spaced(failure)] }),
      spaced(returning(envelope))
    ],
    true,
    true
  );
}
function trustedCheckProgram(takeId, contentId, index2, supplied) {
  const result = awaitValue(
    invoke(group({ tag: "supplied", source: supplied }))
  );
  const value = object(
    property("takeId", json(takeId)),
    property("contentId", json(contentId)),
    property("operationIndex", lit(index2)),
    property("result", result)
  );
  return arrow([], group(value), true, true);
}
export {
  envelopeProgram,
  pageProgram,
  trustedCheckProgram
};
