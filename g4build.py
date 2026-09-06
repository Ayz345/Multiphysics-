"""
g4build.py - builds and runs a generated Geant4 project from inside the GUI.

Handles the parts that are easy to get wrong by hand on Windows:
  * finding the Geant4 install and its CMake package directory,
  * putting Geant4's bin folder on PATH so the DLLs resolve at runtime,
  * setting the G4...DATA environment variables from the installed dataset
    folders (their names carry version numbers, so they're detected, not guessed),
  * running cmake configure -> build -> executable, streaming output back live.

No GUI dependencies here; the caller supplies a line-callback.
"""

import os
import platform
import queue
import shutil
import subprocess
import threading

IS_WINDOWS = platform.system() == "Windows"

# Dataset folder prefix -> environment variable Geant4 reads it from.
DATA_ENV_MAP = {
    "G4NDL": "G4NEUTRONHPDATA",
    "G4EMLOW": "G4LEDATA",
    "PhotonEvaporation": "G4LEVELGAMMADATA",
    "RadioactiveDecay": "G4RADIOACTIVEDATA",
    "G4PARTICLEXS": "G4PARTICLEXSDATA",
    "G4PII": "G4PIIDATA",
    "RealSurface": "G4REALSURFACEDATA",
    "G4SAIDDATA": "G4SAIDXSDATA",
    "G4ABLA": "G4ABLADATA",
    "G4INCL": "G4INCLDATA",
    "G4ENSDFSTATE": "G4ENSDFSTATEDATA",
    "G4CHANNELING": "G4CHANNELINGDATA",
}


class Geant4NotFound(Exception):
    pass


# ---------------------------------------------------------------------------
# Locating the Geant4 installation
# ---------------------------------------------------------------------------

CONFIG_NAMES = ("Geant4Config.cmake", "geant4-config.cmake")


def _is_package_dir(path):
    return any(os.path.exists(os.path.join(path, n)) for n in CONFIG_NAMES)


def _search_under(root, max_depth=4):
    """
    Bounded search for a directory containing Geant4Config.cmake.

    Geant4 has used several layouts across versions:
        <root>/lib/Geant4-10.7.4/          (10.x)
        <root>/lib/cmake/Geant4/           (11.x)
        <root>/lib64/cmake/Geant4-11.4.2/  (some Linux builds)
    Rather than hardcode them, walk a few levels and look for the config file.
    """
    root = os.path.abspath(root)
    if _is_package_dir(root):
        return root

    best = None
    root_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        depth = dirpath.rstrip(os.sep).count(os.sep) - root_depth
        if depth >= max_depth:
            dirnames[:] = []
            continue
        # Don't descend into the data folder: it's huge and never holds the config.
        dirnames[:] = [d for d in dirnames
                       if d.lower() not in ("data", "include", "share")
                       or depth < 1]
        if any(n in filenames for n in CONFIG_NAMES):
            # Prefer the most recent-looking version if several exist.
            if best is None or dirpath > best:
                best = dirpath
    return best


def find_geant4_cmake_dir(hint=None):
    """
    Return the directory containing Geant4Config.cmake (what -DGeant4_DIR wants).

    Accepts either the package directory itself or an install root, and copes
    with the different directory layouts Geant4 has used across versions.
    Search order: explicit hint -> Geant4_DIR env var -> common install roots.
    """
    candidates = []
    if hint:
        candidates.append(hint)
    if os.environ.get("Geant4_DIR"):
        candidates.append(os.environ["Geant4_DIR"])

    home = os.path.expanduser("~")
    candidates += [
        os.path.join(home, "Geant4", "install"),
        os.path.join(home, "geant4", "install"),
        os.path.join(home, "Geant4"),
        "C:/Geant4/install",
        "C:/Geant4",
        "/usr/local",
        "/opt/geant4",
    ]

    for cand in candidates:
        if not cand:
            continue
        cand = os.path.expanduser(cand.strip().strip('"').strip("'"))
        if not os.path.isdir(cand):
            continue
        found = _search_under(cand)
        if found:
            return os.path.abspath(found)
    return None


