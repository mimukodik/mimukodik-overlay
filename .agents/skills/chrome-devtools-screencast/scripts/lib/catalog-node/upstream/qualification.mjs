// packages/catalog-node/src/upstream/qualification.ts
var MOTION_VIDEO = /* @__PURE__ */ new Map([
  [
    "animated-background",
    [
      "highlight",
      "A sliding background marks the active owned card or label during a video demonstration."
    ]
  ],
  [
    "animated-group",
    ["opening", "Coordinated entrance for title/card elements."]
  ],
  ["animated-number", ["data", "Animated statistic in a proof card."]],
  ["border-trail", ["highlight", "Moving border emphasizes an owned card."]],
  ["cursor", ["cursor", "Visible animated pointer during a demonstration."]],
  ["infinite-slider", ["background", "Looping visual strip behind a scene."]],
  ["sliding-number", ["data", "Rolling statistic change in a proof card."]],
  ["spinning-text", ["title", "Rotating title or short label."]],
  [
    "spotlight",
    ["highlight", "Scripted moving spotlight emphasizes a target."]
  ],
  ["text-effect", ["caption", "Animated caption or headline entrance."]],
  ["text-loop", ["title", "Cycle title phrases during a scene."]],
  ["text-morph", ["transition", "Morph headline wording between two states."]],
  ["text-roll", ["caption", "Rolling caption text entrance."]],
  ["text-scramble", ["title", "Scrambled title resolves to readable words."]],
  ["text-shimmer", ["highlight", "Moving shimmer emphasizes title words."]],
  ["text-shimmer-wave", ["highlight", "A travelling shimmer accents a title."]],
  [
    "transition-panel",
    ["transition", "Transition between two owned scene/card states."]
  ]
]);
var MOTION_WORDS = /animat|motion|reveal|entrance|exit|transition|fade|slide|slid|shimmer|puls|drift|loop|grow|bounce|pop|scale|wipe|typewriter|typing|typed|morph|draw|boil|shake|spin|rotat|zoom|sweep|flow|stream|stagger|count|spark|scrambl|cut|glitch|swirl|float|camera|lift|rising|fall|flicker|warp|flip|move|moving|peel|bloom|expand|snap|drop|swing|spring|ripple|burst|assemble|assembly|progress|glide|jitter|walk|fly |flies|roll|orbit|scroll|wave|descend|accelerat|arrive|travell|travels|emerge|dissolv|tween|resolves|kinetic|vfx|multi-scene/i;
function qualifyVideo(record) {
  let role;
  let reason;
  if (record.source_id === "motion-primitives") {
    const choice = MOTION_VIDEO.get(record.name);
    if (choice === void 0) return false;
    [role, reason] = choice;
  } else if (record.source_id === "animate-css") {
    role = record.tags.some((tag) => tag.includes("entrance")) ? "opening" : record.tags.some((tag) => tag.includes("exit")) ? "transition" : "highlight";
    reason = `CSS element motion for a video ${role}; scope it to an owned page element.`;
  } else {
    if (![
      "caption-pill-karaoke",
      "caption-editorial-emphasis",
      "caption-neon-glow",
      "caption-parallax-layers"
    ].includes(record.name) && !MOTION_WORDS.test(record.description))
      return false;
    const categories = [
      [["caption", "captions", "caption-style"], "caption"],
      [["transition", "transitions"], "transition"],
      [["background", "ambient"], "background"],
      [["data", "chart", "stats"], "data"],
      [["highlight", "marker"], "highlight"],
      [["callout", "hand-drawn"], "callout"],
      [["title", "headline", "typography", "text"], "title"],
      [["overlay", "overlays"], "overlay"]
    ];
    role = categories.find(
      ([tags]) => tags.some((tag) => record.tags.includes(tag))
    )?.[1] ?? "scene";
    reason = `Native HyperFrames ${role} motion described by upstream metadata; adapt to live page ownership.`;
  }
  record["video_roles"] = [role];
  record["video_reason"] = reason;
  return true;
}
export {
  qualifyVideo
};
