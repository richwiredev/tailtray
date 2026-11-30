from tailtray import cli, model

ts = cli.Tailscale()
s = model.build_state(ts.status_json(), ts.prefs())
print("backend_running:", s.backend_running, "| logged_in:", s.logged_in)
print("account:", s.account, "| login_server:", s.login_server, "| tailnet:", s.tailnet)
print("this_device:", s.this_device.name, s.this_device.tailnet_ip)
print("exit_node_active:", s.exit_node_active)
print("online peers:", len(s.online_peers), "of", len(s.peers))
for p in s.peers:
    print(f"  {p.name} / {p.tailnet_ip} / {p.public_addr or ('relay:' + str(p.relay) if p.relay else '-')} online={p.online} exit_opt={p.exit_node_option} exit={p.exit_node}")
for k in ("accept_routes", "accept_dns", "shields_up", "advertise_exit_node", "advertise_routes", "run_ssh", "auto_update", "allow_lan_access"):
    print(f"{k}: {getattr(s, k)}")
print("exit-node list:", ts.exit_nodes())
print("set cmd check:", [a for a in ("--exit-node=", "--accept-routes=true")])
