# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

"Memory Building": a static, offline-capable PWA for a memory palace (method of loci). No build step, no package.json. Pushing `main` deploys to GitHub Pages. Three source files plus icons:

- `index.html`: everything: CSS, a viewport-fit script, and the whole app as one minified IIFE (a vendored Preact + htm runtime followed by the app component).
- `sw.js`: service worker, cache name `memory-building-v1`.
- `manifest.webmanifest`: fullscreen, landscape-only.

## Run locally

```sh
python3 -m http.server 8000   # then open http://localhost:8000
```

A service worker needs `localhost` or HTTPS; `file://` won't register it.

## Test

`python3 tests/check.py` (Python Playwright) drives the app in headless Chromium and checks everything that writes data: recall, review dates, photos, routes, move, clear, backup, restore, sync (two devices against a fake Drive). `python3 tests/hands.py` checks the hand signs, with a fake camera, fake hands and a fake voice. Run both after any change to `index.html`; they can run at the same time.

## Editing the app code

There is no unminified source in the repo. App logic is in the last, very long `<script>` in `index.html`, written as minified JS:

- `E` = htm bound to Preact's `h`; `H` = `Component`; `Oe` = `render`.
- `Be` = the single app component. `renderVals()` computes every value and handler the view needs. `render()` is one big `E\`...\`` htm template that only reads from those values (`e.*`). To add UI, add a value or handler in the object `renderVals()` returns, then reference it in the template.
- Edit in place and keep the surrounding minified style; don't reformat the bundle.

## Layout

