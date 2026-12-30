"""Browser checks for the hand signs, with a fake camera, fake hands and a fake voice.
Run: python3 tests/hands.py. The parts run at the same time; name one to run only that."""
import functools, http.server, json, os, re, subprocess, sys, threading
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def eq(got, want, what):
    assert got == want, f"{what}: got {got!r}, want {want!r}"
    print("ok", what)


# window.H = [[x, y, shape, size], ...]: hands in the mirrored picture (0 to 1), the size in picture heights
FAKE = """()=>{window.H=[];window.loads=0;window.heard=[];
const gum=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
navigator.mediaDevices.getUserMedia=c=>gum(c).then(s=>window.cam=s);
speechSynthesis.getVoices=()=>window.voices||[{lang:'en-US',localService:true}];
speechSynthesis.speak=u=>heard.push(u.text);
window.SpeechSynthesisUtterance=class{constructor(t){this.text=t}};
const BITS={fist:'00000',index:'01000',two:'01100',three:'01110',four:'01111',open:'11111',L:'11000',seven:'11100',eight:'11110',up:'10000',down:'10000',side:'10000',pinch:'01111',none:'00010'};
const world=s=>{const b=BITS[s],p=Array.from({length:21},()=>({x:0,y:-.08,z:0}));p[0].y=0;p[17]={x:-.03,y:-.07,z:0};
  [8,12,16,20].forEach((t,i)=>{p[t-2].y=-.12;p[t].y=b[i+1]==='1'?-.17:-.05});
  p[4]=s==='pinch'?{x:.01,y:-.17,z:0}:b[0]==='1'?{x:.08,y:-.05,z:0}:{x:0,y:-.05,z:0};return p};
const picture=(x,y,s,k)=>Array.from({length:21},(_,i)=>({x:1-x,y:y+(i===0?k:i===4?(s==='up'?-k:s==='down'?k:0):0),z:0}));
hands.load=()=>{loads++;return window.broken?Promise.reject(1):Promise.resolve({detect:async()=>{if(window.bad>0){bad--;throw 1}return {
  landmarks:H.map(h=>picture(h[0],h[1],h[2],h[3]||.2)),worldLandmarks:H.map(h=>world(h[2]))}}})}}"""
STEP = {"left": (-.18, 0), "right": (.18, 0), "up": (0, -.24), "down": (0, .24), "in": (0, 0), "out": (0, 0)}
LONG = "long\n" * 90
ROOM = {f"{w}{n}": f"{w}{n} text" for w in "FBLRUD" for n in range(1, 10) if (w, n) != ("F", 9)}


