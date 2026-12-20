"""Server-only Gemini configuration. Run directly to replace the local Windows key."""
import ctypes
import getpass
import os
from pathlib import Path


KEY_FILE = Path(__file__).resolve().parents[1] / ".flow-data" / "gemini-voice.dpapi"


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _windows_protect(data, *, decrypt=False):
    # User-scoped DPAPI, with CRYPTPROTECT_UI_FORBIDDEN for the Flask process.
    buf = ctypes.create_string_buffer(data)
    src = _Blob(len(data), ctypes.addressof(buf))
    out = _Blob()
    lib = ctypes.windll.crypt32
    operation = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    if not operation(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):
        raise OSError("Unable to access the local voice key.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.data))


def get_key():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key or os.name != "nt":
        return key
    try:
        return _windows_protect(KEY_FILE.read_bytes(), decrypt=True).decode("ascii")
    except (OSError, UnicodeError):
        return ""


if __name__ == "__main__":
    if os.name != "nt":
        raise SystemExit("Set GEMINI_API_KEY on the server.")
    key = getpass.getpass("Gemini key (hidden): ").strip()
    if not (20 <= len(key) <= 256 and key.isascii() and key.isprintable() and " " not in key):
        raise SystemExit("Invalid key format. Configuration unchanged.")
    protected = _windows_protect(key.encode("ascii"))
    if _windows_protect(protected, decrypt=True) != key.encode("ascii"):
        raise SystemExit("Unable to verify local protection.")
    KEY_FILE.parent.mkdir(exist_ok=True, parents=True)
    KEY_FILE.write_bytes(protected)
    print("Saved for this Windows user.")
