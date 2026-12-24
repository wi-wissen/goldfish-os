"""Looks into a running Marmota Office over Chromium's DevTools protocol (VM
test, checks 21 and 30).

Marmota Office must have been started with --remote-debugging-port=9222. The
probe runs outside its sandbox, as the account whose Marmota Office runs, and
needs nothing but Python. Every command waits up to 90 seconds until the
document of the editor is open.

    marmota-probe.py pages
        For a text: prints the number of pages, then the first line of every
        page, one per line. Two texts have the same page breaks if the output
        is the same.
    marmota-probe.py type TEXT
        Writes TEXT at the start of a text, as if typed. The file changes
        only when the test saves it (Ctrl+S).
    marmota-probe.py saved
        Waits until the document has no unsaved changes; fails if it still
        has some after the 90 seconds.
    marmota-probe.py rename NAME
        Renames the open file in the app's own dialog (NAME without the
        extension) and prints the new name.
    marmota-probe.py fills
        Prints the sizes of the window and of the editor, and the right and
        lower edge of the editor's place, of its vertical scroll bar and of
        all that is drawn (CSS pixels); fails if the document does not reach
        the edges, for example after the window was maximised.
"""

import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.request

PORT = 9222
TIMEOUT = int(os.environ.get("MARMOTA_PROBE_TIMEOUT", 90))

# The editor is a frame of the window's page; its programming interface
# ("Asc.editor", the one of ONLYOFFICE) is in that frame.
EDITOR = """(() => {
  const frames = [...document.querySelectorAll('iframe')].map(f => f.contentWindow);
  const seen = [];
  while (frames.length) {
    const w = frames.shift();
    try {
      seen.push(...[...w.document.querySelectorAll('iframe')].map(f => f.contentWindow));
      if (w.Asc && w.Asc.editor && w.Asc.editor.isDocumentLoadComplete) return w;
    } catch (e) {}
    if (!frames.length) frames.push(...seen.splice(0));
  }
  return null;
})()"""


