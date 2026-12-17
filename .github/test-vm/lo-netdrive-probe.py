"""Saves a document from the LibreOffice Flatpak to a network drive (VM test
of "My files", netdrives-test.sh).

Runs inside the LibreOffice Flatpak, like lo-impress-probe.py (see there for
the command line); LibreOffice must listen on port 2002 (--accept).

    lo-netdrive-probe.py save URI TEXT
        Opens a new Writer document with TEXT and saves it as OpenDocument
        to URI (smb://... or dav://...), the address the file dialog hands
        LibreOffice for a file on the drive. LibreOffice writes it through
        GIO and gvfs, as when a user saves there. Then opens the saved file
        again from URI and prints its text.
"""

import sys
import time

import uno
from com.sun.star.beans import PropertyValue


def prop(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


def connect():
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    error = None
    for _ in range(90):
        try:
            ctx = resolver.resolve("uno:socket,host=127.0.0.1,port=2002;urp;StarOffice.ComponentContext")
            return ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        except Exception as e:  # LibreOffice is still starting
            error = e
            time.sleep(1)
    sys.exit(f"could not connect to LibreOffice: {error}")


def main():
    command, uri, text = sys.argv[1:4]
    if command != "save":
        sys.exit(f"unknown command {command}")
    desktop = connect()
    doc = desktop.loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
    doc.Text.setString(text)
    doc.storeToURL(uri, (prop("FilterName", "writer8"),))
    doc.setModified(False)
    print(f"saved {uri}", flush=True)
    # Both documents stay open (the test ends LibreOffice): closing the new
    # document right before loading once made Writer abort in its idle
    # handler (run 49967817743), which has nothing to do with the drive.
    again = desktop.loadComponentFromURL(uri, "_blank", 0, (prop("Hidden", True), prop("ReadOnly", True)))
    print(f"read back: {again.Text.getString()}")


if __name__ == "__main__":
    main()
