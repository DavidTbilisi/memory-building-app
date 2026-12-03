"""Browser checks for everything that writes data. Needs: pip install playwright && playwright install chromium
Run from the repo root: python3 tests/check.py"""
import functools, http.server, io, json, os, struct, tempfile, threading, zlib
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://localhost:{server.server_port}/"


def png(w, h):
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    rows = (b"\0" + b"\xff\x66\x00" * w) * h
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def eq(got, want, what):
    assert got == want, f"{what}: got {got!r}, want {want!r}"
    print("ok", what)


with sync_playwright() as p:
    b = p.chromium.launch()
    g = b.new_context(viewport={"width": 914, "height": 411}, has_touch=True, is_mobile=True, service_workers="block").new_page()
    errors = []
    g.on("pageerror", lambda e: errors.append(str(e)))
    g.goto(URL)
    today = g.evaluate("Math.floor((Date.now()-new Date().getTimezoneOffset()*6e4)/864e5)")
    get = lambda k: json.loads(g.evaluate("k=>localStorage.getItem('memory-building-'+k)", k) or "{}")
    data, meta = lambda: get("v1"), lambda: get("meta")

    def load(**store):
        g.evaluate("s=>{localStorage.clear();for(const k in s)localStorage.setItem('memory-building-'+k,JSON.stringify(s[k]))}", {"dirty": 0, **store})
        g.reload()
        g.wait_for_timeout(300)

    def tap(text, exact=True):
        g.get_by_role("button", name=text, exact=exact).first.tap()
        g.wait_for_timeout(60)

    def locus(i):
        # the cube animates in, and rotated walls are awkward to hit: dispatch instead of aiming
        g.locator(f'.locus[aria-label^="Locus {i}"]').dispatch_event("click")
        g.wait_for_timeout(60)

    label = lambda i: g.locator(f'.locus[aria-label^="Locus {i}"]').get_attribute("aria-label")
    photos = lambda: g.evaluate("()=>new Promise(r=>{const q=indexedDB.open('memory-building',1);q.onsuccess=()=>{const t=q.result.transaction('photos').objectStore('photos').getAllKeys();t.onsuccess=()=>{q.result.close();r(t.result)}}})")

    K, UP = "0-3-9-0", "0-4-9-0"
    place = {"lv": 3, "dm": 9, "rm": 0, "bd": 0}

    # recall: hidden until checked, schedule, level up
    load(v1={K: {"F2": "two", "F1": "one", "D1": "three"}, UP: {"F1": "taken"}}, place=place,
         meta={K: {"F1": {"s": 2, "d": today}, "F2": {"s": 5, "d": today + 4}}})
    g.get_by_role("button", name="Recall: 1 due").tap()
    tap("This room: 3")
    eq([label("F1"), label("D1")], ["Locus F1, hidden", "Locus D1, hidden"], "recall hides the text")
    assert "one" not in g.locator("main").inner_text()
    eq(g.get_by_role("button", name="Got it").is_disabled(), True, "no grading before checking")
    tap("What is here? Tap to check"); eq(label("F1"), "Locus F1: one", "check shows the text"); tap("Got it")
    locus("F2"); eq(label("F2"), "Locus F2: two", "tapping the locus checks it"); tap("Got it")
    tap("What is here? Tap to check"); tap("Missed")
    eq(meta()[K], {"F1": {"s": 3, "d": today + 7}, "F2": {"s": 5, "d": today + 4}, "D1": {"s": 0, "d": today + 1}},
       "due: 3rd success gives 7 days, early success changes nothing, a miss gives tomorrow")
    eq(g.locator("h1").inner_text(), "2 of 3 recalled", "score")
    tap("Move up")
    eq((data()[UP], data()[K]), ({"F1": "taken", "F2": "one"}, {"F2": "two", "D1": "three"}), "level up takes the next free spot")
    eq((meta()[UP]["F2"], "F1" in meta()[K]), ({"s": 3, "d": today + 7}, False), "review date moves up too")
    tap("Repeat missed: 1"); tap("What is here? Tap to check"); tap("Got it")
    eq(meta()[K]["D1"], {"s": 0, "d": today + 1}, "repeating a miss today doesn't hide it tomorrow")
    tap("Done"); eq(g.locator(".house").count(), 1, "back to the building")

    # due across rooms, stop half way
    load(v1={K: {"F1": "a"}, "2-1-1-5": {"B5": "b", "B2": "c"}}, place=place,
         meta={K: {"F1": {"s": 1, "d": today + 1}}, "2-1-1-5": {"B5": {"s": 1, "d": today - 3}, "B2": {"s": 4, "d": today}}})
    tap("Recall: 2 due"); tap("Due today: 2")
    eq(get("place"), {"lv": 1, "dm": 1, "rm": 5, "bd": 2}, "due review walks to the room")
    tap("What is here? Tap to check"); tap("Got it"); tap("Stop")
    eq((g.locator("h1").inner_text(), meta()["2-1-1-5"]["B2"]), ("1 of 1 recalled", {"s": 5, "d": today + 21}), "stop keeps what was graded")
    tap("Done")

    # photo: needs text, follows a swap, dropped by clear
    load(v1={K: {"F1": "cat", "F2": "dog"}}, place=place)
    locus("F3"); tap("Photo"); eq(g.get_by_role("alert").inner_text(), "Write a few words first", "photo needs text"); tap("Close")
    locus("F1")
    with g.expect_file_chooser() as fc:
        tap("Photo")
    fc.value.set_files({"name": "x.png", "mimeType": "image/png", "buffer": png(1600, 800)})
    g.locator("main img").wait_for()
    eq(g.evaluate("()=>{const i=document.querySelector('main img');return [i.naturalWidth,i.naturalHeight]}"), [480, 240], "photo is shrunk")
    pid = meta()[K]["F1"]["p"]
    eq(photos(), [pid], "photo stored")
    with g.expect_file_chooser() as fc:
        tap("Change photo")
    fc.value.set_files({"name": "x.jpg", "mimeType": "image/jpeg", "buffer": b"not a picture"})
    eq(g.get_by_role("alert").inner_text(), "Can't read that picture", "broken picture is refused"); eq(meta()[K]["F1"]["p"], pid, "old photo kept")
    tap("Move"); locus("F2")
    eq((data()[K], meta()[K]), ({"F2": "cat", "F1": "dog"}, {"F2": {"p": pid}}), "swap carries the photo")
    tap("Close"); g.reload(); g.wait_for_timeout(300)
    eq(g.locator(".pic").count(), 1, "photo survives a reload")

    # routes
    tap("Recall"); g.locator('input[aria-label="New route name"]').fill("Speech"); tap("Add route")
    tap("Choose stops"); locus("F9"); assert "F9 is empty" in g.locator("main").inner_text()
    locus("F2"); locus("F1"); eq(label("F1"), "Locus F1: dog, stop 2", "stop number on the wall")
    tap("Done"); rid = list(get("routes"))[0]
    g.get_by_role("button", name="Move dog earlier").tap()
    eq([meta()[K][i]["r"][rid] for i in ("F1", "F2")], [0, 1], "reorder stops")
    tap("Walk"); eq(g.locator("main .display", has_text="F1").count(), 1, "walk starts at the first stop"); tap("Stop")

    # backup, then restore onto a device whose own buildings differ
    tap("Settings"); g.evaluate("navigator.canShare=undefined")
    with g.expect_download() as d:
        tap("Backup")
    path = os.path.join(tempfile.mkdtemp(), "b.json"); d.value.save_as(path)
    before, before_meta = data(), meta()
    load(v1={K: {"F1": "other text"}}, place=place, meta={K: {"F1": {"s": 9, "d": today + 9}}})
    eq(photos(), [], "unused photos are deleted at start")
    tap("Settings"); g.locator('input[type=file]').set_input_files(path); g.get_by_text("Restored 2 loci").wait_for()
    eq((data(), meta(), get("routes"), photos()), (before, before_meta, {rid: "Speech"}, [pid]), "restore brings back loci, dates, routes and photos")

    # hostile or broken extras in a backup never get in
    evil = {"app": "memory-building", "version": 1, "data": {K: {"F5": "ok"}}, "routes": {"__proto__": "x", "r1": 5, "r2": " R "},
            "photos": {"p1": "data:image/svg+xml;base64,AAAA", "p2": "https://example.com/x.jpg"},
            "meta": {K: {"F5": {"s": "9", "d": 1.5, "p": "p1", "r": {"r1": 1, "r2": "x", "constructor": 1}}, "F6": {"p": "p2", "s": 1}}}}
    g.locator('input[type=file]').set_input_files({"name": "e.json", "mimeType": "application/json", "buffer": json.dumps(evil).encode()})
    g.get_by_text("Restored 1 loci").wait_for()
    eq(([k for k in ("F5", "F6") if k in meta()[K]], get("routes")), ([], {rid: "Speech", "r2": "R"}), "bad extras are dropped")

    # an old backup without extras keeps dates where the text is the same, drops them where it changed
    old = {"app": "memory-building", "version": 1, "data": {K: {"F1": "dog", "F2": "lion"}}}
    g.locator('input[type=file]').set_input_files({"name": "o.json", "mimeType": "application/json", "buffer": json.dumps(old).encode()})
    g.wait_for_timeout(200)
    eq(("r" in meta()[K]["F1"], "F2" in meta()[K]), (True, False), "old backup")

    # clear and route delete
    g.locator(".page").get_by_role("button", name="Done").tap(); locus("F1"); tap("Clear"); tap("Close")
    eq("F1" in meta()[K], False, "clear drops the extras")
    tap("Recall"); g.locator(".route").first.tap(); tap("Delete"); eq(len(get("routes")), 2, "delete asks first"); tap("Tap to delete"); eq(len(get("routes")), 1, "route deleted")

    # deleting a building shifts the extras with the loci
    load(v1={"7-0-0-0": {"F1": "x"}}, custom={"b": ["One", "Two"], "d": []}, place=place, meta={"7-0-0-0": {"F1": {"s": 1, "d": 5}}})
    tap("Settings"); tap("Edit One"); tap("Delete building")
    eq((data(), meta()), ({"6-0-0-0": {"F1": "x"}}, {"6-0-0-0": {"F1": {"s": 1, "d": 5}}}), "delete building")

    # full storage: nothing half-written
    load(v1={K: {"F1": "a"}}, place=place)
    g.evaluate("() => { Storage.prototype.setItem = () => { throw 1 } }")
    tap("Recall"); tap("This room: 1"); tap("What is here? Tap to check"); tap("Got it")
    assert "Not saved" in g.locator("main").inner_text()
    eq(meta(), {}, "full storage is reported")

    eq(errors, [], "no page errors")
    b.close()
print("all good")
