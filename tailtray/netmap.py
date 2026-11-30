import ipaddress
from dataclasses import dataclass, field

_CGNAT = ipaddress.ip_network("100.64.0.0/10")


def parse_endpoint(ep):
    try:
        host = ep[1:].split("]")[0] if ep.startswith("[") else ep.rsplit(":", 1)[0]
        return ipaddress.ip_address(host)
    except (ValueError, AttributeError):
        return None


def _is_local(addr):
    return addr.is_private and not addr.is_loopback and not addr.is_link_local and addr not in _CGNAT


@dataclass
class NetmapInfo:
    my_subnets: list = field(default_factory=list)
    my_public_ips: set = field(default_factory=set)
    peers: dict = field(default_factory=dict)


def analyze(netmap):
    if not isinstance(netmap, dict) or not netmap.get("SelfNode"):
        return None
    info = NetmapInfo()
    for ep in netmap["SelfNode"].get("Endpoints") or []:
        a = parse_endpoint(ep)
        if a is None:
            continue
        if a.is_global:
            info.my_public_ips.add(a)
        elif a.version == 4 and _is_local(a):
            net = ipaddress.ip_network(f"{a}/24", strict=False)
            if net not in info.my_subnets:
                info.my_subnets.append(net)
    for p in netmap.get("Peers") or []:
        eps = [a for a in map(parse_endpoint, p.get("Endpoints") or []) if a is not None]
        for addr in p.get("Addresses") or []:
            info.peers[addr.split("/")[0]] = eps
    return info


def classify(tailnet_ip, info, db):
    eps = info.peers.get(tailnet_ip)
    if eps is None:
        return None
    on_subnet = any(a.version == 4 and any(a in n for n in info.my_subnets) for a in eps)
    shares_egress = any(a in info.my_public_ips for a in eps)
    if on_subnet and (shares_egress or not info.my_public_ips):
        return "LAN"
    globals_ = sorted((a for a in eps if a.is_global), key=lambda a: a.version)
    if not globals_:
        return "relayed"
    res = db.lookup(str(globals_[0]))
    return res.carrier if res else "unknown"