class Page:
    """One page of the app: evaluates JavaScript over a WebSocket."""

    def __init__(self, url):
        path = url.split("/", 3)[3]
        self.sock = socket.create_connection(("127.0.0.1", PORT), timeout=TIMEOUT)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /{path} HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                           "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        self.stream = self.sock.makefile("rb")
        if b" 101 " not in self.stream.readline():
            raise OSError("no WebSocket")
        while self.stream.readline() not in (b"\r\n", b""):
            pass
        self.number = 0

    def send(self, text):
        data = text.encode()
        mask = os.urandom(4)
        if len(data) < 126:
            head = struct.pack("!BB", 0x81, 0x80 | len(data))
        elif len(data) < 65536:
            head = struct.pack("!BBH", 0x81, 0x80 | 126, len(data))
        else:
            head = struct.pack("!BBQ", 0x81, 0x80 | 127, len(data))
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def receive(self):
        message = b""
        while True:
            first, second = self.stream.read(2)
            length = second & 0x7F
            if length == 126:
                length = struct.unpack("!H", self.stream.read(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self.stream.read(8))[0]
            message += self.stream.read(length)
            if first & 0x80:
                return message.decode()

    def call(self, method, **params):
        self.number += 1
        self.send(json.dumps({"id": self.number, "method": method, "params": params}))
        while True:
            answer = json.loads(self.receive())
            if answer.get("id") == self.number:
                if "error" in answer:
                    raise RuntimeError(answer["error"])
                return answer["result"]

    def js(self, body):
        """The value of the function body BODY, which has the editor's window
        as "w" and its programming interface as "api"."""
        result = self.call("Runtime.evaluate", returnByValue=True, awaitPromise=True,
                           expression=f"(async () => {{ const w = {EDITOR}; if (!w) return null; "
                                      f"const api = w.Asc.editor; {body} }})()")
        if "exceptionDetails" in result:
            raise RuntimeError(json.dumps(result["exceptionDetails"])[:600])
        return result["result"].get("value")


def connect():
    """The page of the app whose document is open."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline, error = time.monotonic() + TIMEOUT, "no window"
    while time.monotonic() < deadline:
        try:
            with opener.open(f"http://127.0.0.1:{PORT}/json", timeout=10) as answer:
                targets = json.load(answer)
            for target in targets:
                if target["type"] == "page" and target["url"].endswith("/index.html"):
                    page = Page(target["webSocketDebuggerUrl"])
                    if page.js("return api.isDocumentLoadComplete === true"):
                        return page
                    error = "the document is not open yet"
        except (OSError, RuntimeError) as e:  # still starting
            error = e
        time.sleep(1)
    sys.exit(f"could not reach a document in Marmota Office: {error}")


PAGES = """
const text = api.WordControl.m_oLogicDocument;
const pages = [];
let count = -1;
// The layout is complete when the number of pages stays the same for 2 s.
for (let same = 0; same < 4; same++) {
  if (api.getCountPages() !== count) { count = api.getCountPages(); same = 0; }
  await new Promise(done => setTimeout(done, 500));
}
for (let page = 0; page < count; page++) {
  text.RemoveSelection();
  api.goToPage(page);
  text.MoveCursorToEndOfLine(true);
  pages.push(api.asc_GetSelectedText().trim());
}
text.RemoveSelection();
api.goToPage(0);
return pages;
"""

TYPE = """
const text = api.WordControl.m_oLogicDocument;
text.RemoveSelection();
text.MoveCursorToStartPos(false);
return api.asc_enterText([...%s].map(c => c.codePointAt(0)));
"""

DISMISS = """
const bar = document.getElementById('message');
if (!bar || bar.hidden) return '';
const words = bar.querySelector('.eo-message-text').textContent;
bar.querySelector('.eo-message-close').click();
await new Promise(done => setTimeout(done, 1000));
return bar.hidden ? words : null;
"""


FILLS = """
const box = e => { const r = e.getBoundingClientRect(); return [r.right, r.bottom].map(Math.round); };
const doc = w.document, place = doc.getElementById('editor_sdk');
const drawn = [...place.querySelectorAll('canvas')].map(box);
return {window: [window.innerWidth, window.innerHeight], editor: [w.innerWidth, w.innerHeight], place: box(place),
        scrollbar: box(doc.getElementById('id_vertical_scroll') || doc.getElementById('ws-v-scrollbar')),
        drawn: [0, 1].map(i => Math.max(...drawn.map(b => b[i])))};
"""


RENAME = """
window.EOLastRename = null;
// As the item "Umbenennen" of the menu Datei does.
const menu = w.DE.getController('LeftMenu').getView('LeftMenu').getMenu('file');
menu.fireEvent('item:click', [menu, 'rename']);
let input = null;
for (let i = 0; i < 40 && !(input = document.getElementById('desktop-rename-name')); i++)
  await new Promise(done => setTimeout(done, 250));
if (!input) return {name: null, failure: 'no dialog for the name'};
input.value = %s;
input.form.requestSubmit();
for (let i = 0; i < 120 && !window.EOLastRename && !window.EOLocalFailure; i++)
  await new Promise(done => setTimeout(done, 250));
return {name: window.EOLastRename && window.EOLastRename.name, failure: window.EOLocalFailure || null};
"""


def main(args):
    if args == ["pages"]:
        pages = connect().js(PAGES)
        print(len(pages))
        print("\n".join(pages))
    elif len(args) == 2 and args[0] == "type":
        page = connect()
        page.js(TYPE % json.dumps(args[1]))
        if not page.js("return api.isDocumentModified()"):
            sys.exit("the document did not change")
        print("typed")
    elif args == ["saved"]:
        page, deadline = connect(), time.monotonic() + TIMEOUT
        while page.js("return api.isDocumentModified()"):
            if time.monotonic() > deadline:
                sys.exit("the document still has unsaved changes")
            time.sleep(1)
        print("saved")
    elif args == ["dismiss"]:
        words = connect().js(DISMISS)
        if words is None:
            sys.exit("the message bar could not be closed")
        print(f"closed: {words}" if words else "no message bar")
    elif len(args) == 2 and args[0] == "rename":
        result = connect().js(RENAME % json.dumps(args[1]))
        if not result["name"]:
            sys.exit(f"not renamed: {result['failure']}")
        print(result["name"])
    elif args == ["fills"]:
        sizes = connect().js(FILLS)
        print(json.dumps(sizes))
        # A table's horizontal scroll bar lies inside its place.
        if any(abs(place - drawn) > 3 for place, drawn in zip(sizes["place"], sizes["drawn"])) or \
                abs(sizes["place"][0] - sizes["scrollbar"][0]) > 3:
            sys.exit("the document does not fill the window")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main([arg for arg in sys.argv[1:] if arg])
