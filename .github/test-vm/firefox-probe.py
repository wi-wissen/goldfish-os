#!/usr/bin/env python3
"""Asks a running Firefox about its state, for check 20 of the VM test.

    firefox-probe.py COMMAND [ARGS...]

Firefox must run with --marionette (port 2828 on 127.0.0.1), with
MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1 (needed to read the browser window), and
with remote.prefs.recommended=false in user.js, so that Marionette does not
change any preference (by default it would, for example, switch off the
restoring of tabs after a crash, which is what the test checks). The test
starts Firefox like that in schule's session; this script runs as root in the
VM and only talks to it.

Commands (each prints one line of JSON):
    tabs                 the addresses of the open tabs
    open URL...          opens each address in a new tab
    translations EN FR   loads both pages and reports, for each, whether the
                         translation button in the address bar is shown,
                         whether the language is a never-translate language,
                         and whether the translation offer (panel) opened
    install-blocked URL  installs the add-on from URL (as a click on "Add to
                         Firefox" on addons.mozilla.org does after the prompt)
                         and reports whether it is active
    about-config         loads about:config and reports whether it is blocked
    toolbars-newtab      opens a new tab (as Ctrl+T) and reports whether the
                         bookmarks toolbar and the account button are shown
    toolbars-page URL    loads URL in the current tab and reports the same
    policy-errors        what about:policies would list under Errors
    state                version, languages, add-ons and packaging of Firefox
    video URL            opens a video file and reports what was decoded
    quit                 quits Firefox
"""

import json
import socket
import sys
import time


class Marionette:
    def __init__(self):
        deadline = time.time() + 120
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", 2828), timeout=120)
                self.stream = self.sock.makefile("rb")
                self.number = 0
                self.receive()  # greeting
                break
            except (OSError, EOFError):
                if time.time() > deadline:
                    raise
                time.sleep(2)
        self.command("WebDriver:NewSession", {"capabilities": {}})

    def receive(self):
        length = b""
        while (char := self.stream.read(1)) != b":":
            if not char:
                raise EOFError("Marionette closed the connection")
            length += char
        return json.loads(self.stream.read(int(length)))

    def command(self, name, parameters=None):
        self.number += 1
        data = json.dumps([0, self.number, name, parameters or {}]).encode()
        self.sock.sendall(str(len(data)).encode() + b":" + data)
        reply = self.receive()
        if reply[2]:
            raise RuntimeError(f"{name}: {reply[2].get('message', reply[2])}")
        return reply[3]

    def chrome(self, script, args=None, asynchronous=False):
        """Runs JavaScript in the browser window (not in a page)."""
        self.command("Marionette:SetContext", {"value": "chrome"})
        try:
            name = "WebDriver:ExecuteAsyncScript" if asynchronous else "WebDriver:ExecuteScript"
            return self.command(name, {"script": script, "args": args or [],
                                       "scriptTimeout": 120000}).get("value")
        finally:
            self.command("Marionette:SetContext", {"value": "content"})


TABS = "return gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec);"

# Makes Firefox collect the tabs' state and write its session file now and returns the tabs it knows
# (in memory) and the tabs in the file it wrote. SessionSaver and
# SessionStore moved from resource:///modules/sessionstore/ to moz-src:///.
SAVE_SESSION = """
const resolve = arguments[arguments.length - 1];
function load(name) {
    for (const uri of ["moz-src:///browser/components/sessionstore/" + name + ".sys.mjs",
                       "resource:///modules/sessionstore/" + name + ".sys.mjs"]) {
        try { return ChromeUtils.importESModule(uri)[name]; } catch (e) {}
    }
    throw new Error(name + " not found");
}
const urls = state => (state.windows || []).flatMap(w => (w.tabs || []).map(
    t => (t.entries || []).map(e => e.url).join(" ")));
(async () => {
    const saver = load("SessionSaver"), store = load("SessionStore");
    // Collects the tabs' history from their pages first, as Firefox does
    // before it closes a window.
    await load("TabStateFlusher").flushWindow(window);
    const path = PathUtils.join(PathUtils.profileDir, "sessionstore-backups", "recovery.jsonlz4");
    const started = Date.now();
    await saver.run();
    const info = await IOUtils.stat(path);
    const file = await IOUtils.readJSON(path, {decompress: true});
    return {saved: true, writtenAfterRequest: info.lastModified >= started - 1000,
            memoryTabs: urls(JSON.parse(store.getBrowserState())), fileTabs: urls(file),
            historyCounts: gBrowser.tabs.map(t => t.linkedBrowser.browsingContext?.sessionHistory?.count ?? null)};
})().then(resolve, e => resolve({saved: false, error: String(e)}));
"""

