"""Looks into a running LibreOffice Impress over UNO (VM test, check 21).

Runs inside the LibreOffice Flatpak, as the account whose LibreOffice runs:
  flatpak run --command=sh org.libreoffice.LibreOffice -c \
      'URE_BOOTSTRAP=vnd.sun.star.pathname:/app/libreoffice/program/fundamentalrc \
       PYTHONPATH=/app/libreoffice/program python3 lo-impress-probe.py COMMAND'
(Without URE_BOOTSTRAP, pyuno has no type library and the bridge breaks.)
LibreOffice must have been started with
  --accept=socket,host=127.0.0.1,port=2002;urp;

lo-impress-probe.py state
    Prints one line per open Impress window: its title, the classic toolbars
    that are visible in it, and the number of shapes on its current slide.
lo-impress-probe.py insert-rectangle
    Inserts a rectangle with the command of the rectangle button in the tab
    "Einfügen" of the tabbed interface (.uno:BasicShapes.rectangle, checked
    against the tabbed interface's own definition). With the Ctrl modifier,
    as with Ctrl+Enter on the button, Impress draws it at a default size in
    the middle of the slide and selects it.
lo-impress-probe.py new
    Opens a new presentation, as File > New does.
lo-impress-probe.py discard
    Marks every open presentation as unchanged, so that LibreOffice quits
    without asking whether to save.
"""

import sys
import time
import xml.etree.ElementTree as ET

import uno
from com.sun.star.beans import PropertyValue

IMPRESS = "com.sun.star.presentation.PresentationDocument"
NOTEBOOKBAR = "/app/libreoffice/share/config/soffice.cfg/modules/simpress/ui/notebookbar.ui"
RECTANGLE = ".uno:BasicShapes.rectangle"
KEY_MOD1 = 8192  # Ctrl


def prop(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


def connect():
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    error = None
    for _ in range(60):
        try:
            ctx = resolver.resolve("uno:socket,host=127.0.0.1,port=2002;urp;StarOffice.ComponentContext")
            return ctx, ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        except Exception as e:  # LibreOffice is still starting
            error = e
            time.sleep(1)
    sys.exit(f"could not connect to LibreOffice: {error}")


def impress_frames(desktop):
    frames = desktop.getFrames()
    for i in range(frames.getCount()):
        frame = frames.getByIndex(i)
        controller = frame.getController()
        model = controller.getModel() if controller else None
        if model is not None and model.supportsService(IMPRESS):
            yield frame


def visible_toolbars(frame):
    layout = frame.LayoutManager
    names = []
    for element in layout.getElements():
        url = element.ResourceURL
        if url.startswith("private:resource/toolbar/") and layout.isElementVisible(url):
            names.append(url[len("private:resource/toolbar/"):])
    return sorted(names)


def state(desktop):
    found = False
    for frame in impress_frames(desktop):
        found = True
        page = frame.getController().getCurrentPage()
        toolbars = visible_toolbars(frame)
        print(f"{frame.Title}: toolbars={','.join(toolbars) or 'none'} shapes={page.getCount()}")
    if not found:
        sys.exit("no Impress window")


def insert_tab_commands():
    """The commands of the tab "Einfügen" (~Insert) of Impress's tabbed interface."""
    root = ET.parse(NOTEBOOKBAR).getroot()
    for tabs in root.iter("object"):
        if tabs.get("class") != "sfxlo-NotebookbarTabControl":
            continue
        page = None
        for child in tabs.findall("child"):
            obj = child.find("object")
            if obj is None:
                continue
            if child.get("type") != "tab":
                page = obj
                continue
            label = next((p.text for p in obj.findall("property") if p.get("name") == "label"), "")
            if label == "~Insert" and page is not None:
                return {p.text for p in page.iter("property") if p.get("name") == "action-name"}
    sys.exit("the tabbed interface has no tab ~Insert")


def insert_rectangle(ctx, desktop):
    if RECTANGLE not in insert_tab_commands():
        sys.exit(f"the tab Einfügen has no button {RECTANGLE}")
    frame = next(impress_frames(desktop), None)
    if frame is None:
        sys.exit("no Impress window")
    page = frame.getController().getCurrentPage()
    before = page.getCount()
    helper = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.DispatchHelper", ctx)
    helper.executeDispatch(frame, RECTANGLE, "", 0, (prop("KeyModifier", KEY_MOD1),))
    time.sleep(2)
    after = page.getCount()
    selection = frame.getController().getSelection()
    selected = selection.getCount() if selection is not None and hasattr(selection, "getCount") else 0
    print(f"{RECTANGLE} from the tab Einfügen: shapes {before} -> {after}, selected {selected}")
    if after != before + 1 or selected != 1:
        sys.exit("the rectangle was not inserted and selected")


def new_presentation(desktop):
    desktop.loadComponentFromURL("private:factory/simpress", "_blank", 0, ())
    time.sleep(5)


def discard(desktop):
    for frame in impress_frames(desktop):
        frame.getController().getModel().setModified(False)


def main():
    ctx, desktop = connect()
    command = sys.argv[1] if len(sys.argv) > 1 else "state"
    if command == "state":
        state(desktop)
    elif command == "insert-rectangle":
        insert_rectangle(ctx, desktop)
    elif command == "new":
        new_presentation(desktop)
    elif command == "discard":
        discard(desktop)
    else:
        sys.exit(f"unknown command {command}")


main()
