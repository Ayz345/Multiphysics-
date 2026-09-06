#!/usr/bin/env python3
"""
make_response.py - measure your HPGe detector's response with Geant4.

Three steps, each runnable on its own:

    python make_response.py generate          write the Geant4 project
    python make_response.py build             compile it
    python make_response.py sweep             run the energy sweep

or all three at once:

    python make_response.py all

Start with a single energy to check the geometry before committing to a long
sweep:

    python make_response.py test --energy 661.7

The sweep writes response_matrix.json, which is the one file to keep. It is a
few hundred kilobytes and contains everything needed to rebuild the detector
response: peak efficiency, escape fractions and continuum shape at each energy.

EDIT YOUR DETECTOR FIRST
------------------------
The defaults describe a generic 25 percent p-type coaxial HPGe. They are not
your detector. Open detector_config.json after the first run and replace the
crystal dimensions and dead layer with the values from your data sheet, then
regenerate. The dead layer especially: it dominates efficiency below about
100 keV, and manufacturers do not always quote it accurately.
"""

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import g4build
import g4hpge
import g4nuclide
import g4sweep

CONFIG_PATH = os.path.join(HERE, "detector_config.json")
PROJECT_ROOT = os.path.join(HERE, "hpge_response")
NUC_ROOT = os.path.join(HERE, "nuclide_response")
NUC_DIR = os.path.join(NUC_ROOT, "NuclideResponse")
NUC_BUILD = os.path.join(NUC_DIR, "build")
NUC_OUT = os.path.join(HERE, "nuclide_output")
LIBRARY_PATH = os.path.join(HERE, "nuclide_library.json")
PROJECT_DIR = os.path.join(PROJECT_ROOT, "HPGeResponse")
BUILD_DIR = os.path.join(PROJECT_DIR, "build")
SWEEP_DIR = os.path.join(HERE, "sweep_output")
MATRIX_PATH = os.path.join(HERE, "response_matrix.json")


def load_config():
    """
    Read the saved detector, or write defaults on first run.

    A saved config takes precedence over defaults, which is what you want for
    your own edits and exactly wrong when the defaults themselves improve. So
    configs carry a version: an outdated one is set aside rather than quietly
    overriding the new geometry.
    """
    if not os.path.exists(CONFIG_PATH):
        det = g4hpge.default_detector()
        save_config(det)
        print(f"Wrote default detector to {CONFIG_PATH}")
        print("EDIT IT with your detector's real dimensions before trusting results.")
        return det

    with open(CONFIG_PATH, "r", encoding="ascii") as f:
        saved = json.load(f)

    version = int(saved.get("config_version", 1))
    if version < g4hpge.CONFIG_VERSION:
        backup = CONFIG_PATH + f".v{version}.bak"
        os.replace(CONFIG_PATH, backup)
        det = g4hpge.default_detector()
        save_config(det)
        print("=" * 66)
        print(f"Your detector_config.json was version {version}; the defaults are "
              f"now version {g4hpge.CONFIG_VERSION}.")
        print("It described the old placeholder geometry, and keeping it would")
        print("have silently overridden the realistic NAA setup.")
        print(f"  old file kept at: {os.path.basename(backup)}")
        print(f"  fresh defaults written to: {os.path.basename(CONFIG_PATH)}")
        print("Re-apply any detector-specific values you had set, then rerun.")
        print("=" * 66)
        return det

    base = g4hpge.default_detector()
    base.update(saved)
    stale = base.pop("physics_list", None)
    if stale is not None:
        if str(stale).endswith("opt4"):
            base["em_physics"] = "opt4"
        save_config(base)
        print("Updated detector_config.json: physics_list -> em_physics "
              f"({base['em_physics']}).")
    return base


def save_config(det):
    with open(CONFIG_PATH, "w", encoding="ascii") as f:
        json.dump(det, f, indent=1)


def find_nuc_exe():
    for d in (NUC_BUILD, os.path.join(NUC_BUILD, "Release"),
              os.path.join(NUC_BUILD, "Debug")):
        for n in ("NuclideResponse.exe", "NuclideResponse"):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return None


