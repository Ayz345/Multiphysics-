"""
g4mech.py - mechanics, as domains sharing the model's state vector.

The catalog has described mechanics since it was written: thermal stress,
creep, fatigue, crack growth, with criteria (`yield_ss316`, `dbtt_limit`) and
material properties (`youngs_modulus`, `expansion`, `poisson_ratio`) already in
place and unused. Nothing computed any of it, so every question of the form
"does it survive" stopped at the temperature.

These are the textbook forms rather than a finite element solve, which is a
deliberate choice and not a placeholder: a lumped body has one temperature, so
the honest stress to compute from it is the one a uniform temperature change
produces against whatever restrains it. A stress field needs a mesh, and a mesh
needs an engine.

Why they are domains and not blocks
-----------------------------------
Creep strain over ten thousand hours next to a thermal transient in seconds is
the same stiffness problem the chemistry has, and for the same reason it wants
the same treatment: one state vector, one implicit solve. Creep also feeds back
- it relaxes the stress that drives it - and a feedback loop closed across a
macro step is a loop with a lag in the worst possible place.

How they connect
----------------
`stress_vm` is published as a *source*, not claimed as state. An elastic stress
is algebraic - it follows from the temperature at this instant, it is not
integrated - so the thing that computes it contributes it in the sources pass,
and creep, fatigue and crack growth read it in the derivatives pass at the same
substep. That ordering is the same one fission power and the heat balance use.

Being a source also means several things can contribute to it, and one does:
creep relaxation subtracts. So what gets *reported* as `stress_vm` is the sum,
read back the same way every other domain reads it - not the elastic term on
its own. Reporting the elastic term would have shown a stress that never came
down while creep, fatigue and crack growth were all working from one that did.

Where this stops being trustworthy is written on each class.
"""

import math

import g4regions

from g4domain import (Domain, GAS_CONSTANT, NeedsInput, OPTIONAL, REQUIRED,
                      REQUIRED_FROM_M0B, SystemError, Unfit,
                      characteristic_length, face_movement, outer_area,
                      port_name)


def _stress_state(model, y, region, u):
    """The stress a body is under this substep, in Pa, or 0 if nothing says."""
    return max(model.input(u, "stress_vm", region.name), 0.0)


# ===========================================================================
# Stress from a temperature change
# ===========================================================================

class ThermalStressFree(Domain):
    """
    A body free to expand: strain, and no stress from the expansion itself.

    Worth having rather than obviously trivial. It is the reference case that
    says how much of a stress is really thermal, it produces the strain a
    dimensional tolerance is checked against, and it is the correct model for a
    body that genuinely is unrestrained - a free-standing crucible, a fuel
    pellet with a gap still open.

    Any `applied_stress` stated as a load still reaches the mechanics through
    it, so a free body under an external pull is not a body under nothing.

    Not trustworthy where: the body is restrained at all. A pellet that has
    closed its gap onto the cladding is `constrained_1d`, and the difference is
    the whole answer.
    """

    ID = "thermal_stress.free_expansion"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"expansion": REQUIRED, "youngs_modulus": REQUIRED,
             "poisson_ratio": 0.3, "yield_strength": OPTIONAL}
    REQUIRED_WHY = ", and read as zero it would compute a stress of nothing"
    CAPABILITY, METHOD = "thermal_stress", "free_expansion"
    PROVIDES = ("stress_vm", "strain")
    REQUIRES = ("temperature", "applied_stress")
    PUBLISHES = ("stress_vm", "strain", "thermal_strain")
    # applied_stress and force arrive from outside, so the reported
    # stress has to be resolved after them.
    FEEDTHROUGH = ("stress_vm",)

    CONSTRAINT = 0.0

    # The constants a stress is made of, by the words a refusal names them in.
    CONSTANTS = {"expansion": "thermal expansion coefficient",
                 "youngs_modulus": "Young's modulus",
                 "poisson_ratio": "Poisson ratio"}

    # -- what it needs in order to mean anything -----------------------------
    def check(self, model):
        """A stress needs its constants, where the body's material has none:
        asked from READS by the compile check (`check_reads`, stage 7b, M0c),
        with `_constants_known` behind it as the backstop."""
        self.check_reads(model)
        for region in self.regions(model):
            self._constants_known(region)

    def reads(self, model):
        """The elastic constants only where the body is held (`_needs`)."""
        table = dict(self.READS)
        if "youngs_modulus" not in self._needs():
            del table["youngs_modulus"], table["poisson_ratio"]
        return table

    def _needs(self):
        """What this reads to make a stress: the expansion always, and the
        elastic constants where the body is held."""
        if self.CONSTRAINT or self.p("constraint") is not None:
            return ("expansion", "youngs_modulus", "poisson_ratio")
        return ("expansion",)

    def _constants_known(self, region):
        """A constant neither the method states nor the body's material has is
        asked for by name - an input nobody gave - and never read as zero: a
        zero expansion or modulus computes a stress of nothing, and nothing
        about it looks wrong (roadmap stage 6b, review N1). The yield strength
        is not among them. It makes only the reported margin, and a body whose
        material has none reports no margin rather than a made-up one."""
        for name in self._needs():
            if self.stated_or(name, None) is None and self.material_known(
                    region, name, region.temperature) is None:
                raise NeedsInput(
                    f"{self.ID} in {region.name}: nothing gives {region.name} a "
                    f"{self.CONSTANTS[name]} - the method states none and its "
                    f"material has none, and read as zero it would compute a "
                    f"stress of nothing. State {name} on the method, or give "
                    f"the material one.", region=region.name)

    def publishes(self, model, region):
        """What it names, but a yield margin only where something gives the
        body a yield strength (`withheld` says why not)."""
        if self.withheld(model, region, "yield_margin"):
            return tuple(q for q in self.PUBLISHES if q != "yield_margin")
        return tuple(self.PUBLISHES)

    def withheld(self, model, region, quantity):
        """A margin is a yield strength over the stress, so a body nothing
        gives a yield strength has none. It is not published there, rather
        than declared and left as a NaN nobody explained, and a goal that
        asks for it is refused in these words (stage 6b, M1's second review,
        R2). Asked of the method that writes the margin in the body: the
        gradient where one covers it, since constrained_1d stands aside for
        it there."""
        if quantity != "yield_margin" or quantity not in self.PUBLISHES:
            return None
        writer = self._margin_writer(model, region.name)
        if writer.stated_or("yield_strength", None) is not None or \
                writer.material_known(region, "yield_strength",
                               region.temperature) is not None:
            return None
        return (f"nothing gives {region.name} a yield strength - "
                f"{writer.ID} states none and its material has none, so its "
                f"yield margin is no number at all. State yield_strength on "
                f"{writer.ID}, or give the material one.")

    def withheld_signal(self, model, region, quantity):
        """Which property of which material a withheld margin lacks, for the
        run's account - by the method that would write it (stage 7b, M0c)."""
        if self.withheld(model, region, quantity) is None or \
                self._margin_writer(model, region.name) is not self:
            return None
        mixture = region.mixture
        what = (getattr(mixture, "label", None) or mixture.describe().split("   ")[0]
                if mixture is not None else region.name)
        return f"no yield strength known for {what}"

    def _margin_writer(self, model, name):
        for domain in getattr(model, "domains", ()):
            if isinstance(domain, ThermalStressGradient) and any(
                    r.name == name for r in domain.regions(model)):
                return domain
        return self

    def assumptions(self, model):
        """A margin withheld is said, not only absent: a reader who expects a
        yield margin beside a stress is told which body has none and what
        would give it one - an absence with nothing said is the quiet cousin
        of the silent NaN (Gate, on M1's second review). Said once per body,
        by the method that would write it."""
        said = []
        for region in self.regions(model):
            words = self.withheld(model, region, "yield_margin")
            if words and self._margin_writer(model, region.name) is self:
                said.append(f"No yield margin is reported for {region.name}: "
                            f"{words[0].upper()}{words[1:]}")
        return tuple(said)

    def reference(self, region):
        # Zero, which every door that seeds the catalogue writes, is no
        # number stated: the body's own starting temperature.
        return float(self.stated_or("stress_free_temperature",
                                    float(region.temperature)))

    def _terms(self, model, t, y, u, region):
        """(thermal strain, thermal stress, applied stress) for one body."""
        temperature = model.temperature(y, region.name)
        reference = self.reference(region)
        alpha = float(self.stated_or(
            "expansion", self.material(region, "expansion", temperature)))
        strain = alpha * (temperature - reference)

        stress = 0.0
        if self.CONSTRAINT or self.p("constraint") is not None:
            modulus = float(self.stated_or(
                "youngs_modulus",
                self.material(region, "youngs_modulus", temperature)))
            nu = float(self.stated_or(
                "poisson_ratio",
                self.material(region, "poisson_ratio", temperature)))
            constraint = float(self.p("constraint", self.CONSTRAINT))
            # Biaxial restraint - a coating on a substrate, a wall held at its
            # edges - carries 1/(1-nu) more stress than a bar in a vice, which
            # is a 43% difference for steel and not a detail.
            if self.p("biaxial", True) and nu < 0.95:
                modulus = modulus / (1.0 - nu)
            stress = -constraint * modulus * strain

        applied = model.input(u, "applied_stress", region.name)
        force = model.input(u, "force", region.name)
        # A section that is being eaten away carries the same load on less
        # metal. Where something in the model is solving for `wall_loss` and a
        # wall thickness has been stated, the stress rises as the wall goes -
        # which is the loop that turns two slow mechanisms into one fast one.
        thinning = 1.0
        thickness = float(self.p("wall_thickness", 0.0))
        if thickness > 0:
            slot = model.find("wall_loss", region.name)
            if slot is not None:
                lost = max(y[slot], 0.0) / thickness
                thinning = 1.0 / max(1.0 - min(lost, 0.95), 0.05)
        if force:
            area = outer_area(region)
            # A force needs an area to become a stress. Half the outer surface
            # is the crude stand-in for a cross-section, and it is crude: state
            # `section_area` where the answer matters.
            section = float(self.p("section_area", 0.0)) or (0.5 * area)
            if section > 0:
                applied += force / section
        return strain, stress, applied * thinning

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            if isinstance(self, ThermalStressConstrained) and any(
                    isinstance(d, ThermalStressGradient) and
                    any(r.name == region.name for r in d.regions(model))
                    for d in model.domains):
                continue
            strain, thermal, applied = self._terms(model, t, y, u, region)
            total = thermal + applied
            # Von Mises of a uniaxial or equibiaxial state is the magnitude.
            # Sign is kept separately because crack growth only cares about the
            # tensile part and compression closes a crack rather than driving
            # it.
            model.contribute("stress_vm", region.name, abs(total))
            model.contribute("strain", region.name, strain)
            model.contribute("stress_signed", region.name, total)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            if isinstance(self, ThermalStressConstrained) and any(
                    isinstance(d, ThermalStressGradient) and
                    any(r.name == region.name for r in d.regions(model))
                    for d in model.domains):
                continue
            strain, _thermal, _applied = self._terms(model, t, y, u, region)
            # The total everything contributed, not this domain's own term.
            # Creep relaxation subtracts from `stress_vm`, and reporting only
            # the elastic part would have shown a stress that never came down
            # while creep, fatigue and crack growth were all reading one that
            # did. Two numbers for the same quantity is the failure this app is
            # most prone to, and it does not stop being one because both are
            # arithmetically correct.
            out[port_name("stress_vm", region.name)] = \
                max(model.input(u, "stress_vm", region.name), 0.0)
            out[port_name("strain", region.name)] = strain
            out[port_name("thermal_strain", region.name)] = strain


