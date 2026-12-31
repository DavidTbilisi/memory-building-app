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
    press("4", "g", "7", "2"); eq(P(), [7, 2, 4, 0], "g72 goes to level 7, domain 2, same room"); press("5"); eq(P(), [7, 2, 5, 0], "then a digit is a room")
    scene = lambda: g.locator(".scene").inner_text(); eq(scene(), "King Arthur nailing a ladder", "the address is a scene")
    press("g", "3", "4", "2"); eq((P(), scene()), ([3, 4, 2, 0], "Moses ripping a net"), "level is the person, domain the action, room the object")
    press("g", "0", "0", "0"); eq((P(), scene()), ([0, 0, 0, 0], "Socrates sawing a sword"), "all three count from 0"); press("g", "7", "2", "5")
    press("g", "3", "l", "6"); eq(P(), [7, 3, 6, 0], "another key drops a half-typed jump")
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

    # index: building, level, domain and room are the four digits, two charts turn them into words
    load(v1={K: {"F1": "one"}, "1-3-4-2": {"F1": "owl", "F2": "moon rain"}}, place=place)
    chip = lambda: g.locator(".index").get_attribute("aria-label")
    eq(chip(), "Index 0390: Moonlight, base", "a room has a number and two words")
    g.locator(".index").tap(); eq(g.locator('.peg[aria-label*="has loci"]').all_inner_texts(), ["Moonlight", "Moan"], "chart of buildings and levels")
    tap("Building 1, level 3: Moan", False); eq((g.locator("h1").inner_text(), g.locator('.peg[aria-label*="has loci"]').all_inner_texts()), ("Moan", ["rain"]), "then domains and rooms")
    tap("Domain 4, room 2: rain", False); eq((P(), chip()), ([3, 4, 2, 1], "Index 1342: Moan, rain"), "two words lead to a room")
    def find(q):
        load(v1={"1-3-4-2": {"F1": "owl", "F2": "moon rain"}}, place=place)
        tap("Search"); g.get_by_label("Search loci").fill(q); g.wait_for_timeout(60)
        return g.locator(".page [role=status]").inner_text(), g.locator(".hit").count()
    for q, want in (("0578", [5, 7, 8, 0]), ("Moan, rain", [3, 4, 2, 1]), ("cafe lightning", [5, 7, 8, 0]), ("saw", [0, 0, 0, 0]), ("fog", [0, 8, 7, 0])):
        eq(find(q), ("1 room", 1), "search " + q); g.locator(".hit").tap(); eq(P(), want, "goes to the room")
    eq(find("6000"), ("No match", 0), "no building 6 yet"); eq(find("moon rain"), ("1 found", 1), "other words still find loci")
    load(custom={"b": ["Zoo"], "d": ["Ten"]}, place={"lv": 3, "dm": 1, "rm": 1, "bd": 6}); eq(chip(), "Index 6311: Monkey, dad", "an added building gets the next row")
    press("x"); eq(g.locator(".page h1").inner_text(), "Index", "x opens the index"); press("Escape")
    load(custom={"b": [], "d": ["Ten"]}, place={"lv": 3, "dm": 10, "rm": 1, "bd": 0}); eq(g.locator(".index").count(), 0, "no index past ten domains")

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

    # the text of a locus
    LONG = "\n".join(f"line {i} of a long text" for i in range(80)) + "\n"
    note = g.locator("#locus-note")
    hide = lambda: g.evaluate("()=>{Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'));delete document.hidden}")
    load(v1={K: {"F1": "one", "F2": "two"}}, place=place, meta={K: {"F1": {"s": 1, "d": today + 3}}})
    locus("F1"); note.fill(LONG); tap("Save")
    eq((data()[K]["F1"], meta()[K]["F1"]), ("one", {"s": 1, "d": today + 3, "n": LONG}), "text is saved beside the title")
    eq((label("F1"), "long text" in g.locator(".cube").inner_text()), ("Locus F1: one", False), "the cube shows only the title")
    g.reload(); g.wait_for_timeout(300); locus("F1"); eq(note.input_value(), LONG, "text survives a reload")
    nb = note.bounding_box(); mid = (nb["x"] + nb["width"] / 2, nb["y"] + nb["height"] / 2)
    touch(*mid, dy=-80); eq((note.evaluate("e=>e.scrollTop>50"), title()), (True, "F1"), "a finger scrolls the text")
    touch(*mid, dx=-150); eq((title(), note.input_value(), note.evaluate("e=>e.scrollTop")), ("F2", "", 0), "swiping the text opens the next locus, at its top")
    note.fill("draft"); locus("F1"); eq((title(), note.input_value()), ("F2", "draft"), "tapping another locus keeps unsaved text")
    g.locator('[aria-label^="Room 1"]').tap(); eq((title(), P()[2]), ("F2", 0), "so does tapping another room")
    g.locator("#locus-input").fill(""); tap("Save"); eq((g.get_by_role("alert").inner_text(), data()[K]["F2"]), ("Write a title first", "two"), "a text needs a title")
    g.locator("#locus-input").fill("two"); hide(); eq((meta()[K]["F2"], title()), ({"n": "draft"}, "F2"), "hiding the app saves the text")
    note.fill("draft 2"); tap("Move"); locus("F1")
    eq((data()[K], meta()[K]["F1"], meta()[K]["F2"]["n"] == LONG), ({"F1": "two", "F2": "one"}, {"n": "draft 2"}, True), "a swap carries both texts")
    tap("Clear"); assert "deletes the text too" in g.get_by_role("alert").inner_text(); eq("F1" in data()[K], True, "clear asks first")
    tap("Clear"); eq(("F1" in data()[K], "F1" in meta()[K], note.input_value()), (False, False, ""), "then clears"); tap("Close")
    locus("F2"); note.fill("  "); tap("Save"); eq(meta()[K]["F2"], {"s": 1, "d": today + 3}, "an emptied text is gone, the date stays")
    press("Shift+F", "2", "t"); g.keyboard.type("by keyboard hjkl"); press("Control+Enter"); eq(meta()[K]["F2"]["n"], "by keyboard hjkl", "t writes the text")

    # with the phone's keyboard up, the text and Save fill what is left of the screen
    locus("F2"); note.fill(LONG); note.evaluate("e=>{e.blur();e.scrollTop=2000}")
    g.evaluate("()=>{window.kb=70;Object.defineProperty(visualViewport,'height',{get:()=>window.kb,configurable:true})}")
    touch(*mid); g.wait_for_timeout(100)
    nb, sb = note.bounding_box(), g.locator(".save-note").bounding_box()
    eq([x["y"] >= -1 and x["y"] + x["height"] <= 71 for x in (nb, sb)], [True, True], "text and Save stay above the keyboard")
    eq(note.evaluate("e=>e.scrollTop>1900&&e.scrollTop<3000"), True, "at the line that was tapped")
    g.locator(".save-note").tap(); g.wait_for_timeout(100); eq((title(), meta()[K]["F2"]["n"] == LONG), (None, True), "Save works there")
    g.evaluate("()=>{delete visualViewport.height;window.dispatchEvent(new Event('resize'))}"); eq(g.locator(".typing").count(), 0, "and the layout goes back")

    # backup and restore
    tap("Settings"); g.evaluate("navigator.canShare=undefined")
    with g.expect_download() as d:
        tap("Backup")
    d.value.save_as(path)
    load(v1={K: {"F2": "one"}}, place=place, meta={K: {"F2": {"n": "other"}}})
    tap("Settings"); g.locator("input[type=file]").set_input_files(path); g.get_by_text("Restored 1 loci").wait_for()
    eq(meta()[K]["F2"], {"s": 1, "d": today + 3, "n": LONG}, "restore brings back the text")
    old = {"app": "memory-building", "version": 1, "data": {K: {"F2": "renamed"}}, "meta": {K: {"F2": {"s": 4, "d": 9, "n": 5}}}}
    g.locator("input[type=file]").set_input_files({"name": "o.json", "mimeType": "application/json", "buffer": json.dumps(old).encode()}); g.wait_for_timeout(300)
    eq((data()[K]["F2"], meta()[K]["F2"]), ("renamed", {"s": 4, "d": 9, "n": LONG}), "a backup without texts deletes none")

    # full storage: nothing half-written
    load(v1={K: {"F1": "a"}}, place=place)
    g.evaluate("() => { Storage.prototype.setItem = () => { throw 1 } }")
    tap("Recall"); tap("This room: 1"); tap("What is here? Tap to check"); tap("Got it")
    assert "Not saved" in g.locator("main").inner_text()
    eq(meta(), {}, "full storage is reported")

    # Google Drive sync: two devices and a fake Drive
    import re, urllib.parse
    HTML = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    assert len(re.findall(r'var CLIENT = "[^"]*";', HTML)) == 1
    drive, state = {}, {"n": 0, "deny": False, "fail": False, "race": None, "email": "me@example.com"}

    def put(name, body):
        state["n"] += 1
        drive[f"id{state['n']}"] = {"name": name, "body": body, "version": "1", "createdTime": "2020-01-01T00:00:00.000Z"}

    def google(r):
        q = r.request
        u = urllib.parse.urlparse(q.url)
        args = dict(urllib.parse.parse_qsl(u.query))
        cors = {"access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*"}
        if q.method == "OPTIONS":
            return r.fulfill(status=204, headers=cors)
        if state["fail"]:
            return r.fulfill(status=500, headers=cors)
        assert q.headers["authorization"] == "Bearer tok"
        send = lambda x: r.fulfill(status=200, headers=cors, content_type="application/json", body=x if isinstance(x, str) else json.dumps(x))
        fid = u.path.rsplit("/", 1)[-1]
        if u.path.endswith("/about"):
            return send({"user": {"emailAddress": state["email"]}})
        if q.method == "GET" and fid == "files":
            return send({"files": [{"id": i, **{k: f[k] for k in ("name", "version", "createdTime")}} for i, f in drive.items()]})
        if q.method == "GET" and args.get("alt") == "media":
            return send(drive[fid]["body"])
        if q.method == "GET":
            if state["race"]:
                hit, state["race"] = state["race"], None
                hit()
            return send({"version": drive[fid]["version"]})
        if q.method == "DELETE":
            del drive[fid]
            return r.fulfill(status=204, headers=cors)
        body = q.post_data_buffer.decode()
        if q.method == "PATCH":
            drive[fid].update(body=body, version=str(int(drive[fid]["version"]) + 1))
        else:
            parts = [x.split("\r\n\r\n", 1)[1].rsplit("\r\n", 1)[0] for x in body.split("--" + q.headers["content-type"].split("boundary=")[1])[1:-1]]
            meta_part = json.loads(parts[0])
            assert meta_part["parents"] == ["appDataFolder"]
            put(meta_part["name"], parts[1])
        send({})

    def signin(r):
        a = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(r.request.url).query))
        assert (a["client_id"], a["response_type"], a["redirect_uri"]) == ("test-client", "token", URL), a
        back = {"error": "access_denied", "state": a["state"]} if state["deny"] else {"access_token": "tok", "expires_in": "3599", "scope": a["scope"], "state": a["state"]}
        # a script, not a 302: Playwright doesn't route the request after a redirect
        r.fulfill(content_type="text/html", body="<script>location.replace(" + json.dumps(a["redirect_uri"] + "#" + urllib.parse.urlencode(back)) + ")</script>")

    class Device:
        def __init__(self, **store):
            self.c = b.new_context(viewport={"width": 914, "height": 411}, has_touch=True, is_mobile=True, service_workers="block")
            self.c.route(re.compile("^" + re.escape(URL) + "(#.*)?$"), lambda r: r.fulfill(content_type="text/html", body=re.sub(r'var CLIENT = "[^"]*";', 'var CLIENT = "test-client";', HTML)))
            self.c.route("https://www.googleapis.com/**", google)
            self.c.route("https://accounts.google.com/**", signin)
            self.g = self.page()
            self.put(**store)

        def page(self):
            x = self.c.new_page()
            x.on("pageerror", lambda e: errors.append(str(e)))
            x.goto(URL)
            return x

        def put(self, **store):
            self.g.evaluate("s=>{for(const k in s)localStorage.setItem('memory-building-'+k,JSON.stringify(s[k]))}", store)
            self.g.goto("about:blank")
            self.g.goto(URL)
            self.g.wait_for_timeout(500)

        def get(self, k):
            return json.loads(self.g.evaluate("k=>localStorage.getItem('memory-building-'+k)", k) or "null")

        def tap(self, text):
            self.g.get_by_role("button", name=re.compile(f"^{text}(:|$)")).first.tap()
            self.g.wait_for_timeout(700)

        def sync(self):
            self.g.reload()
            self.g.wait_for_timeout(700)

        def connect(self):
            self.tap("Settings")
            self.tap("Sync with Google")
            self.g.wait_for_timeout(500)

    cloud = lambda: json.loads(next(f["body"] for f in drive.values() if f["name"] == "memory-building.json"))
    both = lambda: (A.get("v1"), B.get("v1"))
    R0, R1 = "0-0-0-0", "1-2-3-4"

    A = Device(v1={R0: {"F1": "one", "F2": "two", "F3": "three"}}, meta={R0: {"F1": {"s": 1, "d": 10, "r": {"rt1": 0}}}}, routes={"rt1": "Speech"})
    state["deny"] = True
    A.connect(); eq((A.get("sync"), drive), (None, {}), "cancelled sign-in changes nothing")
    state["deny"] = False
    A.connect()
    eq((len(cloud()["loci"]), A.get("dirty"), A.get("sync")["email"], "#" in A.g.url), (3, 0, "me@example.com", False), "first sync uploads, and the token leaves the address bar")

    B = Device(v1={R0: {"F2": "\u2b50 two", "F4": "four"}}); B.connect()
    eq(B.get("v1")[R0], {"F1": "one", "F2": "\u2b50 two", "F3": "three", "F4": "four"}, "a second device joins without losing anything")
    eq((B.get("meta")[R0]["F1"], B.get("routes")), ({"s": 1, "d": 10, "r": {"rt1": 0}}, {"rt1": "Speech"}), "review dates and routes arrive")
    A.sync(); eq(*both(), "both devices match")

    A.put(v1={R0: {"F1": "one A", "F2": "\u2b50 two", "F4": "four"}, R1: {"U1": "new A"}}); B.put(v1={R0: {"F1": "one B", "F2": "two B", "F3": "three", "F4": "four"}})
    A.sync(); B.sync(); A.sync()
    eq(A.get("v1"), {R0: {"F1": "one A / one B", "F2": "two B", "F4": "four"}, R1: {"U1": "new A"}}, "edits merge, a delete travels, a clash keeps both texts")
    eq(*both(), "both devices match again")

    A.put(meta={R0: {"F1": {"s": 0, "d": 11}, "F4": {"s": 1, "d": 20}}}); B.put(meta={R0: {"F1": {"s": 2, "d": 17}}})
    A.sync(); B.sync(); A.sync()
    eq((A.get("meta"), B.get("meta")), ({R0: {"F1": {"s": 0, "d": 11}, "F4": {"s": 1, "d": 20}}},) * 2, "a miss on one device beats a success on the other")

    # delete against edit, and against a mere review
    A.put(v1={R1: {"U1": "new A"}}, meta={})
    B.g.evaluate("localStorage.setItem('memory-building-v1', JSON.stringify({'0-0-0-0':{F1:'one A / one B',F2:'two edited',F4:'four'},'1-2-3-4':{U1:'new A'}})); localStorage.setItem('memory-building-meta', JSON.stringify({'0-0-0-0':{F1:{s:0,d:11},F4:{s:2,d:30}}}))")
    B.sync(); A.sync()
    eq(A.get("v1"), {R0: {"F2": "two edited"}, R1: {"U1": "new A"}}, "an edit survives a delete elsewhere, a review does not")
    B.sync(); eq(*both(), "and both agree")

    # added buildings and domains have different indexes on each device
    A.put(custom={"b": ["Work", "Home"], "d": []}, v1={**A.get("v1"), "6-0-0-0": {"F1": "at work"}, "7-0-0-0": {"F1": "at home"}})
    B.put(custom={"b": ["home"], "d": ["Garden"]}, v1={**B.get("v1"), "6-0-10-0": {"F2": "roses"}})
    A.sync(); B.sync(); A.sync()
    eq((A.get("custom"), B.get("custom")), ({"b": ["Work", "Home"], "d": ["Garden"]}, {"b": ["Home", "Work"], "d": ["Garden"]}), "added buildings match by name")
    eq((A.get("v1")["7-0-10-0"], B.get("v1")["6-0-10-0"], B.get("v1")["7-0-0-0"]), ({"F2": "roses"}, {"F2": "roses"}, {"F1": "at work"}), "their loci follow")

    # photos
    A.g.evaluate("()=>new Promise(r=>{const q=indexedDB.open('memory-building',1);q.onsuccess=()=>{const t=q.result.transaction('photos','readwrite');t.objectStore('photos').put('data:image/jpeg;base64,AAAA','pic1');t.oncomplete=()=>{q.result.close();r()}}})")
    A.put(meta={R1: {"U1": {"p": "pic1"}}}); A.sync(); B.sync()
    eq(B.g.evaluate("()=>new Promise(r=>{const q=indexedDB.open('memory-building',1);q.onsuccess=()=>{const t=q.result.transaction('photos').objectStore('photos').get('pic1');t.onsuccess=()=>{q.result.close();r(t.result)}}})"), "data:image/jpeg;base64,AAAA", "photos travel")
    B.put(meta={}); B.sync(); eq([f["name"] for f in drive.values()], ["memory-building.json"], "an unused photo leaves Drive"); A.sync()

    # texts
    U1 = lambda n, **x: {R1: {"U1": {"n": n, **x}}}
    A.put(meta=U1("a long\ntext")); A.sync(); B.sync(); eq((B.get("meta"), cloud()["sync"]), (U1("a long\ntext"), 2), "texts travel, and older apps are kept out")
    A.put(meta=U1("a long\ntext, A")); B.put(meta=U1("B, a long\ntext", d=40)); A.sync(); B.sync(); A.sync()
    eq((A.get("meta"), B.get("meta")), (U1("a long\ntext, A\n\n---\n\nB, a long\ntext", d=40),) * 2, "a clash keeps both texts")
    A.put(meta=U1("short")); A.sync(); B.sync(); eq(B.get("meta"), U1("short"), "a rewrite on one device replaces the text")
    keep = A.get("v1"); gone = {k: v for k, v in keep.items() if k != R1}
    A.put(v1=gone, meta={}); B.put(meta=U1("written meanwhile")); A.sync(); B.sync(); A.sync()
    eq((A.get("v1"), A.get("meta")), (keep, U1("written meanwhile")), "a text written elsewhere survives a delete")
    A.put(meta={}); A.sync(); B.sync(); eq(B.get("meta"), {}, "deleting a text travels"); A.sync(); B.sync()  # no sync left waiting

    # nothing is wiped by lost storage, another account, a broken file or a failed request
    full = A.get("v1")
    A.g.evaluate("localStorage.removeItem('memory-building-v1')"); A.sync(); A.sync()
    eq(A.get("v1"), full, "lost loci come back instead of being deleted everywhere")
    mine, drive_me = dict(drive), cloud()
    drive.clear(); A.sync(); eq((A.get("v1"), len(drive)), (full, 1), "an empty Drive is filled, not obeyed")
    drive.clear(); put("memory-building.json", json.dumps({**drive_me, "id": "other", "loci": {}})); A.sync()
    eq((A.get("v1"), len(cloud()["loci"])), (full, len(drive_me["loci"])), "someone else's history deletes nothing")
    drive[next(iter(drive))]["body"] = "{broken"; A.sync()
    eq((A.get("v1"), next(iter(drive.values()))["body"]), (full, "{broken"), "a broken file is neither used nor overwritten")
    eq(A.g.get_by_role("button", name="Sync", exact=True).count(), 1, "the trouble shows in the bar")
    drive.clear(); drive.update(mine)
    for f in drive.values(): f["body"] = json.dumps(drive_me)
    state["fail"] = True; A.sync(); eq(A.get("v1"), full, "a failing Drive changes nothing"); state["fail"] = False
    A.sync(); B.sync(); A.sync()

    # another device writes while this one is syncing
    def rival():
        x = cloud(); x["loci"]["0\t0\t0\t0\tD9"] = {"t": "rival"}
        f = next(iter(drive.values())); f.update(body=json.dumps(x), version=str(int(f["version"]) + 1))
    state["race"] = rival
    A.put(v1={**A.get("v1"), "0-0-0-1": {"F1": "mine"}}); A.sync()
    eq((A.get("v1")[R0]["D9"], cloud()["loci"]["0\t0\t0\t1\tF1"]), ("rival", {"t": "mine"}), "a write in between is merged, not lost")

    # typing in the app syncs by itself
    A.g.locator('.locus[aria-label^="Locus F5"]').dispatch_event("click"); A.g.locator("#locus-input").fill("typed"); A.tap("Save")
    if A.g.locator("#locus-input").count(): A.g.keyboard.press("Escape"); A.g.keyboard.press("Escape")
    A.g.wait_for_timeout(11000)
    eq([v["t"] for v in cloud()["loci"].values() if v["t"] == "typed"], ["typed"], "a saved locus uploads by itself")

    # a second window that is out of date must not write over the first
    w2 = A.page(); w2.wait_for_timeout(500)
    w2.evaluate("localStorage.setItem('memory-building-v1', JSON.stringify({'0-0-0-0':{F1:'from window 2'}}))")
    A.g.wait_for_timeout(900)
    eq(A.get("v1"), {R0: {"F1": "from window 2"}}, "an out-of-date window reloads"); w2.close()

    # the hour is over: one tap signs in again
    A.g.evaluate("localStorage.setItem('memory-building-token', JSON.stringify({t:'tok',exp:1}))"); A.sync()
    A.tap("Sync"); A.g.wait_for_timeout(600); eq((A.get("token")["exp"] > 1, A.g.get_by_role("button", name="Sync", exact=True).count()), (True, 0), "an expired sign-in takes one tap")
    A.tap("Settings"); A.tap("Sign out"); eq((A.get("sync"), A.get("token"), len(drive)), (None, None, 1), "signing out keeps the loci and the copy in Drive")
    A.g.goto("about:blank"); A.g.goto(URL + "#access_token=evil&state=x&scope=y&expires_in=9"); A.g.wait_for_timeout(300); eq(A.get("token"), None, "a sign-in this app didn't start is ignored")

    eq(errors, [], "no page errors")
    b.close()
print("all good")
