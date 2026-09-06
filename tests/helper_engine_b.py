"""Engine B: thermal. Reads neutron_flux, writes heat_source. Never heard of A."""
import json, sys
req = json.load(sys.stdin)
flux = req.get("inputs", {}).get("neutron_flux") or {}
out = {}
for w in req["wants"]:
    r = w["region"]
    out.setdefault(w["quantity"], {})[r] = 3.2e-11 * (flux.get(r) or 0.0)
sys.stderr.write("B: flux=%s\n" % flux)
json.dump({"protocol": "g4exchange/1", "values": out}, sys.stdout)
