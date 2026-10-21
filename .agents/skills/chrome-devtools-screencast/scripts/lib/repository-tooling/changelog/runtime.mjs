// packages/repository-tooling/src/changelog/runtime.ts
import { execFileSync } from "node:child_process";
async function guard(range, parser, cwd, output) {
  const git = (...argv) => execFileSync("git", argv, { cwd, encoding: "utf8" });
  const empty = await parser.notes([]);
  let found = 0;
  for (const sha of git("rev-list", "--merges", range).split("\n").filter(Boolean)) {
    const message = git("log", "-1", "--format=%B", sha).replace(/\n$/, "");
    const parsed = parser.parse(message);
    if (await parser.notes(parsed) === empty) continue;
    found = 1;
    const title = message.split(/\r?\n/, 1)[0] ?? "";
    let quoted = title;
    for (const candidate of parsed) {
      if (await parser.notes([candidate]) !== empty) {
        quoted = candidate.message;
        break;
      }
    }
    const titleFlagged = await parser.notes(parser.parse(title)) !== empty;
    const reason = titleFlagged ? "title is a commit line" : "body repeats a commit line";
    const subject = titleFlagged ? ' --subject "Merge pull request #<n> from <owner>/<branch>"' : "";
    output(
      `::error title=Doubled changelog line::${sha} ${quoted} -- this merge commit's ${reason}, so CHANGELOG.md can list it twice; after the release that contains it, remove the duplicate line from CHANGELOG.md with a docs: commit; merge with \`gh pr merge <n> --merge${subject} --body ""\` next time.`
    );
  }
  return found;
}
export {
  guard
};
