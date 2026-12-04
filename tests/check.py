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

    # keyboard
    load(v1={K: {"F1": "one", "R5": "five"}}, place=place)
    P = lambda: (g.wait_for_timeout(60), list(get("place").values()))[1]  # lv, dm, rm, bd
    press = lambda *ks: [(g.keyboard.press(k), g.wait_for_timeout(40)) for k in ks]
    title = lambda: g.locator("label .display").inner_text() if g.locator("label .display").count() else None
    press("k", "h", "4", "w"); eq(P(), [4, 8, 4, 1], "k h room w")
    press("g", "g"); eq(P()[0], 9, "gg"); press("Shift+G", "b", "0"); eq(P(), [0, 8, 0, 0], "G b")
    load(v1={K: {"F1": "one", "R5": "five"}}, place=place)
    press("Shift+R", "5"); eq(title(), "R5", "wall and number open a locus")
    press("h", "k"); eq(title(), "R1", "h k move on the wall"); press("k"); eq(title(), "R1", "stops at the edge")
    press("i"); g.keyboard.type("jq/ new"); eq(g.locator("#locus-input").input_value(), "jq/ new", "letters are text while typing")
    press("Escape", "l"); eq((title(), g.locator("#locus-input").input_value()), ("R1", "jq/ new"), "unsaved text is not lost by moving")
    press("i", "Escape", "Escape"); eq(title(), "R1", "first Esc warns"); press("Enter"); eq((title(), data()[K]["R1"]), (None, "jq/ new"), "Enter saves")
    press("o"); g.keyboard.type("two"); press("Control+Enter"); eq(data()[K]["F2"], "two", "o writes in the next empty locus")
    press("Shift+F", "2", "m", "k", "Shift+D", "9"); eq((data()[UP], "F2" in data()[K]), ({"D9": "two"}, False), "m moves to another room")
    press("d", "d"); eq("D9" in data()[UP], False, "dd clears"); press("Escape"); eq(title(), None, "Esc closes")
    press("/"); g.keyboard.type("five"); press("Enter", "Escape"); eq(g.locator(".page").count(), 0, "Esc leaves search")
    press("/", "Enter", "j", "Enter"); eq(title(), "R5", "j and Enter pick a result"); press("Escape")
    press("r", "r", "Space", "n", "Space", "y"); eq([meta()[K][i]["s"] for i in ("F1", "R1")], [0, 1], "recall by keyboard"); press("Escape", "Escape")
    eq(g.locator(".house").count(), 1, "Esc leaves recall")
    press("?"); eq(g.locator("h1").inner_text(), "Keyboard shortcuts", "help"); press("q")
    press("Control+f", "Meta+k"); eq(P()[0], 3, "browser shortcuts are left alone")
    g.evaluate("document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'კ',code:'KeyK',bubbles:true}))"); eq(P()[0], 4, "Georgian layout")

    # gestures: real touch events, in CSS px
    cdp = g.context.new_cdp_session(g)

    def touch(x, y, dx=0, dy=0, hold=0):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        g.wait_for_timeout(hold)
        for i in range(1, 6) if dx or dy else []:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + dx * i / 5, "y": y + dy * i / 5}]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        g.wait_for_timeout(450)

    # Android's Back reaches the app as a CloseWatcher request
    g.add_init_script("window.CloseWatcher=class extends CloseWatcher{constructor(){super();window.cw=this}destroy(){super.destroy();window.cw=null}}")
    phone_back = lambda: (g.evaluate("window.cw?(window.cw.requestClose(),1):0"), g.wait_for_timeout(80))[0]
    load(v1={K: {"F1": "one", "F2": "two", "F9": "nine"}}, place=place)
    g.wait_for_timeout(300)
    eq(phone_back(), 0, "Back leaves the app when nothing is open")
    touch(500, 200, dx=-120); tap("Search"); eq(g.locator(".page").count(), 1, "a tap right after a swipe counts"); phone_back(); eq(P()[3], 1, "swipe to the next building"); touch(450, 200, dx=120); eq(P()[3], 0, "and back")
    touch(500, 100, dy=120); eq(g.locator('input[aria-label="Search loci"]').count(), 1, "swipe down searches"); phone_back()
    touch(500, 250, dy=-120); eq(g.locator("h1").inner_text(), "Recall", "swipe up opens Recall"); phone_back(); eq(g.locator(".house").count(), 1, "Back closes a page")
    box = g.locator('[aria-label^="Room 1"]').bounding_box(); touch(box["x"] + 5, box["y"] + 20, dx=box["width"] * 4); eq(P()[2], 5, "slide along the rooms")
    g.locator('[aria-label^="Room 0"]').tap(); g.wait_for_timeout(500)
    at = lambda i: (lambda b: (b["x"] + b["width"] / 2, b["y"] + b["height"] / 2))(g.locator(f'[data-id="{i}"]').bounding_box())
    touch(*at("F1"), hold=600); assert "Moving: one" in g.locator("main").inner_text()
    touch(*at("F5")); eq(data()[K], {"F5": "one", "F2": "two", "F9": "nine"}, "hold picks up, tap puts down"); eq(title(), "F5", "opens where it landed")
    touch(700, 60, dx=-120); eq(title(), "F6", "swipe to the next locus"); touch(600, 60, dx=120); touch(600, 60, dx=120); eq(title(), "F4", "and back")
    g.locator("#locus-input").fill("draft"); touch(600, 60, dx=120); eq((title(), g.locator("#locus-input").input_value()), ("F4", "draft"), "swiping never loses text")
    touch(*at("F2"), hold=600); eq(title(), "F4", "nor does holding another locus")
    g.locator("#locus-input").fill("draft 2"); phone_back(); eq(title(), "F4", "Back warns first"); phone_back(); eq((title(), "F4" in data()[K]), (None, False), "then discards")
    locus("F2"); touch(600, 40, dy=120); eq(title(), None, "swipe down closes")
    touch(*at("F2"), hold=600); phone_back(); eq((g.get_by_text("Moving").count(), data()[K]["F2"]), (0, "two"), "Back cancels a move")
    tap("Recall"); tap("This room: 3")
    card = lambda dx: touch(650, 270, dx=dx)
    card(120); eq(meta().get(K, {}), {}, "no grading by swipe before checking")
    touch(650, 270); touch(410, 270, dx=120); touch(650, 270); card(-120)  # the first swipe starts on the answer text
    eq([meta()[K][i]["s"] for i in ("F2", "F5")], [1, 0], "swipe right got it, left missed"); phone_back(); phone_back(); eq(g.locator(".house").count(), 1, "Back stops, then leaves recall")
    tap("Settings"); tap("Gestures"); eq(g.locator("h1").inner_text(), "Gestures", "gesture list"); phone_back()

    # full storage: nothing half-written
    load(v1={K: {"F1": "a"}}, place=place)
    g.evaluate("() => { Storage.prototype.setItem = () => { throw 1 } }")
    tap("Recall"); tap("This room: 1"); tap("What is here? Tap to check"); tap("Got it")
    assert "Not saved" in g.locator("main").inner_text()
    eq(meta(), {}, "full storage is reported")

    eq(errors, [], "no page errors")
    b.close()
print("all good")