class ThermalStressConstrained(ThermalStressFree):
    """
    A body restrained against its own expansion.

        sigma = -c * E * alpha * (T - T_ref) / (1 - nu)

    with `c` from 0 (free) to 1 (rigidly held). Heating something that cannot
    grow puts it in compression; cooling it puts it in tension, which is why a
    weld cracks on the way down rather than on the way up.

    The 1/(1-nu) is for biaxial restraint - a layer bonded to a substrate, a
    vessel wall held by its own hoop. Set `biaxial=False` for a bar in a vice.

    Not trustworthy where: a gradient inside the body is the load. The classic
    thermal shock stress is E*alpha*dT/(1-nu) across the *thickness*, and a
    lumped body has no thickness to have a gradient across. Split it into
    layers and this becomes right again, because then the difference between
    two bodies' temperatures is a real difference. Also elastic only: past
    yield the real stress stops here and the strain goes on, and nothing below
    knows that unless creep is on.
    """

    ID = "thermal_stress.constrained_1d"
    CAPABILITY, METHOD = "thermal_stress", "constrained_1d"
    PUBLISHES = ("stress_vm", "strain", "thermal_strain", "yield_margin")
    FEEDTHROUGH = ("stress_vm", "yield_margin")
    CONSTRAINT = 1.0

    def publish(self, model, t, y, u, out):
        super().publish(model, t, y, u, out)
        for region in self.regions(model):
            temperature = model.temperature(y, region.name)
            yield_strength = float(self.stated_or(
                "yield_strength",
                self.material(region, "yield_strength", temperature)))
            if yield_strength > 0:
                # Against the same total `stress_vm` the rest of the model
                # reads, so a margin cannot disagree with the stress beside it.
                stress = out.get(port_name("stress_vm", region.name), 0.0)
                out[port_name("yield_margin", region.name)] = \
                    yield_strength / max(abs(stress), 1.0)


