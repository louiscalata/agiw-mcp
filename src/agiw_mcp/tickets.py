# Copyright 2026 Louis Calata
# SPDX-License-Identifier: Apache-2.0
"""Claim tickets: validation and an all-or-nothing admission registry.

A ticket is {ticketId, claimState, writeScope, owner}. Only claimState
"Granted" or "Active" is admissible. writeScope is a non-empty list of scope
keys or '/'-separated paths; two scopes overlap when they are equal or one is
a path prefix of the other on a '/' boundary ("src" overlaps "src/a.py", not
"srcx"). Scopes name paths, and filesystems such as APFS and NTFS ignore case,
so scopes are compared case- and normalization-insensitively: "README.md" and
"readme.MD" are the same scope. Each scope is canonicalized once (NFD,
casefold, NFC) and that form is used for comparison, hashing and the stored
lock records. This can refuse two distinct opaque keys as overlapping, never
the reverse. Win32 also treats "calc.py." and "calc.py " as "calc.py", maps
reserved device names (CON, NUL, COM1, ... with any extension) to devices and
reads ':' as an alternate data stream, so scope parts with any of those are
refused rather than normalized.

admit() checks every requested scope against the scopes already admitted and
registers all of them or none. Threads are serialized by a lock; processes by
an admission lock file and one lock file per scope, each created with
O_CREAT|O_EXCL in a private state directory (AGIW_MCP_TICKET_DIR if set,
otherwise "tickets" under the config directory). On POSIX that directory is
reached by a descriptor walk from "/": every directory consulted on the way,
including the targets of and the directories holding any symlinks, must be
owned by root or the effective user and not group- or other-writable unless
sticky, and every symlink must be owned by root or the effective user. The
state directory itself must be a real directory (not a symlink) owned by the
effective user with mode 0700. Anything else fails closed. The descriptor of
the state directory is kept for each admitted ticket and its locks are
released through it, so a registry renamed or replaced in the meantime is
never touched. Any failure, including a failed write or close of a lock file,
removes the lock files this call created. The per-install identity key stays.
Locks with a confirmed dead local owner
are reclaimed after 60 seconds, serialized on the candidate inode. Missing or
unverifiable owner data remains fail-closed; live PIDs and foreign hosts are
never reclaimed. Host and process-start identities in a lock are HMAC-SHA256
under a random per-install key (``identity.key``, mode 0600) in this directory.
The key is never logged. Raw machine and boot identifiers are not written. A
lock that stored them in the clear, or as an unkeyed SHA-256 of a public
prefix, does not match and is not reclaimed.

On Windows admission is refused (TICKET_UNSUPPORTED_PLATFORM) before the filesystem
is touched: there is no reparse-point,
ownership or permission check on the state directory yet, so it cannot be
trusted.

Refusals name only the ticket id, never the owner, the state or the scopes.
"""

from __future__ import annotations

import ctypes
import errno
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import threading
import time
import unicodedata

from .config import config_dir, ensure_private_dir
from .errors import ToolError

ADMISSIBLE_STATES = frozenset({"Granted", "Active"})
TICKET_KEYS = frozenset({"ticketId", "claimState", "writeScope", "owner"})
MAX_SCOPES = 64
MAX_SCOPE_CHARS = 256
MAX_OWNER_CHARS = 256
ADMIT_LOCK = "admit.lock"
ADMIT_WAIT_SECONDS = 2.0
MAX_SYMLINKS = 40
STALE_LOCK_MIN_AGE_SECONDS = 60.0
MAX_LOCK_BYTES = 16384
_LOG = logging.getLogger(__name__)

try:
    import fcntl
except ImportError:  # Windows admission is refused before recovery.
    fcntl = None

_TICKET_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
# Win32 device names, reserved in any case and with any extension ("nul.txt", "COM1.tar.gz").
_WINDOWS_DEVICES = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"{name}{digit}" for name in ("com", "lpt") for digit in "123456789¹²³"}
)
# Descriptor-relative lock operations (POSIX); elsewhere the state directory is used by path.
_DIR_FD = (
    os.name == "posix"
    and hasattr(os, "O_DIRECTORY")
    and hasattr(os, "O_NOFOLLOW")
    and {os.open, os.unlink, os.mkdir, os.stat, os.readlink} <= os.supports_dir_fd
    and os.stat in os.supports_follow_symlinks
    and os.listdir in os.supports_fd
)