def find_exe():
    names = ["HPGeResponse.exe", "HPGeResponse"]
    for d in (BUILD_DIR, os.path.join(BUILD_DIR, "Release"),
              os.path.join(BUILD_DIR, "Debug")):
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return None


# ---------------------------------------------------------------------------

def cmd_generate(args):
    det = load_config()
    ok, msgs = g4hpge.generate_response_project(det, PROJECT_ROOT)
    for m in msgs:
        print(("  " if ok else "  ERROR: ") + m)
    if not ok:
        return 1
    r = g4hpge.resolved(det)
    print(f"\nDetector as configured:")
    print(f"  crystal      {det['crystal_radius']*2:g} mm dia x "
          f"{det['crystal_length']:g} mm, bore {det['bore_radius']*2:g} mm")
    print(f"  dead layer   {det['dead_layer_outer']:g} mm side, "
          f"{det['dead_layer_front']:g} mm front")
    print(f"  end cap      {det['endcap_thickness']:g} mm "
          f"{det['endcap_material']}, {det['endcap_gap']:g} mm gap")
    print(f"\nSample:")
    print(f"  {det.get('sample_mass_mg', 0):g} mg of {det['sample_material']} "
          f"at {r['sample_density']:g} g/cm3")
    print(f"  fills a {det['sample_radius']*2:g} mm vial to "
          f"{r['sample_height']:.2f} mm deep")
    print(f"  {det.get('vial_wall', 0):g} mm {det.get('vial_material','')} wall")
    print(f"  counted {det['sample_distance']:g} mm from the end cap")
    import math as _m
    centre = (det['endcap_gap'] + det['endcap_thickness'] + det['sample_distance']
              + det.get('vial_wall', 0) + 0.5 * r['sample_height'])
    frac = (1 - _m.cos(_m.atan(det['crystal_radius'] / centre))) / 2
    print(f"  geometric solid angle {frac*100:.1f}% of 4 pi")
    print(f"\nPhysics: {det['em_physics']}, cut {det['range_cut_mm']:g} mm, "
          f"fluorescence on")
    print(f"\nEdit {os.path.basename(CONFIG_PATH)} and rerun 'generate' to change these.")
    return 0


def cmd_build(args):
    cmake_dir = g4build.find_geant4_cmake_dir(args.geant4)
    if not cmake_dir:
        print("ERROR: could not find Geant4Config.cmake.")
        print("Pass --geant4 <path to your Geant4 install>.")
        return 1
    print(f"Geant4: {cmake_dir}")
    env = g4build.build_environment(cmake_dir)
    for line in g4build.describe_environment(cmake_dir):
        print("  " + line)

    os.makedirs(BUILD_DIR, exist_ok=True)
    print("\nConfiguring...")
    rc = subprocess.call(["cmake", f"-DGeant4_DIR={cmake_dir}", ".."],
                         cwd=BUILD_DIR, env=env)
    if rc != 0:
        print("cmake configure failed.")
        return rc
    print("\nCompiling...")
    cmd = ["cmake", "--build", ".", "--config", "Release"]
    if os.name != "nt":
        cmd += ["--", f"-j{max(2, os.cpu_count() or 2)}"]
    rc = subprocess.call(cmd, cwd=BUILD_DIR, env=env)
    if rc != 0:
        print("Build failed. The first error above is the real one.")
        return rc
    exe = find_exe()
    print(f"\nBuilt: {exe}" if exe else "\nBuilt, but the executable was not found.")
    return 0 if exe else 1