def install_root_from_cmake_dir(cmake_dir):
    """
    Find the Geant4 install root given its CMake package directory.

    The package dir sits at different depths depending on version
    (lib/Geant4-10.7.4 vs lib/cmake/Geant4), so walk up until we hit a folder
    that looks like an install root rather than assuming a fixed number of
    levels. Falls back to two levels up if nothing matches.
    """
    path = os.path.abspath(cmake_dir)
    for _ in range(5):
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
        has_bin = os.path.isdir(os.path.join(path, "bin"))
        has_share = os.path.isdir(os.path.join(path, "share"))
        has_lib = os.path.isdir(os.path.join(path, "lib")) or \
            os.path.isdir(os.path.join(path, "lib64"))
        if (has_bin or has_share) and has_lib:
            return path
    return os.path.abspath(os.path.join(cmake_dir, "..", ".."))


def build_environment(cmake_dir):
    """
    Return a copy of os.environ with Geant4's bin on PATH and every dataset
    environment variable pointed at the installed folder.
    """
    env = os.environ.copy()
    root = install_root_from_cmake_dir(cmake_dir)

    bindir = os.path.join(root, "bin")
    if os.path.isdir(bindir):
        env["PATH"] = bindir + os.pathsep + env.get("PATH", "")

    libdir = os.path.join(root, "lib")
    if os.path.isdir(libdir) and not IS_WINDOWS:
        env["LD_LIBRARY_PATH"] = libdir + os.pathsep + env.get("LD_LIBRARY_PATH", "")

    datadir = os.path.join(root, "share", "Geant4", "data")
    if os.path.isdir(datadir):
        env["GEANT4_DATA_DIR"] = datadir
        for entry in os.listdir(datadir):
            full = os.path.join(datadir, entry)
            if not os.path.isdir(full):
                continue
            # Folder names embed versions (G4EMLOW8.8), so match on prefix.
            for prefix, var in DATA_ENV_MAP.items():
                if entry.startswith(prefix):
                    env[var] = full
                    break
    return env


def describe_environment(cmake_dir):
    """Human-readable summary of what build_environment() will set."""
    root = install_root_from_cmake_dir(cmake_dir)
    datadir = os.path.join(root, "share", "Geant4", "data")
    lines = [f"Geant4 package dir : {cmake_dir}",
             f"Install root       : {root}"]
    bindir = os.path.join(root, "bin")
    lines.append(f"Adding to PATH     : {bindir}"
                 if os.path.isdir(bindir)
                 else f"WARNING: no bin folder at {bindir} (DLLs may not resolve)")
    if os.path.isdir(datadir):
        found = sum(1 for e in os.listdir(datadir)
                    if os.path.isdir(os.path.join(datadir, e)))
        lines.append(f"Physics datasets   : {found} found in {datadir}")
    else:
        lines.append(f"WARNING: no dataset folder at {datadir}")
    return lines


# ---------------------------------------------------------------------------
# Running the build
# ---------------------------------------------------------------------------