class ThermalStressGradient(ThermalStressFree):
    """
    The stress a body's own temperature gradient puts it under.

    This is the limit written on `constrained_1d` - "a gradient inside the body
    is the load, and a lumped body has no thickness to have a gradient across"
    - answered rather than restated. It needs the body solved as a profile by
    `heat.stack_1d`, and it reads that profile and integrates it.

    Nothing restrains the body from outside. The stress is there because the
    hot part of it wants to be bigger than the cold part and they are the same
    piece of metal, so it is self-equilibrating: compressive where the body is
    hotter than its own mean, tensile where it is cooler, zero at a free
    surface in the direction normal to it, and zero everywhere if the
    temperature is uniform however hot that uniform temperature is. That is
    the stress that cracks a pellet and a quenched vessel, and a lumped model
    cannot see it at all.

    The closed forms are exact for a free body whose temperature varies only
    through the thickness (Timoshenko and Goodier, *Theory of Elasticity*).
    With `C = E*alpha/(1 - nu)`, `T_bar` the volume-weighted mean over the whole
    body, and `T_in(r)` the volume-weighted mean of everything inside radius r:

      slab, free faces     sigma_in_plane = C * (T_bar + slope*z - T(z))
                           sigma_through  = 0
      cylinder, bore a     sigma_r     = C/2 * s * (T_bar - T_in(r))
                           sigma_theta = C   * ((r^2+a^2)/(2r^2) * T_bar
                                                + s/2 * T_in(r) - T(r))
                           sigma_z     = C   * (T_bar - T(r))
      sphere, bore a       sigma_r     = 2C/3 * s * (T_bar - T_in(r))
                           sigma_theta = C    * ((2r^3+a^3)/(3r^3) * T_bar
                                                 + s/3 * T_in(r) - T(r))

    where `s` is `(r^2 - a^2)/r^2` for the cylinder and `(r^3 - a^3)/r^3` for
    the sphere. A solid body has `a = 0`, `s = 1`, and these are the familiar
    rod and ball forms; a tube or a shell needs the bore terms, and without
    them the bore is left carrying a radial traction that refinement does not
    remove.

    Three checks worth keeping in mind, because they are what these are tested
    against. At either free surface `s` or `(T_bar - T_in)` vanishes, so the
    radial stress is exactly zero - a free surface carries no traction, and a
    tube has two of them. At the centre of a solid body the radial and hoop
    stresses are equal, which axisymmetry requires.

    The `slope` in the slab form is the first moment of T about the mid-plane
    divided by the second moment of the section. It is what makes one-sided
    heating bow a plate rather than only compress its hot face, and dropping it
    would overstate the stress in exactly the case a heat shield is in.

    The surface displacement is `alpha * thickness * (T_bar - T_ref)`. The
    elastic constants cancel out of a free expansion entirely - for a solid
    cylinder in plane stress the `(1+nu)` from the strain and the `(1-nu)` from
    the free-surface condition combine to leave `alpha * R * T_bar` exactly -
    so this needs neither E nor nu, only how much hotter the body is than it
    was stress-free, averaged over its own material. That is the number a gap
    reads.

    An applied load is added to the gradient stress **component by component,
    with its sign**, before any von Mises is taken - which needs to know which
    way it acts, so `applied_direction` says. A magnitude added to a magnitude
    cannot tell a load that relieves a stress from one that adds to it, and
    gives the same answer for a compression and a tension.

    Not trustworthy where: the body is restrained from outside (this is the
    gradient term only - add `constrained_1d` for the restraint term, and the
    two superpose *as signed components*, not as von Mises numbers), the
    temperature varies along the body as well as through it, `alpha` changes
    strongly across the range in play, or the stress runs past yield, where
    this keeps rising and the real one does not. The applied load is a single
    stress along stated directions rather than a general tensor, so a shear
    load or an off-axis one is outside this.
    """

    ID = "thermal_stress.gradient_1d"
    CAPABILITY, METHOD = "thermal_stress", "gradient_1d"
    PROVIDES = ("stress_vm", "strain")
    REQUIRES = ("temperature", "applied_stress")
    PUBLISHES = ("stress_vm", "strain", "thermal_strain", "yield_margin",
                 "stress_hoop", "stress_radial", "stress_axial", "displacement")
    FEEDTHROUGH = ("stress_vm", "yield_margin")
    CONSTRAINT = 0.0

    # -- what it needs in order to mean anything -----------------------------
    def check(self, model):
        """A gradient needs somewhere to be a gradient in, one expansion, and
        its constants - asked for after whether it can fit at all, so a body
        it cannot mean anything in says that first."""
        for region in self.regions(model):
            self._one_expansion(model, region)
            if self._geometry(model, region.name) is None:
                raise Unfit(
                    f"{self.ID} in {region.name}: this is the stress a "
                    f"temperature gradient through a body causes, and "
                    f"{region.name} is solved as one temperature, which has no "
                    f"gradient to cause it. Solve it with heat.stack_1d, or "
                    f"use thermal_stress.constrained_1d, which is the right "
                    f"model for a lumped body held against its own expansion.",
                    region=region.name)
        self.check_reads(model)
        for region in self.regions(model):
            self._constants_known(region)

    def _needs(self):
        return ("expansion", "youngs_modulus", "poisson_ratio")

    def _one_expansion(self, model, region):
        """A body grows by one amount, not by one per domain that asks.

        The gap reads `face_movement` and so does this, which makes the
        arithmetic shared - but each caller states its own expansion
        coefficient and its own reference temperature, so sharing the function
        does not make the answers agree. A study that sets them differently is
        describing one body growing two ways, and the gap it closes will not
        be the displacement it reports.
        """
        owner = model._owner.get(("temperature", region.name))
        if not hasattr(owner, "face_movement_of"):
            return
        for knob, mine, theirs in (
                ("expansion", self.stated_or("expansion", None),
                 owner.p("expansion", None)),
                ("reference temperature",
                 self.stated_or("stress_free_temperature", None),
                 owner.p("gap_reference_temperature", None))):
            my_key = 'expansion' if knob == 'expansion' else 'stress_free_temperature'
            other_key = 'expansion' if knob == 'expansion' else 'gap_reference_temperature'
            if mine is None and theirs is not None:
                self.params[my_key] = theirs
                continue
            if theirs is None and mine is not None:
                owner.params[other_key] = mine
                continue
            if mine is None and theirs is None:
                continue
            if abs(float(mine) - float(theirs)) > 1e-12 * max(
                    abs(float(mine)), abs(float(theirs)), 1.0):
                raise SystemError(
                    f"{self.ID} in {region.name}: the mechanics uses a {knob} "
                    f"of {float(mine):g} and the gap on this body's heat "
                    f"method uses {float(theirs):g}. They are describing the "
                    f"same metal growing, so the gap that closes and the "
                    f"displacement that is reported would not be the same "
                    f"movement. Set them to the same value, or leave one "
                    f"unset to take the material's own.")

    def _geometry(self, model, name):
        owner = model._owner.get(("temperature", name))
        reader = getattr(owner, "stack_geometry", None)
        return reader(name) if reader is not None else None

    def _cells(self, model, y, name):
        """(geometry, this body's cell temperatures) or None if it has none."""
        geometry = self._geometry(model, name)
        if geometry is None:
            return None
        owner = model._owner.get(("temperature", name))
        entry = owner._blocks.get(name)
        if entry is None:
            return None
        _block, base, width = entry
        return geometry, list(y[base:base + width])

    # -- the integrals -------------------------------------------------------
    @staticmethod
    def _mean(values, weights):
        total = math.fsum(weights)
        if total <= 0:
            return 0.0
        return math.fsum(v * w for v, w in zip(values, weights)) / total

    @staticmethod
    def _mean_inside(temperatures, volumes):
        """
        The mean temperature inside each cell's centre, cell by cell.

        Evaluated at the centre rather than at the outer face, because that is
        where the stress is being reported: every whole cell further in, plus
        half of this one. Marched outward in one pass, so a hundred cells cost
        one traversal rather than a hundred integrals.
        """
        out, carried, weight = [], 0.0, 0.0
        for temperature, volume in zip(temperatures, volumes):
            half = 0.5 * volume
            total = weight + half
            out.append((carried + temperature * half) / total
                       if total > 0 else temperature)
            carried += temperature * volume
            weight += volume
        return out

    def _stress_cells(self, geometry, temperatures, coefficient):
        """
        (radial, hoop, axial) stress in each cell, in Pa.

        Each shape gets the closed form for that shape rather than a slab's
        form with the volumes swapped. A pellet's centre is in compression and
        its rim in tension by amounts that depend on how the material is
        distributed with radius, and the equivalent slab gets both the shape of
        the profile and the peak wrong.
        """
        shape = geometry["shape"]
        volumes = geometry["volumes"]
        centres = geometry["centres"]
        faces = geometry["faces"]
        if not temperatures or coefficient == 0.0:
            return [(0.0, 0.0, 0.0)] * len(temperatures)
        mean = self._mean(temperatures, volumes)

        if shape == "planar":
            middle = 0.5 * (faces[0] + faces[-1])
            offsets = [c - middle for c in centres]
            second = math.fsum(o * o * v for o, v in zip(offsets, volumes))
            first = math.fsum(t * o * v
                              for t, o, v in zip(temperatures, offsets, volumes))
            slope = first / second if second > 0 else 0.0
            out = []
            for temperature, offset in zip(temperatures, offsets):
                in_plane = coefficient * (mean + slope * offset - temperature)
                # Both faces are free, and a slab is thin in that direction, so
                # it carries nothing through the thickness.
                out.append((0.0, in_plane, in_plane))
            return out

        inside = self._mean_inside(temperatures, volumes)
        # The bore, which is zero for a solid body and is what turns these
        # into the annulus and shell forms. It enters only through the two
        # geometric weights below, and setting it to zero gives back the solid
        # expressions exactly - which is the check worth remembering, because
        # the solid form applied to a tube leaves a nonzero traction on the
        # bore and no amount of refinement removes it.
        bore = faces[0]
        out = []
        for radius, temperature, enclosed in zip(centres, temperatures, inside):
            if radius <= 0:
                out.append((0.0, 0.0, 0.0))
                continue
            if shape == "spherical":
                cubed, bore_cubed = radius ** 3, bore ** 3
                shell = (cubed - bore_cubed) / cubed
                radial = (2.0 / 3.0) * coefficient * shell * (mean - enclosed)
                hoop = coefficient * (
                    (2.0 * cubed + bore_cubed) * mean / (3.0 * cubed)
                    + shell * enclosed / 3.0 - temperature)
                out.append((radial, hoop, hoop))
            else:
                squared, bore_squared = radius * radius, bore * bore
                shell = (squared - bore_squared) / squared
                radial = 0.5 * coefficient * shell * (mean - enclosed)
                hoop = coefficient * (
                    (squared + bore_squared) * mean / (2.0 * squared)
                    + shell * enclosed / 2.0 - temperature)
                # A free-ended tube carries the same axial term as a rod: the
                # bore takes no axial traction either way.
                axial = coefficient * (mean - temperature)
                out.append((radial, hoop, axial))
        return out

    @staticmethod
    def _von_mises(principals):
        a, b, c = principals
        return math.sqrt(0.5 * ((a - b) ** 2 + (b - c) ** 2 + (c - a) ** 2))

    # -- the model's view ----------------------------------------------------
    def _profile(self, model, t, y, u, region):
        """Everything this domain knows about one body, computed in one place."""
        found = self._cells(model, y, region.name)
        if found is None:
            return None
        geometry, temperatures = found
        volumes = geometry["volumes"]
        mean = self._mean(temperatures, volumes)
        reference = self.reference(region)
        alpha = float(self.stated_or(
            "expansion", self.material(region, "expansion", mean)))
        modulus = float(self.stated_or(
            "youngs_modulus",
            self.material(region, "youngs_modulus", mean)))
        nu = float(self.stated_or(
            "poisson_ratio", self.material(region, "poisson_ratio", mean)))
        coefficient = modulus * alpha / (1.0 - nu) if nu < 0.95 else 0.0
        cells = self._stress_cells(geometry, temperatures, coefficient)
        # The load, added component by component with its sign, before any
        # von Mises is taken. Doing it the other way round - a von Mises of
        # the gradient plus the magnitude of the load - cannot represent a
        # load that relieves a stress, and gives the same answer for a
        # compressive and a tensile one.
        applied = self._applied(model, u, region)
        weights = self._direction()
        combined = [tuple(value + applied * weight
                          for value, weight in zip(cell, weights))
                    for cell in cells]
        for restraint in model.domains:
            if isinstance(restraint, ThermalStressConstrained) and not isinstance(restraint, ThermalStressGradient) and any(
                    r.name == region.name for r in restraint.regions(model)):
                _strain, thermal, _load = restraint._terms(model, t, y, u, region)
                directions = (0.0, 1.0, 1.0) if restraint.p('biaxial', True) else (0.0, 0.0, 1.0)
                combined = [tuple(v + thermal * w for v, w in zip(cell, directions))
                            for cell in combined]
        displacement = face_movement(geometry, mean - reference, alpha, 'outer')
        for domain in set(getattr(model, 'contact_models', {}).values()):
            displacement += domain.displacement(model, y, region.name, 'outer')
        # And whatever a neighbour is pressing on it with. Also signed, and
        # also before any von Mises: a contact pressure on the outside of a
        # pellet relieves the tension its own gradient put its rim under, and
        # a magnitude added to a magnitude would report it as making things
        # worse.
        contact = self._contact(model, y, region)
        if contact is not None:
            combined = [tuple(a + b for a, b in zip(cell, extra))
                        for cell, extra in zip(combined, contact)]
        return {
            "geometry": geometry,
            "temperatures": temperatures,
            "mean": mean,
            "applied": applied,
            "combined": combined,
            "strain": alpha * (mean - reference),
            # The same function a gap reads, so a body that has grown and a
            # gap that has narrowed cannot disagree about the same expansion.
            "displacement": displacement,
            "cells": cells,
            "von_mises": [self._von_mises(c) for c in combined],
        }

    def _contact(self, model, y, region):
        """The traction a touching neighbour puts on this body, cell by cell.

        Asked of whatever is solving the contact rather than computed here:
        the pressure and the gap it closed are one event, and a mechanics that
        worked out its own would be free to disagree with the conduction about
        whether the bodies are touching at all.
        """
        for domain in getattr(model, "contact_models", {}).values():
            found = domain.traction(model, y, region.name)
            if found is not None:
                return found
        return None

    APPLIED_DIRECTIONS = {
        # Which principal directions an applied load acts along. (radial,
        # hoop, axial), as multipliers on the stated stress.
        "axial": (0.0, 0.0, 1.0),
        "hoop": (0.0, 1.0, 0.0),
        "biaxial": (0.0, 1.0, 1.0),
        "all": (1.0, 1.0, 1.0),
    }

    def _applied(self, model, u, region):
        """The stated load, as a stress, before it is given a direction."""
        applied = model.input(u, "applied_stress", region.name)
        force = model.input(u, "force", region.name)
        if force:
            section = float(self.p("section_area", 0.0)) or \
                (0.5 * outer_area(region))
            if section > 0:
                applied += force / section
        return applied

    def _direction(self):
        stated = str(self.p("applied_direction", "axial") or "axial")
        found = self.APPLIED_DIRECTIONS.get(stated)
        if found is None:
            raise SystemError(
                f"{self.ID}: applied_direction must be one of "
                f"{', '.join(sorted(self.APPLIED_DIRECTIONS))}, not "
                f"{stated!r}. A load has to act along something before it can "
                f"be added to a stress that already does.")
        return found

    def _terms(self, model, t, y, u, region):
        """(thermal strain, combined peak von Mises, the load that went in).

        The stress reported is the worst cell's *combined* stress, not the
        worst gradient stress plus the size of the load. A mean over a
        self-equilibrating field is zero by construction, so averaging would
        say every gradient is harmless; and adding magnitudes would say a
        compressive load and a tensile one do the same thing to a body that is
        already in tension, which is the opposite of true.
        """
        profile = self._profile(model, t, y, u, region)
        if profile is None:
            return super()._terms(model, t, y, u, region)
        peak = max(profile["von_mises"]) if profile["von_mises"] else 0.0
        return profile["strain"], peak, self._applied(model, u, region)

    def sources(self, model, t, y, u):
        for region in self.regions(model):
            strain, peak, _applied = self._terms(model, t, y, u, region)
            # The peak of the combined field, which is what `publish` reports
            # as the field's maximum. One number, arrived at once.
            model.contribute("stress_vm", region.name, peak)
            model.contribute("strain", region.name, strain)
            model.contribute("stress_signed", region.name,
                             self._signed_peak(model, t, y, u, region))

    def _signed_peak(self, model, t, y, u, region):
        """The most extreme principal stress anywhere, with its sign kept.

        Crack growth reads this and only cares about the tensile part, so what
        it needs is the largest tension - or, if the body is nowhere in
        tension, the largest compression.
        """
        profile = self._profile(model, t, y, u, region)
        if profile is None:
            return 0.0
        values = [v for cell in profile["combined"] for v in cell]
        if not values:
            return 0.0
        return max(values, key=abs) if max(values) <= 0 else max(values)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            profile = self._profile(model, t, y, u, region)
            if profile is None:
                continue
            name = region.name
            cells = profile["combined"]
            out[port_name("stress_vm", name)] = \
                max(model.input(u, "stress_vm", name), 0.0)
            out[port_name("strain", name)] = profile["strain"]
            out[port_name("thermal_strain", name)] = profile["strain"]
            out[port_name("displacement", name)] = profile["displacement"]
            out[port_name("stress_radial", name)] = max(abs(c[0]) for c in cells)
            out[port_name("stress_hoop", name)] = max(abs(c[1]) for c in cells)
            out[port_name("stress_axial", name)] = max(abs(c[2]) for c in cells)
            yield_strength = float(self.stated_or(
                "yield_strength",
                self.material(region, "yield_strength", profile["mean"])))
            if yield_strength > 0:
                stress = out.get(port_name("stress_vm", name), 0.0)
                out[port_name("yield_margin", name)] = \
                    yield_strength / max(abs(stress), 1.0)
            # The shape as well as its peak, so "where would it crack" is a
            # question the result can answer rather than one it reduces away.
            self._publish_fields(model, name, profile)

    @staticmethod
    def _publish_fields(model, name, profile):
        fields = getattr(model, "recorded_fields", None)
        if fields is None:
            return
        import g4engine
        geometry = profile["geometry"]
        faces = geometry["faces"]
        span = faces[-1] - faces[0]
        if span <= 0:
            return
        edges = [(face - faces[0]) / span for face in faces]
        measures = list(geometry["volumes"])
        axis = {"planar": "x", "cylindrical": "r",
                "spherical": "radius"}.get(geometry["shape"], "x")
        cells = profile["combined"]
        for quantity, values in (
                ("stress_vm", profile["von_mises"]),
                ("stress_radial", [c[0] for c in cells]),
                ("stress_hoop", [c[1] for c in cells]),
                ("stress_axial", [c[2] for c in cells])):
            fields[port_name(quantity, name)] = g4engine.Field(
                edges, list(values), "local", measures=measures,
                axis=axis, body=name)


