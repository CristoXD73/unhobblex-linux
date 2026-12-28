"""Official upstream UnhobbleX v0.0.2 MSVC release fetcher and SHA-256 verifier.

Upstream has not yet verified clang-cl cross-builds for exact physics parity across all
games, so UnhobbleX-Linux supports both:
  1. Local / Linux cross-compiled PhysXLoader.dll (artifacts/PhysXLoader.dll, with PR #53 + #60), and
  2. The official upstream v0.0.2 MSVC release PhysXLoader.dll, verified by SHA-256.
"""
import hashlib
import os
import shutil
import tempfile
import urllib.request
import zipfile

from .paths import data_in

OFFICIAL_VERSION = "0.0.2"
OFFICIAL_ZIP_URL = (
    "https://github.com/villevu/UnhobbleX/releases/download/"
    "v0.0.2/UnhobbleX-0.0.2-windows.zip"
)
OFFICIAL_ZIP_SHA256 = "772da9bf75854325c076a888999e70394314de4e16c2b91cd79ea3c56379eb99"
OFFICIAL_DLL_SHA256 = "a6233cbd708e2c0d4933d59349cbcdb2dbe70de90e351aca78cbbaf861234e54"
OFFICIAL_DLL_MEMBER = "UnhobbleX-0.0.2/UnhobbleX-files/loader/PhysXLoader.dll"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def verify_sha256(path, expected):
    actual = sha256_file(path)
    if actual != expected.lower():
        raise ValueError(
            "SHA-256 mismatch for %s: expected %s, got %s" % (path, expected.lower(), actual)
        )
    return actual


def cached_official_loader_path():
    return data_in("releases", "v" + OFFICIAL_VERSION, "PhysXLoader.dll")


def extract_official_dll(zip_path, dest_path=None, verify=True):
    """Extract PhysXLoader.dll from an official UnhobbleX-0.0.2-windows.zip archive."""
    if verify:
        verify_sha256(zip_path, OFFICIAL_ZIP_SHA256)
    dest = dest_path or cached_official_loader_path()
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        member = None
        for name in zf.namelist():
            if name.endswith("loader/PhysXLoader.dll"):
                member = name
                break
        if member is None:
            raise FileNotFoundError("PhysXLoader.dll not found inside " + zip_path)
        tmp = dest + ".tmp"
        with zf.open(member, "r") as src, open(tmp, "wb") as dst:
            shutil.copyfileobj(src, dst)
    try:
        if verify:
            verify_sha256(tmp, OFFICIAL_DLL_SHA256)
        os.replace(tmp, dest)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return dest


def fetch_official_dll(dest_path=None, url=OFFICIAL_ZIP_URL):
    """Download the official v0.0.2 release zip, verify SHA-256, and extract PhysXLoader.dll."""
    dest = dest_path or cached_official_loader_path()
    if os.path.isfile(dest):
        try:
            verify_sha256(dest, OFFICIAL_DLL_SHA256)
            return dest
        except ValueError:
            pass
    fd, tmp_zip = tempfile.mkstemp(prefix="unhobblex-v0.0.2-", suffix=".zip")
    os.close(fd)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "UnhobbleX-Linux/0.1"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_zip, "wb") as out:
            shutil.copyfileobj(resp, out)
        return extract_official_dll(tmp_zip, dest_path=dest, verify=True)
    finally:
        if os.path.exists(tmp_zip):
            os.remove(tmp_zip)