def cmd_test(args):
    """Run one energy and report whether the numbers look sane."""
    exe = find_exe()
    if not exe:
        print("ERROR: executable not found. Run 'build' first.")
        return 1
    cmake_dir = g4build.find_geant4_cmake_dir(args.geant4)
    if not cmake_dir:
        print("ERROR: Geant4 not found; needed for PATH and dataset variables.")
        return 1
    env = g4build.build_environment(cmake_dir)
    os.makedirs(SWEEP_DIR, exist_ok=True)
    out = os.path.join(SWEEP_DIR, f"test_{args.energy:.1f}keV.csv")

    det = load_config()
    print(f"Running {args.events} events at {args.energy} keV...")
    rc = subprocess.call([exe, f"{args.energy:.4f}", str(args.events), out],
                         cwd=SWEEP_DIR, env=env)
    if rc != 0:
        print(f"Run failed, exit code {rc}.")
        if rc in (-1073741819, 3221225477):
            print("That is an access violation: usually a missing DLL or dataset.")
        return 1

    hist = g4sweep.read_histogram(out)
    d = g4sweep.decompose(hist)

    expected = g4hpge.geometry_fingerprint(det)
    found = hist.get("geometry_tag", "")
    if not found:
        print("\nWARNING: this executable predates geometry tagging. Rerun "
              "'generate' and 'build' so results can be matched to a config.")
    elif found != expected:
        print("\n*** STALE EXECUTABLE ***")
        print(f"  built from geometry {found}, config is now {expected}")
        print("  The numbers below describe the OLD geometry. Run:")
        print("    python make_response.py generate")
        print("    python make_response.py build")
        return 1
    print("\n--- results ---")
    print(f"  events                 {hist['events']}")
    print(f"  events with no deposit {hist['empty']} "
          f"({100.0 * hist['empty'] / hist['events']:.2f}%)")
    print(f"  full-energy peak eff   {d['peak_eff']:.4e}")
    print(f"  total interaction eff  {d['total_eff']:.4e}")
    pt = d['peak_eff'] / d['total_eff'] if d['total_eff'] else 0
    print(f"  peak-to-total          {pt:.4f}")
    print(f"  peak counts            {d['peak_counts']}  "
          f"({g4sweep.statistical_error(hist['events'], d['peak_eff']) * 100:.1f}% error)")
    if d['se_eff'] or d['de_eff']:
        print(f"  single / double escape {d['se_eff']:.3e} / {d['de_eff']:.3e}")

    print("\n--- sanity checks ---")
    problems = []
    if d['peak_eff'] <= 0:
        problems.append("Peak efficiency is zero. Is the source pointing at the "
                        "crystal, and is the active volume being scored?")
    if pt > 0.95 and args.energy > 300:
        problems.append("Peak-to-total is implausibly high above 300 keV. The "
                        "crystal may be far too large, or Compton scattering is "
                        "not being tracked.")
    if d['peak_eff'] > 0.5:
        problems.append("Efficiency above 50% per emitted gamma is impossible "
                        "for 4 pi emission unless the geometry is wrong.")
    if hist['overflow'] > hist['events'] * 0.001:
        problems.append("Many events exceed the histogram range; raise emax_keV.")
    print("  " + ("\n  ".join(problems) if problems else
                  "Nothing obviously wrong. Compare against a measured "
                  "efficiency point if you have one."))
    print(f"\nHistogram written to {out}")
    return 0