TRANSLATION_STATE = """
const { TranslationsParent } = ChromeUtils.importESModule("resource://gre/actors/TranslationsParent.sys.mjs");
const button = document.getElementById("translations-button");
const panel = document.getElementById("full-page-translations-panel");
let detected = null;
try {
    detected = gBrowser.selectedBrowser.browsingContext.currentWindowGlobal
        .getActor("Translations").languageState.detectedLanguages;
} catch (e) {}
return {
    enabled: Services.prefs.getBoolPref("browser.translations.enable", false),
    neverTranslate: Services.prefs.getStringPref("browser.translations.neverTranslateLanguages", ""),
    docLang: detected ? detected.docLangTag : null,
    userLang: detected ? detected.userLangTag : null,
    supported: detected ? detected.isDocLangTagSupported : null,
    neverTranslateThisLanguage: detected ? TranslationsParent.shouldNeverTranslateLanguage(detected.docLangTag) : null,
    buttonShown: button ? !button.hidden : false,
    offerOpen: panel ? panel.state == "open" || panel.state == "showing" : false,
};
"""

INSTALL = """
const resolve = arguments[arguments.length - 1];
const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
const report = async (result, id) => {
    const addon = id ? await AddonManager.getAddonByID(id) : null;
    resolve({result, id, installed: !!addon,
             active: addon ? addon.isActive : false, appDisabled: addon ? addon.appDisabled : null});
};
AddonManager.getInstallForURL(arguments[0], {telemetryInfo: {source: "amo"}}).then(install => {
    install.addListener({
        onDownloadFailed: i => report("download failed: " + i.error),
        onInstallFailed: i => report("install failed: " + i.error, i.addon && i.addon.id),
        onInstallCancelled: i => report("install cancelled: " + i.error, i.addon && i.addon.id),
        onInstallEnded: (i, addon) => setTimeout(() => report("install ended", addon.id), 2000),
    });
    install.install().catch(e => report("install() rejected: " + e));
}, e => report("no install: " + e));
"""


TOOLBARS = """
const toolbar = document.getElementById("PersonalToolbar");
const account = document.getElementById("fxa-toolbar-menu-button");
return {
    url: gBrowser.currentURI.spec,
    bookmarksToolbarShown: !toolbar.collapsed && toolbar.checkVisibility(),
    bookmarkItems: document.getElementById("PlacesToolbarItems").childElementCount,
    accountButtonInToolbar: !!account,
    accountButtonShown: account ? account.checkVisibility() : false,
    accountsEnabled: Services.prefs.getBoolPref("identity.fxaccounts.enabled"),
    toolbarVisibility: Services.prefs.getCharPref("browser.toolbars.bookmarks.visibility"),
};
"""

# Version, language and add-ons of the running Firefox, and how it is
# packaged (Flatpak or not, file dialogs through the portal or its own).
STATE = """
const resolve = arguments[arguments.length - 1];
const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
const pref = (name) => {
    const type = Services.prefs.getPrefType(name);
    if (type == Services.prefs.PREF_INT) return Services.prefs.getIntPref(name);
    if (type == Services.prefs.PREF_BOOL) return Services.prefs.getBoolPref(name);
    if (type == Services.prefs.PREF_STRING) return Services.prefs.getStringPref(name);
    return null;
};
let sysconfd = null;
try { sysconfd = Services.dirsvc.get("SysConfD", Ci.nsIFile).path; } catch (e) {}
AddonManager.getAllAddons().then(all => resolve({
    version: Services.appinfo.version,
    buildID: Services.appinfo.appBuildID,
    appLocales: Services.locale.appLocalesAsBCP47,
    requestedLocales: Services.locale.requestedLocales,
    profile: Services.dirsvc.get("ProfD", Ci.nsIFile).path,
    sysconfd,
    policiesStatus: Services.policies.status,
    filePickerPortal: pref("widget.use-xdg-desktop-portal.file-picker"),
    downloadDir: pref("browser.download.dir"),
    addons: all.filter(a => !a.isBuiltin && !a.isSystem && a.type != "theme")
        .map(a => ({id: a.id, version: a.version, active: a.isActive, appDisabled: a.appDisabled,
                    location: a.location ? a.location.name : null})),
}));
"""

# Plays the first <video> of the current page and reports what was decoded.
VIDEO = """
const resolve = arguments[arguments.length - 1];
const v = document.querySelector("video");
if (!v) { resolve({found: false}); return; }
v.muted = false;
v.play().catch(e => {});
setTimeout(() => {
    const q = v.getVideoPlaybackQuality();
    resolve({found: true, currentTime: v.currentTime, paused: v.paused, error: v.error ? v.error.code : null,
             videoWidth: v.videoWidth, videoHeight: v.videoHeight, hasAudio: v.mozHasAudio,
             decodedFrames: q.totalVideoFrames, droppedFrames: q.droppedVideoFrames});
}, 6000);
"""