class BuildRunner:
    """
    Runs configure -> build -> (optionally) execute in a worker thread.

    Output lines are pushed onto self.output (a queue). The GUI drains it on a
    timer, which keeps the window responsive during a long compile.
    """

    def __init__(self):
        self.output = queue.Queue()
        self.thread = None
        self.process = None
        self._cancel = False
        self.finished = threading.Event()
        self.success = False

    # -- public API --------------------------------------------------------
    def is_running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, project_dir, project_name, cmake_dir, run_after=True,
              macro="macros/run1.mac"):
        if self.is_running():
            raise RuntimeError("A build is already running.")
        self._cancel = False
        self.finished.clear()
        self.success = False
        self.thread = threading.Thread(
            target=self._work,
            args=(project_dir, project_name, cmake_dir, run_after, macro),
            daemon=True)
        self.thread.start()

    def cancel(self):
        self._cancel = True
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
            except OSError:
                pass

    # -- internals ---------------------------------------------------------
    def _emit(self, line):
        self.output.put(line)

    def _run(self, cmd, cwd, env, label):
        """Run one command, streaming its output. Returns the exit code."""
        self._emit(f"\n$ {' '.join(cmd)}")
        try:
            self.process = subprocess.Popen(
                cmd, cwd=cwd, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, universal_newlines=True,
                errors="replace")
        except FileNotFoundError:
            self._emit(f"ERROR: '{cmd[0]}' not found. Is it installed and on PATH?")
            return 127
        except OSError as e:
            self._emit(f"ERROR launching {label}: {e}")
            return 1

        for line in self.process.stdout:
            self._emit(line.rstrip("\n"))
            if self._cancel:
                break
        self.process.wait()
        return self.process.returncode

    def _work(self, project_dir, project_name, cmake_dir, run_after, macro):
        try:
            if not shutil.which("cmake"):
                self._emit("ERROR: cmake is not on PATH. Install CMake and reopen "
                           "the app so it picks up the new PATH.")
                return

            env = build_environment(cmake_dir)
            for line in describe_environment(cmake_dir):
                self._emit("  " + line)

            build_dir = os.path.join(project_dir, "build")
            os.makedirs(build_dir, exist_ok=True)

            # --- configure ---
            self._emit("\n=== [1/3] Configuring with CMake ===")
            rc = self._run(["cmake", f"-DGeant4_DIR={cmake_dir}", ".."],
                           build_dir, env, "cmake configure")
            if self._cancel:
                self._emit("\nCancelled.")
                return
            if rc != 0:
                self._emit(f"\nCMake configure failed (exit {rc}). See errors above.")
                return

            # --- build ---
            self._emit("\n=== [2/3] Compiling ===")
            cmd = ["cmake", "--build", ".", "--config", "Release"]
            if not IS_WINDOWS:
                cmd += ["--", f"-j{max(os.cpu_count() or 2, 2)}"]
            rc = self._run(cmd, build_dir, env, "build")
            if self._cancel:
                self._emit("\nCancelled.")
                return
            if rc != 0:
                self._emit(f"\nBuild failed (exit {rc}). The first error above is the "
                           "one that matters; later ones are usually knock-on effects.")
                return

            exe = self._find_executable(build_dir, project_name)
            if not exe:
                self._emit("\nBuild reported success but the executable wasn't found. "
                           f"Look inside {build_dir} for it.")
                return
            self._emit(f"\nBuilt: {exe}")

            if not run_after:
                self._emit("\n=== Done (build only) ===")
                self.success = True
                return

            # --- run ---
            self._emit("\n=== [3/3] Running simulation ===")
            macro_path = macro
            if not os.path.exists(os.path.join(os.path.dirname(exe), macro)):
                # CMake copies macros next to the binary, but fall back to the
                # project's own copy if that didn't happen.
                alt = os.path.join(project_dir, macro)
                if os.path.exists(alt):
                    macro_path = alt
            rc = self._run([exe, macro_path], os.path.dirname(exe), env, "simulation")
            if self._cancel:
                self._emit("\nCancelled.")
                return
            if rc != 0:
                self._emit(f"\nSimulation exited with code {rc}.")
                if rc in (-1073741819, 3221225477):
                    self._emit("That code is an access violation (0xC0000005). Usually "
                               "a missing DLL or dataset - check the warnings above.")
                return

            self._emit("\n=== Done ===")
            self.success = True

        except Exception as e:  # keep the worker from dying silently
            self._emit(f"\nUnexpected error: {type(e).__name__}: {e}")
        finally:
            self.process = None
            self.finished.set()

    @staticmethod
    def _find_executable(build_dir, project_name):
        names = [project_name + (".exe" if IS_WINDOWS else "")]
        search = [
            build_dir,
            os.path.join(build_dir, "Release"),
            os.path.join(build_dir, "Debug"),
        ]
        for d in search:
            for n in names:
                p = os.path.join(d, n)
                if os.path.isfile(p):
                    return os.path.abspath(p)
        # Last resort: walk the tree.
        for root, _dirs, files in os.walk(build_dir):
            for n in names:
                if n in files:
                    return os.path.abspath(os.path.join(root, n))
        return None
