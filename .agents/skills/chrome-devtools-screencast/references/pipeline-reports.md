# The `trim.mjs` reports

Read this to interpret `make.json`, `OUTPUT.trim.json` or `OUTPUT.sound.json`. Which check failed and what to do is in [pipeline.md](pipeline.md#when-a-step-fails).

## `OUTPUT.trim.json`

`input_duration`, `output_duration`, `passes` (each pass's `cuts`, `start` and `end` in that pass's input time), `click_cuts` (every event cut: the click holds, the head and the tail), `head_cut`, `end_cut`, `sync_video_t` (where the sync step was found, in the converted video), and `remaining_freezes`.

## `OUTPUT.sound.json`

| Field         | Meaning                                                                                                                                                             |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `sync`        | `page_t_ms`, the logged sync time, and `video_t`, where the step was found                                                                                          |
| `placed`      | How many `click` and `key` sounds went in                                                                                                                           |
| `dropped`     | `in_cut`, `out_of_range` and `key_gap` counts                                                                                                                       |
| `ignored`     | Log events that make no sound, such as `arrive`                                                                                                                     |
| `events`      | Each placed sound's time in the output and its kind                                                                                                                 |
| `snaps`       | Per logged click: `pred`, the predicted time, `onset`, the ripple's first frame or `null`, and `snap_ms`, the difference                                            |
| `glyph_snaps` | Per annotated intro key: its `index` on the line, `pred`, `onset`, the glyph's first painted frame or `null`, and `snap_ms`. Empty when no key carries a glyph cell |
| `unsnapped`   | Clicks and annotated intro keys that kept their logged time                                                                                                         |

A good run has every click in `snaps` with an `onset`, every glyph in `glyph_snaps` with an `onset`, `unsnapped` 0, and `placed.click` equal to the clicks the plan made, less those inside a cut.

## `make.json`

`make` writes it into its `--out` directory and prints it.

| Field      | Meaning                                                                                                                                                                                                                                                                                                                                               |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `raw`      | The raw screencast `make` read                                                                                                                                                                                                                                                                                                                        |
| `events`   | The event log `make` read                                                                                                                                                                                                                                                                                                                             |
| `encoding` | The encoding of the finished video: `fps`, the frame rate of the take, `quality`, the chosen level, and `crf`, the H.264 CRF it was encoded at                                                                                                                                                                                                        |
| `outputs`  | `h264`, `trimmed`, `final` and `sheet`, the four files it wrote                                                                                                                                                                                                                                                                                       |
| `trim`     | The trim report's `input_duration`, `output_duration`, `head_cut`, `end_cut`, `click_cuts` and `remaining_freezes`                                                                                                                                                                                                                                    |
| `sound`    | The sound report's `sync`, `placed`, `dropped`, `unsnapped`, `snaps` and `glyph_snaps`                                                                                                                                                                                                                                                                |
| `final`    | The probe of the final video                                                                                                                                                                                                                                                                                                                          |
| `frames`   | Each QA frame's `label`, `t` and `path`                                                                                                                                                                                                                                                                                                               |
| `checks`   | `freezes` (ok when `remaining_freezes` is empty), `unsnapped` (ok at 0), `end_card_s` (ok when the end card shows at least 3.0 s) `record_scale` (ok when the recorded scale is within 2% of `--scale`; `null` when the log has no viewport) and `screen_stable` (the distinct `<iw>x<ih>@<dpr>` the log shows; ok with one, or none in an older log) |
| `ok`       | True when every check passed                                                                                                                                                                                                                                                                                                                          |

`sync.video_t`, and each click and glyph snap's `pred` and `onset`, are seconds in the converted video before the cuts; `snap_ms` is `onset` minus `pred`.