# What about:policies lists under Errors (aboutPolicies.js, generateErrors).
POLICY_ERRORS = """
const {PolicyFailures} = ChromeUtils.importESModule("resource://gre/modules/PoliciesHelpers.sys.mjs");
const prefixes = ["Enterprise Policies", "PolicySchemaValidator", "Policies", "WindowsGPOParser",
    "Enterprise Policies Child", "BookmarksPolicies", "ProxyPolicies", "WebsiteFilter Policy",
    "macOSPoliciesParser"];
const storage = Cc["@mozilla.org/consoleAPI-storage;1"].getService(Ci.nsIConsoleAPIStorage);
const messages = storage.getEvents().filter(e => prefixes.includes(e.prefix))
    .map(e => String(e.arguments[0]));
return {status: Services.policies.status, failures: PolicyFailures.getAll(), messages};
"""


def wait_for_translation_state(m, lang):
    """The language detection runs after the page has loaded; wait for it."""
    state = {}
    for _ in range(45):
        time.sleep(1)
        state = m.chrome(TRANSLATION_STATE)
        if state["docLang"] and state["docLang"].startswith(lang):
            # A few more seconds for the button and the offer to appear.
            time.sleep(5)
            return m.chrome(TRANSLATION_STATE)
    return state


def main(argv):
    m = Marionette()
    command = argv[0]
    if command == "tabs":
        result = m.chrome(TABS)
    elif command == "open":
        for url in argv[1:]:
            m.chrome("gBrowser.selectedTab = gBrowser.addTab(arguments[0], "
                     "{triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal()});", [url])
            time.sleep(3)
        result = m.chrome(TABS)
    elif command == "save-session":
        # Writes the session (sessionstore-backups/recovery.jsonlz4) now, as
        # Firefox does every 15 s while the user is active. Without input
        # (as in the VM) Firefox counts the user as idle after 3 minutes and
        # then saves only once an hour.
        result = m.chrome(SAVE_SESSION, asynchronous=True)
    elif command == "translations":
        result = {}
        for url, lang in ((argv[1], "en"), (argv[2], "fr")):
            m.command("WebDriver:Navigate", {"url": url})
            result[lang] = wait_for_translation_state(m, lang)
    elif command == "install-blocked":
        result = m.chrome(INSTALL, [argv[1]], asynchronous=True)
    elif command == "toolbars-newtab":
        # A new tab as the user opens it (Ctrl+T shows the new tab page).
        m.chrome("BrowserCommands.openTab();")
        time.sleep(4)
        result = m.chrome(TOOLBARS)
    elif command == "toolbars-page":
        m.command("WebDriver:Navigate", {"url": argv[1]})
        time.sleep(3)
        result = m.chrome(TOOLBARS)
    elif command == "click-button":
        result = m.chrome("const b = document.getElementById(arguments[0]);"
                          "if (!b) return {found: false};"
                          "const shown = b.checkVisibility();"
                          # An extension's toolbar item reacts only to a click
                          # on its inner button.
                          "const t = b.querySelector('.unified-extensions-item-action-button') || b;"
                          "t.click();"
                          "return {found: true, shown, clicked: t.id};", [argv[1]])
    elif command == "state":
        result = m.chrome(STATE, asynchronous=True)
    elif command == "video":
        # Opens URL (a video file) in the current tab and plays it.
        m.command("WebDriver:Navigate", {"url": argv[1]})
        time.sleep(3)
        result = m.command("WebDriver:ExecuteAsyncScript", {"script": VIDEO, "args": [],
                                                             "scriptTimeout": 60000}).get("value")
    elif command == "quit":
        m.command("Marionette:Quit", {"flags": ["eAttemptQuit"]})
        print(json.dumps({"quit": True}))
        return
    elif command == "policy-errors":
        result = m.chrome(POLICY_ERRORS)
    elif command == "about-config":
        try:
            m.command("WebDriver:Navigate", {"url": "about:config"})
            result = {"blocked": False, "url": m.command("WebDriver:GetCurrentURL")["value"]}
        except RuntimeError as error:
            result = {"blocked": "blockedByPolicy" in str(error), "error": str(error)[:200]}
    else:
        sys.exit(__doc__)
    print(json.dumps(result))
    # Leave the session without closing Firefox.
    m.command("WebDriver:DeleteSession")


if __name__ == "__main__":
    main(sys.argv[1:])