- The app renders into `#stage`, a fixed **3200×1440** canvas. The first script (`fit()`) scales it to the window with a CSS transform. All pixel sizes in the CSS and template are in stage pixels, which is why they look huge.
- Portrait shows a "turn your phone sideways" overlay (`#rotate`).
- `state.page` (`null`, `"settings"`, `"search"`, `"fill"`, `"recall"`, `"index"`, `"keys"`, `"touch"`) replaces the whole main view. Settings: add, rename and delete custom buildings and domains, Backup, Restore. Search: finds loci by text (first 100 shown) and opens the result with its wall facing the user. Quick fill: puts each line of `state.list` into the next empty locus of the current room (F, B, L, R, U, D order); lines that don't fit stay in `state.list` for another room, in memory only.
- The index: the four parts of a room key, joined, are its number, and `themes` (building, level) and `pegs` (domain, room) turn it into two words. `index(key)` gives them, `null` past ten buildings or domains; `roomOf(text)` goes from a number or the words to a key, for Search. Nothing is stored. The words come from the owner's printed charts (except 87, *fog*): people memorise them, so never reorder or reword them. All 199 must stay different under `plain()`. `state.chart` is the chart shown on the page: 0 themes, 1 pegs.
- `state.mv` (`{ key, id }`) means a locus is being moved: the next locus tapped, in any room, receives it, and a filled one swaps. Search, Settings and Quick fill are hidden meanwhile, because deleting a building or domain there would rewrite the keys `mv` points to.
- `state.doc` is the unsaved long text of the open locus, `null` when unchanged. Every `setState` that sets `sel` must also set `doc: null`, or the text leaks into another locus. Anything that leaves an open locus must ask `stay()` first. `keep()` saves when the app is hidden.
- While the on-screen keyboard is up and `#locus-note` has the focus, `fit()` sets `.typing`: the text and a second Save button fill the visible strip (`--vis`). The text box keeps its width, so lines don't rewrap and the tapped line can be scrolled into view.
- `state.rc` is a running recall session: `{ title, list: [{ key, id }], i, shown, ok, miss, up }`. `i === list.length` is the score screen. The facade, rooms and tools are hidden meanwhile, because `list` holds keys. `grade()` sets the review date; `up` collects loci to offer a level up.
- `state.rt` is the id of the route whose stops are being chosen: tapping a filled locus adds it or takes it off.
- The landscape keyboard leaves only about 70 CSS px visible on a real phone. `fit()` slides the stage up so the focused input or textarea stays in view. `keepFocus` (mousedown on `.app`) stops buttons from taking the focus while typing. Without it the page slides back down under the finger and the first tap on Save, Fill or Add is lost.
- The main view is a cube (left, 1260×1260), an info column, the building facade, and a bottom bar with rooms and tools. The facade is the only level and domain control: rows are levels, columns are domains. `mapDown` / `mapMove` turn the finger position into a cell; starting on the level numbers or the domain numbers (`e.drag` = `lv` / `dm`) changes only that one. The towers on each side (`nextDoor`) switch building.
- Only the cube and the building change are animated (`.room-anim`). The facade must stay still while a finger slides over it.
- The camera sits outside the cube (760px perspective, walls at 555px) so the facing wall is large enough to read. That needs `backface-visibility: hidden` on `.wall`, or the near wall covers the view.
- The cube walls have no shared `preserve-3d` parent. Each wall carries the full `perspective() rotate…` transform (`cf` in `renderVals`), because a shared 3D scene cost about 6 GPU passes per frame and dropped frames on a real phone. The wall sides that face into the cube never overlap, so no depth sorting is needed.
- Walls are laid out at `zoom: 0.25` and scaled back up with `scale(4.54)` (4 × 1260/1110). Without this, parts of the walls stayed blank on a real phone, most likely because Chrome rasterizes perspective layers at full device density and ignores the stage's downscale. Keep the zoom on anything with perspective, and don't add `will-change: transform`.
- Dragging the cube writes the transforms straight to the DOM; `cubeUp` commits yaw/pitch with `setState`. Don't re-render on every move.
- The look is a painted building at dusk, deliberately flat: no gloss, glows, gradients, soft shadows or rounded corners. Colours: dusk `#232B55`, street `#171C3D`, moon `#EEF0FA` (text), haze `#AAB3DA` (secondary text), lamp `#FFE29A` (a place that holds loci, and the main action), cold `#8CF0FF` (due for review). Each wall and each building has its own paint; wall colours are the `Qe` table, building colours are in `o`.
- `.display` (Big Shoulders) is for signs and numbers. Everything else is Atkinson Hyperlegible Next, chosen because it keeps `B8`, `D0` and `1` distinct at small sizes. `fs()` picks each locus's text size from its length. It counts non-Latin letters as 1.35 wide, because Georgian is wider and otherwise breaks mid-word. Georgian signs use condensed Noto Sans Georgian.
- Phones have little GPU tile memory. When the limit is exceeded, parts of the screen stay blank or stale after an update. Never use `animation-fill-mode: forwards/both` on a large element: Chrome keeps the element (here `.room-anim`) as a GPU layer forever, and that roughly doubled the memory the page needs. To reproduce, run headless Chromium with `--enable-gpu-rasterization --use-angle=swiftshader --enable-unsafe-swiftshader --force-gpu-mem-available-mb=64` using Playwright's `Pixel 7 landscape` device.

## Data model

The palace hierarchy is **Building (6+) → Level (10) → Domain (10+) → Room (10) → Locus (54)**:

- Buildings: Core, Strategic, Tactical, Reflective, Meta, Buffer (array `o` in `renderVals`).
- Levels, domains and rooms are numbered from 0 everywhere: stored, shown, spoken and typed. The user's Neural OS wiki counts levels and domains from 1; the user chose 0-9 here. `pao` in `renderVals` turns the three digits (level, domain, room) into a person, action and object; `e.scene` is `null` for added domains, which have no single digit.
- Levels 0-9: "Heard Node" through "Universal Node" (array `s`).
- Domains 0-9: life areas like Career, Wealth, Health (array `a`). Each domain's hue is `index * 36`, plus 13 per extra ten.
- Users can add buildings and domains. They are appended to `o` and `a` in `renderVals`, and loci keys store the index, so never reorder or remove entries without rewriting the keys (`remove` in `addCols` does this, and refuses while loci exist). Use `o.length` / `a.length`, not 6 / 10.
- Each room is a 3D cube: 6 faces (F, B, L, R, U, D) × 9 loci each. Locus ids look like `F1` to `D9`.

Storage is `localStorage`:

