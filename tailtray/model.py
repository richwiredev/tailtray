from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Device:
    name: str = ""
    dnsname: str = ""
    tailnet_ip: str = ""
    os: str = ""
    online: bool = False
    is_self: bool = False
    exit_node: bool = False
    exit_node_option: bool = False
    taildrop_ok: bool = False
    public_addr: Optional[str] = None
    relay: Optional[str] = None
    carrier: str = ""


@dataclass
class State:
    backend_running: bool = False
    backend_state: str = ""
    logged_in: bool = False
    auth_url: str = ""
    login_server: str = ""
    account: str = ""
    tailnet: str = ""
    magic_dns_suffix: str = ""
    this_device: Optional[Device] = None
    peers: list = field(default_factory=list)
    exit_node_active: Optional[str] = None
    accept_routes: bool = False
    accept_dns: bool = False
    shields_up: bool = False
    advertise_exit_node: bool = False
    advertise_routes: list = field(default_factory=list)
    run_ssh: bool = False
    auto_update: bool = False
    allow_lan_access: bool = False

    @property
    def online_peers(self):
        return [p for p in self.peers if p.online]

    @property
    def exit_node_options(self):
        return [p for p in self.peers if p.exit_node_option]


def _first_v4(ips):
    for ip in ips or []:
        if "." in ip:
            return ip.split("/")[0]
    return (ips or [""])[0].split("/")[0] if ips else ""


def _host_of(addr):
    if not addr:
        return None
    if addr.startswith("["):
        return addr[1:].split("]")[0]
    return addr.rsplit(":", 1)[0]


def _device(d, is_self=False):
    name = (d.get("DNSName") or "").split(".")[0] or d.get("HostName") or ""
    return Device(
        name=name,
        dnsname=(d.get("DNSName") or "").rstrip("."),
        tailnet_ip=_first_v4(d.get("TailscaleIPs")),
        os=d.get("OS") or "",
        online=bool(d.get("Online")),
        is_self=is_self,
        exit_node=bool(d.get("ExitNode")),
        exit_node_option=bool(d.get("ExitNodeOption")),
        taildrop_ok=d.get("TaildropTarget") == 1,
        public_addr=_host_of(d.get("CurAddr")),
        relay=d.get("Relay") or None,
    )


def build_state(status, prefs):
    status = status or {}
    prefs = prefs or {}
    backend = status.get("BackendState") or ""
    self_raw = status.get("Self") or {}
    users = status.get("User") or {}
    tailnet = status.get("CurrentTailnet") or {}
    profile = (prefs.get("Config") or {}).get("UserProfile") or {}
    user = users.get(str(self_raw.get("UserID"))) or {}

    this = _device(self_raw, True) if self_raw else None
    peers = [_device(p) for p in (status.get("Peer") or {}).values()]
    peers.sort(key=lambda p: (not p.online, p.name.lower()))

    exit_active = None
    es = status.get("ExitNodeStatus") or {}
    if es:
        eid = str(es.get("ID") or "")
        match = next((p for p in (status.get("Peer") or {}).values() if str(p.get("ID")) == eid), None)
        if match is None:
            match = next((p for p in (status.get("Peer") or {}).values() if p.get("ExitNode")), None)
        exit_active = _device(match).name if match else (eid or "unknown")

    auto = prefs.get("AutoUpdate") or {}
    routes = prefs.get("AdvertiseRoutes") or []
    return State(
        backend_running=backend == "Running",
        backend_state=backend,
        logged_in=backend not in ("NeedsLogin", "NoState", "") and not prefs.get("LoggedOut", False),
        auth_url=status.get("AuthURL") or "",
        login_server=prefs.get("ControlURL") or "",
        account=user.get("LoginName") or profile.get("LoginName") or "",
        tailnet=tailnet.get("Name") or "",
        magic_dns_suffix=status.get("MagicDNSSuffix") or tailnet.get("MagicDNSSuffix") or "",
        this_device=this,
        peers=peers,
        exit_node_active=exit_active,
        accept_routes=bool(prefs.get("RouteAll")),
        accept_dns=bool(prefs.get("CorpDNS")),
        shields_up=bool(prefs.get("ShieldsUp")),
        advertise_exit_node=any(r in ("0.0.0.0/0", "::/0") for r in routes),
        advertise_routes=[r for r in routes if r not in ("0.0.0.0/0", "::/0")],
        run_ssh=bool(prefs.get("RunSSH")),
        auto_update=bool(auto.get("Apply")),
        allow_lan_access=bool(prefs.get("ExitNodeAllowLANAccess")),
    )
