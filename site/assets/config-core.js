/* The configuration package of Goldfish OS: reading, checking and writing
   its files. A port of system/usr/lib/goldfish/goldfish_config.py (parse,
   check_document) with the same messages in English and German; the build
   check build/check-config-editor.py compares the two on a set of files
   and fails on any difference. Plain functions without the page, so that
   the check can run them in Node. */
var GoldfishCore = (function () {
  "use strict";

  var VERSION = 1;
  var TOPICS = ["device", "network", "admin", "apps", "desktop", "rooms", "netdrives"];
  var EXAMPLE_ADMIN_PASSWORD = "change-me";

  // Python's str.isspace() and the \s of its re module.
  var SPACE = "\\t\\n\\x0b\\x0c\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
  var HAS_SPACE = new RegExp("[" + SPACE + "]");
  var STRIP = new RegExp("^[" + SPACE + "]+|[" + SPACE + "]+$", "g");
  var NAME_PART = /^[a-z0-9]+$/;
  var APP_ID = /^[A-Za-z_][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$/;
  var QUEUE_NAME = /^[A-Za-z0-9_.-]{1,64}$/;
  var DOMAIN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
  var WEB_URL = new RegExp("^https?://[^" + SPACE + "]+$");

  function strip(s) { return s.replace(STRIP, ""); }
  function lower(s) { return s.toLowerCase(); }
  function codePoints(s) { return Array.from(s).length; }
  // re.match with a pattern ending in $, which also matches before a final newline.
  function matches(re, s) { return re.test(s) || (s.slice(-1) === "\n" && re.test(s.slice(0, -1))); }

  // A JSON number with a fraction or exponent and an integral value
  // (0.0, 1e2): Python keeps it a float, and writes it as such.
  function PyFloat(value) { this.value = value; }
  function num(v) { return v instanceof PyFloat ? v.value : v; }
  function isNumber(v) { return typeof v === "number" || v instanceof PyFloat; }

  function floatRepr(v) {
    if (v !== v) return "nan";
    if (v === Infinity) return "inf";
    if (v === -Infinity) return "-inf";
    if (v === 0) return 1 / v < 0 ? "-0.0" : "0.0";
    var m = /^(-?)(\d)(?:\.(\d+))?e([+-]\d+)$/.exec(v.toExponential());
    var sign = m[1], digits = m[2] + (m[3] || ""), exp = parseInt(m[4], 10);
    if (exp >= -4 && exp < 16) {
      if (exp < 0) return sign + "0." + "0".repeat(-exp - 1) + digits;
      while (digits.length < exp + 1) digits += "0";
      return sign + digits.slice(0, exp + 1) + "." + (digits.slice(exp + 1) || "0");
    }
    var e = Math.abs(exp);
    return sign + digits[0] + (digits.length > 1 ? "." + digits.slice(1) : "") +
      "e" + (exp < 0 ? "-" : "+") + (e < 10 ? "0" : "") + e;
  }

  var NOT_PRINTABLE = /[\p{C}\p{Z}]/u;
  function hex(n, width) { var s = n.toString(16); while (s.length < width) s = "0" + s; return s; }
  function strRepr(s) {
    var quote = s.indexOf("'") >= 0 && s.indexOf('"') < 0 ? '"' : "'";
    var out = quote;
    for (var i = 0; i < s.length;) {
      var cp = s.codePointAt(i), ch = String.fromCodePoint(cp);
      if (cp >= 0xd800 && cp <= 0xdfff) ch = s[i];
      i += ch.length;
      if (ch === quote || ch === "\\") out += "\\" + ch;
      else if (ch === "\t") out += "\\t";
      else if (ch === "\n") out += "\\n";
      else if (ch === "\r") out += "\\r";
      else if (cp < 0x20 || cp === 0x7f) out += "\\x" + hex(cp, 2);
      else if (cp < 0x7f || !NOT_PRINTABLE.test(ch)) out += ch;
      else if (cp < 0x100) out += "\\x" + hex(cp, 2);
      else if (cp < 0x10000) out += "\\u" + hex(cp, 4);
      else out += "\\U" + hex(cp, 8);
    }
    return out + quote;
  }
  // Python's repr() of a JSON value, as in "version 2 is not known".
  function repr(v) {
    if (v === null) return "None";
    if (v === true) return "True";
    if (v === false) return "False";
    if (typeof v === "string") return strRepr(v);
    if (v instanceof PyFloat) return floatRepr(v.value);
    if (typeof v === "number") return Number.isInteger(v) ? String(v) : floatRepr(v);
    if (Array.isArray(v)) return "[" + v.map(repr).join(", ") + "]";
    return "{" + Array.from(v.entries()).map(function (e) { return strRepr(e[0]) + ": " + repr(e[1]); }).join(", ") + "}";
  }

  // --- Problems ---------------------------------------------------------------

  function Problem(file, line, en, de) { this.file = file; this.line = line; this.en = en; this.de = de; }
  Problem.prototype.text = function (german) {
    var reason = german ? this.de : this.en;
    if (this.line) return this.file + ", " + (german ? "Zeile" : "line") + " " + this.line + ": " + reason;
    return this.file + ": " + reason;
  };
  function ConfigError(problems) { this.problems = problems; }
  function problem(file, en, de, line) { return new ConfigError([new Problem(file, line || 0, en, de)]); }

  // --- Reading the bytes of a file ----------------------------------------------

  // The index (after a byte order mark) of the first byte that is not valid
  // UTF-8, or -1.
  function firstInvalidUtf8(b, from) {
    for (var i = from; i < b.length;) {
      var c = b[i], need, lo = 0x80, hi = 0xbf;
      if (c < 0x80) { i++; continue; }
      if (c >= 0xc2 && c <= 0xdf) need = 1;
      else if (c === 0xe0) { need = 2; lo = 0xa0; }
      else if ((c >= 0xe1 && c <= 0xec) || c === 0xee || c === 0xef) need = 2;
      else if (c === 0xed) { need = 2; hi = 0x9f; }
      else if (c === 0xf0) { need = 3; lo = 0x90; }
      else if (c >= 0xf1 && c <= 0xf3) need = 3;
      else if (c === 0xf4) { need = 3; hi = 0x8f; }
      else return i - from;
      for (var k = 1; k <= need; k++) {
        var d = b[i + k];
        if (d === undefined) return i - from;
        if (k === 1 ? d < lo || d > hi : d < 0x80 || d > 0xbf) return i - from;
      }
      i += need + 1;
    }
    return -1;
  }

  // The byte position of the first unit Python's UTF-16 decoder refuses
  // (a lone surrogate, or an odd byte at the end), or -1.
  function firstInvalidUtf16(b, from, little) {
    var n = b.length, i = from;
    function unit(at) { return little ? b[at] | (b[at + 1] << 8) : (b[at] << 8) | b[at + 1]; }
    while (i + 1 < n) {
      var u = unit(i);
      if (u >= 0xd800 && u <= 0xdbff) {
        if (i + 3 < n) {
          var v = unit(i + 2);
          if (v >= 0xdc00 && v <= 0xdfff) { i += 4; continue; }
        }
        return i - from;
      }
      if (u >= 0xdc00 && u <= 0xdfff) return i - from;
      i += 2;
    }
    return i < n ? i - from : -1;
  }

  function decode(file, b) {
    if (b.length >= 4 && ((b[0] === 0xff && b[1] === 0xfe && b[2] === 0 && b[3] === 0) ||
                          (b[0] === 0 && b[1] === 0 && b[2] === 0xfe && b[3] === 0xff))) {
      throw problem(file, "the file is not saved as UTF-8. Save it again with the encoding UTF-8.",
        "die Datei ist nicht als UTF-8 gespeichert. Bitte mit der Codierung UTF-8 neu speichern.");
    }
    if (b.length >= 2 && ((b[0] === 0xff && b[1] === 0xfe) || (b[0] === 0xfe && b[1] === 0xff))) {
      var little = b[0] === 0xff;
      var body = b.subarray(2);
      var badUnit = firstInvalidUtf16(b, 2, little);
      if (badUnit >= 0) {
        // As Python: the line of the text decoded before the damaged unit.
        var before = new TextDecoder(little ? "utf-16le" : "utf-16be", { ignoreBOM: true })
          .decode(body.subarray(0, badUnit - badUnit % 2));
        throw problem(file,
          "the file is saved as UTF-16 but is damaged. Save it again with the encoding UTF-8.",
          "die Datei ist als UTF-16 gespeichert, aber beschädigt. Bitte mit der Codierung UTF-8 neu speichern.",
          before.split("\n").length);
      }
      return new TextDecoder(little ? "utf-16le" : "utf-16be", { ignoreBOM: true }).decode(body);
    }
    if (b.indexOf(0) >= 0) {
      throw problem(file,
        "the file is saved as UTF-16 without a byte order mark. Open it in an editor and save it again with the encoding UTF-8.",
        "die Datei ist als UTF-16 ohne Byte-Order-Mark gespeichert. Bitte im Editor öffnen und mit der Codierung UTF-8 neu speichern.");
    }
    var start = b.length >= 3 && b[0] === 0xef && b[1] === 0xbb && b[2] === 0xbf ? 3 : 0;
    var bad = firstInvalidUtf8(b, start);
    if (bad >= 0) {
      // As Python: the position counts from after the byte order mark, the
      // line from the start of the file.
      var line = 1;
      for (var i = 0; i < bad; i++) if (b[i] === 10) line++;
      throw problem(file, "the file is not saved as UTF-8. Save it again with the encoding UTF-8.",
        "die Datei ist nicht als UTF-8 gespeichert. Bitte mit der Codierung UTF-8 neu speichern.", line);
    }
    return new TextDecoder("utf-8", { ignoreBOM: true }).decode(b.subarray(start));
  }

  // --- JSON with the line of every value (Python's json module) ----------------

  function JsonError(msg, pos) { this.msg = msg; this.pos = pos; }
  var NUMBER = /-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][-+]?[0-9]+)?/y;
  var ESCAPES = { '"': '"', "\\": "\\", "/": "/", b: "\b", f: "\f", n: "\n", r: "\r", t: "\t" };

  function pathKey(path) { return JSON.stringify(path); }

  function parseJson(text) {
    var n = text.length, lines = {}, starts = [0];
    for (var i = 0; i < n; i++) if (text.charCodeAt(i) === 10) starts.push(i + 1);
    function lineOf(pos) {
      var lo = 0, hi = starts.length - 1;
      while (lo < hi) { var mid = (lo + hi + 1) >> 1; if (starts[mid] <= pos) lo = mid; else hi = mid - 1; }
      return lo + 1;
    }
    function fail(msg, pos) { throw new JsonError(msg, pos); }
    function ws(i) {
      while (i < n) { var c = text.charCodeAt(i); if (c === 32 || c === 9 || c === 10 || c === 13) i++; else break; }
      return i;
    }
    function hex4(i) {
      var s = text.substr(i, 4);
      return /^[0-9a-fA-F]{4}$/.test(s) ? parseInt(s, 16) : -1;
    }
    function string(i) {
      var begin = i - 1, end = i, out = "";
      for (;;) {
        var next = end, d = 0;
        for (; next < n; next++) {
          d = text.charCodeAt(next);
          if (d === 34 || d === 92) break;
          if (d <= 0x1f) fail("Invalid control character at", next);
        }
        out += text.slice(end, next);
        if (next < n && d === 34) return [out, next + 1];
        if (next >= n) fail("Unterminated string starting at", begin);
        next++;
        if (next >= n) fail("Unterminated string starting at", begin);
        var c = text[next];
        if (c !== "u") {
          end = next + 1;
          if (!Object.prototype.hasOwnProperty.call(ESCAPES, c)) fail("Invalid \\escape", end - 2);
          out += ESCAPES[c];
          continue;
        }
        next++;
        end = next + 4;
        if (end >= n) fail("Invalid \\uXXXX escape", next - 1);
        var cp = hex4(next);
        if (cp < 0) fail("Invalid \\uXXXX escape", end - 5);
        next = end;
        if (cp >= 0xd800 && cp <= 0xdbff && end + 6 < n && text[next] === "\\" && text[next + 1] === "u") {
          var low = hex4(next + 2);
          if (low < 0) fail("Invalid \\uXXXX escape", end + 1);
          if (low >= 0xdc00 && low <= 0xdfff) {
            out += String.fromCharCode(cp, low);
            end += 6;
            continue;
          }
        }
        out += String.fromCharCode(cp);
      }
    }
    function value(i, path) {
      lines[pathKey(path)] = lineOf(i);
      if (i >= n) fail("Expecting value", i);
      var c = text[i];
      if (c === '"') return string(i + 1);
      if (c === "{") return object(i + 1, path);
      if (c === "[") return array(i + 1, path);
      if (text.startsWith("null", i)) return [null, i + 4];
      if (text.startsWith("true", i)) return [true, i + 4];
      if (text.startsWith("false", i)) return [false, i + 5];
      if (text.startsWith("NaN", i)) return [NaN, i + 3];
      if (text.startsWith("Infinity", i)) return [Infinity, i + 8];
      if (text.startsWith("-Infinity", i)) return [-Infinity, i + 9];
      NUMBER.lastIndex = i;
      var m = NUMBER.exec(text);
      if (!m) fail("Expecting value", i);
      var v = Number(m[0]);
      if ((m[1] || m[2]) && Number.isFinite(v) && Number.isInteger(v)) v = new PyFloat(v);
      return [v, i + m[0].length];
    }
    function object(i, path) {
      var obj = new Map();
      i = ws(i);
      if (i >= n || text[i] !== "}") {
        for (;;) {
          if (i >= n || text[i] !== '"') fail("Expecting property name enclosed in double quotes", i);
          var k = string(i + 1);
          i = ws(k[1]);
          if (i >= n || text[i] !== ":") fail("Expecting ':' delimiter", i);
          var v = value(ws(i + 1), path.concat([k[0]]));
          obj.set(k[0], v[0]);
          i = ws(v[1]);
          if (i < n && text[i] === "}") break;
          if (i >= n || text[i] !== ",") fail("Expecting ',' delimiter", i);
          var comma = i;
          i = ws(i + 1);
          if (i < n && text[i] === "}") fail("Illegal trailing comma before end of object", comma);
        }
      }
      return [obj, i + 1];
    }
    function array(i, path) {
      var list = [];
      i = ws(i);
      if (i >= n || text[i] !== "]") {
        for (;;) {
          var v = value(i, path.concat([list.length]));
          list.push(v[0]);
          i = ws(v[1]);
          if (i < n && text[i] === "]") break;
          if (i >= n || text[i] !== ",") fail("Expecting ',' delimiter", i);
          var comma = i;
          i = ws(i + 1);
          if (i < n && text[i] === "]") fail("Illegal trailing comma before end of array", comma);
        }
      }
      return [list, i + 1];
    }
    if (text.charCodeAt(0) === 0xfeff) fail("Unexpected UTF-8 BOM (decode using utf-8-sig)", 0);
    var r = value(ws(0), []);
    var end = ws(r[1]);
    if (end !== n) fail("Extra data", end);
    return { data: r[0], lines: lines };
  }

  var JSON_ERRORS = [
    ["Illegal trailing comma", "a comma too many before } or ]", "ein Komma zu viel vor } oder ]"],
    ["Expecting property name", "expected a name in quotation marks (a comma too many?)",
      "hier fehlt ein Name in Anführungszeichen (ein Komma zu viel?)"],
    ["Expecting value", "expected a value (a comma too many, or a value missing?)",
      "hier fehlt ein Wert (ein Komma zu viel oder ein fehlender Wert?)"],
    ["Expecting ',' delimiter", "expected a comma (a comma or a quotation mark missing?)",
      "hier fehlt ein Komma (ein fehlendes Komma oder Anführungszeichen?)"],
    ["Expecting ':' delimiter", "expected a colon after the name", "hier fehlt ein Doppelpunkt nach dem Namen"],
    ["Unterminated string", "a text without closing quotation mark", "ein Text ohne schließendes Anführungszeichen"],
    ["Invalid control character", "a line break or tab inside a text", "ein Zeilenumbruch oder Tabulator innerhalb eines Textes"],
    ["Invalid \\escape", "a backslash \\ inside a text (write \\\\)", "ein Backslash \\ innerhalb eines Textes (\\\\ schreiben)"],
    ["Extra data", "more text after the end of the JSON (a { or [ too many?)",
      "weiterer Text nach dem Ende des JSON (ein { oder [ zu viel?)"]
  ];

  function Document(file, data, lines) { this.file = file; this.data = data; this.lines = lines; }
  Document.prototype.line = function (path) {
    path = path.slice();
    while (path.length && !(pathKey(path) in this.lines)) path.pop();
    return this.lines[pathKey(path)] || 0;
  };

  function parseText(file, text) {
    text = text.split("\r\n").join("\n");
    if (!strip(text)) throw problem(file, "the file is empty.", "die Datei ist leer.");
    try {
      var r = parseJson(text);
      return new Document(file, r.data, r.lines);
    } catch (error) {
      if (!(error instanceof JsonError)) throw error;
      var en = error.msg, de = error.msg;
      for (var i = 0; i < JSON_ERRORS.length; i++) {
        if (error.msg.startsWith(JSON_ERRORS[i][0])) { en = JSON_ERRORS[i][1]; de = JSON_ERRORS[i][2]; break; }
      }
      var before = text.slice(0, error.pos), lineno = before.split("\n").length;
      var colno = codePoints(before.slice(before.lastIndexOf("\n") + 1)) + 1;
      throw problem(file, "the JSON is not valid in column " + colno + ": " + en + ".",
        "das JSON ist in Spalte " + colno + " ungültig: " + de + ".", lineno);
    }
  }

  function parse(file, bytes) { return parseText(file, decode(file, bytes)); }

  // --- urllib.parse.urlsplit, as far as the checks use it ------------------------

  function urlsplit(url) {
    url = url.replace(/^[\x00-\x20]+/, "").replace(/[\t\r\n]/g, "");
    var scheme = "", netloc = "", query = "", fragment = "";
    var i = url.indexOf(":");
    if (i > 0 && /^[A-Za-z][A-Za-z0-9+.-]*$/.test(url.slice(0, i))) {
      scheme = url.slice(0, i).toLowerCase();
      url = url.slice(i + 1);
    }
    if (url.slice(0, 2) === "//") {
      var delim = url.length;
      "/?#".split("").forEach(function (c) { var w = url.indexOf(c, 2); if (w >= 0 && w < delim) delim = w; });
      netloc = url.slice(2, delim);
      url = url.slice(delim);
      if (netloc.indexOf("[") >= 0 || netloc.indexOf("]") >= 0) throw new Error("bracketed host");
    }
    var h = url.indexOf("#");
    if (h >= 0) { fragment = url.slice(h + 1); url = url.slice(0, h); }
    var q = url.indexOf("?");
    if (q >= 0) { query = url.slice(q + 1); url = url.slice(0, q); }
    var hostinfo = netloc.slice(netloc.lastIndexOf("@") + 1);
    var colon = hostinfo.indexOf(":");
    var host = colon >= 0 ? hostinfo.slice(0, colon) : hostinfo;
    var port = colon >= 0 ? hostinfo.slice(colon + 1) : "";
    var hostname = null;
    if (host) {
      var pct = host.indexOf("%");
      hostname = pct >= 0 ? host.slice(0, pct).toLowerCase() + host.slice(pct) : host.toLowerCase();
    }
    return {
      scheme: scheme, netloc: netloc, path: url, query: query, fragment: fragment, hostname: hostname,
      port: function () {
        if (!port) return null;
        if (!/^[0-9]+$/.test(port)) throw new Error("port");
        var p = parseInt(port, 10);
        if (p > 65535) throw new Error("port range");
        return p;
      }
    };
  }

  // --- Checks per topic (check_document) ------------------------------------------

  var TYPE_NAMES = {
    str: ["a text in quotation marks", "ein Text in Anführungszeichen"],
    bool: ["true or false", "true oder false"],
    list: ["a list [ ... ]", "eine Liste [ ... ]"],
    dict: ["an object { ... }", "ein Objekt { ... }"],
    float: ["a number", "eine Zahl"]
  };

  function Checker(doc) { this.doc = doc; this.problems = []; }
  Checker.prototype.add = function (path, en, de) {
    this.problems.push(new Problem(this.doc.file, this.doc.line(path), en, de));
  };
  Checker.prototype.isType = function (path, value, kind) {
    var ok;
    if (kind === "str") ok = typeof value === "string";
    else if (kind === "bool") ok = typeof value === "boolean";
    else if (kind === "list") ok = Array.isArray(value);
    else if (kind === "dict") ok = value instanceof Map;
    else ok = isNumber(value);
    if (!ok) {
      var name = path.length ? '"' + path[path.length - 1] + '"' : "the file";
      var nameDe = path.length ? '"' + path[path.length - 1] + '"' : "die Datei";
      this.add(path, name + " must be " + TYPE_NAMES[kind][0] + ".", nameDe + " muss " + TYPE_NAMES[kind][1] + " sein.");
    }
    return ok;
  };
  Checker.prototype.keys = function (path, obj, allowed, required) {
    var self = this;
    obj.forEach(function (_, key) {
      if (allowed && allowed.indexOf(key) < 0) {
        self.add(path.concat([key]), 'unknown key "' + key + '" (allowed: ' + allowed.join(", ") + ").",
          'unbekannter Schlüssel "' + key + '" (erlaubt: ' + allowed.join(", ") + ").");
      }
    });
    (required || []).forEach(function (key) {
      if (!obj.has(key)) self.add(path, '"' + key + '" is missing.', '"' + key + '" fehlt.');
    });
  };
  Checker.prototype.text = function (path, obj, key, empty) {
    if (!obj.has(key)) return null;
    var value = obj.get(key);
    if (!this.isType(path.concat([key]), value, "str")) return null;
    if (!empty && !strip(value)) {
      this.add(path.concat([key]), '"' + key + '" is empty.', '"' + key + '" ist leer.');
      return null;
    }
    return value;
  };
  Checker.prototype.version = function (obj) {
    if (!obj.has("version")) {
      this.add([], '"version": 1 is missing.', '"version": 1 fehlt.');
      return;
    }
    var v = obj.get("version");
    if (!(v === true || (isNumber(v) && num(v) === VERSION))) {
      this.add(["version"], "version " + repr(v) + " is not known to this system (it knows version " + VERSION + ").",
        "Version " + repr(v) + " kennt dieses System nicht (es kennt Version " + VERSION + ").");
    }
  };

  function checkDevice(c, obj) {
    c.keys([], obj, ["version", "room", "number"], ["room", "number"]);
    ["room", "number"].forEach(function (key) {
      var value = c.text([], obj, key);
      if (value !== null && !matches(NAME_PART, lower(strip(value)))) {
        c.add([key], '"' + key + '" may only contain letters a-z and digits.',
          '"' + key + '" darf nur Buchstaben a-z und Ziffern enthalten.');
      }
    });
    var room = obj.get("room"), number = obj.get("number");
    if (typeof room === "string" && typeof number === "string" &&
        codePoints(strip(room)) + codePoints(strip(number)) > 62) {
      c.add([], "the device name <room>-<number> is longer than 63 characters.",
        "der Gerätename <Raum>-<Nummer> ist länger als 63 Zeichen.");
    }
  }

  function checkNetwork(c, obj) {
    c.keys([], obj, ["version", "wifi"]);
    if (!obj.has("wifi") || !c.isType(["wifi"], obj.get("wifi"), "dict")) return;
    var wifi = obj.get("wifi");
    c.keys(["wifi"], wifi, ["ssid", "password", "hidden"], ["ssid"]);
    var ssid = c.text(["wifi"], wifi, "ssid");
    if (ssid !== null && new TextEncoder().encode(ssid).length > 32) {
      c.add(["wifi", "ssid"], "the Wi-Fi name is longer than 32 bytes.", "der WLAN-Name ist länger als 32 Byte.");
    }
    var password = c.text(["wifi"], wifi, "password", true);
    if (password && !(codePoints(password) >= 8 && codePoints(password) <= 63)) {
      c.add(["wifi", "password"], 'a WPA Wi-Fi password has 8 to 63 characters ("" for an open network).',
        'ein WPA-WLAN-Passwort hat 8 bis 63 Zeichen ("" für ein offenes Netz).');
    }
    if (wifi.has("hidden")) c.isType(["wifi", "hidden"], wifi.get("hidden"), "bool");
  }

  function checkAdmin(c, obj) {
    c.keys([], obj, ["version", "password"], ["password"]);
    var password = c.text([], obj, "password");
    if (password === EXAMPLE_ADMIN_PASSWORD) {
      c.add(["password"], '"password" is still the example value "change-me".',
        '"password" ist noch der Beispielwert "change-me".');
    }
  }

  function checkAppEntry(c, path, entry) {
    if (!c.isType(path, entry, "str")) return;
    if (entry.indexOf("://") >= 0) {
      var parts = urlsplit(entry);
      if (parts.scheme !== "https" || !parts.hostname || !parts.path.endsWith(".flatpakref")) {
        c.add(path, '"' + entry + '" is not an https:// address of a .flatpakref file.',
          '"' + entry + '" ist keine https://-Adresse einer .flatpakref-Datei.');
      }
    } else if (!matches(APP_ID, entry)) {
      c.add(path, '"' + entry + '" is not a Flatpak app ID (for example org.gnome.Calculator).',
        '"' + entry + '" ist keine Flatpak-App-ID (zum Beispiel org.gnome.Calculator).');
    }
  }

  function checkApps(c, obj) {
    c.keys([], obj, ["version", "apps", "add", "remove"]);
    if (obj.has("apps") && (obj.has("add") || obj.has("remove"))) {
      c.add(["apps"], '"apps" replaces the whole list: use either "apps" or "add" and "remove".',
        '"apps" ersetzt die ganze Liste: entweder "apps" oder "add" und "remove" verwenden.');
    }
    ["apps", "add", "remove"].forEach(function (key) {
      if (obj.has(key) && c.isType([key], obj.get(key), "list")) {
        obj.get(key).forEach(function (entry, index) { checkAppEntry(c, [key, index], entry); });
      }
    });
  }

  function checkDesktop(c, obj) {
    c.keys([], obj, ["version", "bookmarks", "wallpaper", "pointer"]);
    if (obj.has("bookmarks") && c.isType(["bookmarks"], obj.get("bookmarks"), "list")) {
      obj.get("bookmarks").forEach(function (mark, index) {
        var path = ["bookmarks", index];
        if (!c.isType(path, mark, "dict")) return;
        c.keys(path, mark, ["title", "url"], ["title", "url"]);
        c.text(path, mark, "title");
        var url = c.text(path, mark, "url");
        if (url !== null && !matches(WEB_URL, url)) {
          c.add(path.concat(["url"]), '"' + url + '" is not an http:// or https:// address.',
            '"' + url + '" ist keine http://- oder https://-Adresse.');
        }
      });
    }
    var name = c.text([], obj, "wallpaper");
    if (name !== null && (name.indexOf("/") >= 0 || name.indexOf("\\") >= 0 || name.startsWith("."))) {
      c.add(["wallpaper"], '"wallpaper" is the file name of a picture next to desktop.json, without a folder.',
        '"wallpaper" ist der Dateiname eines Bildes neben desktop.json, ohne Ordner.');
    }
    if (obj.has("pointer") && c.isType(["pointer"], obj.get("pointer"), "dict")) {
      var pointer = obj.get("pointer");
      c.keys(["pointer"], pointer, ["touchpad_speed", "mouse_speed"]);
      ["touchpad_speed", "mouse_speed"].forEach(function (key) {
        if (pointer.has(key) && c.isType(["pointer", key], pointer.get(key), "float")) {
          var v = num(pointer.get(key));
          if (!(v >= -1 && v <= 1)) {
            c.add(["pointer", key], '"' + key + '" is a number from -1.0 to 1.0.',
              '"' + key + '" ist eine Zahl von -1.0 bis 1.0.');
          }
        }
      });
    }
  }

  function checkRooms(c, obj) {
    c.keys([], obj, ["version", "rooms", "printers", "default_printers"]);
    var names = [];
    if (obj.has("printers") && c.isType(["printers"], obj.get("printers"), "list")) {
      obj.get("printers").forEach(function (printer, index) {
        var path = ["printers", index];
        if (!c.isType(path, printer, "dict")) return;
        c.keys(path, printer, ["name", "uri", "description", "location"], ["name", "uri"]);
        var name = c.text(path, printer, "name");
        if (name !== null) {
          if (!matches(QUEUE_NAME, name)) {
            c.add(path.concat(["name"]),
              '"name" may only contain letters, digits, "-", "_" and "." (no spaces).',
              '"name" darf nur Buchstaben, Ziffern, "-", "_" und "." enthalten (keine Leerzeichen).');
          } else if (names.indexOf(lower(name)) >= 0) {
            c.add(path.concat(["name"]), 'the printer "' + name + '" is listed twice.',
              'der Drucker "' + name + '" steht doppelt in der Liste.');
          }
          names.push(lower(name));
        }
        var uri = c.text(path, printer, "uri");
        if (uri !== null) {
          var parts = urlsplit(uri);
          if ((parts.scheme !== "ipp" && parts.scheme !== "ipps") || !parts.hostname) {
            c.add(path.concat(["uri"]),
              '"' + uri + '" is not an ipp:// or ipps:// address (driverless printing, for example ipp://192.168.10.25/ipp/print).',
              '"' + uri + '" ist keine ipp://- oder ipps://-Adresse (treiberloses Drucken, zum Beispiel ipp://192.168.10.25/ipp/print).');
          }
        }
        c.text(path, printer, "description", true);
        c.text(path, printer, "location", true);
      });
    }
    function printerList(path, chosen) {
      if (!c.isType(path, chosen, "list")) return;
      chosen.forEach(function (name, index) {
        if (c.isType(path.concat([index]), name, "str") && names.indexOf(lower(name)) < 0) {
          c.add(path.concat([index]), 'there is no printer "' + name + '" in "printers".',
            'in "printers" gibt es keinen Drucker "' + name + '".');
        }
      });
    }
    if (obj.has("rooms") && c.isType(["rooms"], obj.get("rooms"), "list")) {
      var rooms = [];
      obj.get("rooms").forEach(function (room, index) {
        var path = ["rooms", index];
        if (!c.isType(path, room, "dict")) return;
        c.keys(path, room, null, ["name"]);
        var name = c.text(path, room, "name");
        if (name !== null) {
          var key = lower(strip(name));
          if (!matches(NAME_PART, key)) {
            c.add(path.concat(["name"]), 'the room "' + name + '" may only contain letters a-z and digits.',
              'der Raum "' + name + '" darf nur Buchstaben a-z und Ziffern enthalten.');
          } else if (rooms.indexOf(key) >= 0) {
            c.add(path.concat(["name"]), 'the room "' + name + '" is listed twice.',
              'der Raum "' + name + '" steht doppelt in der Liste.');
          }
          rooms.push(key);
        }
        if (room.has("printers")) printerList(path.concat(["printers"]), room.get("printers"));
      });
    }
    if (obj.has("default_printers")) printerList(["default_printers"], obj.get("default_printers"));
  }

  function checkNetdriveUrl(c, path, url) {
    var rest = url.split("{user}").join("");
    if (HAS_SPACE.test(url)) {
      c.add(path, '"' + url + '" contains a space (write it as %20).', '"' + url + '" enthält ein Leerzeichen (als %20 schreiben).');
      return;
    }
    if (rest.indexOf("{") >= 0 || rest.indexOf("}") >= 0) {
      c.add(path, '"' + url + '": only the placeholder {user} is allowed.', '"' + url + '": nur der Platzhalter {user} ist erlaubt.');
      return;
    }
    var parts = urlsplit(url.split("{user}").join("user"));
    var portOk;
    try { var p = parts.port(); portOk = p === null || p >= 0; } catch (e) { portOk = false; }
    if (["smb", "dav", "davs"].indexOf(parts.scheme) < 0 || !parts.hostname) {
      c.add(path, '"' + url + '" is not an smb://, dav:// or davs:// address with a server.',
        '"' + url + '" ist keine smb://-, dav://- oder davs://-Adresse mit Server.');
    } else if (parts.netloc.indexOf("@") >= 0) {
      c.add(path, '"' + url + '" contains a user name (use {user} in the path).',
        '"' + url + '" enthält einen Benutzernamen ({user} im Pfad verwenden).');
    } else if (parts.query || parts.fragment) {
      c.add(path, '"' + url + '" must not contain ? or #.', '"' + url + '" darf kein ? und kein # enthalten.');
    } else if (!portOk) {
      c.add(path, '"' + url + '": the port is not a number.', '"' + url + '": der Port ist keine Zahl.');
    }
  }

  function checkNetdrives(c, obj) {
    c.keys([], obj, ["version", "services"], ["services"]);
    if (obj.has("services") && c.isType(["services"], obj.get("services"), "list")) {
      checkNetdriveServices(c, ["services"], obj.get("services"));
    }
  }

  function checkNetdriveServices(c, root, data) {
    if (!data.length) {
      c.add(root, (root.length ? '"services"' : "the list") + " is empty (leave the file out for no network drives).",
        (root.length ? '"services"' : "die Liste") + " ist leer (ohne Netzlaufwerke die Datei weglassen).");
    }
    var names = [];
    data.forEach(function (service, index) {
      var path = root.concat([index]);
      if (!c.isType(path, service, "dict")) return;
      c.keys(path, service, ["name", "domain", "drives"], ["name", "drives"]);
      var name = c.text(path, service, "name");
      if (name !== null) {
        if (names.indexOf(name) >= 0) {
          c.add(path.concat(["name"]), 'the service "' + name + '" is listed twice.',
            'der Dienst "' + name + '" steht doppelt in der Liste.');
        }
        names.push(name);
      }
      var domain = c.text(path, service, "domain");
      if (domain !== null && !matches(DOMAIN, domain)) {
        c.add(path.concat(["domain"]), '"' + domain + '" is not a domain name (letters, digits, ".", "-").',
          '"' + domain + '" ist kein Domänenname (Buchstaben, Ziffern, ".", "-").');
      }
      if (!service.has("drives") || !c.isType(path.concat(["drives"]), service.get("drives"), "list")) return;
      var drives = service.get("drives");
      if (!drives.length) c.add(path.concat(["drives"]), '"drives" is empty.', '"drives" ist leer.');
      drives.forEach(function (drive, number) {
        var dpath = path.concat(["drives", number]);
        if (!c.isType(dpath, drive, "dict")) return;
        c.keys(dpath, drive, ["name", "url"], ["name", "url"]);
        c.text(dpath, drive, "name");
        var url = c.text(dpath, drive, "url");
        if (url !== null) checkNetdriveUrl(c, dpath.concat(["url"]), url);
      });
    });
  }

  var CHECKS = { device: checkDevice, network: checkNetwork, admin: checkAdmin, apps: checkApps,
    desktop: checkDesktop, rooms: checkRooms, netdrives: checkNetdrives };

  function checkDocument(topic, doc) {
    var c = new Checker(doc);
    try {
      // netdrives.json before "version" 1: the list of services alone.
      if (topic === "netdrives" && Array.isArray(doc.data)) checkNetdriveServices(c, [], doc.data);
      else if (c.isType([], doc.data, "dict")) {
        c.version(doc.data);
        CHECKS[topic](c, doc.data);
      }
    } catch (e) {
      // An address with [ ] that Python's urlsplit refuses with an exception.
      c.add([], "an address in the file cannot be read.", "eine Adresse in der Datei ist nicht lesbar.");
    }
    return c.problems;
  }

  // --- Writing ------------------------------------------------------------------

  var WIDTH = 100;
  function isScalar(v) {
    return v === null || typeof v === "string" || typeof v === "boolean" || typeof v === "number" || v instanceof PyFloat;
  }
  function scalarText(v) {
    if (v === null) return "null";
    if (typeof v === "boolean") return String(v);
    if (typeof v === "string") return JSON.stringify(v);
    if (v instanceof PyFloat) return floatRepr(v.value);
    if (v !== v) return "NaN";
    if (v === Infinity) return "Infinity";
    if (v === -Infinity) return "-Infinity";
    return Number.isInteger(v) ? String(v) : floatRepr(v);
  }
  function inlineList(v) {
    if (!v.every(isScalar)) return null;
    return "[" + v.map(scalarText).join(", ") + "]";
  }
  function inlineObject(m) {
    var parts = [];
    for (var e of m) {
      var s = isScalar(e[1]) ? scalarText(e[1]) : Array.isArray(e[1]) ? inlineList(e[1]) : null;
      if (s === null) return null;
      parts.push(JSON.stringify(e[0]) + ": " + s);
    }
    return "{ " + parts.join(", ") + " }";
  }
  // The layout of the example files: two spaces; a list of plain values,
  // and an object of plain values inside a list, on one line if it fits.
  function format(v, indent, used, comma, inList) {
    if (isScalar(v)) return scalarText(v);
    var inner = indent + "  ", out, one;
    if (Array.isArray(v)) {
      if (!v.length) return "[]";
      one = inlineList(v);
      if (one !== null && used + one.length + comma <= WIDTH) return one;
      out = "[\n";
      v.forEach(function (x, i) {
        var c = i < v.length - 1 ? 1 : 0;
        out += inner + format(x, inner, inner.length, c, true) + (c ? "," : "") + "\n";
      });
      return out + indent + "]";
    }
    if (!v.size) return "{}";
    if (inList) {
      one = inlineObject(v);
      if (one !== null && used + one.length + comma <= WIDTH) return one;
    }
    out = "{\n";
    var keys = Array.from(v.keys());
    keys.forEach(function (k, i) {
      var c = i < keys.length - 1 ? 1 : 0, p = JSON.stringify(k) + ": ";
      out += inner + p + format(v.get(k), inner, inner.length + p.length, c, false) + (c ? "," : "") + "\n";
    });
    return out + indent + "}";
  }
  function dumps(data) { return format(data, "", 0, 0, false) + "\n"; }

  // The problems of data edited in the page, with the lines of its file.
  function checkData(topic, data) {
    var file = topic + ".json";
    try {
      return checkDocument(topic, parseText(file, dumps(data)));
    } catch (error) {
      if (error instanceof ConfigError) return error.problems;
      throw error;
    }
  }

  // A file that was opened: {problems, data}; data is null if the file
  // could not be read at all.
  function checkFile(topic, name, bytes) {
    try {
      var doc = parse(name, bytes);
      return { problems: checkDocument(topic, doc), data: doc.data };
    } catch (error) {
      if (error instanceof ConfigError) return { problems: error.problems, data: null };
      throw error;
    }
  }

  // The printer address a person types: a host name or an IP address
  // becomes an ipp:// address with the usual path /ipp/print; a name
  // without a dot is a Bonjour (mDNS) name and gets ".local". A complete
  // address (anything with "://") and anything else is kept as typed, for
  // the checks to judge.
  function printerUri(value) {
    var s = value.trim();
    if (!s || s.indexOf("://") >= 0) return value;
    var m = /^([A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*)\.?(:[0-9]{1,5})?$/.exec(s);
    if (m) {
      if (/^[0-9]+$/.test(m[1])) return value;
      return "ipp://" + m[1] + (m[1].indexOf(".") < 0 ? ".local" : "") + (m[2] || "") + "/ipp/print";
    }
    if (/^[0-9A-Fa-f]*:[0-9A-Fa-f]*:[0-9A-Fa-f:.]*$/.test(s)) return "ipp://[" + s + "]/ipp/print";
    if (/^\[[0-9A-Fa-f:.]+\](:[0-9]{1,5})?$/.test(s)) return "ipp://" + s + "/ipp/print";
    return value;
  }

  // The topic of a file name as the installer finds it (any case, also
  // ".json.txt"); a browser's " (1)" of a second download is accepted too.
  function topicOf(name) {
    var m = /^([a-z]+)(?: ?\(\d+\))?\.json(?:\.txt)?$/.exec(lower(name.replace(/^.*[\\/]/, "")));
    return m && TOPICS.indexOf(m[1]) >= 0 ? m[1] : null;
  }

  // Inserts KEY into the object M before the keys that come after it in ORDER.
  function put(m, key, value, order) {
    if (m.has(key) || !order) { m.set(key, value); return; }
    var rank = order.indexOf(key), entries = Array.from(m.entries()), at = entries.length;
    for (var i = 0; i < entries.length && rank >= 0; i++) {
      if (order.indexOf(entries[i][0]) > rank) { at = i; break; }
    }
    entries.splice(at, 0, [key, value]);
    m.clear();
    entries.forEach(function (e) { m.set(e[0], e[1]); });
  }

  function newModel(topic) {
    var m = new Map([["version", VERSION]]);
    if (topic === "device") { m.set("room", ""); m.set("number", ""); }
    if (topic === "network") m.set("wifi", new Map([["ssid", ""], ["hidden", false]]));
    if (topic === "admin") m.set("password", "");
    if (topic === "netdrives") m.set("services", [newService()]);
    return m;
  }
  function newService() { return new Map([["name", ""], ["drives", [new Map([["name", ""], ["url", ""]])]]]); }

  // The data of an opened file in today's form: netdrives.json as the bare
  // list of services (before "version" 1) becomes {"version": 1, "services"}.
  function upgrade(topic, data) {
    if (topic === "netdrives" && Array.isArray(data)) return new Map([["version", VERSION], ["services", data]]);
    return data;
  }

  // --- ZIP (stored, without compression) ------------------------------------------

  var CRC_TABLE = (function () {
    var t = [];
    for (var n = 0; n < 256; n++) {
      var c = n;
      for (var k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
      t.push(c >>> 0);
    }
    return t;
  })();
  function crc32(b) {
    var c = 0xffffffff;
    for (var i = 0; i < b.length; i++) c = CRC_TABLE[(c ^ b[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }

  // FILES: [{name, data: Uint8Array}]; DATE: a Date for the entries.
  function zip(files, date) {
    var time = (date.getHours() << 11) | (date.getMinutes() << 5) | (date.getSeconds() >> 1);
    var day = ((date.getFullYear() - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate();
    var parts = [], central = [], offset = 0;
    function header(size) { var b = new Uint8Array(size); return { b: b, v: new DataView(b.buffer) }; }
    files.forEach(function (f) {
      var name = new TextEncoder().encode(f.name), crc = crc32(f.data);
      var h = header(30 + name.length), v = h.v;
      v.setUint32(0, 0x04034b50, true); v.setUint16(4, 20, true); v.setUint16(6, 0x0800, true);
      v.setUint16(8, 0, true); v.setUint16(10, time, true); v.setUint16(12, day, true);
      v.setUint32(14, crc, true); v.setUint32(18, f.data.length, true); v.setUint32(22, f.data.length, true);
      v.setUint16(26, name.length, true); v.setUint16(28, 0, true);
      h.b.set(name, 30);
      var ch = header(46 + name.length), w = ch.v;
      w.setUint32(0, 0x02014b50, true); w.setUint16(4, 20, true); w.setUint16(6, 20, true);
      w.setUint16(8, 0x0800, true); w.setUint16(10, 0, true); w.setUint16(12, time, true); w.setUint16(14, day, true);
      w.setUint32(16, crc, true); w.setUint32(20, f.data.length, true); w.setUint32(24, f.data.length, true);
      w.setUint16(28, name.length, true); w.setUint32(38, 0x81a40000, true); w.setUint32(42, offset, true);
      ch.b.set(name, 46);
      parts.push(h.b, f.data);
      central.push(ch.b);
      offset += h.b.length + f.data.length;
    });
    var size = central.reduce(function (s, b) { return s + b.length; }, 0);
    var end = header(22), e = end.v;
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true);
    e.setUint32(12, size, true); e.setUint32(16, offset, true);
    var all = parts.concat(central, [end.b]), total = all.reduce(function (s, b) { return s + b.length; }, 0);
    var out = new Uint8Array(total), at = 0;
    all.forEach(function (b) { out.set(b, at); at += b.length; });
    return out;
  }

  // The entries of a ZIP: [{name, method, data}], data still compressed
  // for method 8 (deflate). Throws an Error for what is not a ZIP.
  function unzipEntries(b) {
    var v = new DataView(b.buffer, b.byteOffset, b.byteLength), end = -1;
    for (var i = b.length - 22; i >= 0 && i >= b.length - 22 - 65535; i--) {
      if (v.getUint32(i, true) === 0x06054b50) { end = i; break; }
    }
    if (end < 0) throw new Error("not a zip");
    var count = v.getUint16(end + 10, true), at = v.getUint32(end + 16, true), entries = [];
    for (var n = 0; n < count; n++) {
      if (v.getUint32(at, true) !== 0x02014b50) throw new Error("bad zip");
      var flags = v.getUint16(at + 8, true), method = v.getUint16(at + 10, true);
      var csize = v.getUint32(at + 20, true), nlen = v.getUint16(at + 28, true);
      var elen = v.getUint16(at + 30, true), clen = v.getUint16(at + 32, true), local = v.getUint32(at + 42, true);
      var name = new TextDecoder().decode(b.subarray(at + 46, at + 46 + nlen));
      at += 46 + nlen + elen + clen;
      if (name.endsWith("/")) continue;
      var start = local + 30 + v.getUint16(local + 26, true) + v.getUint16(local + 28, true);
      entries.push({ name: name, method: flags & 1 ? -1 : method, data: b.subarray(start, start + csize) });
    }
    return entries;
  }

  return {
    TOPICS: TOPICS, PyFloat: PyFloat, num: num, floatRepr: floatRepr, Problem: Problem,
    checkFile: checkFile, checkData: checkData, dumps: dumps, topicOf: topicOf, put: put,
    newModel: newModel, newService: newService, upgrade: upgrade, zip: zip, unzipEntries: unzipEntries, printerUri: printerUri
  };
})();