- `memory-building-v1`: `{ "<bd>-<lv>-<dm>-<rm>": { "<locusId>": "title" } }`. The constructor migrates older 2-part and 3-part keys to this 4-part form (building 0, room 0), so keep that migration if you change the key format.
- `memory-building-custom`: `{ b: ["name"], d: ["name"] }`, the added buildings and domains. The first `b` is building 6, the first `d` is domain 10.
- `memory-building-meta`: `{ "<bd>-<lv>-<dm>-<rm>": { "<locusId>": { n, s, d, p, r } } }`, the extras of a locus, all optional. `n` = its long text (the title is in `v1`), `s` = successful reviews in a row, `d` = local day number it is due, `p` = photo id, `r` = `{ routeId: position }`. Anything that moves, clears or re-keys loci must do the same to `meta` (use `swap` and `edit`).
- `memory-building-routes`: `{ routeId: "name" }`. The stops live in `meta`, so they follow a locus when it moves.
- `memory-building-place`: `{ lv, dm, rm, bd }`, the last open room. Out-of-range values fall back to 0.
- `memory-building-dirty`: time of the first change since the last backup, `0` after a backup. "Backup due" shows after 7 days, or at once if loci exist and the key is missing.
- `memory-building-muted`: `"1"` or `"0"`.

- `memory-building-sync`: `{ id, email, at, base }`, present while sync is connected. `base` is the last synced copy, `id` names the Drive file it came from.
- `memory-building-token`: `{ t, exp }`, the one-hour Google token. `memory-building-oauth` holds the `state` value during a sign-in.

Photos are JPEG data URLs (480px at most) in IndexedDB `memory-building`, store `photos`, keyed by `p`. They are never changed in place. At start, photos no locus points to are deleted.

The Backup button exports `{ app: "memory-building", version: 1, exported, custom, data, meta, routes, photos }` (Web Share sheet on phones, file download otherwise). Restore matches custom buildings and domains by name (adding missing ones and remapping their indexes), validates keys and locus ids, then merges into existing data; the backup wins when both have the same locus. Extras are rebuilt field by field in `clean()`, so nothing unchecked from a file reaches storage or an `<img>`.

Write loci, extras, routes and custom names only through `save()`: it writes all keys or none, marks the data as changed, updates state, and returns `false` on failure so the caller can show an error and keep the user's text.

Navigation state is `bd`, `ry` = level × 50, `rx` = domain × 50, `rm` = room. Level and domain are stored as scroll offsets (`n = 50` per step) so the mouse wheel can move them smoothly.

## Google Drive sync

The second `<script>` in `index.html` (`var sync`), written readably, not minified. `CLIENT` is the OAuth client ID; empty hides the feature.

- Sign-in is a full-page redirect that returns the token in the URL fragment. Google calls this flow legacy, but a page without a server can't use the newer code flow, and Google's pop-up library is unreliable in an installed app and in Brave. Only `signIn` and the block at the end know about it.
- Drive's `appDataFolder` holds `memory-building.json` and one `photo-<id>` file per photo.
- `flat()` turns the state into loci keyed by building and domain **name**, since added ones can have different indexes on each device. `unflat()` turns it back. A new kind of stored data must go through `flat`, `unflat`, `merge` and `clean`, or it won't sync and may be lost.
- `merge(base, local, remote)` is what can delete things. `base` is used only if its `id` matches the Drive file and the local loci are readable. Otherwise the merge is a union that deletes nothing.
- The file's `sync` number is the format version. Raise it when adding a field, because an older app would drop what it doesn't know and then upload the loss. `clean()` refuses higher numbers.
- It applies changes only when `idle` (no locus open, moving, recall or renaming), because those states hold room keys.
- `sync.fresh()` reloads a window when another window has saved, so an old copy never overwrites newer loci. `save()` updates `sync.seen`.
- `sw.js` must never cache `www.googleapis.com`: a stale copy would look like deletions.

## Hand signs

The third `<script>` in `index.html` (`var hands`), written readably. The hand button on the cube starts it. The goal is to use the palace without looking at the screen, so a sign never depends on where something is drawn, and every sign gets a spoken answer.

