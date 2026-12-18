"""The signs ("Melden") of the classroom management (classroom/).

A pupil raises one sign from the classroom indicator in the top bar (the
GNOME Shell extension, extension/controls.js, holds the same list); the
teacher's app shows it on the device's tile with its place in the order in
which the signs came. Changing the sign keeps that place; the teacher can
take one or all of them away. The icons are drawn for Goldfish OS
(icons/signs/, 16 px symbolic, installed into the hicolor theme).
"""

# (name, English, German), in the order of the menu.
SIGNS = (
    ("question", "Question", "Frage"),
    ("thumbs-up", "Thumbs up", "Daumen hoch"),
    ("thumbs-down", "Thumbs down", "Daumen runter"),
    ("done", "Done", "Fertig"),
    ("break", "Break", "Pause"),
    ("slower", "Slower, please", "Bitte langsamer"),
    ("faster", "Faster, please", "Bitte schneller"),
)
NAMES = tuple(name for name, _en, _de in SIGNS)
ICON_PREFIX = "io.github.wi_wissen.GoldfishOS.Classroom-sign-"


def icon_name(sign):
    return f"{ICON_PREFIX}{sign}-symbolic"


def label(sign, tr):
    for name, english, german in SIGNS:
        if name == sign:
            return tr(english, german)
    return sign
