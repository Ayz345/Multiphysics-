"""A stand-in for a neutron transport code. Knows nothing about this app."""
import json, sys
req = json.load(sys.stdin)
temps = req.get("inputs", {}).get("temperature", {}) or {}
out = {}
for want in req["wants"]:
    q, r = want["quantity"], want["region"]
    T = temps.get(r) or 293.15
    # A crude Doppler feedback: hotter fuel absorbs more, so power falls.
    power = 400.0 * (1.0 - 0.0004 * (T - 293.15))
    out.setdefault(q, {})[r] = power if q == "dose_rate" else 0.01 * power
sys.stderr.write("transport: T(Core)=%.1f K\n" % (temps.get("Core") or 0.0))
json.dump({"protocol": "g4exchange/1", "values": out}, sys.stdout)
