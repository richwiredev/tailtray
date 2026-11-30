import ipaddress
import mmap
import re
import struct
import threading
from dataclasses import dataclass
from pathlib import Path

from . import asn_update, netmap as netmap_mod

CARRIER_MAP = {
    "CHARTER": "Spectrum",
    "SPECTRUM": "Spectrum",
    "ATT": "AT&T",
    "AT&T": "AT&T",
    "VERIZON": "Verizon",
    "MCI": "Verizon",
    "UUNET": "Verizon",
    "COMCAST": "Xfinity",
    "TMOBILE": "T-Mobile",
    "T-MOBILE": "T-Mobile",
    "COX": "Cox",
    "CENTURYLINK": "CenturyLink",
    "LUMEN": "CenturyLink",
    "QWEST": "CenturyLink",
    "FRONTIER": "Frontier",
    "METRONET": "Metronet",
    "GOOGLE-FIBER": "Google Fiber",
    "STARLINK": "Starlink",
    "SPACEX": "Starlink",
}

_PATTERNS = [
    (re.compile(r"(?<![A-Z0-9])" + re.escape(k) + r"(?![A-Z0-9])"), v)
    for k, v in CARRIER_MAP.items()
]


@dataclass
class CarrierInfo:
    asn: int
    org_raw: str
    carrier: str


def normalize(org_raw):
    up = org_raw.upper()
    for pat, name in _PATTERNS:
        if pat.search(up):
            return name
    desc = org_raw.split(" - ", 1)[1] if " - " in org_raw else org_raw
    return desc.title() if desc.isupper() else desc


class _Index:
    def __init__(self, path):
        self.f = open(path, "rb")
        self.mm = mmap.mmap(self.f.fileno(), 0, access=mmap.ACCESS_READ)
        magic, family, self.n, norgs, orgs_off = asn_update.HEADER.unpack_from(self.mm, 0)
        if magic != asn_update.MAGIC:
            raise ValueError("bad index")
        self.klen = asn_update.KEY_LEN[family]
        self.rsize = 2 * self.klen + 4
        self.base = asn_update.HEADER.size
        self.norgs = norgs
        self.off_pos = orgs_off
        self.asn_pos = orgs_off + 4 * (norgs + 1)
        self.blob_pos = self.asn_pos + 4 * norgs

    def close(self):
        self.mm.close()
        self.f.close()

    def find(self, key):
        lo, hi = 0, self.n
        mm, klen = self.mm, self.klen
        while lo < hi:
            mid = (lo + hi) // 2
            p = self.base + mid * self.rsize
            if mm[p:p + klen] <= key:
                lo = mid + 1
            else:
                hi = mid
        if lo == 0:
            return None
        p = self.base + (lo - 1) * self.rsize
        if key > mm[p + klen:p + 2 * klen]:
            return None
        oid = struct.unpack_from(">I", mm, p + 2 * klen)[0]
        o0, o1 = struct.unpack_from("<2I", mm, self.off_pos + 4 * oid)
        asn = struct.unpack_from("<I", mm, self.asn_pos + 4 * oid)[0]
        org = bytes(mm[self.blob_pos + o0:self.blob_pos + o1]).decode("utf-8", "replace")
        return asn, org


class AsnDb:
    def __init__(self, paths=None):
        self._paths = paths
        self._lock = threading.Lock()
        self._loaded = False
        self._idx = {}

    def load(self):
        with self._lock:
            self._idx = {}
            paths = self._paths or asn_update.index_paths()
            for fam, path in paths.items():
                if not Path(path).exists():
                    tsv = asn_update.tsv_paths().get(fam) if self._paths is None else None
                    if tsv is not None and tsv.exists():
                        try:
                            asn_update.build_index(fam, tsv, Path(path))
                            tsv.unlink(missing_ok=True)
                        except Exception:
                            continue
                try:
                    self._idx[fam] = _Index(path)
                except (OSError, ValueError, struct.error):
                    pass
            self._loaded = True

    def reload(self):
        self._loaded = False

    @property
    def available(self):
        if not self._loaded:
            self.load()
        return bool(self._idx)

    def lookup(self, ip):
        try:
            addr = ipaddress.ip_address(ip.strip().strip("[]"))
        except ValueError:
            return None
        if not addr.is_global:
            return None
        if not self._loaded:
            self.load()
        idx = self._idx.get(addr.version)
        if idx is None:
            return None
        hit = idx.find(addr.packed)
        if hit is None:
            return None
        asn, org = hit
        return CarrierInfo(asn, org, normalize(org))


_default = AsnDb()


def lookup(ip):
    return _default.lookup(ip)


def endpoint_label(db, public_addr, relay):
    if public_addr:
        try:
            addr = ipaddress.ip_address(public_addr.strip("[]"))
        except ValueError:
            return "unknown"
        if not addr.is_global:
            return "LAN"
        info = db.lookup(public_addr)
        return info.carrier if info else "unknown"
    if relay:
        return "relayed"
    return "unknown"


def enrich_state(state, db, netmap_info=None):
    for d in state.peers:
        if not d.online:
            d.carrier = "offline"
        elif d.public_addr:
            d.carrier = endpoint_label(db, d.public_addr, d.relay)
        else:
            label = netmap_mod.classify(d.tailnet_ip, netmap_info, db) if netmap_info else None
            d.carrier = label or endpoint_label(db, None, d.relay)
    return state
