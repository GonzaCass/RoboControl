"""Last successful connection; custom passwords use Windows user-bound DPAPI."""
import ctypes
from ctypes import wintypes
import os

from .profiles import PROFILES
from .remote import ConnectionOptions
from .storage import atomic_bytes


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def protect(data: bytes, *, decrypt=False) -> bytes:
    if os.name != "nt":
        raise OSError("El almacenamiento de contraseñas requiere Windows.")
    buffer = ctypes.create_string_buffer(data)
    source = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    result = _Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if decrypt:
        ok = crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result))
    else:
        ok = crypt.CryptProtectData(ctypes.byref(source), "VozLab SSH", None, None, None, 1, ctypes.byref(result))
    if not ok:
        raise OSError("No se pudo usar el almacén protegido de Windows.")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel.LocalFree(result.data)


def forget_connection(store):
    store.set_preference("last_connection", None)
    (store.root / "connection.secret").unlink(missing_ok=True)


def save_connection(store, options, *, factory, automatic):
    secret = store.root / "connection.secret"
    saved = False
    if not factory and options.password:
        try:
            atomic_bytes(secret, protect(options.password.encode("utf-8")))
            saved = True
        except OSError:
            secret.unlink(missing_ok=True)
    else:
        secret.unlink(missing_ok=True)
    store.set_preference("last_connection", {
        "host": options.host, "username": options.username, "directory": options.directory,
        "profile": options.profile, "legacy_ssh": options.legacy_ssh,
        "factory": factory, "secret_saved": saved, "automatic": automatic,
    })


def last_connection(store):
    record = store.preference("last_connection")
    if not isinstance(record, dict):
        return None, None
    try:
        profile = PROFILES.get(record["profile"])
        password = profile.password if record.get("factory") and profile else ""
        if not record.get("factory") and record.get("secret_saved"):
            try:
                password = protect((store.root / "connection.secret").read_bytes(), decrypt=True).decode("utf-8")
            except (OSError, UnicodeError):
                password = ""
        return record, ConnectionOptions(record["host"], record["username"], password,
                                         record["directory"], record["profile"],
                                         legacy_ssh=bool(record.get("legacy_ssh")))
    except (KeyError, TypeError):
        return None, None
