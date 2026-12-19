"""TEST ONLY, on the school server: connects to a device's classroom port
with a fresh key and a certificate of the school's key for PRINCIPAL
(PRINCIPAL "none": with the school's key itself, without a certificate);
MODE "lock" sends lock and view messages, "view" asks for the view command.
Prints sshd's verdict: the exit status of ssh and the end of its errors."""
import subprocess
import sys
import tempfile
sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom as gc  # noqa: E402

address, principal, mode = sys.argv[1:4]
work = tempfile.mkdtemp()
subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", work + "/k"], check=True)
identity = work + "/k"
if principal == "none":
    identity = gc.KEY   # the school's key itself, without a certificate
else:
    subprocess.run(["ssh-keygen", "-q", "-s", gc.KEY, "-I", "s5-test", "-n", principal, "-V", "-5m:+10m",
                    work + "/k.pub"], check=True)
command = ["ssh", "-F", "none", "-T", "-i", identity, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
           "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "ConnectTimeout=5",
           "-p", str(gc.SSH_PORT), "-l", gc.SSH_USER, address]
data = b""
if mode == "view":
    command.append("view watch")
else:
    data = gc.encode({"cmd": "lock", "on": True}) + gc.encode({"cmd": "view", "mode": "watch", "id": 1})
result = subprocess.run(command, input=data, capture_output=True, timeout=30)
print(result.returncode, result.stdout[:200], result.stderr.decode(errors="replace").strip()[-200:])
