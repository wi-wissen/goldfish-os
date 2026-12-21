# Awkward account names in a drive name with {user} (check 30e): cleaned,
# never refused. Run on the device with the installed program.
import importlib.machinery
import importlib.util
import sys

loader = importlib.machinery.SourceFileLoader("netdrives", sys.argv[1] if len(sys.argv) > 1 else "/usr/libexec/goldfish-netdrives/goldfish-netdrives")
module = importlib.util.module_from_spec(importlib.util.spec_from_loader("netdrives", loader))
loader.exec_module(module)
cases = {("Cloud {user}", "max.muster"): "Cloud max.muster",
         ("{user}", "GOLDTEST/max\\muster\t\x07"): "GOLDTEST max muster",
         ("{user}", "/\\\x00 "): "Netzlaufwerk", ("Ordner {user}", "\x01/"): "Ordner",
         ("{user}", "ä" * 100): "ä" * 64, ("Klasse 7/8", "max"): "Klasse 7/8"}
bad = {repr(k): module.drive_name(*k) for k, v in cases.items() if module.drive_name(*k) != v}
print(bad or "ok")
sys.exit(1 if bad else 0)
