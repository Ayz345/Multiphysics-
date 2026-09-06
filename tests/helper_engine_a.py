"""Engine A: neutronics. Reads k_eff (a global), writes neutron_flux."""
import json, sys
req = json.load(sys.stdin)
keff = req.get("inputs", {}).get("k_eff") or 1.0
out = {}
for w in req["wants"]:
    out.setdefault(w["quantity"], {})[w["region"]] = 1e13 * keff
sys.stderr.write("A: k_eff=%s\n" % keff)
json.dump({"protocol": "g4exchange/1", "values": out}, sys.stdout)
