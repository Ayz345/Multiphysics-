"""
g4spectrum.py - turns an emission line list into a realistic HPGe spectrum.

    det  = DetectorModel()
    spec = synthesize(lines, det, live_time_s=3600)

WHAT THIS IS, AND WHAT IT ISN'T
-------------------------------
The detector response here is PARAMETRIC. Peak efficiency, resolution and the
Compton continuum come from analytic models, not from transport through a real
geometry. The Compton shape is a genuine Klein-Nishina calculation, and the
resolution and efficiency forms are the ones used throughout the literature, so
the output is physically sensible and good for building and debugging a
pipeline. It is NOT a validated detector model, and it knows nothing about your
particular crystal, dead layer, or sample self-attenuation.

The whole module is arranged so that this is replaceable. Everything downstream
depends only on:

    response(energy_kev) -> list of counts per channel, per emitted gamma

Once a Geant4 response matrix exists, subclass DetectorModel, override
`response`, and every other function keeps working unchanged. That swap is the
point of the design - see MatrixDetector at the bottom.

Pure standard library. No numpy required.
"""

import bisect
import csv
import math
import os
import random

MODULE_VERSION = 6

MEC2 = 510.999  # electron rest energy, keV

# Germanium detector physics.
#   eps  - mean energy to create one electron-hole pair, at liquid nitrogen
#          temperature. 2.96 eV is the standard reference value.
#   F    - Fano factor. Charge creation is correlated rather than independent,
#          so the variance is F times the Poisson expectation. Around 0.13 for
#          germanium; reported values span roughly 0.06 to 0.13.
EH_PAIR_GERMANIUM = 2.96e-3      # keV per electron-hole pair
FANO_GERMANIUM = 0.13
FWHM_PER_SIGMA = 2.3548200450309493

# Germanium K X-ray. Escaping from near the crystal surface leaves a peak this
# far below the photopeak; significant below roughly 200 keV.
GE_XRAY_ESCAPE = 9.886


# ---------------------------------------------------------------------------
# Channel axis
# ---------------------------------------------------------------------------

class Calibration:
    """Channel <-> energy. energy = offset + gain * channel."""

    def __init__(self, channels=4096, gain=0.75, offset=0.0):
        self.channels = int(channels)
        self.gain = float(gain)
        self.offset = float(offset)

    def energy(self, channel):
        return self.offset + self.gain * channel

    def channel(self, energy):
        return (energy - self.offset) / self.gain

    def energies(self):
        return [self.energy(i) for i in range(self.channels)]

    @property
    def e_max(self):
        return self.energy(self.channels - 1)


# ---------------------------------------------------------------------------
# Klein-Nishina Compton continuum
# ---------------------------------------------------------------------------

def klein_nishina_continuum(energy_kev, edges):
    """
    Distribution of energy deposited by singly Compton-scattered photons that
    then escape, for an incident photon of `energy_kev`.

    The cross section is evaluated directly at each bin centre rather than by
    sampling scattering angles: with thousands of channels, angle sampling
    leaves gaps between samples and the continuum comes out spiky. Inverting
    the kinematics per bin gives the exact smooth shape at O(channels) cost.

    Returns a list, one entry per bin defined by `edges`, normalised to sum 1.
    """
    n = len(edges) - 1
    hist = [0.0] * n
    alpha = energy_kev / MEC2
    if alpha <= 0:
        return hist

    t_max = energy_kev * 2.0 * alpha / (1.0 + 2.0 * alpha)   # Compton edge
    total = 0.0

    for i in range(n):
        t = 0.5 * (edges[i] + edges[i + 1])       # electron energy in this bin
        if t <= 0.0 or t >= t_max:
            continue
        width = edges[i + 1] - edges[i]

        p = 1.0 - t / energy_kev                   # E_scattered / E_incident
        if p <= 0.0:
            continue
        cos_t = 1.0 - (1.0 / p - 1.0) / alpha
        if cos_t < -1.0 or cos_t > 1.0:
            continue
        sin2 = max(0.0, 1.0 - cos_t * cos_t)

        # Klein-Nishina per solid angle (constants dropped; only shape matters).
        dsigma_domega = 0.5 * p * p * (p + 1.0 / p - sin2)
        # dOmega = 2 pi sin(theta) dtheta and dT/dtheta = E p^2 alpha sin(theta),
        # so the sin(theta) factors cancel exactly.
        dsigma_dt = 2.0 * math.pi * dsigma_domega / (energy_kev * p * p * alpha)

        value = dsigma_dt * width
        hist[i] = value
        total += value

    if total > 0:
        hist = [h / total for h in hist]
    return hist


def compton_edge(energy_kev):
    alpha = energy_kev / MEC2
    return energy_kev * 2.0 * alpha / (1.0 + 2.0 * alpha)


def backscatter_energy(energy_kev):
    alpha = energy_kev / MEC2
    return energy_kev / (1.0 + 2.0 * alpha)


