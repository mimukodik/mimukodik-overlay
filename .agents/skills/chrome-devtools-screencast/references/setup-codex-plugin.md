# The Codex project plugin

Read this to install the plugin into one Codex project, or to replace an existing manual Codex recorder with the plugin's. The recorder itself, its flags and the manual setup are in [setup.md](setup.md).

The project plugin route is a local plugin copy plus
`.agents/plugins/marketplace.json` and a project `.codex/config.toml`
`[plugins."chrome-devtools-screencast@<marketplace-name>"]` table with
`enabled = true`. The plugin repository's `README.md`, section "Install in Codex for one
project" (not part of a skill-only install), has the complete marketplace and installation examples.

For an existing recorder, identify Chrome's actual absolute profile first.
A direct `npx` launch can have created a literal `$HOME/` directory under
the project. Keep that directory, including its profile name, by changing
`--user-data-dir` in the project-local plugin copy's `.mcp.codex.json`;
escape literal dollars as `\$` for the shell (`\\$` in JSON). Preserve
that customized source file when updating the local copy. Plugin policy
tables can preserve existing approvals, but cannot replace the bundled
launch arguments. The migration examples in the plugin repository's `README.md`, section
"Migrate an existing project recorder" (not part of a skill-only install),
show both JSON escaping and plugin-scoped tool policies.

When replacing an existing manual recorder with the plugin, check the
project's `.codex/config.toml` for both `[mcp_servers.rec]` and
`[mcp_servers.chrome-video-recorder]`. Move each present manual recorder's
tool policies to the plugin server, then remove those manual recorder
tables and their tool tables. The plugin supplies the only recorder.
A deliberate skill-only installation keeps the current pinned manual
setup under [setup.md, Adding by hand](setup.md#adding-chrome-video-recorder-by-hand).

Start a new session from the affected project. Discover the callable
recorder tools in that session and check the server's plugin provenance;
for the app-server API, `mcpServerStatus/list` must report a non-null
`pluginId` for the recorder. A manual server reports no plugin identity.
A parser result establishes discovery only; verify startup and a real
recorder operation from the newly enabled project plugin. In the measured
Codex app-server session, output access was limited to the inherited Node
OS temp directory: choose an owned subdirectory there when project output
paths are rejected, then copy the finished file to its destination. Keep
`HOME`, `CODEX_HOME` and the recorder's quality flags unchanged.
