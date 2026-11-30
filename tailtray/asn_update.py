import gzip
import os
import shutil
import socket
import struct
import tempfile
import time
import urllib.request
from pathlib import Path

SOURCES = {
    4: "https://iptoasn.com/data/ip2asn-v4.tsv.gz",
    6: "https://iptoasn.com/data/ip2asn-v6.tsv.gz",
}
USER_AGENT = "tailtray/0.1"
MAGIC = b"TTIDX001"
HEADER = struct.Struct("<8sIIII8x")
KEY_LEN = {4: 4, 6: 16}


def data_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(base) / "tailtray"


def index_paths():
    d = data_dir()
    return {fam: d / f"ip2asn-v{fam}.idx" for fam in SOURCES}


def tsv_paths():
    d = data_dir()
    return {fam: d / f"ip2asn-v{fam}.tsv" for fam in SOURCES}


def _age_days(path):
    try:
        return (time.time() - path.stat().st_mtime) / 86400
    except OSError:
        return None


def _download(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp, gzip.GzipFile(fileobj=resp) as gz, open(dest, "wb") as out:
        shutil.copyfileobj(gz, out)
    if os.path.getsize(dest) == 0:
        raise ValueError("empty download")


def _key(family, text):
    if family == 4:
        return socket.inet_aton(text)
    return socket.inet_pton(socket.AF_INET6, text)


def build_index(family, tsv, dest):
    klen = KEY_LEN[family]
    rec = struct.Struct(f">{klen}s{klen}sI")
    orgs = {}
    org_list = []
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=dest.name + ".", suffix=".part")
    count = 0
    try:
        with os.fdopen(fd, "wb") as out, open(tsv, encoding="utf-8", errors="replace") as src:
            out.write(b"\0" * HEADER.size)
            last = b""
            for line in src:
                p = line.rstrip("\n").split("\t")
                if len(p) < 5:
                    continue
                try:
                    asn = int(p[2])
                    start, end = _key(family, p[0]), _key(family, p[1])
                except (ValueError, OSError):
                    continue
                if asn == 0:
                    continue
                if start < last:
                    raise ValueError("unsorted source")
                last = start
                key = (asn, p[4])
                oid = orgs.get(key)
                if oid is None:
                    oid = orgs[key] = len(org_list)
                    org_list.append(key)
                out.write(rec.pack(start, end, oid))
                count += 1
            orgs_off = out.tell()
            blobs = [o[1].encode("utf-8") for o in org_list]
            offsets, pos = [], 0
            for b in blobs:
                offsets.append(pos)
                pos += len(b)
            offsets.append(pos)
            out.write(struct.pack(f"<{len(offsets)}I", *offsets))
            out.write(struct.pack(f"<{len(org_list)}I", *[o[0] for o in org_list]))
            out.write(b"".join(blobs))
            out.seek(0)
            out.write(HEADER.pack(MAGIC, family, count, len(org_list), orgs_off))
        if count == 0:
            raise ValueError("no records")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _refresh_family(family, force, max_age_days, errors):
    idx, tsv = index_paths()[family], tsv_paths()[family]
    age = _age_days(idx)
    need = force or age is None or age > max_age_days
    if not need:
        return False
    try:
        fd, tmp = tempfile.mkstemp(dir=idx.parent, prefix=tsv.name + ".", suffix=".part")
        os.close(fd)
        try:
            _download(SOURCES[family], tmp)
            build_index(family, tmp, idx)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        tsv.unlink(missing_ok=True)
        return True
    except Exception as e:
        errors.append(f"v{family}: {e}")
    if age is None and tsv.exists():
        try:
            build_index(family, tsv, idx)
            tsv.unlink(missing_ok=True)
        except Exception as e:
            errors.append(f"v{family} local build: {e}")
    return False


def ensure_db(max_age_days=7, force=False):
    status = {"ok": False, "status": "missing", "updated": False, "error": None,
              "paths": {}}
    try:
        data_dir().mkdir(parents=True, exist_ok=True)
        status["paths"] = {f"v{f}": str(p) for f, p in index_paths().items()}
        errors = []
        for fam in SOURCES:
            if _refresh_family(fam, force, max_age_days, errors):
                status["updated"] = True
        have_all = all(p.exists() and p.stat().st_size > HEADER.size for p in index_paths().values())
        status["ok"] = have_all
        if errors:
            status["error"] = "; ".join(errors)
            status["status"] = "stale, using cached" if have_all else "failed"
        else:
            status["status"] = "updated" if status["updated"] else "fresh"
    except Exception as e:
        status["error"] = str(e)
        status["status"] = "failed"
    return status
