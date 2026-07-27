# centaur-overlay

The pixi delivery-agent overlay for the berek centaur plane: persona system
prompt plus workspace skills, in the conventional centaur overlay layout.

- `services/sandbox/SYSTEM_PROMPT.md` — appended to every sandbox's base
  prompt via `CENTAUR_OVERLAY_DIR`.
- `.agents/skills/` — copied into every sandbox workspace by the tool-shim
  installer.

Deployed by the repo-cache: this repo is a `visibility: public` overlays
source in `berek/apps/berek/values.yaml`, which places its clone under
`repos/public` so **every** sandbox principal — including the public-access
thread principals pult-delegated jobs run as — receives the overlay. That
placement is the whole reason this repo is separate from the platform repo:
nothing here is sensitive, while the platform repo must stay private-placed.

The repo itself stays GitHub-private; the repo-cache reads it with the
`REPO_CACHE_GITHUB_TOKEN` fine-grained PAT, so this repo must be on that
token's repository list.
