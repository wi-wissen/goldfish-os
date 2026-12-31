#!/usr/bin/env python3
"""Opens a session as GDM's session worker does, for the reset test.

    session.py USER COMMAND

Runs as root: the account and session parts of the PAM service gdm-password
(systemd-logind makes the session and moves this process into its scope),
then COMMAND in bash as USER. When the command ends or a line arrives on the
FIFO /run/goldfish-test-end, the session is closed. Prints what PAM says.
"""

import ctypes
import ctypes.util
import os
import pwd
import signal
import sys

SERVICE = "gdm-password"
PAM_ESTABLISH_CRED, PAM_DELETE_CRED = 0x2, 0x4
END = "/run/goldfish-test-end"

CONV_FUNC = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p)


class PamConv(ctypes.Structure):
    _fields_ = [("conv", CONV_FUNC), ("appdata_ptr", ctypes.c_void_p)]


def main():
    user, command = sys.argv[1:3]
    pam = ctypes.CDLL(ctypes.util.find_library("pam"))
    pam.pam_strerror.restype = ctypes.c_char_p
    pam.pam_getenvlist.restype = ctypes.POINTER(ctypes.c_char_p)
    handle = ctypes.c_void_p()

    def check(result, what):
        if result != 0:
            sys.exit(f"{what}: {pam.pam_strerror(handle, result).decode()}")

    conversation = PamConv(CONV_FUNC(lambda *_: 19), None)    # PAM_CONV_ERR: nothing to answer
    check(pam.pam_start(SERVICE.encode(), user.encode(), ctypes.byref(conversation), ctypes.byref(handle)), "pam_start")
    check(pam.pam_putenv(handle, b"XDG_SESSION_CLASS=user"), "pam_putenv")
    check(pam.pam_putenv(handle, b"XDG_SESSION_TYPE=wayland"), "pam_putenv")
    check(pam.pam_acct_mgmt(handle, 0), "account")
    check(pam.pam_setcred(handle, PAM_ESTABLISH_CRED), "credentials")
    check(pam.pam_open_session(handle, 0), "session")
    environment = {}
    listed = pam.pam_getenvlist(handle)
    index = 0
    while listed[index]:
        name, _, value = listed[index].decode().partition("=")
        environment[name] = value
        index += 1
    entry = pwd.getpwnam(user)
    if os.path.exists(END):
        os.unlink(END)
    os.mkfifo(END, 0o600)
    child = os.fork()
    if child == 0:
        os.setsid()
        os.initgroups(user, entry.pw_gid)
        os.setgid(entry.pw_gid)
        os.setuid(entry.pw_uid)
        os.chdir(entry.pw_dir)
        environment.update(HOME=entry.pw_dir, USER=user, LOGNAME=user, SHELL=entry.pw_shell, PATH=os.environ["PATH"])
        os.execve("/usr/bin/bash", ["bash", "-c", command], environment)
    with open(END, encoding="ascii") as end:
        end.readline()
    # The session's first program ends; what it left running is logind's.
    os.kill(child, signal.SIGKILL)
    os.waitpid(child, 0)
    pam.pam_close_session(handle, 0)
    pam.pam_setcred(handle, PAM_DELETE_CRED)
    pam.pam_end(handle, 0)


if __name__ == "__main__":
    main()
