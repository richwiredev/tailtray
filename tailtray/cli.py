import re
import subprocess
from dataclasses import dataclass
import json


@dataclass
class Result:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    returncode: int = 0


class TailscaleError(RuntimeError):
    pass


class Tailscale:
    def __init__(self, binary="tailscale", timeout=30):
        self.binary = binary
        self.timeout = timeout

    def _run(self, args, check=False, timeout=None):
        try:
            p = subprocess.run(
                [self.binary, *args],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                text=True,
                timeout=timeout or self.timeout,
            )
            res = Result(p.returncode == 0, p.stdout, p.stderr, p.returncode)
        except FileNotFoundError:
            res = Result(False, "", f"{self.binary} not found", 127)
        except subprocess.TimeoutExpired:
            res = Result(False, "", "tailscale command timed out", 124)
        if check and not res.ok:
            raise TailscaleError(res.stderr.strip() or f"exit {res.returncode}")
        return res

    def _json(self, args):
        return json.loads(self._run(args, check=True).stdout)

    def status_json(self):
        return self._json(["status", "--json"])

    def prefs(self):
        return self._json(["debug", "prefs"])

    def netmap_json(self):
        res = self._run(["debug", "netmap"], timeout=30)
        if not res.ok:
            return {}
        try:
            data = json.loads(res.stdout)
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def version(self):
        res = self._run(["version"])
        return res.stdout.splitlines()[0].strip() if res.ok and res.stdout.strip() else ""

    def supports_auto_update(self):
        res = self._run(["update", "--dry-run"], timeout=45)
        text = f"{res.stdout}\n{res.stderr}".lower()
        return not ("not supported" in text or "unsupported" in text)

    def exit_nodes(self):
        res = self._run(["exit-node", "list"])
        if not res.ok:
            return []
        lines = [l for l in res.stdout.splitlines() if l.strip() and not l.lstrip().startswith("#")]
        if len(lines) < 2:
            return []
        header = lines[0]
        cols = [(m.group(0), m.start()) for m in re.finditer(r"\S+", header)]
        rows = []
        for line in lines[1:]:
            row = {}
            for i, (name, start) in enumerate(cols):
                end = cols[i + 1][1] if i + 1 < len(cols) else len(line)
                val = line[start:end].strip()
                row[name.lower()] = None if val in ("", "-") else val
            rows.append(row)
        return rows

    def up(self):
        return self._run(["up"], timeout=120)

    def down(self):
        return self._run(["down"])

    def logout(self):
        return self._run(["logout"])

    def set(self, **flags):
        args = ["set"]
        for key, val in flags.items():
            name = key.replace("_", "-")
            if val is None:
                args.append(f"--{name}=")
            elif isinstance(val, bool):
                args.append(f"--{name}={'true' if val else 'false'}")
            elif isinstance(val, (list, tuple)):
                args.append(f"--{name}={','.join(map(str, val))}")
            else:
                args.append(f"--{name}={val}")
        return self._run(args)

    def file_cp(self, path, target):
        return self._run(["file", "cp", str(path), f"{target}:"], timeout=3600)

    def file_get(self, dest):
        return self._run(["file", "get", "--conflict=rename", str(dest)], timeout=300)
