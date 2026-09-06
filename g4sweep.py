"""
g4sweep.py - runs the HPGe response project across an energy grid and turns the
results into something g4spectrum can use.

    sweep = ResponseSweep(project_dir, exe_path, energies, events_per_point)
    sweep.run(on_line=print)
    matrix = sweep.build_matrix()
    matrix.save("response.json")

Why the matrix is not just "one Geant4 histogram per energy"
------------------------------------------------------------
You cannot linearly interpolate raw response columns. A column for 500 keV has
its full-energy peak at 500 keV and one for 550 keV has it at 550; averaging
them gives TWO peaks and nothing at 525. So each column is decomposed into
pieces that interpolate sensibly:

  * full-energy peak efficiency   - a smooth function of energy, interpolated
                                    in log-log space and re-placed at the exact
                                    line energy
  * escape peak fractions         - smooth, re-placed at E-511 and E-1022
  * the remaining continuum       - stored against a NORMALISED axis,
                                    x = E_deposited / E_source, because the
                                    Compton edge sits at a fixed fraction of the
                                    source energy, so the shape is nearly
                                    invariant in x and interpolates well

Resolution broadening is deliberately NOT applied here. Geant4 reports energy
deposited, so its peaks are one bin wide; Fano statistics and electronic noise
are added later where they can be fitted to a real detector.

Pure standard library.
"""

import concurrent.futures
import json
import math
import os
import subprocess
import time

MEC2 = 510.999
PAIR_THRESHOLD = 2 * MEC2      # 1022 keV: no escape peaks below this

# Gamma energies that actually matter in NAA, including the 511 keV
# annihilation line. Putting grid nodes exactly here means the strongest peaks
# need no interpolation at all.
NAA_LINES = (103.2, 121.8, 133.0, 228.2, 238.6, 277.6, 300.1, 311.9, 320.1,
             344.3, 411.8, 479.5, 482.2, 487.0, 511.0, 554.3, 559.1, 564.2,
             609.3, 619.1, 657.1, 661.7, 685.7, 776.5, 815.8, 846.8, 889.3,
             911.2, 964.1, 1099.2, 1115.5, 1120.5, 1173.2, 1291.6, 1332.5,
             1368.6, 1408.0, 1434.1, 1460.8, 1524.6, 1596.2, 1642.7,
             1778.9, 1810.7, 2113.1, 2167.4, 2614.5, 2754.0)

# Germanium K X-rays. When a photon is absorbed near the crystal surface, the
# resulting characteristic X-ray can escape, leaving a peak this far below the
# full-energy peak. It matters below roughly 200 keV, where absorption happens
# close to the entrance face; deeper in the crystal the X-ray is reabsorbed.
GE_KALPHA = 9.886
GE_KBETA = 10.982


# ---------------------------------------------------------------------------
# Reading one Geant4 run
# ---------------------------------------------------------------------------