def cmd_sweep(args):
    exe = find_exe()
    if not exe:
        print("ERROR: executable not found. Run 'build' first.")
        return 1
    cmake_dir = g4build.find_geant4_cmake_dir(args.geant4)
    if not cmake_dir:
        print("ERROR: Geant4 not found.")
        return 1

    det = load_config()
    if args.energies:
        energies = [float(e) for e in args.energies.split(",")]
    elif args.grid == "ultra":
        energies = g4sweep.ultra_energy_grid(max(args.emin, 24.0), args.emax)
    elif args.grid == "dense":
        energies = g4sweep.dense_energy_grid(args.emin, args.emax)
    elif args.grid == "fine":
        energies = g4sweep.refined_energy_grid(args.emin, args.emax)
    else:
        energies = g4sweep.default_energy_grid(args.emin, args.emax)

    # If a previous sweep exists, use its efficiency curve to decide how many
    # events each point needs, rather than running every point equally deep.
    events_fn = None
    if args.adaptive and os.path.exists(MATRIX_PATH):
        prior = g4sweep.ResponseMatrix.load(MATRIX_PATH)
        events_fn = g4sweep.events_for_target(prior, args.target_counts)
        print("Adaptive event counts, from the previous sweep:")
        for e in (energies[0], 60.0, 150.0, 600.0, energies[-1]):
            if energies[0] <= e <= energies[-1]:
                print(f"  {e:>6.0f} keV -> {events_fn(e):>10,} events")
        total = sum(events_fn(e) for e in energies)
        print(f"  total {total / 1e6:.0f}M events across {len(energies)} points")
    elif args.adaptive:
        print("No previous response_matrix.json, so using a flat event count.")

    # The Geant4 environment has to be in place for the child processes too.
    env = g4build.build_environment(cmake_dir)
    os.environ.update({k: v for k, v in env.items()
                       if k.startswith("G4") or k in ("PATH", "GEANT4_DATA_DIR",
                                                      "LD_LIBRARY_PATH")})

    probe = os.path.join(SWEEP_DIR, "_geometry_probe.csv")
    os.makedirs(SWEEP_DIR, exist_ok=True)
    subprocess.call([exe, "661.7", "2000", probe], cwd=SWEEP_DIR, env=env)
    try:
        tag = g4sweep.read_histogram(probe).get("geometry_tag", "")
    except (OSError, ValueError):
        tag = ""
    expected = g4hpge.geometry_fingerprint(det)
    if tag and tag != expected:
        print(f"\n*** STALE EXECUTABLE: built from {tag}, config is {expected}")
        print("Run 'generate' then 'build' before sweeping.")
        return 1
    if os.path.exists(probe):
        os.remove(probe)

    sweep = g4sweep.ResponseSweep(exe, SWEEP_DIR, energies, args.events,
                                  workers=args.workers, events_fn=events_fn)
    ok = sweep.run(on_line=print)
    if not sweep.results:
        print("No usable results.")
        return 1

    matrix = sweep.build_matrix(meta={
        "detector": det,
        "source_mode": det["source_mode"],
    })
    matrix.save(MATRIX_PATH)
    eff_csv = os.path.join(HERE, "efficiency_curve.csv")
    matrix.efficiency_csv(eff_csv)

    print(f"\nWrote {MATRIX_PATH}")
    print(f"      {eff_csv}")
    size = os.path.getsize(MATRIX_PATH) / 1024
    print(f"\nresponse_matrix.json is {size:.0f} kB - that is the file to keep "
          "and to share.")
    if not ok:
        print(f"NOTE: {len(sweep.failures)} energies failed; the matrix covers "
              "the rest. Rerun 'sweep' to retry just those (finished points are "
              "reused).")
    return 0



def cmd_nuclides(args):
    """Generate, build and run the whole-decay simulation for every nuclide."""
    det = load_config()
    cfg = dict(det)
    cfg.setdefault("coincidence_window_us", args.window)
    cfg["coincidence_window_us"] = args.window

    print("=== generating ===")
    ok, msgs = g4nuclide.generate_nuclide_project(cfg, NUC_ROOT)
    for s in msgs:
        print(("  " if ok else "  ERROR: ") + s)
    if not ok:
        return 1
    print(f"  coincidence window {args.window} us")
    print(f"  same detector geometry as the gamma sweep "
          f"({g4hpge.geometry_fingerprint(cfg)})")

    cmake_dir = g4build.find_geant4_cmake_dir(args.geant4)
    if not cmake_dir:
        print("ERROR: Geant4 not found.")
        return 1
    env = g4build.build_environment(cmake_dir)

    if not args.no_build:
        print("\n=== building ===")
        os.makedirs(NUC_BUILD, exist_ok=True)
        rc = subprocess.call(["cmake", f"-DGeant4_DIR={cmake_dir}", ".."],
                             cwd=NUC_BUILD, env=env)
        if rc != 0:
            return rc
        cmd = ["cmake", "--build", ".", "--config", "Release"]
        if os.name != "nt":
            cmd += ["--", f"-j{max(2, os.cpu_count() or 2)}"]
        rc = subprocess.call(cmd, cwd=NUC_BUILD, env=env)
        if rc != 0:
            print("Build failed. The first error above is the real one.")
            return rc

    exe = find_nuc_exe()
    if not exe:
        print("ERROR: NuclideResponse executable not found.")
        return 1
    print(f"\n=== simulating ===\n  {exe}")

    os.environ.update({k: v for k, v in env.items()
                       if k.startswith("G4") or k in ("PATH", "GEANT4_DATA_DIR",
                                                      "LD_LIBRARY_PATH")})

    wanted = g4nuclide.nuclide_set(args.set)
    print(f"  nuclide set '{args.set}': {len(wanted)} nuclides")
    if args.only:
        keep = {s.strip() for s in args.only.split(",")}
        wanted = [n for n in wanted if n[3] in keep]
        if not wanted:
            print(f"None of {sorted(keep)} are in the nuclide list.")
            return 1

    sweep = g4sweep.NuclideSweep(exe, NUC_OUT, wanted, args.decays,
                                 workers=args.workers)
    ok = sweep.run(on_line=print)
    if not sweep.results:
        print("No usable results.")
        return 1

    lib = sweep.build_library(meta={"detector": det,
                                    "coincidence_window_us": args.window,
                                    "nuclide_set": args.set})
    silent = lib.meta.get("silent_nuclides", [])
    if silent:
        print(f"\n{len(silent)} nuclide(s) produced no counts and were dropped "
              "(stable, extremely long-lived, or no decay data):")
        print("  " + ", ".join(silent))
    lib.save(LIBRARY_PATH)
    print(f"\nWrote {LIBRARY_PATH}  ({os.path.getsize(LIBRARY_PATH)/1024:.0f} kB)")
    print("Load it on the Activation tab to use simulated coincidence summing.")
    if not ok:
        print(f"NOTE: {len(sweep.failures)} nuclide(s) failed; the library covers "
              "the rest. Rerun to retry - finished ones are reused.")
    return 0