# ---------------------------------------------------------------------------
# Detector model
# ---------------------------------------------------------------------------

class DetectorModel:
    """
    Parametric coaxial HPGe.

    resolution:  FWHM(E) = sqrt(fwhm_a + fwhm_b * E)   [keV]
                 defaults give about 0.9 keV at 122 keV and 1.9 keV at 1332 keV,
                 which is a typical good detector.

    efficiency:  a rising low-energy edge from absorption in the window and dead
                 layer, a broad maximum near 100-150 keV, and a power-law fall
                 above it. `rel_efficiency` scales the whole curve.

    peak-to-total: falls with energy, so high-energy lines sit on relatively
                 more continuum, as they do in a real spectrum.
    """

    def __init__(self, rel_efficiency=25.0, noise_fwhm_kev=0.75,
                 fano=FANO_GERMANIUM, eh_pair_kev=EH_PAIR_GERMANIUM,
                 cc_coefficient=0.0,
                 dead_layer_kev=28.0, peak_energy=140.0, high_slope=0.72,
                 escape_scale=1.0, backscatter_frac=0.03, tail_frac=0.02,
                 fwhm_a=None, fwhm_b=None):
        self.rel_efficiency = float(rel_efficiency)
        self.noise_fwhm = float(noise_fwhm_kev)
        self.fano = float(fano)
        self.eh_pair = float(eh_pair_kev)
        self.cc_coefficient = float(cc_coefficient)
        # Older callers passed an empirical FWHM^2 = a + b*E. Accept it so
        # existing configs keep working, but the Fano form is the default.
        self.fwhm_a = fwhm_a
        self.fwhm_b = fwhm_b
        self.dead_layer_kev = float(dead_layer_kev)
        self.peak_energy = float(peak_energy)
        self.high_slope = float(high_slope)
        self.escape_scale = float(escape_scale)
        self.backscatter_frac = float(backscatter_frac)
        self.tail_frac = float(tail_frac)
        self._cache = {}

    # -- basic curves --
    def fwhm(self, energy_kev):
        """
        Peak width in keV.

            FWHM^2 = noise^2 + (2.355)^2 * F * eps * E + (c*E)^2

        The middle term is the real physics: the number of electron-hole pairs
        fluctuates, but NOT as pure Poisson. Charge creation events are
        correlated, so the variance is suppressed by the Fano factor F, about
        0.13 in germanium. Treating it as Poisson (F = 1) would predict 4.7 keV
        at 1332 keV instead of the 1.8 keV a real detector delivers.

        The first term is preamplifier noise, flat in energy. The third is
        incomplete charge collection, off by default; it only matters for large
        or radiation-damaged crystals.
        """
        if self.fwhm_a is not None and self.fwhm_b is not None:
            return math.sqrt(max(self.fwhm_a + self.fwhm_b * energy_kev, 1e-6))
        stat = FWHM_PER_SIGMA ** 2 * self.fano * self.eh_pair * energy_kev
        cc = (self.cc_coefficient * energy_kev) ** 2
        return math.sqrt(max(self.noise_fwhm ** 2 + stat + cc, 1e-6))

    def sigma(self, energy_kev):
        return self.fwhm(energy_kev) / 2.3548200450309493

    def peak_efficiency(self, energy_kev):
        """Absolute full-energy-peak efficiency, as a fraction of emitted gammas."""
        if energy_kev <= 0:
            return 0.0
        # Low-energy suppression: window plus germanium dead layer. The cubic
        # form gives the sharp turn-on seen below about 60 keV.
        low = math.exp(-((self.dead_layer_kev / energy_kev) ** 3))
        if energy_kev <= self.peak_energy:
            shape = 1.0
        else:
            shape = (self.peak_energy / energy_kev) ** self.high_slope
        # rel_efficiency is quoted relative to a 3x3 NaI at 1332 keV; the 0.0012
        # factor puts a 25% detector at a realistic absolute efficiency there.
        return low * shape * self.rel_efficiency * 0.0012

    def peak_to_total(self, energy_kev):
        """Fraction of interacting photons that land in the full-energy peak."""
        if energy_kev <= 0:
            return 1.0
        pt = 1.0 / (1.0 + (energy_kev / 190.0) ** 1.05)
        return min(max(pt, 0.02), 0.995)

    def escape_fractions(self, energy_kev):
        """(single escape, double escape) fractions, relative to the peak."""
        if energy_kev < 1022.0:
            return (0.0, 0.0)
        excess = (energy_kev - 1022.0) / 1000.0
        single = 0.020 * excess * self.escape_scale
        double = 0.008 * excess * self.escape_scale
        return (min(single, 0.30), min(double, 0.15))

    # -- the interface everything downstream depends on --
    def response(self, energy_kev, cal):
        """
        Counts per channel for ONE emitted gamma of this energy.

        Includes the full-energy peak, its low-energy tail, the Compton
        continuum with a correctly placed edge, the backscatter bump, and
        single/double escape peaks where they can exist.
        """
        key = (round(energy_kev, 3), cal.channels, cal.gain, cal.offset)
        hit = self._cache.get(key)
        if hit is not None:
            return hit

        n = cal.channels
        out = [0.0] * n
        eff = self.peak_efficiency(energy_kev)
        if eff <= 0:
            self._cache[key] = out
            return out

        pt = self.peak_to_total(energy_kev)
        total_interacting = eff / pt          # peak counts / peak-to-total
        peak_counts = eff
        continuum_counts = total_interacting - peak_counts

        se_frac, de_frac = self.escape_fractions(energy_kev)
        se_counts = peak_counts * se_frac
        de_counts = peak_counts * de_frac

        # Full-energy peak, with a small exponential tail on the low side from
        # incomplete charge collection.
        tail = peak_counts * self.tail_frac
        self._add_gaussian(out, cal, energy_kev, peak_counts * (1.0 - self.tail_frac))
        if tail > 0:
            self._add_tail(out, cal, energy_kev, tail)

        # Compton continuum, shaped by Klein-Nishina.
        if continuum_counts > 0:
            edges = [cal.energy(i) - 0.5 * cal.gain for i in range(n + 1)]
            shape = klein_nishina_continuum(energy_kev, edges)
            for i, frac in enumerate(shape):
                if frac:
                    out[i] += continuum_counts * frac * (1.0 - self.backscatter_frac)
            # Backscatter bump: photons that scattered near 180 degrees outside
            # the crystal and then entered it.
            bs = backscatter_energy(energy_kev)
            self._add_gaussian(out, cal, bs,
                               continuum_counts * self.backscatter_frac,
                               widen=2.5)

        if se_counts > 0:
            self._add_gaussian(out, cal, energy_kev - MEC2, se_counts)
        if de_counts > 0:
            self._add_gaussian(out, cal, energy_kev - 2.0 * MEC2, de_counts)

        self._cache[key] = out
        return out

    # -- helpers --
    def _add_gaussian(self, out, cal, energy_kev, area, widen=1.0):
        if area <= 0 or energy_kev <= 0 or energy_kev > cal.e_max:
            return
        sigma_kev = self.sigma(energy_kev) * widen
        sigma_ch = sigma_kev / cal.gain
        centre = cal.channel(energy_kev)
        lo = max(0, int(centre - 5 * sigma_ch))
        hi = min(cal.channels - 1, int(centre + 5 * sigma_ch) + 1)
        if hi <= lo:
            return
        norm = 1.0 / (sigma_ch * math.sqrt(2.0 * math.pi))
        for ch in range(lo, hi + 1):
            d = (ch - centre) / sigma_ch
            out[ch] += area * norm * math.exp(-0.5 * d * d)

    def _add_tail(self, out, cal, energy_kev, area, length_sigma=6.0):
        """Exponential tail on the low-energy side of a peak."""
        sigma_ch = self.sigma(energy_kev) / cal.gain
        centre = cal.channel(energy_kev)
        lo = max(0, int(centre - length_sigma * sigma_ch * 3))
        hi = min(cal.channels - 1, int(centre))
        if hi <= lo:
            return
        decay = max(length_sigma * sigma_ch, 1.0)
        weights = [math.exp((ch - centre) / decay) for ch in range(lo, hi + 1)]
        total = sum(weights)
        if total <= 0:
            return
        for ch, w in zip(range(lo, hi + 1), weights):
            out[ch] += area * w / total


