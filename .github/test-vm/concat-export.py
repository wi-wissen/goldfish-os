#!/usr/bin/python3
"""Cuts and exports a video with Concat, without its window (VM test, check 19).

    concat-export.py INPUT.mp4 OUTPUT.mp4

Runs as schule in the VM. Concat has a built-in MCP server ("concat --mcp
headless"): JSON-RPC over stdin and stdout, with the same project and export
code as the window. This script uses it like a person would use the editor:
new project in ~/Videos, import the video, put it on the timeline, split it
at 2 seconds, delete the second part, save, export. The exported file is
checked on the runner (length about 2 seconds, first colour of the input).

CONCAT_PROJECT names the project (default Concat-Test; the website
pictures use another name), CONCAT_SPLIT the time of the split in seconds
(default 2).

Concat is started without extra permissions on the command line, so the
project in the home folder only works if the image's Flatpak override
(filesystems=home) is in place.
"""

import json
import os
import shutil
import subprocess
import sys

SPLIT_AT = float(os.environ.get("CONCAT_SPLIT", "2"))


class Concat:
    def __init__(self):
        self.process = subprocess.Popen(
            ["flatpak", "run", "app.concat.editor", "--mcp", "headless"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.next_id = 0

    def send(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def call(self, method, params):
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params})
        while True:
            line = self.process.stdout.readline()
            if not line:
                raise SystemExit(f"Concat ended during {method}")
            message = json.loads(line)
            if message.get("id") == self.next_id:
                return message

    def tool(self, tool_name, **arguments):
        answer = self.call("tools/call", {"name": tool_name, "arguments": arguments})
        print(f"{tool_name}: {json.dumps(answer)[:400]}", flush=True)
        result = answer.get("result", {})
        if "error" in answer or result.get("isError"):
            raise SystemExit(f"Concat: {tool_name} failed")
        content = result.get("structuredContent")
        if content is None:
            try:
                content = json.loads(result["content"][0]["text"])
            except (KeyError, IndexError, ValueError):
                content = {}
        return content


def clips_on(timeline, track_id):
    clips = [c for c in timeline["timeline"]["clips"] if track_id in (c.get("track"), c.get("trackId"))]
    print("clips: " + json.dumps(clips)[:600])
    return clips


def main(source, output):
    # Concat writes only below the real path of the home folder
    # (/var/home/schule; /home is a link to /var/home).
    source, output = os.path.realpath(source), os.path.realpath(output)
    videos = os.path.dirname(output)
    name = os.environ.get("CONCAT_PROJECT", "Concat-Test")
    project = os.path.join(videos, name)
    shutil.rmtree(project, ignore_errors=True)
    if os.path.exists(output):
        os.remove(output)

    concat = Concat()
    concat.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "goldfish-vm-test", "version": "1"}})
    concat.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    concat.tool("concat_version")

    concat.tool("project_create", location=videos, name=name)
    media = concat.tool("media_import", path=project, file=source)
    timeline = concat.tool("timeline_read", path=project)
    # The last track is the lowest video track, where a dropped clip goes.
    track = timeline["timeline"]["tracks"][-1]["id"]
    concat.tool("clip_add", path=project, mediaId=media["createdId"], trackId=track, start=0.0)
    clip = clips_on(concat.tool("timeline_read", path=project), track)[0]["id"]
    concat.tool("clips_split", path=project, clipIds=[clip], time=SPLIT_AT)
    clips = clips_on(concat.tool("timeline_read", path=project), track)
    if len(clips) != 2:
        raise SystemExit(f"expected 2 clips after the split, found {len(clips)}")
    print("clips after the split: " + json.dumps(clips)[:600])
    # The two parts in timeline order; the second one is deleted.
    second = max(clips, key=lambda c: c.get("start", 0))["id"]
    concat.tool("clips_remove", path=project, clipIds=[second])
    concat.tool("project_save", path=project)

    job = concat.tool("export_start", path=project, output=output).get("job")
    status = concat.tool("export_wait", job=job, timeoutSeconds=600)
    if status.get("state") != "done" or not os.path.getsize(output):
        raise SystemExit(f"export did not finish: {json.dumps(status)}")
    concat.process.stdin.close()
    concat.process.wait(timeout=30)
    print(f"exported {output} ({os.path.getsize(output)} bytes)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