def read_histogram(path):
    """
    Read one pulse-height CSV written by HPGeResponse.
    Returns dict with energy, events, bin width and a {bin: counts} mapping.
    """
    meta = {}
    counts = {}
    with open(path, "r", encoding="ascii", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                parts = line[1:].split(",")
                if len(parts) >= 2:
                    meta[parts[0].strip()] = parts[1].strip()
                continue
            if line.startswith("bin,"):
                continue
            parts = line.split(",")
            if len(parts) < 3:
                continue
            try:
                counts[int(parts[0])] = int(parts[2])
            except ValueError:
                continue
    if "source_energy_keV" not in meta or "events" not in meta:
        raise ValueError(f"{os.path.basename(path)} is missing its header.")
    return {
        "energy": float(meta["source_energy_keV"]),
        "events": int(meta["events"]),
        "bin_kev": float(meta.get("bin_width_keV", 1.0)),
        "emax_kev": float(meta.get("emax_keV", 3000.0)),
        "empty": int(meta.get("empty_events", 0)),
        "overflow": int(meta.get("overflow_events", 0)),
        "geometry_tag": meta.get("geometry_tag", ""),
        "counts": counts,
    }


def decompose(hist, peak_window_kev=3.0):
    """
    Split one run into peak efficiency, escape fractions and continuum shape.

    peak_window_kev is how far either side of the source energy still counts as
    "full energy". Geant4 deposits the exact energy, so the peak occupies very
    few bins; the window only needs to cover binning and the small amount of
    energy that escapes as bremsstrahlung.
    """
    e0 = hist["energy"]
    n = hist["events"]
    bw = hist["bin_kev"]
    counts = hist["counts"]
    if n <= 0:
        raise ValueError("Run has no events.")

    def window_sum(centre, half_width):
        lo = int((centre - half_width) / bw)
        hi = int((centre + half_width) / bw)
        return sum(counts.get(b, 0) for b in range(lo, hi + 1)), lo, hi

    peak_counts, plo, phi = window_sum(e0, peak_window_kev)

    # Escape peaks exist only above the pair-production threshold of 1022 keV.
    # Below that there is no annihilation pair to escape, so anything sitting at
    # E-511 is ordinary continuum and must not be relabelled as a peak.
    se_counts = de_counts = 0
    se_range = de_range = (0, -1)
    if e0 > PAIR_THRESHOLD + 10:
        se_counts, lo, hi = window_sum(e0 - MEC2, peak_window_kev)
        se_range = (lo, hi)
        de_counts, lo, hi = window_sum(e0 - 2 * MEC2, peak_window_kev)
        de_range = (lo, hi)

    # Germanium K X-ray escape. Both K-alpha and K-beta escape, only about
    # 1 keV apart, so one window covers the pair.
    ge_counts = 0
    ge_range = (0, -1)
    if e0 - GE_KBETA > 5.0:
        centre = e0 - 0.5 * (GE_KALPHA + GE_KBETA)
        half = 0.5 * (GE_KBETA - GE_KALPHA) + peak_window_kev
        ge_counts, lo, hi = window_sum(centre, half)
        ge_range = (lo, hi)

    total_counts = sum(counts.values())

    # Everything that is not one of the identified peaks is continuum. Store it
    # on the normalised axis so it can be stretched to another source energy.
    excluded = set(range(plo, phi + 1))
    excluded |= set(range(se_range[0], se_range[1] + 1))
    excluded |= set(range(de_range[0], de_range[1] + 1))
    excluded |= set(range(ge_range[0], ge_range[1] + 1))

    nbins_norm = 256
    cont = [0.0] * nbins_norm
    cont_total = 0
    for b, c in counts.items():
        if b in excluded or c <= 0:
            continue
        edep = (b + 0.5) * bw
        x = edep / e0
        if x <= 0 or x >= 1.0:
            continue                     # above the source energy is pile-up, not this
        idx = min(nbins_norm - 1, int(x * nbins_norm))
        cont[idx] += c
        cont_total += c

    if cont_total > 0:
        cont = [c / cont_total for c in cont]

    return {
        "energy": e0,
        "events": n,
        "peak_eff": peak_counts / n,
        "se_eff": se_counts / n,
        "de_eff": de_counts / n,
        "ge_escape_eff": ge_counts / n,
        "continuum_eff": cont_total / n,
        "total_eff": total_counts / n,
        "continuum_shape": cont,
        "peak_counts": peak_counts,
        "overflow": hist["overflow"],
    }


# ---------------------------------------------------------------------------
# Response matrix
# ---------------------------------------------------------------------------

class ResponseMatrix:
    """
    Geant4-derived detector response, in a form that interpolates correctly.

    Consumed by g4spectrum.Geant4Detector, which turns it into a channel
    spectrum by placing the peaks at exact energies and broadening everything
    with a resolution function.
    """

    def __init__(self, points, meta=None):
        self.points = sorted(points, key=lambda p: p["energy"])
        self.meta = meta or {}

    @property
    def energies(self):
        return [p["energy"] for p in self.points]

    def _bracket(self, energy):
        es = self.energies
        if not es:
            return None, None, 0.0
        if energy <= es[0]:
            return self.points[0], self.points[0], 0.0
        if energy >= es[-1]:
            return self.points[-1], self.points[-1], 0.0
        lo = 0
        for i, e in enumerate(es):
            if e > energy:
                lo = i - 1
                break
        hi = lo + 1
        e0, e1 = es[lo], es[hi]
        f = 0.0 if e1 == e0 else (energy - e0) / (e1 - e0)
        return self.points[lo], self.points[hi], f

    @staticmethod
    def _interp_log(a, b, f):
        """Interpolate efficiencies geometrically - they vary over decades."""
        if a <= 0 or b <= 0:
            return a + (b - a) * f
        return math.exp(math.log(a) * (1 - f) + math.log(b) * f)

    def peak_efficiency(self, energy):
        p0, p1, f = self._bracket(energy)
        if p0 is None:
            return 0.0
        return self._interp_log(p0["peak_eff"], p1["peak_eff"], f)

    def escape_efficiencies(self, energy):
        p0, p1, f = self._bracket(energy)
        if p0 is None:
            return 0.0, 0.0
        return (p0["se_eff"] + (p1["se_eff"] - p0["se_eff"]) * f,
                p0["de_eff"] + (p1["de_eff"] - p0["de_eff"]) * f)

    def ge_escape_efficiency(self, energy):
        """Germanium K X-ray escape, at E - 9.9 keV. Matters below ~200 keV."""
        p0, p1, f = self._bracket(energy)
        if p0 is None:
            return 0.0
        a = p0.get("ge_escape_eff", 0.0)
        b = p1.get("ge_escape_eff", 0.0)
        return a + (b - a) * f

    def continuum(self, energy):
        """
        Returns (total_continuum_efficiency, shape) where shape is a list over
        the normalised axis x = E_dep / E_source in [0, 1).
        """
        p0, p1, f = self._bracket(energy)
        if p0 is None:
            return 0.0, []
        eff = self._interp_log(p0["continuum_eff"], p1["continuum_eff"], f)
        s0, s1 = p0["continuum_shape"], p1["continuum_shape"]
        shape = [a * (1 - f) + b * f for a, b in zip(s0, s1)]
        total = sum(shape)
        if total > 0:
            shape = [s / total for s in shape]
        return eff, shape

    def total_efficiency(self, energy):
        p0, p1, f = self._bracket(energy)
        if p0 is None:
            return 0.0
        return self._interp_log(p0["total_eff"], p1["total_eff"], f)

    # -- persistence --
    def save(self, path):
        with open(path, "w", encoding="ascii") as f:
            json.dump({"meta": self.meta, "points": self.points}, f, indent=1)
        return path

    @staticmethod
    def load(path):
        with open(path, "r", encoding="ascii") as f:
            data = json.load(f)
        return ResponseMatrix(data["points"], data.get("meta", {}))

    def efficiency_csv(self, path):
        """Write the efficiency curve, for comparison with a measured one."""
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write("energy_keV,peak_efficiency,total_efficiency,"
                    "peak_to_total,single_escape,double_escape,ge_xray_escape\n")
            for p in self.points:
                pt = p["peak_eff"] / p["total_eff"] if p["total_eff"] > 0 else 0.0
                f.write(f'{p["energy"]:.3f},{p["peak_eff"]:.6e},'
                        f'{p["total_eff"]:.6e},{pt:.6f},'
                        f'{p["se_eff"]:.6e},{p["de_eff"]:.6e},'
                        f'{p.get("ge_escape_eff", 0.0):.6e}\n')
        return path


# ---------------------------------------------------------------------------
# Driving the runs
# ---------------------------------------------------------------------------

def default_energy_grid(emin=30.0, emax=2800.0):
    """Coarse survey grid. Fine enough above 100 keV, deliberately quick."""
    grid = []
    e = emin
    while e < 150:
        grid.append(round(e, 1)); e += 10
    while e < 400:
        grid.append(round(e, 1)); e += 25
    while e < 1000:
        grid.append(round(e, 1)); e += 50
    while e <= emax:
        grid.append(round(e, 1)); e += 100
    return grid


def refined_energy_grid(emin=20.0, emax=2800.0):
    """Moderate refinement: tightens the low-energy turn-on, ~85 points."""
    spans = [(emin, 70.0, 2.0), (70.0, 120.0, 5.0), (120.0, 200.0, 10.0),
             (200.0, 400.0, 25.0), (400.0, 1000.0, 50.0), (1000.0, emax, 100.0)]
    grid = []
    for lo, hi, step in spans:
        e = lo
        while e < hi:
            grid.append(round(e, 1))
            e += step
    grid.append(round(emax, 1))
    for extra in (1020.0, 1030.0, 1060.0):
        if emin <= extra <= emax:
            grid.append(extra)
    return sorted(set(grid))


def dense_energy_grid(emin=25.0, emax=2900.0):
    """
    High-resolution grid, around 320 points.

    Spacing follows the measured curvature of the response rather than being
    uniform. Leave-one-out testing on the survey sweep put interpolation error
    at 64% near 40 keV and 0.6% above 100 keV, so the grid is packed where the
    curve bends and relaxed where it is straight in log-log.

    The lower limit is 25 keV on purpose. Efficiency there is already about
    2e-4 and falling steeply, so points below it would need enormous statistics
    to measure something no NAA line produces anyway - and anything that low
    would be absorbed by the vial and end cap regardless.
    """
    spans = [
        (emin, 100.0, 1.0),      # the turn-on cliff, where curvature is extreme
        (100.0, 200.0, 2.0),     # rounding over the efficiency maximum
        (200.0, 400.0, 5.0),
        (400.0, 1000.0, 10.0),
        (1000.0, 1600.0, 20.0),
        (1600.0, emax, 25.0),
    ]
    grid = []
    for lo, hi, step in spans:
        e = lo
        while e < hi - 1e-9:
            grid.append(round(e, 1))
            e += step
    grid.append(round(emax, 1))

    # Bracket the pair-production threshold tightly: escape peaks switch on
    # abruptly at 1022 keV and a coarse straddle would smear the transition.
    for extra in (1015.0, 1022.0, 1025.0, 1035.0):
        if emin <= extra <= emax:
            grid.append(extra)

    # Real NAA lines, so the strongest peaks sit exactly on a grid node and need
    # no interpolation at all.
    for line in NAA_LINES:
        if emin <= line <= emax:
            grid.append(round(line, 1))

    return sorted(set(grid))


def ultra_energy_grid(emin=24.0, emax=2800.0):
    """
    Roughly 1000 points, spaced so interpolation error stays well under the
    counting error everywhere.

    Derived from the 361-point sweep rather than chosen by eye. There,
    interpolation beat counting almost everywhere EXCEPT the 24-70 keV
    turn-on, where the two were comparable. So this grid halves the spacing
    across the turn-on and tightens the rest modestly. Interpolation error
    scales roughly as the square of the spacing, so a 2x refinement buys a 4x
    reduction where it is applied.

    Only worth running together with a higher event target: at fixed CPU, more
    points means fewer events each, and counting noise would swamp the gain.
    Below 24 keV nothing is measurable - the end cap, dead layer and vial
    absorb essentially everything - so the grid does not start lower.
    """
    spans = [
        (emin, 70.0, 0.5),       # interpolation-limited in the 361-point sweep
        (70.0, 150.0, 0.5),      # across the efficiency maximum
        (150.0, 400.0, 1.0),
        (400.0, 1000.0, 2.5),
        (1000.0, 1600.0, 5.0),
        (1600.0, emax, 10.0),
    ]
    grid = []
    for lo, hi, step in spans:
        e = lo
        while e < hi - 1e-9:
            grid.append(round(e, 2))
            e += step
    grid.append(round(emax, 2))
    for extra in (1015.0, 1022.0, 1025.0, 1035.0):
        if emin <= extra <= emax:
            grid.append(extra)
    for line in NAA_LINES:
        if emin <= line <= emax:
            grid.append(round(line, 1))
    return sorted(set(grid))


def events_for_target(reference, target_peak_counts=10000, floor=200_000,
                      cap=5_000_000):
    """
    Build an events-per-energy function from an earlier sweep.

    Uniform event counts waste time: at 100 keV the efficiency is 6e-2 and a
    million events is overkill, while at 30 keV it is 2e-4 and the same million
    gives only 242 counts. Scaling by the measured efficiency evens the
    statistics out for the same total cost.
    """
    def fn(energy):
        eff = reference.peak_efficiency(energy)
        if eff <= 0:
            return cap
        return int(min(cap, max(floor, target_peak_counts / eff)))
    return fn


def estimate_runtime(energies, events, seconds_per_million=90.0, workers=None,
                     events_fn=None):
    """
    Rough wall-clock estimate, in seconds. seconds_per_million is per core;
    calibrate it once you have timed a real point.
    """
    workers = workers or (os.cpu_count() or 4)
    if events_fn:
        total = sum(events_fn(e) for e in energies)
    else:
        total = len(energies) * events
    return (total / 1e6) * seconds_per_million / max(1, workers)


def statistical_error(events, peak_eff):
    """Relative error on the peak efficiency, from Poisson counting alone."""
    counts = events * peak_eff
    return 1.0 / math.sqrt(counts) if counts > 0 else float("inf")


class ResponseSweep:
    """Runs one process per energy point, several at a time."""

    def __init__(self, exe_path, workdir, energies, events, workers=None,
                 seed_base=1000, events_fn=None):
        self.exe = exe_path
        self.workdir = workdir
        self.energies = list(energies)
        self.events = int(events)
        self.workers = workers or max(1, (os.cpu_count() or 4) - 1)
        self.seed_base = seed_base
        # Optional callable energy -> event count, so points where efficiency is
        # low can be given more events instead of running the whole grid deep.
        self.events_fn = events_fn
        self.results = {}
        self.failures = []
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def _out_path(self, energy):
        return os.path.join(self.workdir, f"resp_{energy:.1f}keV.csv")

    def _run_one(self, index_energy):
        index, energy = index_energy
        out = self._out_path(energy)
        if os.path.exists(out):
            try:
                return energy, read_histogram(out), None    # resume support
            except (OSError, ValueError):
                pass
        n = int(self.events_fn(energy)) if self.events_fn else self.events
        cmd = [self.exe, f"{energy:.4f}", str(n), out,
               str(self.seed_base + index)]
        try:
            proc = subprocess.run(cmd, cwd=self.workdir, capture_output=True,
                                  text=True, errors="replace")
        except OSError as e:
            return energy, None, f"could not start: {e}"
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()
            return energy, None, ("exit %d: %s" % (proc.returncode,
                                                   tail[-1] if tail else "no output"))
        try:
            return energy, read_histogram(out), None
        except (OSError, ValueError) as e:
            return energy, None, str(e)

    def run(self, on_line=None, on_progress=None):
        """
        Execute the sweep. on_line(str) receives log messages; on_progress(done,
        total) is called as points finish. Returns True if every point succeeded.
        """
        say = on_line or (lambda s: None)
        os.makedirs(self.workdir, exist_ok=True)
        say(f"Sweeping {len(self.energies)} energies, {self.events} events each, "
            f"{self.workers} at a time")
        est = estimate_runtime(self.energies, self.events, workers=self.workers,
                               events_fn=self.events_fn)
        say(f"Rough estimate: {est / 60:.0f} min. Points already computed are reused.")

        start = time.time()
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = {pool.submit(self._run_one, (i, e)): e
                       for i, e in enumerate(self.energies)}
            for fut in concurrent.futures.as_completed(futures):
                if self._cancel:
                    for f in futures:
                        f.cancel()
                    say("Cancelled.")
                    return False
                energy, hist, err = fut.result()
                done += 1
                if err:
                    self.failures.append((energy, err))
                    say(f"  {energy:.1f} keV FAILED: {err}")
                else:
                    self.results[energy] = hist
                    peak = sum(v for k, v in hist["counts"].items()
                               if abs((k + 0.5) * hist["bin_kev"] - energy) < 3.0)
                    rel = 1.0 / math.sqrt(peak) if peak > 0 else float("inf")
                    flag = "  (poor statistics)" if rel > 0.05 else ""
                    say(f"  {energy:.1f} keV: {peak} peak counts, "
                        f"{rel * 100:.1f}% error{flag}")
                if on_progress:
                    on_progress(done, len(self.energies))

        say(f"Finished in {(time.time() - start) / 60:.1f} min, "
            f"{len(self.results)} ok, {len(self.failures)} failed")
        return not self.failures

    def build_matrix(self, meta=None):
        points = []
        for energy in sorted(self.results):
            try:
                points.append(decompose(self.results[energy]))
            except ValueError:
                continue
        info = dict(meta or {})
        info.update({
            "events_per_point": self.events,
            "n_points": len(points),
            "generated_by": "Geant4 Project Builder response sweep",
            "note": "Energy deposit only. Resolution broadening is applied "
                    "downstream, not baked in here.",
        })
        return ResponseMatrix(points, info)


# ---------------------------------------------------------------------------
# Nuclide library: whole-decay spectra
# ---------------------------------------------------------------------------

def read_nuclide_histogram(path):
    """Read one pulse-height CSV written by NuclideResponse."""
    meta, counts = {}, {}
    with open(path, "r", encoding="ascii", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                parts = line[1:].split(",")
                if len(parts) >= 2:
                    meta[parts[0].strip()] = parts[1].strip()
                continue
            if line.startswith("bin,"):
                continue
            parts = line.split(",")
            if len(parts) < 3:
                continue
            try:
                counts[int(parts[0])] = int(parts[2])
            except ValueError:
                continue
    if "nuclide" not in meta or "decays" not in meta:
        raise ValueError(f"{os.path.basename(path)} is missing its header.")
    return {
        "nuclide": meta["nuclide"],
        "z": int(meta.get("z", 0)),
        "a": int(meta.get("a", 0)),
        "decays": int(meta["decays"]),
        "bin_kev": float(meta.get("bin_width_keV", 1.0)),
        "emax_kev": float(meta.get("emax_keV", 3000.0)),
        "window_us": float(meta.get("coincidence_window_us", 0.0)),
        "empty": int(meta.get("empty_events", 0)),
        "overflow": int(meta.get("overflow_events", 0)),
        "geometry_tag": meta.get("geometry_tag", ""),
        "counts": counts,
    }


class NuclideLibrary:
    """
    Per-decay pulse-height spectra, one per nuclide, straight from Geant4.

    Each entry answers: "for one decay of this nuclide inside the sample, what
    does the detector record?" Coincidence summing, annihilation radiation,
    daughter X-rays and bremsstrahlung are all already in there, because they
    all happened in the same simulated event.

    Stored as probability per decay per keV bin, so a spectrum is just

        sum over nuclides of  decays_in_count * entry
    """

    def __init__(self, entries, meta=None):
        self.entries = {e["nuclide"]: e for e in entries}
        self.meta = meta or {}

    def __contains__(self, nuclide):
        return nuclide in self.entries

    @property
    def nuclides(self):
        return sorted(self.entries)

    def per_decay(self, nuclide):
        """(bin_width_keV, [probability per bin]) for one decay."""
        e = self.entries.get(nuclide)
        if not e:
            return None, []
        n = e["decays"]
        if n <= 0:
            return None, []
        nbins = int(e["emax_kev"] / e["bin_kev"] + 0.5)
        out = [0.0] * nbins
        for b, c in e["counts"].items():
            if 0 <= b < nbins:
                out[b] = c / n
        return e["bin_kev"], out

    def detection_probability(self, nuclide):
        """Chance a decay produces any count at all."""
        e = self.entries.get(nuclide)
        if not e or e["decays"] <= 0:
            return 0.0
        return sum(e["counts"].values()) / e["decays"]

    def save(self, path):
        with open(path, "w", encoding="ascii") as f:
            json.dump({"meta": self.meta,
                       "entries": [dict(e, counts={str(k): v
                                                   for k, v in e["counts"].items()})
                                   for e in self.entries.values()]},
                      f, indent=0)
        return path

    @staticmethod
    def load(path):
        with open(path, "r", encoding="ascii") as f:
            data = json.load(f)
        entries = []
        for e in data["entries"]:
            e = dict(e)
            e["counts"] = {int(k): v for k, v in e["counts"].items()}
            entries.append(e)
        return NuclideLibrary(entries, data.get("meta", {}))


class NuclideSweep:
    """Runs the whole-decay simulation once per nuclide, several at a time."""

    def __init__(self, exe_path, workdir, nuclides, decays, workers=None,
                 seed_base=5000):
        self.exe = exe_path
        self.workdir = workdir
        self.nuclides = list(nuclides)      # (Z, A, excitation_keV, label)
        self.decays = int(decays)
        self.workers = workers or max(1, (os.cpu_count() or 4) - 1)
        self.seed_base = seed_base
        self.results = {}
        self.failures = []
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def _run_one(self, item):
        index, (z, a, excit, label) = item
        out = os.path.join(self.workdir, f"nuc_{label}.csv")
        if os.path.exists(out):
            try:
                return label, read_nuclide_histogram(out), None
            except (OSError, ValueError):
                pass
        cmd = [self.exe, label, str(z), str(a), str(self.decays), out,
               str(self.seed_base + index), f"{excit:.3f}"]
        try:
            proc = subprocess.run(cmd, cwd=self.workdir, capture_output=True,
                                  text=True, errors="replace")
        except OSError as e:
            return label, None, f"could not start: {e}"
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()
            return label, None, f"exit {proc.returncode}: {tail[-1] if tail else '?'}"
        try:
            return label, read_nuclide_histogram(out), None
        except (OSError, ValueError) as e:
            return label, None, str(e)

    def run(self, on_line=None, on_progress=None):
        say = on_line or (lambda s: None)
        os.makedirs(self.workdir, exist_ok=True)
        say(f"Simulating {len(self.nuclides)} nuclides, {self.decays} decays each, "
            f"{self.workers} at a time")
        start = time.time()
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = {pool.submit(self._run_one, (i, n)): n[3]
                       for i, n in enumerate(self.nuclides)}
            for fut in concurrent.futures.as_completed(futures):
                if self._cancel:
                    say("Cancelled.")
                    return False
                label, hist, err = fut.result()
                done += 1
                if err:
                    self.failures.append((label, err))
                    say(f"  {label} FAILED: {err}")
                else:
                    self.results[label] = hist
                    detected = sum(hist["counts"].values())
                    frac = detected / hist["decays"] if hist["decays"] else 0
                    say(f"  {label}: {frac*100:.2f}% of decays gave a count "
                        f"({detected} counts)")
                    if detected == 0:
                        say(f"     nothing detected - check that Geant4 has decay "
                            f"data for Z={hist['z']} A={hist['a']}", )
                if on_progress:
                    on_progress(done, len(self.nuclides))
        say(f"Finished in {(time.time()-start)/60:.1f} min, "
            f"{len(self.results)} ok, {len(self.failures)} failed")
        return not self.failures

    def build_library(self, meta=None, min_detection=1e-6):
        """
        Assemble the library, dropping nuclides that produced nothing.

        A nuclide can be silent for good reasons: it is actually stable, or its
        half-life is so long that essentially nothing decayed, or Geant4 has no
        decay data for it. All three mean it cannot appear in a spectrum, so it
        does not belong in the library.
        """
        kept, silent = [], []
        for label, hist in self.results.items():
            detected = sum(hist["counts"].values())
            frac = detected / hist["decays"] if hist["decays"] else 0.0
            if frac >= min_detection:
                kept.append(hist)
            else:
                silent.append(label)
        info = dict(meta or {})
        info["silent_nuclides"] = sorted(silent)
        info.update({
            "decays_per_nuclide": self.decays,
            "n_nuclides": len(kept),
            "n_simulated": len(self.results),
            "generated_by": "Geant4 Project Builder whole-decay simulation",
            "note": "Per-decay pulse-height spectra with coincidence summing "
                    "included. Energy deposit only; resolution is applied "
                    "downstream.",
        })
        return NuclideLibrary(kept, info)
