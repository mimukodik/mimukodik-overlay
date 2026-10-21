# The `chrome-video-recorder` recorder server

## Contents

- [What it is](#what-it-is)
- [Tool names](#tool-names)
- [Chrome profile](#chrome-profile)
- [Codex project plugin](#codex-project-plugin)
- [Adding by hand](#adding-chrome-video-recorder-by-hand)

Read this when the screencast tools cannot be found, when the server has to be added by hand, or before recording through any other chrome-devtools MCP server.

## What it is

Installed finishing, catalog and compiler commands use Node.js 26.10.0 or newer. Developing this repository requires Bun 1.4.2; shipped `.mjs` commands need no workspace dependencies. The optional test-page rehearsal uses the external Python standard-library HTTP server and preserves its POST 501 fixture response.

`chrome-video-recorder` is chrome-devtools-mcp@1.10.1 started with its own Chrome profile and these flags:

```
--viewport=1920x1080 --chrome-arg=--force-device-scale-factor=2 --experimental-screencast --experimental-screencast-fps=60
```

The Codex plugin smoke recorded VP9 at 3810x2160 and 60 fps: the page's
15 px vertical scrollbar is left out of the 1920 px viewport, and the
rest is doubled by the scale factor. Different scrollbar geometry can
change the width. The 60 fps container rate is not the browser's paint
rate or the number of distinct frames per second. The server encodes VP9
whichever of `.webm` and `.mp4` it writes. `trim.mjs` keeps the 60 fps
through every step.

The motion and sound-alignment figures in `pipeline.md` come from full
recordings with these recorder settings; the plugin smoke verified
startup, profile, frame size and container rate, not sound alignment. Another chrome-devtools MCP server records at its own viewport and scale, and has the screencast tools only when it was started with `--experimental-screencast`. Record through it only when `chrome-video-recorder` cannot be set up, and say in the hand-over that the video was not made at `chrome-video-recorder`'s quality.

## Tool names

Find the exposed tools for the `chrome-video-recorder` server, including
`evaluate_script`, `screencast_start` and `screencast_stop`, before calling
them. Harnesses add their own prefixes; a plugin namespace can differ
from a manually configured server's namespace. In Claude Code, look under
the `chrome-devtools-screencast` plugin's recorder when using the plugin.
In Codex, the app-server API accepts server `chrome-video-recorder` and
tool `screencast_start`; use the callable name your session exposes.

How far each harness has been tested:

- **Claude Code**: full recordings through the plugin's recorder supplied the quality measurements. Startup of the pinned definition under its current name has not been tested in Claude Code.
- **Codex CLI 0.160.0**: a new affected-project session loaded the installed/enabled project plugin, connected the pinned recorder with its plugin identity, exposed 32 tools and recorded VP9 at 3810x2160 and 60 fps on an owned page. Its existing absolute literal-dollar profile was retained, with no user-config or `HOME`/`CODEX_HOME` change. This smoke does not recalibrate storyboard motion or sound alignment.
- **`agy`**: `agy plugin validate` accepted the plugin and processed its MCP server; whether `chrome-video-recorder` starts under `agy` at runtime is not tested.

## Chrome profile

`chrome-video-recorder` runs its own Chrome profile, so a recording never shows the user's own browser state, and a login made in it stays for the next recording. The plugin keeps it at:

- Claude Code: `${CLAUDE_PLUGIN_DATA}/chrome-profile`, which Claude Code deletes when the plugin is uninstalled unless `--keep-data` is given.
- Codex: `$HOME/.cache/chrome-devtools-screencast/codex-profile`.
- `agy`: `$HOME/.cache/chrome-devtools-screencast/agy-profile`.

Codex and `agy` expand no variables in a plugin's MCP config, so their configs start the server through `sh -c`, where the shell expands `$HOME`. The commands below do the same in every harness.

## Codex project plugin

The project plugin route is a local plugin copy plus
`.agents/plugins/marketplace.json` and a project `.codex/config.toml`
`[plugins."chrome-devtools-screencast@<marketplace-name>"]` table with
`enabled = true`. The [README's Codex setup](../../../README.md#-install-in-codex-for-one-project)
has the complete marketplace and installation examples.

For an existing recorder, identify Chrome's actual absolute profile first.
A direct `npx` launch can have created a literal `$HOME/` directory under
the project. Keep that directory, including its profile name, by changing
`--user-data-dir` in the project-local plugin copy's `.mcp.codex.json`;
escape literal dollars as `\$` for the shell (`\\$` in JSON). Preserve
that customized source file when updating the local copy. Plugin policy
tables can preserve existing approvals, but cannot replace the bundled
launch arguments. The [migration examples](../../../README.md#-migrate-an-existing-project-recorder)
show both JSON escaping and plugin-scoped tool policies.

When replacing an existing manual recorder with the plugin, check the
project's `.codex/config.toml` for both `[mcp_servers.rec]` and
`[mcp_servers.chrome-video-recorder]`. Move each present manual recorder's
tool policies to the plugin server, then remove those manual recorder
tables and their tool tables. The plugin supplies the only recorder.
A deliberate skill-only installation keeps the current pinned manual
setup under [Adding by hand](#adding-chrome-video-recorder-by-hand).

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

## Adding `chrome-video-recorder` by hand

A skill folder copied without the plugin brings no server. Add one named `chrome-video-recorder` that runs the same command the plugin runs, using the project-level route below.

**Claude Code**: `--scope project` writes the project's `.mcp.json`.

```sh
claude mcp add --scope project chrome-video-recorder -- sh -c 'exec npx -y chrome-devtools-mcp@1.10.1 --user-data-dir="$HOME/.cache/chrome-devtools-screencast/claude-profile" --chrome-arg=--force-device-scale-factor=2 --viewport=1920x1080 --experimental-screencast --experimental-screencast-fps=60'
```

**Codex**: put this table in the project's `.codex/config.toml`, which Codex reads only in a trusted project:

```toml
[mcp_servers.chrome-video-recorder]
command = "sh"
args = ["-c", 'exec npx -y chrome-devtools-mcp@1.10.1 --user-data-dir="$HOME/.cache/chrome-devtools-screencast/codex-profile" --chrome-arg=--force-device-scale-factor=2 --viewport=1920x1080 --experimental-screencast --experimental-screencast-fps=60']
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**`agy`**: put this in the project's `.agents/mcp_config.json`:

```json
{
  "mcpServers": {
    "chrome-video-recorder": {
      "command": "sh",
      "args": [
        "-c",
        "exec npx -y chrome-devtools-mcp@1.10.1 --user-data-dir=\"$HOME/.cache/chrome-devtools-screencast/agy-profile\" --chrome-arg=--force-device-scale-factor=2 --viewport=1920x1080 --experimental-screencast --experimental-screencast-fps=60"
      ]
    }
  }
}
```

Start a new session after adding the server, so the harness starts it.