# ===========================================================================
# What happens after two surfaces meet
# ===========================================================================

class ContactElastic1D(Domain):
    """
    The pressure two bodies press on each other with, once the gap has closed.

    The limit written on the gap: "once gap_closed reads 1 there is no contact
    pressure, no solid-to-solid conduction and no change to the stress, so
    anything past first touch is outside this." This is that, answered.

    A gap that follows free expansion narrows until the surfaces touch, and
    then the free-expansion answer becomes impossible - the two bodies would
    have to occupy the same metal. What actually happens is that they push on
    each other hard enough to fit, which is an interference fit, and the
    classical elasticity for one is exact for the shapes this already solves
    (Timoshenko and Goodier again, or any machine-design text). With `b` the
    radius they meet at, `a` the inner body's bore and `c` the outer body's
    outside:

        delta = p * b * (C_out / E_out + C_in / E_in)

        cylinder  C_out = (c^2 + b^2)/(c^2 - b^2) + nu_out
                  C_in  = (b^2 + a^2)/(b^2 - a^2) - nu_in
        sphere    C_out = (1 - nu_out)(2b^3 + c^3)/(2(c^3 - b^3)) + nu_out
                  C_in  = (1 - nu_in)(2a^3 + b^3)... see `_compliance`

    and for two slabs pressed face to face it is two springs in series,
    `delta = p (L_in/E_in + L_out/E_out)`, with no radius in it at all.

    `delta` is how far past each other the two bodies would have grown if
    nothing had stopped them, which is exactly what the gap already computes -
    so the gap that closes and the pressure that follows are the same
    movement, and a study cannot end up with one without the other.

    Three things follow from that pressure, and all three are here:

      the gap conducts       through the gas *and* through the asperities
      more than gas          actually touching, by the Cooper-Mikic-Yovanovich
                             correlation `1.25 k m (P/H)^0.95 / sigma`
      the stress changes     the inner body sees an external pressure on its
                             outside and the outer body an internal one on its
                             bore, both added to the gradient stress as signed
                             Lame fields rather than as magnitudes
      it is reported         `contact_pressure` is published, so "did it touch,
                             and how hard" is a question the result answers

    Not trustworthy where: the pressure runs past the yield of either body,
    where the real contact flattens and this keeps rising; the surfaces slide,
    since there is no friction here and nothing resists rotation; the contact
    is partial, because this presses two whole surfaces together evenly; or
    the bodies separate again having been plastically deformed, which needs a
    history this does not keep - unloading here retraces the loading curve
    exactly.
    """

    ID = "contact.elastic_1d"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"youngs_modulus": REQUIRED, "poisson_ratio": 0.3}
    REQUIRED_WHY = (", and with none there is nothing to say how hard it "
                    "pushes back")
    CAPABILITY, METHOD = "contact", "elastic_1d"
    REQUIRES = ("temperature",)
    PUBLISHES = ("contact_pressure",)

    # -- who this is responsible for -----------------------------------------
    def read_regions(self, model):
        """The bodies of the pairs it speaks for, whose moduli it reads."""
        names = {name for pair in self.pairs(model) for name in pair}
        return [r for r in self.regions(model) if r.name in names]

    def stated_property(self, name, region, model):
        """A modulus or a Poisson ratio is stated on the stress method that
        holds the body, as `_properties` reads it - not on the contact."""
        for domain in getattr(model, "domains", ()):
            if getattr(domain, "CAPABILITY", "") == "thermal_stress" and any(
                    r.name == region.name for r in domain.regions(model)):
                return float(domain.params.get(name, 0.0) or 0.0) or None
        return None

    def carries(self, model, name_a, name_b):
        """A contact pressure acts across a contact of two bodies this domain
        holds both of - its own pairs (F-7 R-215)."""
        wanted = {r.name for r in self.regions(model)}
        return name_a in wanted and name_b in wanted

    def pairs(self, model):
        """The interfaces this domain speaks for."""
        out = []
        for name_a, name_b, area, _distance in getattr(model, "interfaces", ()):
            if area > 0 and self.carries(model, name_a, name_b):
                out.append((name_a, name_b))
        return out

    def check(self, model):
        # Whether each body it was asked for can take a contact pressure at
        # all is asked before whether it has a partner: a body solved as one
        # temperature cannot, whatever it touches. Asked the other way round,
        # the partner was an input whose answer met this same refusal - and
        # a person who gave it then owned a method that could not fit (stage
        # 6b, M1's second review, R1). The gradient asks in this order too.
        for region in (self.regions(model) if self.where else ()):
            self._thickness(model, region.name)
        found = self.pairs(model)
        # The thickness pressed through is the body's own profile, and a
        # tube's runs from its bore to its rim: across a tube's END it has no
        # cell to press on (F-7 R-212 (ii)) - the one answer the catalog's
        # offer and heat.stack_1d's refusal read.
        volumes = getattr(model, "_contact_volumes", None) or ()
        ends = g4regions.ends_met(volumes, getattr(model, "interfaces", ()))
        placed = {v.get("name"): v for v in volumes}
        for name_a, name_b in found:
            for near, far in ((name_a, name_b), (name_b, name_a)):
                if far in ends.get(near, ()):
                    where = g4regions.how_met(placed[near], placed[far], placed)
                    why = ("which has no cell at its end - so there is no face there to press on"
                           if where == f"across {near}'s end" else
                           "which presses through one face, at its bore or at its rim, and has no cell at its end")
                    raise SystemError(
                        f"{self.ID}: {far} meets {near} {where}, "
                        f"and the thickness a contact pressure acts through "
                        f"is {near}'s profile from its bore to its rim, {why}. "
                        f"Take the contact off {near}, or solve "
                        f"the two with the finite-element solve (the meshfem "
                        f"engine).")
        if not found:
            raise NeedsInput(
                f"{self.ID}: contact is between two bodies that touch, and "
                f"the bodies this was asked for "
                f"({', '.join(r.name for r in self.regions(model)) or 'none'}) "
                f"have no interface between them. Add the contact on the "
                f"geometry step, or name both bodies here.")
        for name_a, name_b in found:
            self._sides(model, name_a, name_b)       # raises with the reason
            self._surface(name_a, name_b)
            model.contact_models[(name_a, name_b)] = self

    def claim(self, model):
        # Nothing is claimed - the pressure follows from the temperatures. The
        # registration happens in `check`, after every mesh exists.
        model.contact_models = getattr(model, "contact_models", {})

    # -- the geometry of the pair -------------------------------------------
    def _thickness(self, model, near):
        """The body's own heat method and its profile, or `Unfit`: a body
        solved as one temperature has no thickness to press through."""
        owner = model._owner.get(("temperature", near))
        geometry = getattr(owner, "stack_geometry", lambda _n: None)(near)
        if geometry is None:
            raise Unfit(
                f"{self.ID}: {near} is solved as one temperature, so it "
                f"has no thickness for a contact pressure to act through. "
                f"Solve both bodies with heat.stack_1d.", region=near)
        return owner, geometry

    def _sides(self, model, name_a, name_b):
        """(inner, outer) by which face each body touches through.

        A body touching through its outermost cell is the one on the inside:
        its growth eats the gap. That is the same test the gap itself makes,
        and it is made here rather than assumed from the order the two bodies
        happen to be named in.
        """
        sides = {}
        for near, far in ((name_a, name_b), (name_b, name_a)):
            owner, geometry = self._thickness(model, near)
            # Asked of the body's own heat method rather than of the model's
            # table, because that table is filled in after every domain has
            # been checked - and this is one of the checks.
            face = owner.contact_face(model, near, far)
            if face is None:
                raise NeedsInput(
                    f"{self.ID}: nothing says which face of {near} touches "
                    f"{far}, so there is no surface to press on. State "
                    f"contact_face on {near}'s heat method.", region=near)
            outermost = len(geometry["centres"]) - 1
            sides["inner" if face == outermost else "outer"] = (near, geometry)
        if len(sides) != 2:
            raise SystemError(
                f"{self.ID}: {name_a} and {name_b} both touch through the "
                f"same kind of face, so neither is inside the other. A "
                f"contact pressure needs one body pressing outward and one "
                f"pressing back.")
        return sides["inner"], sides["outer"]

    def _surface(self, name_a, name_b):
        """The knobs a conducting contact needs, or a refusal naming them."""
        roughness = float(self.p("roughness", 0.0) or 0.0)
        hardness = float(self.p("microhardness", 0.0) or 0.0)
        slope = float(self.p("asperity_slope", 0.0) or 0.0)
        if roughness <= 0 or hardness <= 0 or slope <= 0:
            raise NeedsInput(
                f"{self.ID} on {name_a} / {name_b}: a contact conducts "
                f"through the asperities that are actually touching, and how "
                f"many those are is a surface property. State roughness (RMS, "
                f"in metres - a machined surface is about 1e-6), "
                f"asperity_slope (about 0.05 to 0.15) and microhardness (Pa - "
                f"roughly three times the yield strength). Without them there "
                f"is no contact conductance to compute, only a gas gap.")
        return roughness, slope, hardness

    def _properties(self, model, name, geometry, temperature):
        """(E, nu, k) for one side of the contact, where it currently is."""
        region = model.region(name)
        owner = model._owner.get(("temperature", name))
        stated = {}
        for domain in model.domains:
            if getattr(domain, "CAPABILITY", "") != "thermal_stress":
                continue
            if any(r.name == name for r in domain.regions(model)):
                stated = domain.params
                break
        modulus = float(stated.get("youngs_modulus", 0.0) or 0.0) or \
            float(self.material(region, "youngs_modulus", temperature))
        nu = float(stated.get("poisson_ratio", 0.0) or 0.0) or \
            float(self.material(region, "poisson_ratio", temperature))
        if modulus <= 0:
            raise NeedsInput(
                f"{self.ID}: {name} has no Young's modulus, so there is "
                f"nothing to say how hard it pushes back. State it on the "
                f"mechanics method for that body, or give the material one.",
                region=name)
        entry = getattr(owner, "_blocks", {}).get(name)
        conductivity = float(entry[0].p("k", 0.0)) if entry else 0.0
        return modulus, nu, max(conductivity, 1e-9)

    def _compliance(self, shape, radius, bore, outside, modulus_in, nu_in,
                    modulus_out, nu_out, length_in, length_out):
        """How much interference one pascal of contact pressure absorbs.

        Metres of interference per pascal. The pressure is the interference
        divided by this, so everything shape-dependent is in one place and the
        three shapes are three lines rather than three code paths.
        """
        if shape == "planar":
            # Two slabs pressed face to face: springs in series, and the
            # radius does not enter at all.
            return length_in / modulus_in + length_out / modulus_out
        if radius <= 0:
            raise SystemError(
                f"{self.ID}: the two bodies meet at a radius of {radius!r}, "
                f"which is not a surface anything can press on.")
        if shape == "spherical":
            inner = ((1.0 - nu_in) * (2.0 * radius ** 3 + bore ** 3)
                     / (2.0 * (radius ** 3 - bore ** 3)) - nu_in) \
                if radius ** 3 > bore ** 3 else (1.0 - 2.0 * nu_in)
            outer = ((1.0 - nu_out) * (2.0 * radius ** 3 + outside ** 3)
                     / (2.0 * (outside ** 3 - radius ** 3)) + nu_out)
        else:
            inner = ((radius * radius + bore * bore)
                     / (radius * radius - bore * bore) - nu_in) \
                if radius > bore else (1.0 - nu_in)
            outer = ((outside * outside + radius * radius)
                     / (outside * outside - radius * radius) + nu_out)
        return radius * (inner / modulus_in + outer / modulus_out)

    # -- what the gap asks it ------------------------------------------------
    def gap(self, model, y, name_a, name_b, free, floor, gas_k):
        """(width, conductance) for a gap that may have closed.

        Called by the heat method instead of its own free-expansion answer, so
        there is one width and one conductance rather than a thermal opinion
        and a mechanical one. Above the roughness this is the gas gap it
        always was; at and below it the surfaces are touching, the width stops
        narrowing, and what the asperities conduct is added to what the gas
        between them does.
        """
        floor = floor if floor > 0 else float(self.p("roughness", 0.0) or 0.0)
        if free > floor:
            return free, gas_k / free
        width = floor if floor > 0 else 1e-9
        pressure = self.pressure_at(model, y, name_a, name_b, free, floor)
        return width, gas_k / width + self.conductance(model, y, name_a,
                                                       name_b, pressure)

    def pressure_at(self, model, y, name_a, name_b, free, floor):
        """Pa, from how far past each other the two bodies would have grown.

        Zero until they meet, and continuous through first touch - a pressure
        that appeared as a step would be a discontinuity in the middle of an
        implicit step, which is a different kind of wrong from being slightly
        early.
        """
        floor = floor if floor > 0 else float(self.p('roughness', 0.0) or 0.0)
        interference = floor - free
        if interference <= 0:
            return 0.0
        (inner, inner_mesh), (outer, outer_mesh) = self._sides(model, name_a,
                                                               name_b)
        shape = inner_mesh["shape"]
        if shape != outer_mesh["shape"]:
            raise SystemError(
                f"{self.ID}: {inner} is solved as a {shape} body and {outer} "
                f"as a {outer_mesh['shape']} one. Two bodies in contact have "
                f"one interface, and it cannot be flat from one side and "
                f"curved from the other.")
        warm_in = self._temperature(model, y, inner)
        warm_out = self._temperature(model, y, outer)
        modulus_in, nu_in, _k = self._properties(model, inner, inner_mesh,
                                                 warm_in)
        modulus_out, nu_out, _k2 = self._properties(model, outer, outer_mesh,
                                                    warm_out)
        compliance = self._compliance(
            shape, inner_mesh["faces"][-1], inner_mesh["faces"][0],
            outer_mesh["faces"][-1], modulus_in, nu_in, modulus_out, nu_out,
            inner_mesh["faces"][-1] - inner_mesh["faces"][0],
            outer_mesh["faces"][-1] - outer_mesh["faces"][0])
        if compliance <= 0:
            return 0.0
        return interference / compliance

    def _temperature(self, model, y, name):
        owner = model._owner.get(("temperature", name))
        found = getattr(owner, "mean_temperature", lambda *_a: None)(y, name)
        if found is not None:
            return found
        return model.at_temperature(y, name)

    def conductance(self, model, y, name_a, name_b, pressure):
        """W/m2/K through the asperities that are actually touching.

        Cooper, Mikic and Yovanovich: `h = 1.25 k (m/sigma) (P/H)^0.95`, with
        `k` the harmonic mean of the two conductivities, `m` the effective
        asperity slope, `sigma` the effective RMS roughness and `H` the
        microhardness of the softer surface. It is a correlation for
        conforming rough surfaces in a vacuum, so this adds it to the gas term
        rather than replacing it - the two paths are in parallel, and at low
        pressure the gas is most of the answer.
        """
        if pressure <= 0:
            return 0.0
        roughness, slope, hardness = self._surface(name_a, name_b)
        (inner, inner_mesh), (outer, outer_mesh) = self._sides(model, name_a,
                                                               name_b)
        _e, _nu, k_in = self._properties(model, inner, inner_mesh,
                                         self._temperature(model, y, inner))
        _e2, _nu2, k_out = self._properties(model, outer, outer_mesh,
                                            self._temperature(model, y, outer))
        harmonic = 2.0 * k_in * k_out / (k_in + k_out)
        ratio = min(pressure / hardness, 1.0)     # fully flattened at H
        return 1.25 * harmonic * (slope / roughness) * (ratio ** 0.95)

    # -- what the mechanics asks it -----------------------------------------
    def traction(self, model, y, name):
        """(radial, hoop, axial) Pa in each cell of `name` from the contact.

        The Lame field of the pressure on the surface it acts on, signed:
        compressive at the contact, falling off the way the shape says it
        does. Added to the gradient stress component by component, which is
        the only way a load that relieves a stress can be told from one that
        adds to it.
        """
        for (name_a, name_b), domain in getattr(model, "contact_models",
                                                {}).items():
            if domain is not self or name not in (name_a, name_b):
                continue
            found = self._live(model, y, name_a, name_b)
            if found is None:
                continue
            pressure, inner, inner_mesh, outer_mesh = found
            if pressure <= 0:
                continue
            mine = inner_mesh if name == inner else outer_mesh
            return self._lame(mine["shape"], mine, pressure,
                              inside=(name == inner),
                              radius=inner_mesh["faces"][-1])
        return None

    def _live(self, model, y, name_a, name_b):
        """The pressure right now, and the two meshes, or None."""
        owner = model._owner.get(("temperature", name_a))
        if owner is None:
            return None
        found = getattr(owner, "free_gap", lambda *_a: None)(model, y, name_a,
                                                             name_b)
        if found is None:
            return None
        free, floor = found
        (inner, inner_mesh), (_outer, outer_mesh) = self._sides(model, name_a,
                                                                name_b)
        pressure = self.pressure_at(model, y, name_a, name_b, free, floor)
        return pressure, inner, inner_mesh, outer_mesh

    def displacement(self, model, y, name, face='outer'):
        """Elastic displacement caused by the same pressure as the traction."""
        for (a, b), owner in model.contact_models.items():
            if owner is not self or name not in (a, b):
                continue
            found = self._live(model, y, a, b)
            if found is None:
                continue
            pressure, inner, inner_mesh, outer_mesh = found
            mine = inner_mesh if name == inner else outer_mesh
            modulus, nu, _k = self._properties(model, name, mine,
                                              self._temperature(model, y, name))
            radius = mine['faces'][-1] if face == 'outer' else mine['faces'][0]
            if mine['shape'] == 'planar':
                return -pressure * (mine['faces'][-1] - mine['faces'][0]) / modulus if face == 'outer' else 0.0
            if radius == 0:
                return 0.0
            surface = dict(mine, centres=[radius])
            radial, hoop, axial = self._lame(mine['shape'], surface, pressure,
                                           name == inner, inner_mesh['faces'][-1])[0]
            return radius * (hoop - nu * (radial + axial)) / modulus
        return 0.0

    @staticmethod
    def _lame(shape, mesh, pressure, inside, radius):
        """The stress field of a pressure on one surface of one body."""
        centres = mesh["centres"]
        faces = mesh["faces"]
        out = []
        if shape == "planar":
            # Pressed face to face: the through-thickness direction carries
            # all of it and the body is free to bulge sideways.
            return [(-pressure, 0.0, 0.0)] * len(centres)
        if inside:
            bore = faces[0]
            for r in centres:
                if r <= 0:
                    out.append((-pressure, -pressure,
                                -pressure if shape == "spherical" else 0.0))
                    continue
                if shape == "spherical":
                    span = radius ** 3 - bore ** 3
                    if span <= 0:
                        out.append((-pressure, -pressure, 0.0))
                        continue
                    scale = radius ** 3 / (r ** 3 * span)
                    out.append((-pressure * scale * (r ** 3 - bore ** 3),
                                -pressure * scale
                                * (2.0 * r ** 3 + bore ** 3) / 2.0,
                                -pressure * scale * (2.0 * r ** 3 + bore ** 3) / 2.0))
                else:
                    span = radius * radius - bore * bore
                    if span <= 0:
                        out.append((-pressure, -pressure, 0.0))
                        continue
                    scale = radius * radius / (r * r * span)
                    out.append((-pressure * scale * (r * r - bore * bore),
                                -pressure * scale * (r * r + bore * bore),
                                0.0))
            return out
        outside = faces[-1]
        for r in centres:
            if r <= 0:
                out.append((0.0, 0.0, 0.0))
                continue
            if shape == "spherical":
                span = outside ** 3 - radius ** 3
                if span <= 0:
                    out.append((-pressure, pressure, 0.0))
                    continue
                scale = pressure * radius ** 3 / span
                out.append((scale * (1.0 - outside ** 3 / r ** 3),
                            scale * (1.0 + outside ** 3 / (2.0 * r ** 3)),
                            scale * (1.0 + outside ** 3 / (2.0 * r ** 3))))
            else:
                span = outside * outside - radius * radius
                if span <= 0:
                    out.append((-pressure, pressure, 0.0))
                    continue
                scale = pressure * radius * radius / span
                out.append((scale * (1.0 - outside * outside / (r * r)),
                            scale * (1.0 + outside * outside / (r * r)), 0.0))
        return out

    # -- reporting -----------------------------------------------------------
    def publishes(self, model, region):
        return ("contact_pressure",)

    def publish(self, model, t, y, u, out):
        for name_a, name_b in self.pairs(model):
            found = self._live(model, y, name_a, name_b)
            pressure = found[0] if found is not None else 0.0
            for name in (name_a, name_b):
                out[port_name("contact_pressure", name)] = pressure

    def assumptions(self, model):
        said = []
        for name_a, name_b in self.pairs(model):
            said.append(
                f"Contact between {name_a} and {name_b} is solved as an "
                f"elastic interference fit: the pressure is whatever makes "
                f"the two bodies fit, and it conducts by the "
                f"Cooper-Mikic-Yovanovich correlation for conforming rough "
                f"surfaces. There is no plasticity in it, so a pressure past "
                f"either body's yield is a number this keeps computing and "
                f"the metal does not; no friction, so nothing resists "
                f"sliding; and no history, so unloading retraces loading "
                f"exactly.")
        return tuple(said)


