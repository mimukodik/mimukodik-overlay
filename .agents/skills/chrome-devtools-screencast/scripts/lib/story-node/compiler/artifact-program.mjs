// packages/story-node/src/compiler/artifact-program.ts
import { hasText } from "../data.mjs";
import { id, lit, mem, invoke, bin, group, expr, returning } from "./syntax.mjs";
var field = (name, value) => value === void 0 ? { name } : { name, value };
var object = (...fields) => ({ tag: "object", fields });
var arrow = (parameter, body) => ({
  tag: "arrow",
  parameters: [parameter],
  body
});
var spaced = (s) => ({ ...s, indent: " " });
var not = (value) => ({
  tag: "unary",
  operator: "!",
  value
});
var every = (name, parameter) => invoke(mem(id(name), "every"), arrow(parameter, mem(id(parameter), "ok")));
var observed = (checks) => invoke(group({ tag: "observe" }), { tag: "json", value: checks });
var declaration = (name, value) => ({
  tag: "variable",
  declaration: "const",
  name,
  value,
  spaced: true
});
function outcomeProgram(checks) {
  return {
    tag: "arrow",
    parameters: [],
    spaced: true,
    body: [
      spaced(declaration("results", observed(checks))),
      spaced(
        returning(
          object(
            field("ok", every("results", "r")),
            field("status", lit("dom-checks-only")),
            field("results")
          )
        )
      )
    ]
  };
}
function keyProgram(check, index) {
  return [
    declaration("r", observed([check])),
    {
      tag: "if",
      spaced: true,
      condition: not(every("r", "x")),
      yes: {
        tag: "throw",
        value: {
          tag: "call",
          construct: true,
          target: id("Error"),
          args: [lit("key effect check failed at action " + String(index))]
        }
      }
    }
  ];
}
function preflightProgram(checks, origin, trusted) {
  const pendingEmpty = bin(id("pendingRaw"), "===", lit(null)), error = bin(mem(id("e"), "message"), "||", id("e"));
  const originCheck = hasText(origin) ? {
    tag: "binary",
    left: mem(id("location"), "origin"),
    operator: "===",
    right: { tag: "json", value: origin },
    spaced: true
  } : lit(true);
  const ok = bin(
    bin(
      bin(every("results", "r"), "&&", pendingEmpty),
      "&&",
      not(id("storageError"))
    ),
    "&&",
    id("originOk")
  );
  return {
    tag: "arrow",
    parameters: [],
    spaced: true,
    body: [
      spaced(declaration("results", observed(checks))),
      spaced({ tag: "declare", names: ["pendingRaw", "storageError"] }),
      spaced({
        tag: "try",
        error: "e",
        body: [
          spaced(
            expr({
              tag: "binary",
              operator: "=",
              left: id("pendingRaw"),
              right: invoke(
                mem(id("sessionStorage"), "getItem"),
                lit("__demoStory")
              ),
              spaced: true
            })
          )
        ],
        recovery: [
          spaced(
            expr(
              bin(
                id("storageError"),
                "=",
                invoke(
                  mem(invoke(id("String"), error), "slice"),
                  lit(0),
                  lit(240)
                )
              )
            )
          )
        ]
      }),
      spaced(declaration("originOk", originCheck)),
      spaced(
        returning(
          object(
            field("ok", ok),
            field("status", lit("dom-checks-only")),
            field("requiresTrustedPacket", lit(trusted)),
            field("pendingEmpty", pendingEmpty),
            field("originOk"),
            {
              spread: group({
                tag: "conditional",
                condition: id("storageError"),
                yes: object(field("storageError")),
                no: object()
              })
            },
            field("results")
          )
        )
      )
    ]
  };
}
function runProgram(steps, options, trusted) {
  if (trusted)
    return {
      tag: "arrow",
      async: true,
      parameters: [],
      spaced: true,
      body: [
        spaced({
          tag: "throw",
          value: {
            tag: "call",
            construct: true,
            target: id("Error"),
            args: [
              lit(
                "requires verified full trusted-event execution packet; generated run is blocked"
              )
            ]
          }
        })
      ]
    };
  return {
    tag: "arrow",
    async: true,
    parameters: [],
    spaced: true,
    body: {
      tag: "call",
      target: mem(mem(id("window"), "__demoStory"), "run"),
      args: [
        { tag: "json", value: steps },
        { tag: "json", value: options }
      ],
      spacedArgs: true
    }
  };
}
export {
  keyProgram,
  outcomeProgram,
  preflightProgram,
  runProgram
};
