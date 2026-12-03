# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

"Memory Building": a static, offline-capable PWA for a memory palace (method of loci). No build step, no package.json, no tests, no git repo. Three source files plus icons:

- `index.html`: everything: CSS, a viewport-fit script, and the whole app as one minified IIFE (a vendored Preact + htm runtime followed by the app component).
- `sw.js`: service worker, cache name `memory-building-v1`.
- `manifest.webmanifest`: fullscreen, landscape-only.

## Run locally

```sh
python3 -m http.server 8000   # then open http://localhost:8000
```

A service worker needs `localhost` or HTTPS; `file://` won't register it.

## Editing the app code

There is no unminified source in the repo. App logic is in the last, very long `<script>` in `index.html`, written as minified JS:

- `E` = htm bound to Preact's `h`; `H` = `Component`; `Oe` = `render`.
- `Be` = the single app component. `renderVals()` computes every value and handler the view needs. `render()` is one big `E\`...\`` htm template that only reads from those values (`e.*`). To add UI, add a value or handler in the object `renderVals()` returns, then reference it in the template.
- Edit in place and keep the surrounding minified style; don't reformat the bundle.

## Layout

- The app renders into `#stage`, a fixed **3200×1440** canvas. The first script (`fit()`) scales it to the window with a CSS transform. All pixel sizes in the CSS and template are in stage pixels, which is why they look huge.
- Portrait shows a "turn your phone sideways" overlay (`#rotate`).
- `state.page` (`null`, `"settings"`, `"search"`, `"fill"`) replaces the whole main view. Settings: add, rename and delete custom buildings and domains, Backup, Restore. Search: finds loci by text (first 100 shown) and opens the result with its wall facing the user. Quick fill: puts each line of `state.list` into the next empty locus of the current room (F, B, L, R, U, D order); lines that don't fit stay in `state.list` for another room, in memory only.
- `state.mv` (`{ key, id }`) means a locus is being moved: the next locus tapped, in any room, receives it, and a filled one swaps. Search, Settings and Quick fill are hidden meanwhile, because deleting a building or domain there would rewrite the keys `mv` points to.
- The landscape keyboard leaves only about 70 CSS px visible on a real phone. `fit()` slides the stage up so the focused input or textarea stays in view.
- The cube walls have no shared `preserve-3d` parent. Each wall carries the full `perspective() rotate…` transform (`cf` in `renderVals`), because a shared 3D scene cost about 6 GPU passes per frame and dropped frames on a real phone. Walls of a cube seen from inside never overlap, so no depth sorting is needed.
- Walls and the map are laid out at `zoom: 0.25` and scaled back up with `scale(4)`. Without this, parts of the walls stayed blank on a real phone, most likely because Chrome rasterizes perspective layers at full device density and ignores the stage's downscale. Keep the zoom on anything with perspective, and don't add `will-change: transform`.
- Dragging the cube writes the transforms straight to the DOM; `cubeUp` commits yaw/pitch with `setState`. Don't re-render on every move.
- The look is deliberately flat wireframe: no gloss, glows, shadows or rounded corners.
- Phones have little GPU tile memory. When the limit is exceeded, parts of the screen stay blank or stale after an update. Never use `animation-fill-mode: forwards/both` on a large element: Chrome keeps the element (here the full-screen `.room-anim`) as a GPU layer forever, and that roughly doubled the memory the page needs. To reproduce, run headless Chromium with `--enable-gpu-rasterization --use-angle=swiftshader --enable-unsafe-swiftshader --force-gpu-mem-available-mb=64` using Playwright's `Pixel 7 landscape` device.

## Data model

The palace hierarchy is **Building (6+) → Level (10) → Domain (10+) → Room (10) → Locus (54)**:

- Buildings: Core, Strategic, Tactical, Reflective, Meta, Buffer (array `o` in `renderVals`).
- Levels 0-9: "Heard Node" through "Universal Node" (array `s`).
- Domains 0-9: life areas like Career, Wealth, Health (array `a`). Each domain's hue is `index * 36`, plus 13 per extra ten.
- Users can add buildings and domains. They are appended to `o` and `a` in `renderVals`, and loci keys store the index, so never reorder or remove entries without rewriting the keys (`remove` in `addCols` does this, and refuses while loci exist). Use `o.length` / `a.length`, not 6 / 10.
- Each room is a 3D cube: 6 faces (F, B, L, R, U, D) × 9 loci each. Locus ids look like `F1` to `D9`.

Storage is `localStorage`:

- `memory-building-v1`: `{ "<bd>-<lv>-<dm>-<rm>": { "<locusId>": "text" } }`. The constructor migrates older 2-part and 3-part keys to this 4-part form (building 0, room 0), so keep that migration if you change the key format.
- `memory-building-custom`: `{ b: ["name"], d: ["name"] }`, the added buildings and domains. The first `b` is building 6, the first `d` is domain 10.
- `memory-building-place`: `{ lv, dm, rm, bd }`, the last open room. Out-of-range values fall back to 0.
- `memory-building-dirty`: time of the first change since the last backup, `0` after a backup. "Backup due" shows after 7 days, or at once if loci exist and the key is missing.
- `memory-building-muted`: `"1"` or `"0"`.

The Backup button exports `{ app: "memory-building", version: 1, exported, custom, data }` (Web Share sheet on phones, file download otherwise). Restore matches custom buildings and domains by name (adding missing ones and remapping their indexes), validates keys and locus ids, then merges into existing data; the backup wins when both have the same locus.

Write loci and custom names only through `save()`: it writes all keys or none, marks the data as changed, updates state, and returns `false` on failure so the caller can show an error and keep the user's text.

Navigation state is `bd`, `ry` = level × 50, `rx` = domain × 50, `rm` = room. Level and domain are stored as scroll offsets (`n = 50` per step) so the gear-strip drag controls can move them smoothly.

## Other behavior

- Sound effects are synthesized with WebAudio in `sfx()` (`tick`, `room`, `whoosh`, `pop`, `chime`, `clear`). No audio files.
- The service worker serves from cache first and refreshes the cache in the background. After a deploy, users see the change on their **second** load. Bump `CACHE` in `sw.js` when you add or rename shell files, and update its `SHELL` list.
- Fonts (Inter, Space Grotesk) load from Google Fonts and are cached by the SW after the first online visit.