# ===========================================================================
# Creep
# ===========================================================================

class CreepNorton(Domain):
    """
    Secondary creep by the Norton-Bailey power law.

        de/dt = A * (sigma / sigma_ref)^n * exp(-Q / R T)

    Three numbers decide a component's life at temperature and none of them can
    be derived: A, n and Q are fits to creep tests on that alloy in that heat
    treatment. The defaults here are for austenitic stainless in the 800-1000 K
    range and are a starting point rather than a datasheet.

    It relaxes what drives it. Where a body is displacement-controlled - held
    to a fixed strain by something stiffer - creep strain replaces elastic
    strain and the stress falls. That is `relaxation=True`, and it is the
    difference between a bolt that stays tight and one that does not.

    Not trustworthy where: primary creep matters (the first few percent of
    life, where the rate is falling and this says it is constant), where
    tertiary creep has started (the rate accelerates into rupture and this does
    not), or outside the stress range the fit came from - a power law
    extrapolated down two decades in stress is a guess with a curve through it.
    """

    ID = "creep.norton"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"youngs_modulus": REQUIRED_FROM_M0B}
    CAPABILITY, METHOD = "creep", "norton"
    PROVIDES = ("creep_strain", "strain_rate")
    REQUIRES = ("stress_vm", "temperature")
    PUBLISHES = ("creep_rate", "stress_relaxation")
    # the stress it reads is contributed, not owned
    FEEDTHROUGH = ("creep_rate",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "creep_strain", region.name, ["eps_cr"], [0.0])

    def rate(self, model, y, region, u):
        stress = _stress_state(model, y, region, u)
        if stress <= 0:
            return 0.0
        temperature = max(model.temperature(y, region.name), 1.0)
        a = float(self.p("A", 1e-10))
        n = float(self.p("n", 5.0))
        q = float(self.p("Q", 280e3))
        reference = float(self.p("sigma_ref", 1e6))     # so sigma is in MPa
        try:
            return a * (stress / reference) ** n * math.exp(-q / (GAS_CONSTANT
                                                                  * temperature))
        except (OverflowError, ValueError):
            return 0.0

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("creep_strain", region.name)
            if slot is None:
                continue
            dy[slot] += self.rate(model, y, region, u)

    def sources(self, model, t, y, u):
        """Creep strain that replaces elastic strain unloads the body."""
        if not self.p("relaxation", False):
            return
        for region in self.regions(model):
            slot = model.find("creep_strain", region.name)
            if slot is None:
                continue
            temperature = model.temperature(y, region.name)
            modulus = float(self.p("youngs_modulus",
                                   self.material(region, "youngs_modulus",
                                                  temperature)))
            if modulus <= 0:
                continue
            model.contribute("stress_vm", region.name,
                             -modulus * max(y[slot], 0.0))

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            slot = model.find("creep_strain", region.name)
            if slot is None:
                continue
            out[port_name("creep_rate", region.name)] = \
                self.rate(model, y, region, u)
            temperature = model.temperature(y, region.name)
            modulus = self.material(region, "youngs_modulus", temperature)
            out[port_name("stress_relaxation", region.name)] = \
                modulus * max(y[slot], 0.0)


