#!/usr/bin/env python3
"""Asks a PAM service whether a user may sign in with a password (VM test).

    pam-probe.py SERVICE USER [account]

Reads the password from stdin (one line; an empty line is "no password"),
runs pam_authenticate and pam_acct_mgmt of SERVICE for USER, and prints
"success" or the PAM error. Run as root in the VM, the way GDM's session
worker or login(1) run the stack. Every prompt of the conversation is
answered with the password and printed, so that the log shows whether a
password was asked for at all. Messages the stack shows (why an account is
refused) are printed too. With "account" only pam_acct_mgmt runs: whether the
account may sign in at the moment, whoever it is.
"""

import ctypes
import ctypes.util
import sys

PAM_PROMPT_ECHO_OFF, PAM_PROMPT_ECHO_ON = 1, 2


class PamMessage(ctypes.Structure):
    _fields_ = [("msg_style", ctypes.c_int), ("msg", ctypes.c_char_p)]


class PamResponse(ctypes.Structure):
    _fields_ = [("resp", ctypes.c_char_p), ("resp_retcode", ctypes.c_int)]


CONV_FUNC = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.POINTER(PamMessage)),
    ctypes.POINTER(ctypes.POINTER(PamResponse)), ctypes.c_void_p)


class PamConv(ctypes.Structure):
    _fields_ = [("conv", CONV_FUNC), ("appdata_ptr", ctypes.c_void_p)]


def main():
    service, user = sys.argv[1:3]
    password = sys.stdin.readline().rstrip("\n")
    libpam = ctypes.CDLL(ctypes.util.find_library("pam"))
    libc = ctypes.CDLL(ctypes.util.find_library("c"))
    libc.calloc.restype = ctypes.c_void_p
    libc.strdup.restype = ctypes.c_void_p
    libpam.pam_strerror.restype = ctypes.c_char_p
    prompts = []
    shown = []

    @CONV_FUNC
    def conv(n, messages, responses, _data):
        array = libc.calloc(n, ctypes.sizeof(PamResponse))
        responses[0] = ctypes.cast(array, ctypes.POINTER(PamResponse))
        for i in range(n):
            message = messages[i].contents
            if message.msg_style in (PAM_PROMPT_ECHO_OFF, PAM_PROMPT_ECHO_ON):
                prompts.append((message.msg or b"").decode(errors="replace"))
                responses[0][i].resp = ctypes.cast(libc.strdup(password.encode()), ctypes.c_char_p)
            else:
                shown.append((message.msg or b"").decode(errors="replace").strip())
        return 0

    handle = ctypes.c_void_p()
    rc = libpam.pam_start(service.encode(), user.encode(),
                          ctypes.byref(PamConv(conv, None)), ctypes.byref(handle))
    if rc == 0 and sys.argv[3:] != ["account"]:
        rc = libpam.pam_authenticate(handle, 0)
    if rc == 0:
        rc = libpam.pam_acct_mgmt(handle, 0)
    result = "success" if rc == 0 else libpam.pam_strerror(handle, rc).decode()
    libpam.pam_end(handle, rc)
    print(f"{service} {user}: {result} (prompts: {prompts or 'none'})", file=sys.stderr)
    for text in shown:
        print(f"message: {text}", file=sys.stderr)
    print(result)


if __name__ == "__main__":
    main()
