# The `chrome-video-recorder` recorder server

Read this for what the `chrome-video-recorder` server is, its tool names and its Chrome profile. If its tools are not available in the session, tell the user that the recorder is not available and stop.

## Contents

- [What it is](#what-it-is)
- [Tool names](#tool-names)
- [Chrome profile](#chrome-profile)

## What it is

The shipped finishing, catalog and compiler commands (`scripts/*.mjs`) run on Node.js 26.10.0 or newer and need no workspace dependencies. Bun 1.4.2 is needed only to develop and build the skill's source repository. The optional test-page rehearsal ([templates.md](templates.md#rehearse-on-the-test-page)) uses Python's standard-library HTTP server, which answers the page's payment POST with 501.

`chrome-video-recorder` is chrome-devtools-mcp@1.12.0 started with a Chrome profile of its own, the first free one of a pool ([Chrome profile](#chrome-profile)), and these flags:

```
--viewport=1920x1080 --chrome-arg=--force-device-scale-factor=2 --headless --ignore-default-chrome-arg=--hide-scrollbars
```

In Claude Code and Codex the recorder runs behind the skill's own wrapper,
`scripts/rec-proxy.mjs`:

```
node <scripts>/rec-proxy.mjs --config "<profile>.fps.json" -- npx -y chrome-devtools-mcp@1.12.0 <flags>
```

The wrapper writes `{"screencastFps":30}` to that file when it starts and
passes `--config=<file> --watchConfig` to the recorder, so the recorder
reloads the ceiling from the file. The wrapper adds one tool,
`set_recording_fps`, with the argument `{ "fps": 30..60 }`: it writes the
ceiling, waits one second for the recorder to reload it, and answers
`The next screencast_start records at up to N fps.`. It appends one line to
every `screencast_start` answer, `Recording frame rate: up to N fps.`,
after the optional `Emulating viewport: {...}` line. Everything else passes
unchanged. The `agy` config has no wrapper and records at a fixed
`--screencast-fps=30`, so a take there can only be 30 fps.

`screencast_start` uses Chrome's built-in recorder and writes an AV1
`.mp4` at a variable frame rate under the take's ceiling. Its frame is
the page's CSS viewport, scrollbar included, times the page's device
pixel ratio, up to the scale factor 2: a page emulated at `1920x1080x1`
records 1920x1080 (Full HD, the default take), and a page left at the
server's ratio 2 records 3840x2160 (4K, on request)
([screen-sizes.md](screen-sizes.md#video-frame-size)). The ceiling is not
the browser's paint rate or the number of distinct frames per second.
`trim.mjs` does not read the frame rate from the raw file: `make --fps`
names the take's frame rate and every encode runs at exactly that rate.
Do not add `--experimental-screencast`: it switches to an older ffmpeg
recorder that the measurements do not cover.

The recorder's Chrome runs headless, so no window opens. In a visible
window a navigation started by the page itself turns the frame back to
the window's shape, and a window cannot be narrower than 500 px; headless
keeps every size from [screen-sizes.md](screen-sizes.md) through every
navigation. Puppeteer hides the scrollbars in every headless Chrome it
starts, and `--ignore-default-chrome-arg=--hide-scrollbars` keeps them,
so a headless frame looks like a windowed one. The agent does every step,
a login included, through the recorder's own tools.

The motion and sound-alignment figures in [measurements.md](measurements.md) come from full
recordings with these recorder settings and a 60 fps ceiling.

## Tool names

Find the exposed tools for the `chrome-video-recorder` server, including
`evaluate_script`, `screencast_start`, `screencast_stop` and the wrapper's
`set_recording_fps`, before calling
them. Harnesses add their own prefixes. In Claude Code, look under
the `chrome-devtools-screencast` plugin's recorder.
In Codex, the app-server API accepts server `chrome-video-recorder` and
tool `screencast_start`; use the callable name your session exposes.

How far each harness has been tested:

- **Claude Code**: full recordings through the plugin's recorder on chrome-devtools-mcp 1.10.1 supplied quality measurements. The 1.12.0 measurements in [measurements.md](measurements.md) come from a scripted MCP client running this server command with `--isolated` or a temporary `--user-data-dir` in place of the plugin's profile, not from Claude Code. Startup of the pinned definition under its current name has not been tested in Claude Code.
- **Codex CLI 0.160.0**: with chrome-devtools-mcp 1.10.1 and `--experimental-screencast`, a new affected-project session loaded the installed/enabled project plugin, connected the recorder with its plugin identity, exposed 32 tools and recorded VP9 at 3810x2160 and 60 fps on an owned page. Its existing absolute literal-dollar profile was retained, with no user-config or `HOME`/`CODEX_HOME` change. This smoke does not recalibrate storyboard motion or sound alignment, and the 1.12.0 pin has not been started under Codex.
- **`agy`**: `agy plugin validate` accepted the plugin and processed its MCP server; whether `chrome-video-recorder` starts under `agy` at runtime is not tested.

## Chrome profile

`chrome-video-recorder` runs its own Chrome profile, so a recording never shows the user's own browser state, and a login made in it stays for the next recording. The plugin keeps it at:

- Claude Code: `${CLAUDE_PLUGIN_DATA}/chrome-profile`, which Claude Code deletes when the plugin is uninstalled unless `--keep-data` is given.
- Codex: `$HOME/.cache/chrome-devtools-screencast/codex-profile`.
- `agy`: `$HOME/.cache/chrome-devtools-screencast/agy-profile`.

Each of these paths is the first of a pool, because one Chrome profile opens in one browser at a time. The launcher in every config takes the first free one: the path above, then `<path>-2`, `<path>-3`. The claim is a kernel lock on `<path>.lock`, taken with `flock` or, where flock(1) is missing (macOS), with `perl`. The recorder's own process holds it, and the operating system drops it when that process exits, also after a crash or a kill, so there is no stale claim to clean up. A Chrome that outlives its recorder still keeps the profile busy through Chrome's own `SingletonLock`. As a safety stop the launcher gives up above 100 profiles. A new profile starts logged out: the agent logs in once through the recorder's own tools, and the login stays in that profile.

The launcher needs `flock` or `perl` on `PATH`. With neither of them on `PATH` it does not start the recorder and prints `chrome-video-recorder: the profile pool needs flock or perl`.

Codex and `agy` expand no variables in a plugin's MCP config, so their configs start the server through `sh -c`, where the shell expands `$HOME`.
