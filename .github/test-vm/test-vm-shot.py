#!/usr/bin/env python3
"""Checks vm-shot.py without a VM: when it takes the picture, and how it talks to QEMU's monitor."""

import importlib.util
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "vm-shot.py")
spec = importlib.util.spec_from_file_location("vm_shot", SCRIPT)
vm_shot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm_shot)


def ppm(value):
    return b"P6\n2 1\n255\n" + bytes([value]) * 6


class RestTest(unittest.TestCase):
    def rest(self, pictures):
        """The answer and the seconds it took, if the screen shows PICTURES one after the other and then stays."""
        now = [0.0]
        shown = iter(pictures)
        last = [None]

        def look():
            last[0] = next(shown, last[0])
            return last[0]

        def pause(seconds):
            now[0] += seconds
        return vm_shot.wait_for_rest(look, 4, lambda: now[0], pause), round(now[0], 1)

    def test_a_still_screen_is_taken_at_once(self):
        self.assertEqual(self.rest([ppm(9)]), (True, 0.4))

    def test_it_waits_until_the_screen_rests(self):
        self.assertEqual(self.rest([ppm(1), ppm(2), ppm(3)]), (True, 1.2))

    def test_a_blanked_screen_is_not_a_picture(self):
        self.assertEqual(self.rest([ppm(0), ppm(0), ppm(0), ppm(5)]), (True, 1.6))

    def test_what_never_rests_is_taken_after_the_old_pause(self):
        for pictures in ([ppm(value % 250 + 1) for value in range(99)], [ppm(0)]):
            answer, seconds = self.rest(pictures)
            self.assertFalse(answer)
            self.assertGreaterEqual(seconds, 4)
            self.assertLess(seconds, 4.5)


class MonitorTest(unittest.TestCase):
    def shot(self, refuse=False):
        """Runs the script against a stand-in of the monitor. Returns the commands it got, the exit status and the files."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "monitor.sock")
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(path)
            server.listen(1)
            commands = []

            def serve():
                peer, _ = server.accept()
                with peer, peer.makefile("rb") as lines:
                    peer.sendall(b"QEMU 10.2 monitor - type 'help' for more information\r\n(qemu) ")
                    for line in lines:
                        words = line.decode().split()
                        commands.append(" ".join([words[0]] + [os.path.basename(word) for word in words[1:]]))
                        if words[0] == "screendump" and not refuse:
                            with open(words[1], "wb") as file:
                                file.write(b"png" if "png" in words else ppm(7))
                        peer.sendall(line + (b"Error: no\r\n" if refuse else b"") + b"(qemu) ")
            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            done = subprocess.run([sys.executable, SCRIPT, path, os.path.join(folder, "a.png")], stderr=subprocess.DEVNULL, timeout=30)
            thread.join(10)
            server.close()
            return commands, done.returncode, sorted(name for name in os.listdir(folder) if not name.endswith(".sock"))

    def test_it_wakes_looks_twice_and_writes_the_picture(self):
        commands, status, files = self.shot()
        self.assertEqual(commands, ["sendkey shift", "screendump a.png.look", "screendump a.png.look", "screendump a.png -f png"])
        self.assertEqual((status, files), (0, ["a.png"]))

    def test_an_error_of_qemu_is_an_error(self):
        _, status, files = self.shot(refuse=True)
        self.assertNotEqual(status, 0)
        self.assertEqual(files, [])


if __name__ == "__main__":
    unittest.main()