class CreepLarsonMiller(Domain):
    """
    Time to rupture by the Larson-Miller parameter, consumed as life fraction.

        LMP = T * (C + log10 t_r)          t_r in hours
        LMP = a - b * log10(sigma / MPa)   the usual straight-line fit
        d(life)/dt = 1 / t_r(sigma, T)     Robinson's rule

    This answers the question creep strain does not: not "how far has it
    stretched" but "how much of its life has it used", which is what an
    inspection interval is written against. Because it integrates a rate, a
    varying duty cycle is handled correctly - an hour at 900 K and an hour at
    950 K spend different fractions, and the sum is what matters.

    Not trustworthy where: the fit is extrapolated. Larson-Miller collapses
    decades of test data onto one line and the line is only a line over the
    range tested; past it, and especially at low stress where a different
    mechanism takes over, it is optimistic. Robinson's rule also assumes damage
    accumulates independently of order, and it does not - a hot excursion early
    does more harm than the same excursion late.
    """

    ID = "creep.larson_miller"
    CAPABILITY, METHOD = "creep", "larson_miller"
    PROVIDES = ("creep_life_fraction",)
    REQUIRES = ("stress_vm", "temperature")
    PUBLISHES = ("time_to_rupture",)
    FEEDTHROUGH = ("time_to_rupture",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "creep_life_fraction", region.name,
                        ["life"], [0.0])

    def rupture_seconds(self, model, y, region, u):
        stress = _stress_state(model, y, region, u)
        temperature = max(model.temperature(y, region.name), 1.0)
        if stress <= 0:
            return float("inf")
        a = float(self.p("lmp_a", 30000.0))
        b = float(self.p("lmp_b", 5000.0))
        constant = float(self.p("C", 20.0))
        lmp = a - b * math.log10(max(stress, 1.0) / 1e6)
        exponent = lmp / temperature - constant
        if exponent > 300:
            return float("inf")
        if exponent < -30:
            return 1e-6
        return 3600.0 * (10.0 ** exponent)

    def derivatives(self, model, t, y, dy, u):
        for region in self.regions(model):
            slot = model.find("creep_life_fraction", region.name)
            if slot is None:
                continue
            life = self.rupture_seconds(model, y, region, u)
            if life > 0 and life != float("inf"):
                dy[slot] += 1.0 / life

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            if model.find("creep_life_fraction", region.name) is None:
                continue
            life = self.rupture_seconds(model, y, region, u)
            out[port_name("time_to_rupture", region.name)] = \
                min(life, 1e30)