def cmd_all(args):
    for step in (cmd_generate, cmd_build, cmd_sweep):
        rc = step(args)
        if rc != 0:
            return rc
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--geant4", default=None,
                        help="Path to your Geant4 install (autodetected if omitted)")

    sub.add_parser("generate", parents=[common])
    sub.add_parser("build", parents=[common])
    sub.add_parser("all", parents=[common])

    t = sub.add_parser("test", parents=[common])
    t.add_argument("--energy", type=float, default=661.7)
    t.add_argument("--events", type=int, default=200000)

    s = sub.add_parser("sweep", parents=[common])
    s.add_argument("--events", type=int, default=1000000,
                   help="events per energy point (default 1e6)")
    s.add_argument("--emin", type=float, default=20.0)
    s.add_argument("--emax", type=float, default=2800.0)
    s.add_argument("--energies", default=None,
                   help="explicit comma-separated list, overrides emin/emax")
    s.add_argument("--workers", type=int, default=None)
    s.add_argument("--grid", choices=["survey", "fine", "dense", "ultra"],
                   default="survey",
                   help="'fine' ~85, 'dense' ~360, 'ultra' ~1000 points")
    s.add_argument("--adaptive", action="store_true",
                   help="scale events per point using a previous sweep")
    s.add_argument("--target-counts", type=int, default=10000, dest="target_counts",
                   help="peak counts to aim for per point when adaptive")

    n = sub.add_parser("nuclides", parents=[common],
                       help="simulate whole decays, giving real coincidence summing")
    n.add_argument("--decays", type=int, default=500000,
                   help="decays simulated per nuclide")
    n.add_argument("--window", type=float, default=6.0,
                   help="coincidence window in microseconds (amplifier shaping time)")
    n.add_argument("--set", choices=["naa", "extended", "all"], default="naa",
                   help="'naa' 24 classic, 'extended' ~75, 'all' every "
                        "(n,gamma) product (~180)")
    n.add_argument("--only", default=None,
                   help="comma-separated nuclide labels, e.g. Co-60,Na-24")
    n.add_argument("--workers", type=int, default=None)
    n.add_argument("--no-build", action="store_true", dest="no_build")

    args = p.parse_args()
    if not args.command:
        p.print_help()
        return 0
    return {"generate": cmd_generate, "build": cmd_build, "test": cmd_test,
            "sweep": cmd_sweep, "nuclides": cmd_nuclides,
            "all": cmd_all}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