class MatrixDetector(DetectorModel):
    """
    Drop-in replacement backed by a Geant4-computed response matrix.

    `matrix` maps a source energy onto a channel distribution:
        matrix[i] is the channel array for grid_energies[i],
        already normalised to counts per emitted gamma.

    Energies between grid points are linearly interpolated. Once the sweep
    exists, using it is just:

        det = MatrixDetector(grid_energies, matrix)

    and every function below keeps working untouched.
    """

    def __init__(self, grid_energies, matrix, **kw):
        super().__init__(**kw)
        self.grid = list(grid_energies)
        self.matrix = matrix

    def response(self, energy_kev, cal):
        if not self.grid:
            return [0.0] * cal.channels
        idx = bisect.bisect_left(self.grid, energy_kev)
        if idx <= 0:
            return list(self.matrix[0])
        if idx >= len(self.grid):
            return list(self.matrix[-1])
        e0, e1 = self.grid[idx - 1], self.grid[idx]
        f = 0.0 if e1 == e0 else (energy_kev - e0) / (e1 - e0)
        a, b = self.matrix[idx - 1], self.matrix[idx]
        return [(1.0 - f) * x + f * y for x, y in zip(a, b)]


class Geant4Detector(DetectorModel):
    """
    Detector response measured by Geant4 rather than parametrised.

    Drops into every place DetectorModel is used. The difference is where the
    numbers come from: peak efficiency, peak-to-total, the Compton continuum
    shape and the escape-peak intensities are all read from a response matrix
    produced by transporting real photons through the real geometry, instead of
    from analytic curves that know nothing about your crystal.

    Two things still come from this class rather than from Geant4:

    * Resolution. Geant4 reports energy deposited, so its full-energy peak is
      one bin wide. Fano statistics and preamplifier noise are applied here,
      via DetectorModel.fwhm, where they can be fitted to your detector.
    * Nothing else. Efficiency, continuum and escapes are all measured.

        matrix = g4sweep.ResponseMatrix.load("response_matrix.json")
        det = Geant4Detector(matrix, noise_fwhm_kev=0.75)
    """

    def __init__(self, matrix, **kw):
        super().__init__(**kw)
        self.matrix = matrix
        self._cache = {}

    # -- curves come from the matrix now --
    def peak_efficiency(self, energy_kev):
        return self.matrix.peak_efficiency(energy_kev)

    def peak_to_total(self, energy_kev):
        total = self.matrix.total_efficiency(energy_kev)
        if total <= 0:
            return 1.0
        return min(1.0, self.matrix.peak_efficiency(energy_kev) / total)

    def escape_fractions(self, energy_kev):
        """Returned relative to the peak, matching the base class contract."""
        peak = self.matrix.peak_efficiency(energy_kev)
        if peak <= 0:
            return (0.0, 0.0)
        se, de = self.matrix.escape_efficiencies(energy_kev)
        return (se / peak, de / peak)

    @property
    def energy_range(self):
        es = self.matrix.energies
        return (es[0], es[-1]) if es else (0.0, 0.0)

    def covers(self, energy_kev):
        lo, hi = self.energy_range
        return lo <= energy_kev <= hi

    # -- the response itself --
    def response(self, energy_kev, cal):
        key = (round(energy_kev, 3), cal.channels, cal.gain, cal.offset)
        hit = self._cache.get(key)
        if hit is not None:
            return hit

        n = cal.channels
        out = [0.0] * n
        if energy_kev <= 0:
            self._cache[key] = out
            return out

        peak_eff = self.matrix.peak_efficiency(energy_kev)
        se_eff, de_eff = self.matrix.escape_efficiencies(energy_kev)
        ge_eff = self.matrix.ge_escape_efficiency(energy_kev)
        cont_eff, shape = self.matrix.continuum(energy_kev)

        # Peaks are placed at their exact energies and given the detector's
        # resolution. Interpolating stored peak shapes would put a peak at each
        # bracketing grid energy instead of one at the line energy.
        if peak_eff > 0:
            tail = peak_eff * self.tail_frac
            self._add_gaussian(out, cal, energy_kev, peak_eff - tail)
            if tail > 0:
                self._add_tail(out, cal, energy_kev, tail)

        if ge_eff > 0:
            self._add_gaussian(out, cal, energy_kev - GE_XRAY_ESCAPE, ge_eff)
        if se_eff > 0:
            self._add_gaussian(out, cal, energy_kev - MEC2, se_eff)
        if de_eff > 0:
            self._add_gaussian(out, cal, energy_kev - 2.0 * MEC2, de_eff)

        if cont_eff > 0 and shape:
            self._add_continuum(out, cal, energy_kev, cont_eff, shape)

        self._cache[key] = out
        return out

    def _add_continuum(self, out, cal, energy_kev, total, shape):
        """
        Map the stored shape from its normalised axis onto real channels.

        The shape is held against x = E_deposited / E_source because the Compton
        edge sits at a fixed fraction of the source energy, which makes the
        shape nearly invariant and safe to interpolate between grid points.
        Here it is stretched back to absolute energy.
        """
        nbins = len(shape)
        raw = [0.0] * cal.channels
        acc = 0.0
        for ch in range(cal.channels):
            e = cal.energy(ch)
            if e <= 0 or e >= energy_kev:
                continue
            pos = (e / energy_kev) * nbins - 0.5
            i0 = int(math.floor(pos))
            frac = pos - i0
            v0 = shape[i0] if 0 <= i0 < nbins else 0.0
            v1 = shape[i0 + 1] if 0 <= i0 + 1 < nbins else 0.0
            density = v0 * (1.0 - frac) + v1 * frac
            raw[ch] = density
            acc += density
        if acc <= 0:
            return
        scale = total / acc
        for ch in range(cal.channels):
            raw[ch] *= scale

        # Broaden. Only really visible at the Compton edge, but doing it
        # properly costs little and keeps the edge from looking artificially
        # sharp next to the resolution-broadened peaks.
        self._smear(out, raw, cal)

    def _smear(self, out, raw, cal):
        n = cal.channels
        for ch in range(n):
            v = raw[ch]
            if v <= 0:
                continue
            sigma_ch = self.sigma(cal.energy(ch)) / cal.gain
            if sigma_ch < 0.5:
                out[ch] += v
                continue
            width = int(3 * sigma_ch) + 1
            lo = max(0, ch - width)
            hi = min(n - 1, ch + width)
            norm = 0.0
            weights = []
            for k in range(lo, hi + 1):
                d = (k - ch) / sigma_ch
                w = math.exp(-0.5 * d * d)
                weights.append(w)
                norm += w
            if norm <= 0:
                out[ch] += v
                continue
            for k, w in zip(range(lo, hi + 1), weights):
                out[k] += v * w / norm