def _invalid(message: str, ticket_id: str | None = None) -> ToolError:
    details = {"ticketId": ticket_id} if ticket_id else {}
    return ToolError("TICKET_INVALID", message, **details)


def _refuse_unsupported_platform() -> None:
    """Windows admission is disabled: the state directory's reparse points, owner and ACL are not checked."""
    if os.name == "nt" or sys.platform == "win32":
        raise ToolError(
            "TICKET_UNSUPPORTED_PLATFORM",
            "Ticket admission is disabled on Windows until the "
            "ticket state directory gets a reparse-point, ownership and permission check; "
            "nothing was admitted.",
        )


def _encodable(value: str) -> bool:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def canonical_scope(key: str) -> str:
    """The case- and normalization-insensitive identity of a scope (canonical caseless form)."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", key).casefold())


def _part_ok(part: str) -> bool:
    """A canonical scope part that names one file the same way on every supported filesystem."""
    if part in ("", ".", "..") or part != part.strip() or part.endswith((".", " ")) or ":" in part:
        return False
    return part.split(".", 1)[0].rstrip(" ") not in _WINDOWS_DEVICES


def _normalize_scope(value) -> str | None:
    """Canonicalize, strip surrounding '/' and refuse malformed or Win32-aliased parts; None when malformed."""
    if (
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
        or len(value) > MAX_SCOPE_CHARS
        or "\\" in value
        or any(ord(c) < 32 for c in value)
        or not _encodable(value)
    ):
        return None
    key = canonical_scope(value).strip("/")
    if not key or len(key) > MAX_SCOPE_CHARS or "\\" in key or any(ord(c) < 32 for c in key):
        return None
    if not all(_part_ok(part) for part in key.split("/")):
        return None
    return key


def validate(ticket) -> dict:
    """Return a normalized ticket or raise TICKET_INVALID / TICKET_NOT_ADMISSIBLE.

    writeScope comes back as canonical scopes (see canonical_scope)."""
    if not isinstance(ticket, dict) or not ticket:
        raise _invalid("ticket must be an object with ticketId, claimState, writeScope and owner.")
    ticket_id = ticket.get("ticketId")
    if not isinstance(ticket_id, str) or not _TICKET_ID.fullmatch(ticket_id):
        raise _invalid("ticket.ticketId must be 1 to 128 letters, digits, '.', '_', ':' or '-'.")
    if set(ticket) != TICKET_KEYS:
        raise _invalid("ticket must have exactly ticketId, claimState, writeScope and owner.", ticket_id)
    owner = ticket["owner"]
    if (
        not isinstance(owner, str)
        or not owner.strip()
        or len(owner) > MAX_OWNER_CHARS
        or "\x00" in owner
        or not _encodable(owner)
    ):
        raise _invalid("ticket.owner must be non-empty text.", ticket_id)
    state = ticket["claimState"]
    if not isinstance(state, str) or not state.strip():
        raise _invalid("ticket.claimState must be non-empty text.", ticket_id)
    scope = ticket["writeScope"]
    if not isinstance(scope, list) or not 1 <= len(scope) <= MAX_SCOPES:
        raise _invalid(f"ticket.writeScope must be a list of 1 to {MAX_SCOPES} scope keys or paths.", ticket_id)
    keys = []
    for item in scope:
        key = _normalize_scope(item)
        if key is None:
            raise _invalid(
                "Each ticket.writeScope entry must be a non-empty key or relative path without '.', "
                "'..' or empty parts, parts ending in '.' or space, ':', or Windows device names.",
                ticket_id,
            )
        if key not in keys:
            keys.append(key)
    if state not in ADMISSIBLE_STATES:
        raise ToolError(
            "TICKET_NOT_ADMISSIBLE",
            "The ticket is not admissible; only 'Granted' or 'Active' tickets may run.",
            ticketId=ticket_id,
        )
    return {"ticketId": ticket_id, "claimState": state, "writeScope": tuple(keys), "owner": owner}


def overlaps(a: str, b: str) -> bool:
    a, b = canonical_scope(a), canonical_scope(b)
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def state_dir() -> Path:
    override = os.environ.get("AGIW_MCP_TICKET_DIR")
    if override:
        path = Path(override)
        if not path.is_absolute():
            raise ToolError("TICKET_DIR_INVALID", "AGIW_MCP_TICKET_DIR must be an absolute path.")
        return path
    return config_dir() / "tickets"


def _scope_name(key: str) -> str:
    return "scope-" + hashlib.sha256(canonical_scope(key).encode("utf-8")).hexdigest() + ".lock"


def _unsafe(ticket_id: str) -> ToolError:
    return ToolError(
        "TICKET_REGISTRY_UNSAFE",
        "The ticket state directory must be a directory (not a symlink) "
        "owned by this user with mode 0700, below directories that only root or this user can "
        "change; nothing was admitted.",
        ticketId=ticket_id,
    )


def _trusted_owner(info: os.stat_result) -> bool:
    return info.st_uid in (0, os.geteuid())


def _secure_ancestor(info: os.stat_result) -> bool:
    """A directory no other user can rename entries in: trusted owner, not group/other-writable unless sticky."""
    mode = info.st_mode
    return (
        stat.S_ISDIR(mode)
        and _trusted_owner(info)
        and (not mode & (stat.S_IWGRP | stat.S_IWOTH) or bool(mode & stat.S_ISVTX))
    )


def _open_child(parent: int, name: str) -> int:
    return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)


def _walk_parent(parts: list[str], ticket_id: str) -> int:
    """Open the directory named by ``parts`` (from "/") with every step validated; returns its descriptor.

    Symlinks are resolved here, one component at a time, so the directory holding each link and every
    directory its target passes through are validated too. Missing directories are created (0700)
    inside directories that already passed. Raises TICKET_REGISTRY_UNSAFE or OSError."""
    pending = list(reversed(parts))
    links = 0
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        if not _secure_ancestor(os.fstat(fd)):
            raise _unsafe(ticket_id)
        while pending:
            name = pending.pop()
            if name in ("", "."):
                continue
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                if name == "..":
                    raise
                try:
                    os.mkdir(name, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode):
                links += 1
                if links > MAX_SYMLINKS or not _trusted_owner(info):
                    raise _unsafe(ticket_id)
                target = os.readlink(name, dir_fd=fd)
                pending.extend(reversed(target.split("/")))
                if target.startswith("/"):
                    os.close(fd)
                    fd = -1
                    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
                    if not _secure_ancestor(os.fstat(fd)):
                        raise _unsafe(ticket_id)
                continue
            child = _open_child(fd, name)
            os.close(fd)
            fd = child
            if not _secure_ancestor(os.fstat(fd)):
                raise _unsafe(ticket_id)
        return fd
    except BaseException:
        if fd >= 0:
            os.close(fd)
        raise


def _check_private(fd: int, ticket_id: str) -> os.stat_result:
    """The state directory itself: a directory owned by this user with mode 0700 (tightened if possible)."""
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid():
        raise _unsafe(ticket_id)
    if stat.S_IMODE(info.st_mode) != 0o700:
        try:
            os.fchmod(fd, 0o700)
            info = os.fstat(fd)
        except OSError:
            raise _unsafe(ticket_id) from None
        if stat.S_IMODE(info.st_mode) != 0o700:
            raise _unsafe(ticket_id)
    return info


def _open_dir(root: Path, ticket_id: str) -> int | None:
    """Create ``root`` if needed and return a descriptor for it once it and its ancestry are verified.

    None where descriptor-relative operations are unavailable: there ``root`` is used by path. (Windows
    never gets here; admit() refuses it first.)"""
    try:
        if not _DIR_FD:
            ensure_private_dir(root)
            return None
        parts = Path(os.path.normpath(root)).parts[1:]
        if not parts or parts[-1] in (".", ".."):
            raise _unsafe(ticket_id)
        parent = _walk_parent(list(parts[:-1]), ticket_id)
        try:
            try:
                os.mkdir(parts[-1], 0o700, dir_fd=parent)
            except FileExistsError:
                pass
            fd = _open_child(parent, parts[-1])
        finally:
            os.close(parent)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise _unsafe(ticket_id) from None
        raise ToolError(
            "TICKET_REGISTRY_UNAVAILABLE",
            "The ticket state directory could not be created; nothing was admitted.",
            ticketId=ticket_id,
        ) from None
    try:
        _check_private(fd, ticket_id)
    except BaseException:
        os.close(fd)
        raise
    return fd


def _identity(root: Path, dir_fd: int | None) -> tuple[int, int] | None:
    try:
        info = os.fstat(dir_fd) if dir_fd is not None else os.stat(root)
    except OSError:
        return None
    return info.st_dev, info.st_ino


def _at(root: Path, dir_fd: int | None, name: str) -> tuple[str, dict]:
    return (name, {"dir_fd": dir_fd}) if dir_fd is not None else (str(root / name), {})


# Domain separator inside the HMAC message. It is not a key.
_LOCK_IDENTITY_PREFIX = b"agiw-mcp.lock-identity.v1\0"
_LOCK_IDENTITY_SECRET_NAME = "identity.key"
_LOCK_IDENTITY_SECRET_LEN = 32


def _digest_identity(text: str, secret: bytes) -> str:
    """HMAC-SHA256 of a lock identity. The raw machine id and boot id are not stored.

    The same text under a different per-install ``secret`` does not match, so a lock cannot confirm
    a guessed id or be linked to another install."""
    return hmac.new(secret, _LOCK_IDENTITY_PREFIX + text.encode("utf-8"), hashlib.sha256).hexdigest()


def _secret_mode_ok(info: os.stat_result) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and info.st_nlink == 1
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_size == _LOCK_IDENTITY_SECRET_LEN
    )


def _read_identity_secret(root: Path, dir_fd: int | None) -> bytes | None:
    """Read the per-install key. None unless it is a private 32-byte file with no other links. Never log it."""
    target, at = _at(root, dir_fd, _LOCK_IDENTITY_SECRET_NAME)
    try:
        fd = os.open(target, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), **at)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not _secret_mode_ok(info):
            return None
        data = os.read(fd, _LOCK_IDENTITY_SECRET_LEN + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(data) != _LOCK_IDENTITY_SECRET_LEN:
        return None
    return data


def _identity_secret(root: Path, dir_fd: int | None) -> bytes | None:
    """Random per-install HMAC key in the state directory, created mode 0600.

    The name appears only after the bytes are synced, so a reader never sees a partial key. The key
    is never logged. A file that is not mode 0600, not owned by this user, or linked elsewhere is
    ignored and locks stay unreclaimed."""
    current = _read_identity_secret(root, dir_fd)
    if current is not None:
        return current
    tmp = ".identity.key." + secrets.token_hex(8)
    target, at = _at(root, dir_fd, tmp)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(target, flags, 0o600, **at)
    except OSError:
        return _read_identity_secret(root, dir_fd)
    secret: bytes | None = None
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        secret = secrets.token_bytes(_LOCK_IDENTITY_SECRET_LEN)
        view = memoryview(secret)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError(errno.EIO, "identity secret write made no progress")
            view = view[written:]
        os.fsync(fd)
        if not _secret_mode_ok(os.fstat(fd)):
            secret = None
    except OSError:
        secret = None
    finally:
        os.close(fd)
    if secret is None:
        _unlink(root, dir_fd, tmp)
        return None
    final = _LOCK_IDENTITY_SECRET_NAME
    try:
        if dir_fd is not None:
            os.link(tmp, final, src_dir_fd=dir_fd, dst_dir_fd=dir_fd, follow_symlinks=False)
        else:
            os.link(root / tmp, root / final, follow_symlinks=False)
    except FileExistsError:
        _unlink(root, dir_fd, tmp)
        return _read_identity_secret(root, dir_fd)
    except OSError:
        _unlink(root, dir_fd, tmp)
        return None
    _unlink(root, dir_fd, tmp)
    published = _read_identity_secret(root, dir_fd)
    if published is None or not hmac.compare_digest(published, secret):
        return None
    return published


def _host_identity(secret: bytes | None) -> str | None:
    """Stable machine identity, with Linux PID namespace isolation; never use hostname alone.

    The returned value is an HMAC-SHA256 under ``secret``. The same machine and the same key still
    compare equal. A lock written with the raw identity, or with an unkeyed SHA-256, does not match
    and stays unreclaimed."""
    if not isinstance(secret, bytes) or not secret:
        return None
    try:
        if sys.platform.startswith("linux"):
            machine = Path("/etc/machine-id").read_text(encoding="ascii").strip()
            namespace = os.readlink("/proc/self/ns/pid")
            if re.fullmatch(r"[0-9a-fA-F]{32}", machine):
                return _digest_identity("linux:" + machine.lower() + ":" + namespace, secret)
        elif sys.platform == "darwin":

            class Timespec(ctypes.Structure):
                _fields_ = [("seconds", ctypes.c_long), ("nanoseconds", ctypes.c_long)]

            value = (ctypes.c_ubyte * 16)()
            gethostuuid = ctypes.CDLL(None, use_errno=True).gethostuuid
            gethostuuid.argtypes = [ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(Timespec)]
            gethostuuid.restype = ctypes.c_int
            if gethostuuid(value, ctypes.byref(Timespec(1, 0))) == 0 and any(value):
                return _digest_identity("darwin:" + bytes(value).hex(), secret)
    except (OSError, ValueError, AttributeError):
        pass
    return None


def _process_start(pid: int, secret: bytes | None) -> str | None:
    """Best-effort start identity; failure is never evidence of process death."""
    if not isinstance(secret, bytes) or not secret:
        return None
    try:
        if sys.platform.startswith("linux"):
            # comm may contain spaces and parentheses; starttime is field 22.
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
            return _digest_identity(boot + ":" + fields[19], secret)
        if sys.platform == "darwin":
            # Darwin sys/proc_info.h: PROC_PIDTBSDINFO (3), struct proc_bsdinfo.
            class ProcBSDInfo(ctypes.Structure):
                _fields_ = [
                    ("flags_and_ids", ctypes.c_uint32 * 12),
                    ("comm", ctypes.c_char * 16),
                    ("name", ctypes.c_char * 32),
                    ("files_and_groups", ctypes.c_uint32 * 5),
                    ("nice", ctypes.c_int32),
                    ("start_sec", ctypes.c_uint64),
                    ("start_usec", ctypes.c_uint64),
                ]

            info = ProcBSDInfo()
            proc_pidinfo = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True).proc_pidinfo
            proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
            proc_pidinfo.restype = ctypes.c_int
            size = ctypes.sizeof(info)
            if proc_pidinfo(pid, 3, 0, ctypes.byref(info), size) == size:
                return _digest_identity(f"{info.start_sec}:{info.start_usec}", secret)
    except (OSError, ValueError, IndexError, AttributeError):
        pass
    return None


def _lock_owner(root: Path, dir_fd: int | None) -> dict:
    secret = _identity_secret(root, dir_fd)
    return {
        "host": _host_identity(secret),
        "pid": os.getpid(),
        "startTime": _process_start(os.getpid(), secret),
        "createdAt": time.time(),
    }


def _dead_owner(record: dict, info: os.stat_result, secret: bytes | None) -> bool:
    owner = record.get("processOwner")
    if not isinstance(owner, dict):
        return False
    pid, created = owner.get("pid"), owner.get("createdAt")
    host = _host_identity(secret)
    if (
        not host
        or owner.get("host") != host
        or type(pid) is not int
        or not 0 < pid <= 2147483647
        or type(created) not in (int, float)
        or not 0 < created <= time.time()
    ):
        return False
    # Both the record and filesystem must be old enough (also refuses future timestamps).
    if time.time() - max(created, info.st_mtime) < STALE_LOCK_MIN_AGE_SECONDS:
        return False
    recorded_start = owner.get("startTime")
    if recorded_start is not None:
        if not isinstance(recorded_start, str) or not recorded_start:
            return False
        if _process_start(pid, secret) == recorded_start:
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False  # EPERM and unknown errors cannot establish death.
    # Even a mismatching start identity does not authorize removing a live PID's lock.
    return False


def _reclaim_stale(root: Path, dir_fd: int | None, name: str) -> bool:
    """Compare and unlink a dead owner's lock under an inode flock; only one reclaimer wins.

    No extra recovery lock file can itself be stranded by a crash. Waiters on an old
    inode must verify the pathname again, so they cannot unlink its replacement.
    Recovery requires the descriptor-based, verified private registry directory.
    """
    if dir_fd is None or fcntl is None:
        return False
    target, at = _at(root, dir_fd, name)
    try:
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, **at)
    except OSError:
        return False
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1:
            return False
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        data = os.read(fd, MAX_LOCK_BYTES + 1)
        if len(data) > MAX_LOCK_BYTES:
            return False
        record = json.loads(data.decode("utf-8"))
        secret = _identity_secret(root, dir_fd)
        if not isinstance(record, dict) or not _dead_owner(record, info, secret):
            return False
        current = os.stat(target, follow_symlinks=False, **at)
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            return False
        os.unlink(target, **at)
        # No scope, user-supplied owner, host identifier, identity key, or arbitrary filename.
        kind = "admission" if name == ADMIT_LOCK else "scope"
        _LOG.warning(
            "TICKET_LOCK_RECLAIMED kind=%s pid=%d reason=dead_local_owner age_seconds=%d",
            kind,
            record["processOwner"]["pid"],
            int(time.time() - info.st_mtime),
        )
        return True
    except (OSError, UnicodeError, ValueError, RecursionError):
        return False
    finally:
        os.close(fd)


def _create_exclusive(root: Path, dir_fd: int | None, name: str, data: bytes) -> None:
    """Create ``name`` exclusively holding all of ``data``; on any failure the created file is removed."""
    target, at = _at(root, dir_fd, name)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600, **at)
    done = False
    try:
        try:
            view = memoryview(data)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError(errno.EIO, "lock file write made no progress")
                view = view[written:]
        finally:
            os.close(fd)
        done = True
    finally:
        if not done:
            _unlink(root, dir_fd, name)


def _read(root: Path, dir_fd: int | None, name: str) -> bytes:
    """A lock record: a regular file of at most MAX_LOCK_BYTES, else ValueError.

    O_NONBLOCK keeps a FIFO or device under a lock name from blocking admission while admit.lock is held."""
    target, at = _at(root, dir_fd, name)
    fd = os.open(target, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), **at)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("lock record is not a regular file")
        chunks, size = [], 0
        while size <= MAX_LOCK_BYTES and (chunk := os.read(fd, MAX_LOCK_BYTES + 1 - size)):
            chunks.append(chunk)
            size += len(chunk)
        if size > MAX_LOCK_BYTES:
            raise ValueError("lock record is too large")
        return b"".join(chunks)
    finally:
        os.close(fd)


def _unlink(root: Path, dir_fd: int | None, name: str) -> None:
    target, at = _at(root, dir_fd, name)
    try:
        os.unlink(target, **at)
    except FileNotFoundError:
        pass


class _Admission:
    """The lock files of one admitted ticket and the state directory they were created in."""

    def __init__(self, names: list[str], dir_fd: int | None, identity: tuple[int, int] | None):
        self.names = names
        self.dir_fd = dir_fd
        self.identity = identity


class Registry:
    """Admitted tickets backed by lock files under ``root``."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._lock = threading.Lock()
        self._owned: dict[str, _Admission] = {}

    def _held(self, dir_fd: int | None) -> list[tuple[str, str]]:
        """(scope, ticketId) for every scope lock file currently present."""
        held = []
        names = os.listdir(self.root if dir_fd is None else dir_fd)
        for name in sorted(n for n in names if n.startswith("scope-") and n.endswith(".lock")):
            if _reclaim_stale(self.root, dir_fd, name):
                continue
            try:
                record = json.loads(_read(self.root, dir_fd, name).decode("utf-8"))
            except FileNotFoundError:
                continue  # released between listing and reading
            except (OSError, UnicodeError, ValueError, RecursionError):
                record = None
            if (
                not isinstance(record, dict)
                or not isinstance(record.get("scope"), str)
                or not isinstance(record.get("ticketId"), str)
            ):
                raise ToolError(
                    "TICKET_REGISTRY_CORRUPT",
                    "A ticket scope lock could not be read; nothing was "
                    "admitted. Remove the ticket state directory once no runs are active.",
                )
            held.append((record["scope"], record["ticketId"]))
        return held

    def _acquire_admission(self, dir_fd: int | None, ticket_id: str) -> None:
        deadline = time.monotonic() + ADMIT_WAIT_SECONDS
        data = json.dumps({"processOwner": _lock_owner(self.root, dir_fd)}).encode("utf-8")
        while True:
            try:
                _create_exclusive(self.root, dir_fd, ADMIT_LOCK, data)
                return
            except FileExistsError:
                if _reclaim_stale(self.root, dir_fd, ADMIT_LOCK):
                    continue
                if time.monotonic() >= deadline:
                    raise ToolError(
                        "TICKET_REGISTRY_BUSY",
                        "Another admission holds the ticket registry lock "
                        "(or a crashed run left it behind); nothing was admitted. Try again, or "
                        "remove admit.lock from the ticket state directory if no run is active.",
                        ticketId=ticket_id,
                    ) from None
                time.sleep(0.01)
            except OSError:
                raise ToolError(
                    "TICKET_REGISTRY_UNAVAILABLE",
                    "The ticket registry lock could not be written; nothing was admitted.",
                    ticketId=ticket_id,
                ) from None

    def admit(self, ticket) -> dict:
        """Validate ``ticket`` and register all of its scopes, or none of them.

        On POSIX the state directory's descriptor stays open until release(). Refused on Windows
        (TICKET_UNSUPPORTED_PLATFORM) before anything else."""
        _refuse_unsupported_platform()
        clean = validate(ticket)
        ticket_id = clean["ticketId"]
        with self._lock:
            if ticket_id in self._owned:
                raise ToolError("TICKET_SCOPE_CONFLICT", "This ticket is already admitted.", ticketId=ticket_id)
            dir_fd = _open_dir(self.root, ticket_id)
            try:
                identity = _identity(self.root, dir_fd)
                if identity is None:
                    raise ToolError(
                        "TICKET_REGISTRY_UNAVAILABLE",
                        "The ticket state directory could not be read; nothing was admitted.",
                        ticketId=ticket_id,
                    )
                names = self._admit_locked(dir_fd, clean)
            except BaseException:
                if dir_fd is not None:
                    os.close(dir_fd)
                raise
            self._owned[ticket_id] = _Admission(names, dir_fd, identity)
        return clean

    def _admit_locked(self, dir_fd: int | None, clean: dict) -> list[str]:
        ticket_id = clean["ticketId"]
        self._acquire_admission(dir_fd, ticket_id)
        created: list[str] = []
        try:
            for scope_key, holder in self._held(dir_fd):
                if holder == ticket_id or any(overlaps(scope_key, key) for key in clean["writeScope"]):
                    raise ToolError(
                        "TICKET_SCOPE_CONFLICT",
                        "The ticket's write scope overlaps a ticket that is already admitted; nothing was admitted.",
                        ticketId=ticket_id,
                    )
            process_owner = _lock_owner(self.root, dir_fd)
            for key in clean["writeScope"]:
                name = _scope_name(key)
                data = json.dumps(
                    {"scope": key, "ticketId": ticket_id, "owner": clean["owner"], "processOwner": process_owner}
                ).encode("utf-8")
                try:
                    _create_exclusive(self.root, dir_fd, name, data)
                except FileExistsError:
                    raise ToolError(
                        "TICKET_SCOPE_CONFLICT",
                        "The ticket's write scope overlaps a ticket that is already admitted; nothing was admitted.",
                        ticketId=ticket_id,
                    ) from None
                except OSError:
                    raise ToolError(
                        "TICKET_REGISTRY_UNAVAILABLE",
                        "A ticket scope lock could not be written; nothing was admitted.",
                        ticketId=ticket_id,
                    ) from None
                created.append(name)
        except BaseException:
            for name in created:
                _unlink(self.root, dir_fd, name)
            raise
        finally:
            _unlink(self.root, dir_fd, ADMIT_LOCK)
        return created

    def release(self, ticket_id: str) -> bool:
        """Remove the scope locks this registry created for ``ticket_id``. False if it was not admitted.

        Locks are removed only from the directory they were created in: through the descriptor kept
        since admission, or (without descriptor support) by path only while that path still names the
        same directory. If that directory is no longer private or no longer the same, the locks stay:
        they keep refusing overlapping admissions until removed by hand (fail closed)."""
        with self._lock:
            admission = self._owned.pop(ticket_id, None)
            if admission is None:
                return False
            dir_fd = admission.dir_fd
            try:
                if dir_fd is not None:
                    try:
                        _check_private(dir_fd, ticket_id)
                    except ToolError:
                        return True
                elif _identity(self.root, None) != admission.identity:
                    return True
                for name in admission.names:
                    _unlink(self.root, dir_fd, name)
            finally:
                if dir_fd is not None:
                    os.close(dir_fd)
            return True

    def admitted(self) -> list[str]:
        with self._lock:
            return sorted(self._owned)


_REGISTRIES: dict[str, Registry] = {}
_REGISTRIES_LOCK = threading.Lock()


def registry(root: Path | None = None) -> Registry:
    """One Registry per state directory in this process, so its thread lock is shared."""
    path = Path(state_dir() if root is None else root)
    with _REGISTRIES_LOCK:
        key = str(path)
        if key not in _REGISTRIES:
            _REGISTRIES[key] = Registry(path)
        return _REGISTRIES[key]