# ===========================================================================
# Fatigue and cracks
# ===========================================================================

class FatigueMiner(Domain):
    """
    Cycles spent, by Basquin and Miner.

        N_f    = 0.5 * (sigma_a / sigma_f)^(1/b)      b negative, ~ -0.1
        d(usage)/dt = cycles_per_second / N_f

    Usage of 1 means the life is spent. Because it is a rate, a duty cycle
    whose amplitude changes as the model runs is integrated correctly rather
    than binned afterwards, which is the one thing this form does better than a
    hand calculation.

    Where the amplitude comes from is stated, not counted. Give
    `stress_amplitude` and `cycles_per_second` and it uses them; leave the
    amplitude out and it takes `amplitude_fraction` of the current mean stress,
    which is the standard screening assumption for a pulsating load.

    Not trustworthy where: the load is irregular. There is no rainflow counting
    here - a real spectrum has to be reduced to an amplitude and a rate before
    it arrives, and the reduction is where the engineering judgement lives.
    Miner's rule itself is order independent and known to be non-conservative
    for a spectrum with occasional large cycles. Mean stress is handled by
    Goodman only if `ultimate_strength` is set.
    """

    ID = "fatigue.miner"
    # What it reads of a body's material, and where it has none (stage 7b, M0c; Domain.READS).
    READS = {"yield_strength": 2e8}
    STATED_BY = {"yield_strength": "sigma_f"}
    CAPABILITY, METHOD = "fatigue", "miner"
    PROVIDES = ("fatigue_usage",)
    REQUIRES = ("stress_vm", "turbulence")
    PUBLISHES = ("cycles_to_failure",)
    FEEDTHROUGH = ("cycles_to_failure",)

    def claim(self, model):
        for region in self.regions(model):
            model.claim(self, "fatigue_usage", region.name, ["usage"], [0.0])

    def amplitude(self, model, y, region, u):
        # Zero, which every door that seeds the catalogue writes, is no
        # amplitude stated: a fraction of the mean stress, as the words say.
        stated = self.stated_or("stress_amplitude", None)
        if stated is not None:
            return stated
        mean = _stress_state(model, y, region, u)
        # A load that fluctuates because the flow around it does. Reading the
        # turbulence intensity another domain computed is what lets a blade in
        # a wake see a rougher load than one in clean air - the mean thrust
        # there is *lower*, so a model taking a fixed fraction of the mean
        # reports less damage in the wake, which has the wrong sign.
        if self.p("amplitude_from") == "turbulence":
            gust = float(self.p("gust_factor", 3.0))
            return gust * model.input(u, "turbulence", region.name) * mean
        return float(self.p("amplitude_fraction", 0.5)) * mean

    def cycles_to_failure(self, model, y, region, u):
        amplitude = self.amplitude(model, y, region, u)
        if amplitude <= 0:
            return float("inf")
        temperature = model.temperature(y, region.name)
        coefficient = float(self.p("sigma_f", 0.0)) or \
            1.5 * self.material(region, "yield_strength", temperature)
        ultimate = float(self.p("ultimate_strength", 0.0))
        if ultimate > 0:
            mean = _stress_state(model, y, region, u)
            # Goodman: a tensile mean stress makes the same swing worse.
            factor = 1.0 - min(max(mean / ultimate, 0.0), 0.95)
            amplitude = amplitude / max(factor, 0.05)
        exponent = float(self.p("b", -0.1))
        if exponent >= 0:
            return float("inf")
        try:
            cycles = 0.5 * (amplitude / coefficient) ** (1.0 / exponent)
        except (OverflowError, ValueError, ZeroDivisionError):
            return float("inf")
        return max(cycles, 1.0)

    def derivatives(self, model, t, y, dy, u):
        frequency = float(self.p("cycles_per_second", 0.0))
        if frequency <= 0:
            return
        for region in self.regions(model):
            slot = model.find("fatigue_usage", region.name)
            if slot is None:
                continue
            cycles = self.cycles_to_failure(model, y, region, u)
            if cycles and cycles != float("inf"):
                dy[slot] += frequency / cycles

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            if model.find("fatigue_usage", region.name) is None:
                continue
            out[port_name("cycles_to_failure", region.name)] = \
                min(self.cycles_to_failure(model, y, region, u), 1e30)