def load_geant4_detector(path, **kw):
    """
    Build a Geant4Detector from a response_matrix.json written by g4sweep.

    Imported lazily so g4spectrum stays usable without the sweep tooling.
    """
    import g4sweep
    matrix = g4sweep.ResponseMatrix.load(path)
    if not matrix.points:
        raise ValueError("That response matrix has no points in it.")
    return Geant4Detector(matrix, **kw)


# ---------------------------------------------------------------------------
# Background
# ---------------------------------------------------------------------------

# Always-present natural background lines: (energy keV, relative strength).
BACKGROUND_LINES = [
    (1460.8, 1.00),   # K-40
    (2614.5, 0.35),   # Tl-208, thorium series
    (609.3, 0.55),    # Bi-214, radon daughter
    (351.9, 0.45),    # Pb-214
    (295.2, 0.25),    # Pb-214
    (911.2, 0.20),    # Ac-228
    (238.6, 0.40),    # Pb-212
    (511.0, 0.30),    # annihilation
]


def add_background(spectrum, det, cal, level, live_time_s):
    """
    Continuum plus the usual natural lines. `level` is counts per second in the
    continuum at the low-energy end - zero switches background off entirely.
    """
    if level <= 0:
        return spectrum
    for ch in range(cal.channels):
        e = cal.energy(ch)
        if e <= 0:
            continue
        # Falling continuum, roughly exponential with a slow tail.
        spectrum[ch] += level * live_time_s * math.exp(-e / 450.0) * cal.gain
    for energy, strength in BACKGROUND_LINES:
        if energy > cal.e_max:
            continue
        area = level * live_time_s * strength * 12.0
        det._add_gaussian(spectrum, cal, energy, area)
    return spectrum