- MediaPipe Hand Landmarker (pinned version, about 12 MB) is fetched on first use, checked against the SHA-384 hashes in `FILES`, and cached by `sw.js`. To upgrade it, change the version and the hashes together. It runs in a worker on the CPU, because a detection takes about 50 ms and the GPU memory is needed for the walls.
- `bones()` draws all 21 points of each hand over the camera picture, coloured by `fingers()`, the same test `shape()` uses, so the picture shows why a sign was misread.
- The path of a sign: `shape()` names each hand, `read()` turns hands over time into a key (`two-left`, `pinch`, `two+seven`), `act()` does it. The left hand in the mirrored picture comes first in a two-hand key. A new sign goes in `MOVES`, `act()` and the README; practice, the Gestures page and the names follow from `MOVES`.
- `read()` measures from where the hand took its shape, in palm lengths. For one finger (outside practice) the start is the current spot in a grid of nine that stays put, so the place of the fingertip is the spot; `nine()` draws that grid over the camera picture. After a two-hand sign the last hand to leave is ignored (`wait`).
- `act()` uses the same handlers as the buttons, and answers with `talk()` after the change is rendered. It must never discard unsaved text without a warning first.
- `me.walk` is set while outside the room: `{ at: 1 }` windows, `{ at: 2 }` doors, `x` and `y` what the finger is on. `choose()` moves it, `act()` goes in and out, `sheet()` draws it. A pinch takes what the voice last named, because closing the fingers moves the fingertip.
- `JUTSU` are chains of signs. `act()` counts how far Travel has come in `trip`; every sign of it still acts on its own. In practice a chain is one lesson: `drill.key` is the sign due now, `drill.todo` the rest.
- `talk()` uses only voices with `localService`; others would send the text to a server.
- `hands.spot` is the current spot, ringed on the wall. `state.at` is `[x, y, z, boom]`: the point looked from, and how far the eye has come forward from its usual place 760px behind it. `step()` glides there by writing the transforms with `vals.look()`, and `setState` commits at the end.
- `hands.view`: 0 room, 1 map, 2 dark. `sheet()` returns what covers the stage for those and for practice.
- Practice (`practise`, `next`, `answer`) follows concrete, pictorial, abstract. Scores are in `memory-building-hands`: `{ "<lesson>": 0 to 9 }`, three points a stage. `memory-building-lessons` is the list of lessons chosen on the Practise page (`state.page` `"signs"`, `choice()`); empty means all, in the order of `LESSONS`. Neither is synced or backed up. Signs change nothing in the palace meanwhile.
- On a page, one finger is a pointer that clicks what it rests on, through `elementFromPoint`. A button that opens a file picker needs `data-finger`, because browsers refuse that without a real tap.

## Other behavior

- Touch gestures: `swipeDown` / `swipeMove` / `swipeUp` on `<main>` (building, Search, Recall, next locus, recall grading), `roomDown` / `roomMove` on the room numbers, and the `e.hold` timer in `cubeDown` (hold a locus to move it). `noFling` cancels `touchmove`, because a browser fling after a swipe swallows the next tap. New gestures also go in the `showTouch` page.
- `back()` closes the topmost open thing. Esc, swipe down in a locus and Android's Back all use it. Back arrives through a `CloseWatcher` that `watch()` keeps alive while anything is open. It warns once before unsaved text is discarded.
- Keyboard shortcuts are all in `key()`, a document listener that calls the handlers in `this.vals` (the last `renderVals()`). Non-Latin letters are read by key position, so Georgian layouts work. `this.chord` holds the keys waiting for the next one (`gg`, `g72`, `dd`, `F6`). A new shortcut also goes in the list in the `showKeys` page.
- Sound effects are synthesized with WebAudio in `sfx()` (`tick`, `room`, `whoosh`, `pop`, `chime`, `clear`). No audio files.
- The service worker serves from cache first and refreshes the cache in the background. After a deploy, users see the change on their **second** load. Bump `CACHE` in `sw.js` when you add or rename shell files, and update its `SHELL` list.
- Fonts (Atkinson Hyperlegible Next, Big Shoulders, Noto Sans Georgian) load from Google Fonts and are cached by the SW after the first online visit.