class App:
    def __init__(self, p, **store):
        self.errors, self.asked = [], []
        self.b = p.chromium.launch(args=["--host-resolver-rules=MAP fonts.googleapis.com ~NOTFOUND",  # a slow connection must not fail a check
                                          "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
        self.g = self.b.new_context(viewport={"width": 914, "height": 411}, has_touch=True, is_mobile=True, service_workers="block").new_page()
        self.g.on("pageerror", lambda e: self.errors.append(str(e)))
        self.g.on("request", lambda r: self.asked.append(r.url))
        self.g.goto(URL)
        self.load(**store)
        self.button = self.g.get_by_role("button", name="Move with your hand")

    def load(self, **store):
        self.g.evaluate("s=>{localStorage.clear();for(const k in s)localStorage.setItem('memory-building-'+k,JSON.stringify(s[k]))}", {"dirty": 0, **store})
        self.g.reload(); self.g.wait_for_timeout(300); self.g.evaluate(FAKE)

    def start(self):
        self.button.tap(); self.g.wait_for_timeout(400)

    def hands(self, *h, ms=0):
        self.g.evaluate("h=>{H=h}", [list(x) for x in h]); self.g.wait_for_timeout(ms)

    def sign(self, key):
        """makes the sign and takes the hands away; returns what was said"""
        self.g.evaluate("heard.length=0")
        if "+" in key:
            a, b = key.split("+"); self.hands([.25, .5, a], [.75, .5, b], ms=1150)
        elif "-" in key:
            s, d = key.split("-"); self.hands([.5, .5, s], ms=500)
            x, y = STEP[d]; self.hands([.5 + x, .5 + y, s, {"in": .3, "out": .13}.get(d, .2)], ms=300)
        else:
            self.hands([.5, .5, key], ms=1150)
        self.hands(ms=250)
        return " | ".join(self.g.evaluate("heard"))

    def get(self, k):
        return json.loads(self.g.evaluate("k=>localStorage.getItem('memory-building-'+k)", k) or "{}")

    def eye(self):
        t = self.g.locator(".wall").first.get_attribute("style")
        n = lambda k: [float(x) for x in re.search(k + r"\(([^)]*)\)", t)[1].replace("px", "").replace("deg", "").split(",")]
        return [round(n("rotateY")[0]) % 360, round(n("rotateX")[0]), round(n("translateZ")[0]), [round(-x) + 0 for x in n("translate3d")]]

    live = lambda self: self.g.evaluate("cam.getTracks()[0].readyState")
    count = lambda self, css: self.g.locator(css).count()

    def end(self):
        eq(self.errors, [], "no page errors"); self.b.close()


def walk(p):
    a = App(p, v1={"0-0-0-0": ROOM}); s = a.sign
    eq([u for u in a.asked if "mediapipe" in u], [], "nothing is downloaded until it is asked for")
    a.start(); eq(a.live(), "live", "camera on")
    a.hands([.5, .5, "open"], ms=1500); eq(a.eye(), [0, 0, 0, [0, 0, 0]], "a still open hand does nothing"); a.hands(ms=200)
    eq(s("open-right"), "Right wall, 5: R5 text", "turn right, and hear where"); a.g.wait_for_timeout(700); eq(a.eye()[:2], [90, 0], "the view turns too")
    s("open-up"); eq(s("open-left"), "No further. Ceiling", "the ceiling has no sides"); eq(s("open-down"), "Right wall, 5: R5 text", "down ends at the same wall")
    eq(s("open-left"), "Front wall, 5: F5 text", "turn left")
    eq([s("open-in"), s("open-in"), s("open-in"), s("open-in")], ["Step 1", "Step 2", "Step 3", "No further"], "three steps to the wall")
    a.g.wait_for_timeout(800); eq(a.eye(), [0, 0, 760, [0, 0, -250]], "right in front of the spot")
    eq(s("index-right"), "6: F6 text", "one finger moves to the next spot"); a.g.wait_for_timeout(800); eq(a.eye()[3], [360, 0, -250], "and the eye goes with it")
    eq(s("index-right"), "Edge", "edge of the wall"); eq(s("index-down"), "9, empty", "an empty spot"); eq(s("open-out"), "Step 2", "step back")
    # one finger: a grid of nine in the camera picture, around the finger. A cell is 0.18 of the picture high, 0.135 wide
    spot = lambda: a.g.evaluate("hands.spot")
    under = lambda: a.g.evaluate("""()=>{const d=document.querySelector('.hand-pic').getBoundingClientRect(),x=d.x+d.width*H[0][0],y=d.y+d.height*H[0][1];
      return [...document.querySelectorAll('.hand-nine span')].filter(c=>{const r=c.getBoundingClientRect();return x>r.x&&x<r.right&&y>r.y&&y<r.bottom}).map(c=>c.textContent+(c.style.boxShadow==='none'?'':' lit')).join()}""")
    a.hands([.6, .5, "index"], ms=500); eq((spot(), under(), a.count(".beside")), ("F9", "9 lit", 1), "one finger shows the grid, large, with the finger in the current spot")
    a.hands([.6 - .135, .5, "index"], ms=1500); eq((spot(), under()), ("F8", "8 lit"), "the cell under the finger is the spot, and resting there does not repeat")
    a.hands([.6 - .27, .5 - .36, "index"], ms=1500); eq((spot(), under()), ("F1", "1 lit"), "across the grid")
    a.hands([.6 - .135, .5, "index"], ms=1200); eq((spot(), under()), ("F8", "8 lit"), "and back")
    a.hands(ms=200); eq((a.count(".hand-nine"), a.count(".beside")), (0, 0), "no finger, no grid")
    ink = lambda x: a.g.evaluate("x=>[...document.querySelector('.hand-pic canvas').getContext('2d').getImageData(x*640,240,1,1).data].join()", x)
    a.hands([.25, .5, "fist"], [.75, .5, "open"], ms=300); eq((ink(.25), ink(.75)), ("140,240,255,255", "255,226,154,255"), "both hands are drawn: folded fingers blue, the others yellow")
    a.hands(ms=300); eq((ink(.25), ink(.75)), ("0,0,0,0",) * 2, "and gone with the hands")
    a.hands([.5, .5, "none"], ms=1200); a.hands(ms=100); eq(a.g.evaluate("hands.spot"), "F8", "other shapes mean nothing")

    # the walk: out of the room, a window, a door. at() puts the finger on a part of the building
    at = lambda x, y, n, rows, ms=900: a.hands([.5 + ((x + .5) / n - .5) * .6, .45 + ((y + .5) / rows - .5) * .6, "index"], ms=ms)
    title = lambda: a.g.locator(".hand-title").inner_text()
    a.load(v1={"0-3-2-4": {"F5": "x"}}); a.start()
    eq((s("open-out"), title()), ("Outside Core. Point at a window", "Level 0, Career / Mission"), "a step back from the whole room is the street")
    at(2, 6, 10, 10); eq((title(), a.g.evaluate("hands.said")), (a.g.evaluate("hands.said"), title()), "the window under the finger is lit and named"); eq(title()[:9], "Level 3, ", "the right floor")
    name = title(); at(2, 7.3, 10, 10, 100); a.hands([.5, .5, "pinch"], ms=1000); a.hands(ms=200)
    eq((a.g.evaluate("hands.said"), a.get("place")["lv"], a.get("place")["dm"]), (name + ". Point at a door", 3, 2), "a pinch goes in where the voice said, not where the finger slipped")
    at(4, 5, 10, 10); eq(title(), "Room 4", "a door"); eq((s("pinch"), a.count(".hand-sheet"), a.get("place")["rm"]), ("Room 4, 1 filled", 0, 4), "in the room")
    s("open-out"); eq((s("open-right"), s("two+two"), s("fist"), a.count(".hand-sheet")), ("Strategic", "Pinch to go in, fist to go back", "Room 4, 0 filled", 0), "the next building, and back in")
    s("open-out"); s("open-in"); eq((s("fist"), a.count(".hand-walk span")), ("Outside", 100), "back from the doors"); a.g.locator(".hand-sheet").tap(); a.g.wait_for_timeout(100); eq(a.count(".hand-sheet"), 0, "a tap ends the walk")

    a.load(v1={"0-0-0-0": {"F5": "x"}}, custom={"b": ["Mine"], "d": ["Extra"]}); a.start()
    eq([s("two-right"), s("two-left"), s("two-left")], ["Room 1, 0 filled", "Room 0, 1 filled", "No further. Room 0, 1 filled"], "two fingers: rooms")
    eq([s("three-right"), s("four-up"), s("four-right"), s("four-left")], ["Domain 1, Wealth / Money", "Level 1, Tagged Node", "Strategic", "Core"], "three: domains, four: levels and buildings")
    eq([s("two+seven"), s("three+side"), s("four+open"), s("open+three")], ["Room 7, 0 filled", "Domain 5, Family / Friends", "Level 9, Universal Node", "Tactical"], "left hand what, right hand number")
    eq((a.get("place"), s("index+L"), s("two+up")), ({"lv": 9, "dm": 5, "rm": 7, "bd": 2}, "6, empty", "Room 5, 0 filled"), "the numbers land where they say")
    eq([s("four+three"), s("three+side"), s("two+two")], ["Level 3, Functional Node", "Domain 5, Family / Friends", "Travel. Level 3, Functional Node. Domain 5, Family / Friends. Room 2, 0 filled"], "Travel: three signs, then the whole address")
    eq((s("four+three"), s("three+side"), s("L")[:8], s("two+two")), ("Level 3, Functional Node", "Domain 5, Family / Friends", "Tactical", "Room 2, 0 filled"), "a number for where you are is no error, another sign breaks the chain")
    s("four+open"); s("two+side")
    eq([s("open+eight"), s("index+fist")], ["Buildings are 1 to 7", "Spots are 1 to 9"], "numbers that don't exist")
    eq(s("L"), "Tactical. Level 9, Universal Node. Domain 5, Family / Friends. Room 5, 0 filled. Bread, lily. Front wall. 6, empty", "where am I")
    a.end()


def loci(p):
    a = App(p, v1={"0-0-0-0": {"F5": "five", "F6": "six"}}, meta={"0-0-0-0": {"F6": {"n": LONG}}}); s = a.sign; a.start()
    data = lambda: a.get("v1").get("0-0-0-0")
    eq((s("pinch"), a.count("#locus-input")), ("5: five", 1), "a pinch opens the spot and reads it")
    eq(s("index-right").startswith("6: six"), True, "next spot, still open"); assert "long" in s("pinch"); print("ok its text is read too")
    note = a.g.locator("#locus-note"); a.hands([.5, .95, "open"], ms=700); a.hands(ms=100); eq(note.evaluate("e=>e.scrollTop>100"), True, "an open hand scrolls a text")
    note.fill("short"); assert "Not saved yet" in s("two-right"); eq((a.count("#locus-note"), a.get("place")["rm"]), (1, 0), "no sign loses unsaved text")
    assert "Not saved yet" in s("fist"); eq((s("up"), a.get("meta")["0-0-0-0"]["F6"]["n"]), ("Saved", "short"), "thumb up saves")
    s("pinch"); eq((s("fist"), a.count("#locus-note")), ("Closed", 0), "a fist closes")
    assert s("fist+fist").startswith("This deletes 6: six"); eq(data(), {"F5": "five", "F6": "six"}, "clearing asks first")
    s("L"); s("fist+fist"); eq("F6" in data(), True, "and the second time must follow at once")
    eq((s("fist+fist"), data(), a.count("#locus-note")), ("Cleared", {"F5": "five"}, 0), "both fists again clear it, text and all")
    s("index-left"); assert s("pinch+pinch").startswith("Picked up"); s("two-right"); eq(s("pinch"), "Put down at 5: five", "pick up, go, put down")
    eq(a.get("v1").get("0-0-0-1"), {"F5": "five"}, "it is in the other room"); s("fist")
    eq((s("down+down"), a.get("muted"), s("L"), s("up+up")), ("", 1, "", "Sound on"), "both thumbs: sound off and on")
    eq((s("fist+two"), a.live(), a.count(".page")), ("Search", "live", 1), "a page opens, the hand still works")
    eq(s("two-right"), "Close the page first, with a fist", "room signs wait"); eq((s("fist"), a.count(".page")), ("Closed", 0), "a fist closes the page")
    s("fist+four"); d = a.g.get_by_role("button", name="Done").bounding_box(); x, y = (d["x"] + d["width"] / 2) / 914, (d["y"] + d["height"] / 2) / 411
    a.hands([.5 + (x * 2 - 1) * .3, .45 + (y * 2 - 1) * .3, "index"], ms=1900); a.hands(ms=100); eq(a.count(".page"), 0, "on a page one finger points and presses")
    a.end()


def recall(p):
    a = App(p, v1={"0-0-0-0": {"F2": "two", "R5": "five"}}); s = a.sign; a.start()
    eq([s("L+L"), a.count(".hand-map"), s("L+L"), a.g.locator(".hand-sheet").inner_text()], ["Map", 1, "Dark. The same gestures work", ""], "map, then dark")
    eq(s("fist+index"), "Recall, 2 in this room. Front wall 2, Core, room 0", "recall starts in the dark")
    eq([s("up"), s("pinch"), s("up")], ["Pinch first, to check", "two", "Right wall 5, Core, room 0"], "check, got it, next")
    eq([s("two-right"), s("pinch"), s("down"), s("up")], ["Not during Recall", "five", "1 of 2 recalled", "Recall finished"], "missed, score, finish")
    eq([a.get("meta")["0-0-0-0"][i]["s"] for i in ("F2", "R5")], [1, 0], "the answers are stored")
    a.g.locator(".hand-sheet").tap(); a.g.wait_for_timeout(100); eq(a.count(".hand-sheet"), 0, "a tap brings the room back")

    # voices that are not on the device would send the text away
    a.g.evaluate("voices=[{lang:'en-US',localService:false}]"); eq((s("open-right"), a.g.locator(".hand-say").inner_text().split("\n")[-1]), ("", "Back wall, 5, empty"), "no online voice, written instead")

    # camera
    a.button.tap(); a.g.wait_for_timeout(150); eq((a.live(), a.count(".hand-view")), ("ended", 0), "switching off frees the camera")
    a.start(); eq((a.g.evaluate("loads"), a.live()), (1, "live"), "hand tracking is loaded once")
    a.g.evaluate("bad=5"); a.g.wait_for_timeout(700); s("L+L"); eq((a.g.evaluate("bad"), a.live(), a.g.evaluate("hands.said")), (0, "live", "Map"), "a few missed pictures change nothing")
    a.g.evaluate("bad=1e9"); a.g.wait_for_timeout(3500); eq((a.g.locator(".hand-say").inner_text(), a.live()), ("Hand tracking stopped working", "ended"), "but it stops when none come"); a.g.evaluate("bad=0"); a.start()
    a.g.evaluate("()=>{Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'));delete document.hidden}")
    a.g.wait_for_timeout(100); eq(a.live(), "ended", "hiding the app switches the camera off")
    a.load(); a.g.evaluate("broken=1"); a.start(); eq((a.g.locator(".hand-say").inner_text(), a.live()), ("Couldn't get hand tracking. Check the connection and try again", "ended"), "a failed download is reported")
    a.g.evaluate("()=>{navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('','NotAllowedError'))}"); a.start()
    assert "blocked" in a.g.locator(".hand-say").inner_text(); eq(a.button.get_attribute("aria-pressed"), "false", "so is a blocked camera")
    a.end()


def practice(p):
    a = App(p, v1={"0-0-0-0": {"F5": "five"}}); a.start()
    drill = lambda: a.g.evaluate("hands.drill&&{key:hands.drill.key,lesson:hands.drill.lesson,stage:hands.drill.stage}")
    score = lambda l: a.get("hands").get(l, 0)
    sheet = lambda: a.g.locator(".hand-sheet").inner_text()

    def solve():
        k = drill(); said = a.sign(k["key"]); a.g.wait_for_timeout(750); return k, said

    assert "Practise" not in sheet() if a.count(".hand-sheet") else True
    said = a.sign("fist+open"); d = drill(); eq(d["stage"], 0, "practice starts concrete")
    eq((a.count(".beside"), "Open hand, " in sheet(), "Open hand, " in said), (1, True, True), "own hand, drawn hand, words and voice")
    k, _ = solve(); eq((score(k["lesson"]), a.get("v1"), a.eye()[0]), (1, {"0-0-0-0": {"F5": "five"}}, 0), "a right answer counts, the room stays as it is")
    k = drill(); assert a.sign("three-left").startswith("That was Previous domain. "); eq((score(k["lesson"]), drill()), (max(0, score(k["lesson"])), k), "a wrong one is explained and asked again")
    a.sign("fist+open"); eq((drill(), a.count(".hand-sheet")), (None, 0), "the same sign ends practice")

    first = ["open-left", "open-right", "open-up", "open-down"]
    a.load(hands={k: 3 for k in first}); a.start(); a.sign("fist+open"); t = sheet()
    eq(("Open hand" in t, "Pictorial" in t, a.count(".beside")), (False, True, 0), "pictorial: what it does, not how")
    a.g.wait_for_timeout(5500); eq("Open hand" in sheet(), True, "a hint after a while"); k, _ = solve(); eq(score(k["lesson"]), 3, "an answer after a hint does not count")
    a.load(hands={k: 6 for k in first}); a.start(); said = a.sign("fist+open"); eq((sheet(), "Turn" in said or "Look" in said, "Open hand" in said), ("", True, False), "abstract: dark, only the name is spoken")
    k, _ = solve(); eq(score(k["lesson"]), 7, "and it counts")
    everything = a.g.evaluate("hands.lessons")
    a.load(hands={**{k: 9 for k in everything}, "two+#": 0}); a.start(); a.g.evaluate("Math.random=()=>.6"); a.sign("fist+open")
    eq((drill()["key"], "Left hand: two fingers. Right hand: " in sheet()), ("two+L", True), "numbers are practised too"); k, _ = solve(); eq(score("two+#"), 1, "with both hands")
    a.g.locator(".hand-sheet").tap(); a.g.wait_for_timeout(100); eq(drill(), None, "a tap ends practice")
    a.end()


def course(p):
    a = App(p)
    drill = lambda: a.g.evaluate("hands.drill&&{key:hands.drill.key,lesson:hands.drill.lesson,stage:hands.drill.stage}")
    score = lambda l: a.get("hands").get(l, 0)
    sheet = lambda: a.g.locator(".hand-sheet").inner_text()

    def solve():
        k = drill(); said = a.sign(k["key"]); a.g.wait_for_timeout(750); return k, said

    everything = a.g.evaluate("hands.lessons")

    # a jutsu: three signs, one answer
    a.load(lessons=["travel"]); a.start(); a.g.evaluate("Math.random=()=>.6"); a.sign("fist+open"); seen = []
    eq("Travel: level 6, domain 6, room 6" in sheet(), True, "the whole trip is named first")
    lit = lambda: a.g.locator(".hand-pics svg").last.evaluate("s=>[...s.querySelectorAll('rect')].flatMap((r,i)=>r.getAttribute('fill')==='#FFE29A'?[i]:[])")
    lamps = []
    for _ in range(3): lamps.append(lit()); seen.append((drill()["key"], score("travel"))); said = a.sign(drill()["key"])
    eq((seen, score("travel"), a.get("place")), ([("four+L", 0), ("three+L", 0), ("two+L", 0)], 1, {"lv": 0, "dm": 0, "rm": 0, "bd": 0}), "it counts once, after the last sign, and nobody has moved")

    eq(lamps, [list(range(31, 41)), [37], [37, 107]], "its picture lights the floor, the window, the room")

    # choosing what to practise
    a.load(hands={"two-left": 9}); a.start()
    tap = lambda n: (a.g.get_by_role("button", name=re.compile("^" + n)).first.tap(), a.g.wait_for_timeout(100))
    chosen = lambda: a.g.evaluate("JSON.parse(localStorage.getItem('memory-building-lessons'))")
    tap("Practise"); eq(sum(a.g.locator(".page section").evaluate_all("s=>s.map(x=>x.querySelectorAll('button').length-1)")), len(everything), "every sign can be chosen, once")
    tap("Rooms"); eq(chosen(), ["two+#", "two-left", "two-right"], "a whole group"); tap("Room by number"); tap("Next room"); tap("Thumb|Yes"); eq(chosen(), ["up", "two-left"], "single signs")
    tap("Start"); seen = set()
    for _ in range(3): seen.add(drill()["key"]); solve()
    eq((seen, a.count(".page")), ({"up", "two-left"}, 0), "only those come up, learned or not")
    a.sign("fist+open"); a.g.reload(); a.g.wait_for_timeout(300); a.g.evaluate(FAKE); a.start(); a.sign("fist+open"); eq(drill()["key"] in seen, True, "the sign starts with the remembered choice")
    a.sign("fist+open"); tap("Practise"); tap("Clear choice"); eq(chosen(), [], "back to all of them"); tap("Close"); eq(a.count(".page"), 0, "and out")
    a.end()


PARTS = {f.__name__: f for f in (walk, loci, recall, practice, course)}
if len(sys.argv) > 1:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    URL = f"http://localhost:{server.server_port}/"
    with sync_playwright() as p:
        PARTS[sys.argv[1]](p)
else:
    runs = [(n, subprocess.Popen([sys.executable, __file__, n], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for n in PARTS]
    for n, r in runs:
        print(f"== {n}\n{r.communicate()[0]}", end="")
    bad = [n for n, r in runs if r.returncode]
    print("FAILED: " + ", ".join(bad) if bad else "all good")
    sys.exit(bool(bad))
