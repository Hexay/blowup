"""Block side effects while unknown functions are called with junk input.

An audit hook stops accidents such as a function deleting the path it is given. It is not a sandbox against hostile code:
native extensions can bypass it.
"""
import os
import sys

WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
BLOCKED_PREFIXES = ("shutil.", "subprocess.", "socket.", "winreg.", "ftplib.", "smtplib.", "urllib.", "http.client.", "sqlite3.", "webbrowser.", "msvcrt.")
BLOCKED = {
    "os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.link", "os.symlink", "os.truncate", "os.chmod", "os.chown", "os.chflags", "os.utime",
    "os.system", "os.exec", "os.fork", "os.forkpty", "os.posix_spawn", "os.spawn", "os.startfile", "os.kill", "os.killpg", "os.putenv", "os.unsetenv",
    "os.setxattr", "os.removexattr", "signal.pthread_kill", "pty.spawn", "tempfile.mkstemp", "tempfile.mkdtemp",
}


class Blocked(PermissionError):
    pass


class Guard:
    """Context manager that is active only around calls. The hook itself can never be removed, so install one per process."""

    def __init__(self):
        self.active = False
        sys.addaudithook(self._audit)

    def __enter__(self):
        self.active = True

    def __exit__(self, *_):
        self.active = False

    def _audit(self, event, args):
        if not self.active:
            return
        if event == "open":
            path, mode, flags = args
            if path != os.devnull and ((isinstance(mode, str) and set(mode) & set("wax+")) or (flags or 0) & WRITE_FLAGS):
                raise Blocked(f"blowup blocked a write to {path!r}")
        elif event in BLOCKED or event.startswith(BLOCKED_PREFIXES):
            raise Blocked(f"blowup blocked {event}")
