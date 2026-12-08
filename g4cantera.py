"""Cantera homogeneous gas kinetics evaluated at every ODE stage."""
from g4domain import Domain, ChemistryKinetics, DOMAINS
from g4system import SystemError, Unavailable, Unfit


class CanteraKinetics(Domain):
    ID = "chemistry.cantera"
    CAPABILITY, METHOD = "chemistry", "cantera"
    PROVIDES = ("moles", "temperature")
    REQUIRES = ("heat_source", "dose_rate")

    def claim(self, model):
        # SpeciesInventory supplies the shared slots; this hook validates ownership.
        # What Cantera owns is decided before the library is imported, so a machine
        # without it refuses the same domain the same way. A domain that reads or
        # writes a gas's inventory or temperature beside Cantera cannot run in that
        # gas: the refusal is that domain's, as unfit, in that body - so the
        # resolver's go-back sets it aside there when it was the resolver's pick
        # (stage B5). Another chemistry model on the same gas is said below, as before.
        covered = {r.name for r in self.regions(model)}
        for other in model.domains:
            if other is self or isinstance(other, (ChemistryKinetics, CanteraKinetics)):
                continue
            if other.ID != "inventory" and other.ID != "species_inventory" and type(other).__name__ != "SpeciesInventory":
                if "moles" in other.PROVIDES or "moles" in other.REQUIRES or "temperature" in other.PROVIDES:
                    shared = sorted(covered.intersection(r.name for r in other.regions(model)))
                    if shared:
                        label = getattr(other, "ID", type(other).__name__)
                        unfit = Unfit(
                            f"{label} cannot run in {shared[0]}: Cantera owns that gas's inventory and "
                            f"temperature, and {label} would read or write them beside it. "
                            f"Take {label} off {shared[0]}, or chemistry.cantera off it.",
                            region=shared[0])
                        unfit.domain = other
                        raise unfit
        try:
            import cantera as ct
        except ImportError as error:
            raise Unavailable("chemistry.cantera needs Cantera in the app Python environment") from error
        self._gases = {}
        self._rates = {}
        self._thermal = {}
        names = set(model.species)
        if model.conduction or model.spec.moves():
            raise SystemError("Cantera closed constant-volume regions require conduction=false and no body motion; use explicit heat sources")
        for other in model.domains:
            if other is self:
                continue
            if isinstance(other, (ChemistryKinetics, CanteraKinetics)) and covered.intersection(r.name for r in other.regions(model)):
                raise SystemError("Cantera and another chemistry model cannot own the same region")
        for region in self.regions(model):
            if region.mixture.dominant_phase() != "gas":
                raise SystemError("Cantera kinetics currently requires a homogeneous gas region")
            gas = ct.Solution(self.p("mechanism", ""))
            missing = set(gas.species_names) - names
            if missing:
                raise SystemError("Add all Cantera species to model transients: " + ", ".join(sorted(missing)))
            self._gases[region.name] = gas
            model.claim(self, "temperature", region.name, ["T"], [region.temperature])

    def sources(self, model, t, y, u):
        self._rates = {}
        for region in self.regions(model):
            gas = self._gases[region.name]
            base = model.find("moles", region.name)
            amounts = {name: max(y[base+k], 0.0) for k, name in enumerate(model.species)}
            if any(n > 0 and name not in gas.species_names for name, n in amounts.items()):
                raise SystemError("gas inventory contains a species absent from the Cantera mechanism")
            amounts = {name: amounts[name] for name in gas.species_names}
            total = sum(amounts.values())
            if total <= 0:
                raise SystemError("Cantera closed reactor inventory became empty")
            volume = region.volume_m3()
            if volume <= 0:
                raise SystemError("Cantera requires positive gas volume")
            density = sum(amounts[name]*gas.molecular_weights[i]/1000
                          for i, name in enumerate(gas.species_names))/volume
            gas.TDX = model.temperature(y, region.name), density, amounts
            self._rates[region.name] = dict(zip(gas.species_names, gas.net_production_rates * (1000*volume)))
            # A rigid reactor uses internal energy and Cv, not enthalpy and Cp.
            heat = -float(sum(gas.net_production_rates * gas.partial_molar_int_energies))*volume
            capacity = float(gas.density * gas.cv_mass)*volume
            self._thermal[region.name] = (heat, capacity)

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            base = model.find("moles", region.name)
            rates = self._rates[region.name]
            for k, name in enumerate(model.species):
                dy[base+k] += float(rates.get(name, 0))
            if not region.fixed_temperature:
                heat, capacity = self._thermal[region.name]
                if capacity <= 0:
                    raise SystemError("Cantera returned nonpositive thermal capacity")
                power = heat + model.input(u, "heat_source", region.name) + model.dose_heating(u, region)
                dy[model.find("temperature", region.name)] += power/capacity


# It contributes to an existing inventory, even though claim validates the mechanism.
CanteraKinetics.OWNS_NO_STATE = True
DOMAINS[CanteraKinetics.ID] = CanteraKinetics
import g4catalog
g4catalog.register_backend("chemistry", "cantera", CanteraKinetics.PROVIDES)