class CrackParis(Domain):
    """
    A crack growing under cyclic load, by Paris.

        dK     = dsigma * Y * sqrt(pi a)
        da/dN  = C * dK^m          above the threshold, zero below
        da/dt  = f * da/dN

    Started from `a0`, which is not a measurement of a crack anybody found -
    it is the largest crack the inspection could have missed, which is what a
    damage tolerance case is actually built on.

    It reports the stress intensity beside the length, because the length on
    its own says nothing: a crack is dangerous when K reaches the toughness,
    and where that happens depends on the stress as much as on the size.

    Not trustworthy where: the geometry factor Y is wrong. Y is 1.12 for an
    edge crack in a wide plate and goes to several for a crack at a hole or in
    a thin section, and nothing here works it out - it is a stated number and
    it is the largest source of error in the answer. Also long-crack data only:
    short cracks grow below the threshold this model stops at. Retardation
    after an overload is ignored, which is conservative.
    """

    ID = "crack_growth.paris"
    CAPABILITY, METHOD = "crack_growth", "paris"
    PROVIDES = ("crack_length",)
    REQUIRES = ("stress_vm", "dpa")
    PUBLISHES = ("stress_intensity", "toughness_margin", "toughness")
    FEEDTHROUGH = ("stress_intensity", "toughness_margin")

    def claim(self, model):
        a0 = float(self.p("a0", 1e-3))
        for region in self.regions(model):
            model.claim(self, "crack_length", region.name, ["a"], [a0])

    def _range(self, model, y, region, u):
        stated = self.stated_or("stress_range", None)
        if stated is not None:
            return stated
        return float(self.p("range_fraction", 1.0)) * \
            _stress_state(model, y, region, u)

    def intensity(self, model, y, region, u, length=None):
        if length is None:
            slot = model.find("crack_length", region.name)
            length = y[slot] if slot is not None else 0.0
        length = max(length, 1e-9)
        shape = float(self.p("Y", 1.12))
        return self._range(model, y, region, u) * shape * math.sqrt(math.pi *
                                                                    length)

    def derivatives(self, model, t, y, dy, u):
        frequency = float(self.p("cycles_per_second", 0.0))
        if frequency <= 0:
            return
        coefficient = float(self.p("C", 1e-12))     # m/cycle at dK in MPa.m^0.5
        exponent = float(self.p("m", 3.0))
        threshold = float(self.p("dK_threshold", 5e6))
        limit = self.stated_or("max_length", None)
        for region in self.regions(model):
            slot = model.find("crack_length", region.name)
            if slot is None:
                continue
            ceiling = float(limit) if limit is not None else \
                2.0 * characteristic_length(region)
            if ceiling > 0 and y[slot] >= ceiling:
                continue                    # through-wall; it has failed
            dk = self.intensity(model, y, region, u)
            if dk <= threshold:
                continue
            try:
                growth = coefficient * (dk / 1e6) ** exponent
            except (OverflowError, ValueError):
                continue
            dy[slot] += frequency * growth

    def toughness(self, model, y, region):
        """
        Fracture toughness now, after whatever irradiation has done to it.

        Embrittlement is the reason a vessel's life is a question at all: the
        flaw barely grows over forty years, and what closes the margin is the
        toughness coming down to meet it. A crack model with a constant
        toughness cannot see that, and reports a forty-year-old vessel as being
        in the same condition as a new one.

        `toughness_per_dpa` is the fractional loss per dpa. It is a fit to a
        surveillance programme, not anything derivable, and it is the number
        the whole answer turns on.
        """
        base = float(self.p("fracture_toughness", 100e6))
        per_dpa = float(self.p("toughness_per_dpa", 0.0))
        if per_dpa <= 0:
            return base
        slot = model.find("dpa", region.name)
        if slot is None:
            return base
        floor = float(self.p("toughness_floor", 0.15))
        return base * max(1.0 - per_dpa * max(y[slot], 0.0), floor)

    def publish(self, model, t, y, u, out):
        for region in self.regions(model):
            slot = model.find("crack_length", region.name)
            if slot is None:
                continue
            dk = self.intensity(model, y, region, u)
            toughness = self.toughness(model, y, region)
            out[port_name("stress_intensity", region.name)] = dk
            out[port_name("toughness", region.name)] = toughness
            out[port_name("toughness_margin", region.name)] = \
                toughness / max(dk, 1.0)


DOMAINS = [ContactElastic1D, ThermalStressFree, ThermalStressConstrained, ThermalStressGradient,
           CreepNorton,
           CreepLarsonMiller, FatigueMiner, CrackParis]

# Joining the registry from this end too, so importing this module directly
# still tells the catalog the physics is here. `adopt` is idempotent.
import g4domain as _g4domain                            # noqa: E402

_g4domain.adopt(DOMAINS)
