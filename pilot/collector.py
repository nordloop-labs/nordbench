"""Guest-side lifecycle. The worker shares only the relay's isolated loopback."""
import json
import os
from pathlib import Path
import select
import subprocess
import uuid

DEVICE = "/dev/vport0p1"
ENDPOINT = "http://127.0.0.1:8901/v1"


def collect(cfg, dest, harness, launch):
    if cfg["effort"] != "medium" or cfg["model"] != "gpt-6-luna":
        raise ValueError("unsupported experiment")
    if not Path(DEVICE).is_char_device():
        raise ValueError("trusted collector unavailable")
    context = {k: cfg[k] for k in ("image", "model", "effort", "budget_usd",
                                    "attempt_reserve_usd", "timeout", "rates", "billing", "service_tier_requested")}
    context.update(attempt_id=dest.name, harness=harness)
    name = "nb-relay-" + uuid.uuid4().hex
    script = Path(__file__).with_name("relay.py").resolve()
    cmd = ["docker", "run", "--rm", "-i", "--name", name, "--pull=never", "--network=none",
           "--device=" + DEVICE + ":rw", "--cap-drop=ALL", "--security-opt=no-new-privileges",
           "--read-only", "--pids-limit=12", "--memory=96m", "-v", f"{script}:/relay.py:ro",
           cfg["image"], "python3", "-B", "-u", "/relay.py", json.dumps(context)]
    env = {"PATH": os.defpath}
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          env=env, bufsize=0) as relay:
        try:
            if not select.select([relay.stdout], [], [], 15)[0] or relay.stdout.readline(16) != b"READY\n":
                raise ValueError("collector handshake failed")
            if relay.poll() is not None:
                raise ValueError("collector unavailable")
            result = launch(name)
            data, _ = relay.communicate(b"SEAL\n", timeout=15)
            if relay.returncode:
                raise ValueError("collector did not seal")
            ledger = json.loads(data)
            if (ledger["attempt_id"] != dest.name or ledger["harness"] != harness
                    or ledger["complete"] is not True or not ledger["requests"]):
                raise ValueError("incomplete ledger")
            for seq, row in enumerate(ledger["requests"], 1):
                if (row["attempt_id"] != dest.name or row["harness"] != harness
                        or row["seq"] != seq or row["returned_effort"] != "medium"):
                    raise ValueError("misbound provider record")
            tmp = dest / "provider-usage.tmp"
            with tmp.open("xb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            tmp.replace(dest / "provider-usage.json")
            return result
        except (KeyError, TypeError) as error:
            raise ValueError("malformed evidence") from error
        finally:
            if relay.poll() is None:
                relay.kill()
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, env=env, timeout=15)