# ---------------------------------------------------------------------------
# Detector-electronics effects
# ---------------------------------------------------------------------------

def apply_gain_drift(spectrum, cal, gain_shift_pct=0.0, offset_shift_kev=0.0):
    """
    Re-bin as if the amplifier gain and zero point had moved. This is the effect
    that breaks naive peak-position matching, so it belongs in any honest
    benchmark.
    """
    if gain_shift_pct == 0.0 and offset_shift_kev == 0.0:
        return spectrum
    n = cal.channels
    factor = 1.0 + gain_shift_pct / 100.0
    shift_ch = offset_shift_kev / cal.gain
    out = [0.0] * n
    for ch, value in enumerate(spectrum):
        if value == 0.0:
            continue
        target = ch * factor + shift_ch
        lo = int(math.floor(target))
        frac = target - lo
        if 0 <= lo < n:
            out[lo] += value * (1.0 - frac)
        if 0 <= lo + 1 < n:
            out[lo + 1] += value * frac
    return out


def apply_pileup(spectrum, cal, rate_cps, tau_us, coarse=512):
    """
    Random summing of two pulses arriving within the resolving time.

    The self-convolution is done on a coarse rebin and then spread back, which
    keeps this fast in pure Python while preserving the shape of the pile-up
    continuum - it is broad by nature, so the coarse grid costs little.
    """
    if rate_cps <= 0 or tau_us <= 0:
        return spectrum
    pileup_prob = 1.0 - math.exp(-rate_cps * tau_us * 1e-6)
    if pileup_prob < 1e-9:
        return spectrum

    n = cal.channels
    block = max(1, n // coarse)
    nb = (n + block - 1) // block
    coarse_spec = [0.0] * nb
    for ch, v in enumerate(spectrum):
        coarse_spec[ch // block] += v
    total = sum(coarse_spec)
    if total <= 0:
        return spectrum

    probs = [v / total for v in coarse_spec]
    summed = [0.0] * nb
    for i, pi in enumerate(probs):
        if pi <= 1e-12:
            continue
        for j, pj in enumerate(probs):
            if pj <= 1e-12:
                continue
            k = i + j
            if k < nb:
                summed[k] += pi * pj
    moved = total * pileup_prob

    out = [v * (1.0 - pileup_prob) for v in spectrum]
    for kb, weight in enumerate(summed):
        if weight <= 0:
            continue
        counts = moved * weight
        lo = kb * block
        hi = min(n, lo + block)
        if hi <= lo:
            continue
        share = counts / (hi - lo)
        for ch in range(lo, hi):
            out[ch] += share
    return out


def apply_dead_time(spectrum, dead_time_pct):
    """Uniform loss of counts. Reported live time already accounts for this in
    a real MCA, but the raw count loss still matters for pile-up studies."""
    if dead_time_pct <= 0:
        return spectrum
    keep = max(0.0, 1.0 - dead_time_pct / 100.0)
    return [v * keep for v in spectrum]


def apply_poisson(spectrum, rng=None):
    """Counting statistics. This is what makes a synthetic spectrum look real."""
    rng = rng or random
    out = []
    for v in spectrum:
        if v <= 0:
            out.append(0)
        elif v < 30:
            # Knuth's method, fine for small means.
            limit = math.exp(-v)
            k, p = 0, 1.0
            while True:
                p *= rng.random()
                if p <= limit:
                    break
                k += 1
                if k > 400:
                    break
            out.append(k)
        else:
            # Normal approximation is accurate above about 30 counts.
            out.append(max(0, int(round(rng.gauss(v, math.sqrt(v))))))
    return out


# ---------------------------------------------------------------------------
# True coincidence summing
#
# Distinct from pile-up. Pile-up is two unrelated decays arriving close in time,
# so it scales with count rate. This is two gammas from the SAME decay, emitted
# picoseconds apart; it happens at any rate, and depends only on how much solid
# angle the detector subtends. Counting close to the crystal buys efficiency and
# pays for it in summing.
#
# What this implements:
#   * loss from each photopeak when a cascade partner also deposits energy
#   * sum peaks where every member deposits its full energy
#
# What it does not:
#   * angular correlation between cascade members. Real cascades are not emitted
#     isotropically with respect to each other, which shifts summing by a few
#     percent. Including it needs correlation coefficients per transition.
#   * partial-sum redistribution. Events summed out of a photopeak are removed,
#     but the continuum they land in is not rebuilt, so the continuum is very
#     slightly under-filled.
#   * cascades for nuclides with no scheme data. cascading_products() reports
#     which those are, and the app warns when any are present.
# ---------------------------------------------------------------------------

def peak_component(detector, energy_kev, cal):
    """
    Just the full-energy peak of a response, with its low-energy tail.

    Coincidence summing removes events from the photopeak specifically, not
    from the whole response: a summed event still deposits energy, it just
    lands somewhere else. So the correction has to be applied to this
    component alone.
    """
    out = [0.0] * cal.channels
    eff = detector.peak_efficiency(energy_kev)
    if eff <= 0:
        return out
    tail = eff * detector.tail_frac
    detector._add_gaussian(out, cal, energy_kev, eff - tail)
    if tail > 0:
        detector._add_tail(out, cal, energy_kev, tail)
    return out


def coincidence_losses(rows, cascades, detector):
    """
    Fraction of each line's photopeak lost to summing.

    For a line emitted together with partner gammas, an event is lost from the
    photopeak whenever ANY partner also deposits energy in the crystal. The
    probability of that is the partner's TOTAL efficiency, not its peak
    efficiency: a partner that Compton-scatters and escapes still adds charge
    to the same pulse.

    Only the fraction of a line's emissions that actually came with a partner
    is affected, so the loss is weighted by cascade rate over line rate.
    """
    losses = {}
    if not cascades:
        return losses
    by_energy = {}
    for r in rows:
        by_energy.setdefault(round(r["energy_kev"], 1), 0.0)
        by_energy[round(r["energy_kev"], 1)] += r["gammas"]

    for c in cascades:
        events = c["events"]
        for i, e in enumerate(c["gammas"]):
            key = round(e, 1)
            emitted = by_energy.get(key, 0.0)
            if emitted <= 0:
                continue
            # Chance at least one partner deposits something.
            survive = 1.0
            for j, other in enumerate(c["gammas"]):
                if j == i:
                    continue
                survive *= (1.0 - _total_efficiency(detector, other))
            fraction_paired = min(1.0, events / emitted)
            losses[key] = losses.get(key, 0.0) + fraction_paired * (1.0 - survive)
    return {k: min(v, 0.95) for k, v in losses.items()}


def _total_efficiency(detector, energy_kev):
    """Probability a gamma deposits ANY energy in the active volume."""
    matrix = getattr(detector, "matrix", None)
    if matrix is not None:
        return matrix.total_efficiency(energy_kev)
    pt = detector.peak_to_total(energy_kev)
    return detector.peak_efficiency(energy_kev) / pt if pt > 0 else 0.0


def sum_peaks(cascades, detector, cal):
    """
    Peaks at the summed energy of a cascade.

    Produced when every member of the cascade deposits its FULL energy in the
    same pulse, so the rate is the product of the peak efficiencies. Cascades
    summing above the spectrum range are dropped: those counts leave the
    spectrum entirely, which is already accounted for as loss.
    """
    peaks = []
    for c in cascades:
        total_e = sum(c["gammas"])
        if total_e > cal.e_max:
            continue
        prob = 1.0
        for e in c["gammas"]:
            prob *= detector.peak_efficiency(e)
        counts = c["events"] * prob
        if counts > 0:
            peaks.append({"energy_kev": total_e, "counts": counts,
                          "product": c["product"],
                          "members": list(c["gammas"])})
    return peaks


# ---------------------------------------------------------------------------
# Top level
# ---------------------------------------------------------------------------

def synthesize(lines, detector=None, cal=None, live_time_s=3600.0,
               background_cps=0.0, gain_shift_pct=0.0, offset_shift_kev=0.0,
               pileup_tau_us=0.0, dead_time_pct=0.0, poisson=True, seed=None,
               background=None, cascades=None):
    """
    Build a spectrum from an emission line list.

    `lines` is the output of g4activation.emission_lines: dicts with
    energy_kev and gammas (number emitted into 4-pi over the counting window).

    Returns (channels, counts, info).
    """
    det = detector or DetectorModel()
    cal = cal or Calibration()
    rng = random.Random(seed) if seed is not None else random

    spectrum = [0.0] * cal.channels
    used = 0
    losses = coincidence_losses(lines, cascades, det) if cascades else {}

    for line in lines:
        energy = float(line["energy_kev"])
        gammas = float(line["gammas"])
        if gammas <= 0 or energy <= 0 or energy > cal.e_max:
            continue
        resp = det.response(energy, cal)
        for ch, v in enumerate(resp):
            if v:
                spectrum[ch] += gammas * v
        loss = losses.get(round(energy, 1), 0.0)
        if loss > 0:
            # Remove the summed-out events from the photopeak only. They still
            # deposited energy, so the rest of the response stays.
            pc = peak_component(det, energy, cal)
            for ch, v in enumerate(pc):
                if v:
                    spectrum[ch] -= gammas * loss * v
        used += 1

    summed = sum_peaks(cascades, det, cal) if cascades else []
    for sp in summed:
        det._add_gaussian(spectrum, cal, sp["energy_kev"], sp["counts"])

    if background is not None:
        # A measured background replaces the model entirely: scale its rate to
        # this counting time and add it channel for channel.
        for ch, cps in enumerate(background.to_cps_per_channel(cal)):
            if cps:
                spectrum[ch] += cps * live_time_s
    else:
        add_background(spectrum, det, cal, background_cps, live_time_s)

    gross = sum(spectrum)
    rate = gross / live_time_s if live_time_s > 0 else 0.0

    spectrum = apply_pileup(spectrum, cal, rate, pileup_tau_us)
    spectrum = apply_gain_drift(spectrum, cal, gain_shift_pct, offset_shift_kev)
    spectrum = apply_dead_time(spectrum, dead_time_pct)
    if poisson:
        spectrum = apply_poisson(spectrum, rng)

    info = {
        "lines_used": used,
        "gross_counts": sum(spectrum),
        "count_rate_cps": rate,
        "live_time_s": live_time_s,
        "channels": cal.channels,
        "gain_kev_per_ch": cal.gain,
        "offset_kev": cal.offset,
        "coincidence": bool(cascades),
        "sum_peaks": len(summed),
        "background": ("measured: " + os.path.basename(background.source)
                       if background is not None else f"model {background_cps} cps"),
    }
    return list(range(cal.channels)), spectrum, info


def peak_labels(lines, cal, detector=None):
    """
    Where each emission line should appear, for labelling a benchmark sample.
    Returns rows with the channel, energy, expected peak area and the parent
    nuclide - the ground truth a model is meant to recover.
    """
    det = detector or DetectorModel()
    rows = []
    for line in lines:
        e = float(line["energy_kev"])
        if e <= 0 or e > cal.e_max:
            continue
        rows.append({
            "energy_kev": e,
            "channel": cal.channel(e),
            "expected_peak_counts": float(line["gammas"]) * det.peak_efficiency(e),
            "fwhm_kev": det.fwhm(e),
            "product": line.get("product", ""),
            "element": line.get("element", ""),
        })
    return rows


def write_spectrum_csv(channels, counts, path, cal=None):
    cal = cal or Calibration()
    with open(path, "w", newline="", encoding="ascii") as f:
        w = csv.writer(f)
        w.writerow(["channel", "energy_kev", "counts"])
        for ch, c in zip(channels, counts):
            w.writerow([ch, f"{cal.energy(ch):.3f}", int(c)])
    return path


def write_labels_csv(rows, path):
    with open(path, "w", newline="", encoding="ascii") as f:
        w = csv.writer(f)
        w.writerow(["energy_kev", "channel", "expected_peak_counts", "fwhm_kev",
                    "product", "element"])
        for r in rows:
            w.writerow([f'{r["energy_kev"]:.2f}', f'{r["channel"]:.2f}',
                        f'{r["expected_peak_counts"]:.6g}', f'{r["fwhm_kev"]:.3f}',
                        r["product"], r["element"]])
    return path


DETECTOR_PRESETS = {
    # Resolution is now physics-based, so a preset only has to say how noisy the
    # preamplifier is and how big the crystal is. Quoted FWHM values follow.
    "HPGe coaxial 25%": dict(rel_efficiency=25.0, noise_fwhm_kev=0.75,
                             dead_layer_kev=28.0),
    "HPGe coaxial 40%": dict(rel_efficiency=40.0, noise_fwhm_kev=0.85,
                             dead_layer_kev=30.0),
    "HPGe broad energy": dict(rel_efficiency=15.0, noise_fwhm_kev=0.35,
                              dead_layer_kev=8.0, peak_energy=90.0),
    "HPGe well detector": dict(rel_efficiency=60.0, noise_fwhm_kev=0.95,
                               dead_layer_kev=20.0),
    "HPGe, degraded resolution": dict(rel_efficiency=25.0, noise_fwhm_kev=1.6,
                                      cc_coefficient=0.0008, dead_layer_kev=28.0),
}


# ---------------------------------------------------------------------------
# Spectra from a whole-decay nuclide library
# ---------------------------------------------------------------------------

def synthesize_from_library(inventory, library, detector=None, cal=None,
                            live_time_s=3600.0, background_cps=0.0,
                            gain_shift_pct=0.0, offset_shift_kev=0.0,
                            pileup_tau_us=0.0, dead_time_pct=0.0,
                            poisson=True, seed=None, background=None):
    """
    Build a spectrum from simulated whole decays instead of from a line list.

    `inventory` is g4activation.activate() output; `library` is a
    g4sweep.NuclideLibrary. For each nuclide the library holds the pulse-height
    distribution per decay, already containing coincidence summing, annihilation
    radiation, daughter X-rays and bremsstrahlung, because all of those happened
    in the same simulated event.

    Nothing here has to know about cascades or branching ratios. The only thing
    still applied on this side is resolution broadening, since Geant4 reports
    energy deposited rather than pulse height.

    Returns (channels, counts, info). info["missing"] lists nuclides present in
    the sample that the library does not cover.
    """
    det = detector or DetectorModel()
    cal = cal or Calibration()
    rng = random.Random(seed) if seed is not None else random

    raw = [0.0] * cal.channels
    used, missing = [], []

    for item in inventory:
        nuclide = item["product"]
        decays = item["decays_in_count"]
        if decays <= 0:
            continue
        if nuclide not in library:
            missing.append(nuclide)
            continue
        bin_kev, per_decay = library.per_decay(nuclide)
        if not per_decay:
            missing.append(nuclide)
            continue
        # Map the library's energy bins onto the requested channel axis.
        for b, p in enumerate(per_decay):
            if p <= 0:
                continue
            energy = (b + 0.5) * bin_kev
            if energy <= 0 or energy > cal.e_max:
                continue
            ch = int(cal.channel(energy))
            if 0 <= ch < cal.channels:
                raw[ch] += decays * p
        used.append(nuclide)

    # Broaden. The library is a deposited-energy histogram, so its peaks are one
    # bin wide until the detector's resolution is applied.
    spectrum = [0.0] * cal.channels
    for ch, v in enumerate(raw):
        if v <= 0:
            continue
        sigma_ch = det.sigma(cal.energy(ch)) / cal.gain
        if sigma_ch < 0.5:
            spectrum[ch] += v
            continue
        width = int(3 * sigma_ch) + 1
        lo, hi = max(0, ch - width), min(cal.channels - 1, ch + width)
        weights, norm = [], 0.0
        for k in range(lo, hi + 1):
            d = (k - ch) / sigma_ch
            w = math.exp(-0.5 * d * d)
            weights.append(w)
            norm += w
        if norm <= 0:
            spectrum[ch] += v
            continue
        for k, w in zip(range(lo, hi + 1), weights):
            spectrum[k] += v * w / norm

    if background is not None:
        for ch, cps in enumerate(background.to_cps_per_channel(cal)):
            if cps:
                spectrum[ch] += cps * live_time_s
    else:
        add_background(spectrum, det, cal, background_cps, live_time_s)

    gross = sum(spectrum)
    rate = gross / live_time_s if live_time_s > 0 else 0.0

    spectrum = apply_pileup(spectrum, cal, rate, pileup_tau_us)
    spectrum = apply_gain_drift(spectrum, cal, gain_shift_pct, offset_shift_kev)
    spectrum = apply_dead_time(spectrum, dead_time_pct)
    if poisson:
        spectrum = apply_poisson(spectrum, rng)

    info = {
        "source": "whole-decay library",
        "nuclides_used": len(used),
        "missing": sorted(set(missing)),
        "gross_counts": sum(spectrum),
        "count_rate_cps": rate,
        "live_time_s": live_time_s,
        "channels": cal.channels,
        "gain_kev_per_ch": cal.gain,
        "offset_kev": cal.offset,
        "coincidence": "simulated",
    }
    return list(range(cal.channels)), spectrum, info
