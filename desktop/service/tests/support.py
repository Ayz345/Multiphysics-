"""Shared helpers for the service's tests.

Every test runs headless, in this process, against the real core, with the
person's own materials catalog replaced by an empty file in the temp folder
(GEANT4APP_CATALOG), and writes only below the system temp folder
(mpservice_tests): the service folder sits inside the core, which is never written.
"""

import glob
import json
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.dirname(HERE)
if SERVICE not in sys.path:
    sys.path.insert(0, SERVICE)

TMP = os.path.join(tempfile.gettempdir(), "mpservice_tests")
os.makedirs(TMP, exist_ok=True)
os.environ["GEANT4APP_CATALOG"] = os.path.join(TMP, "catalog", "catalog.json")
os.environ["MPSERVICE_RUNS"] = os.path.join(TMP, "runs")
os.environ["MPSERVICE_CACHE"] = os.path.join(TMP, "cache")
os.environ["GEANT4APP_RUNS"] = os.path.join(TMP, "core_runs")

from mpservice import core, rpc  # noqa: E402

CORE = core.core_path()


def shipped():
    """The shipped studies and the engine examples' *_study.json."""
    studies = sorted(glob.glob(os.path.join(CORE, "studies", "*.json")))
    examples = sorted(glob.glob(os.path.join(CORE, "examples", "engines", "*_study.json")))
    return studies, examples


def fresh_dir(*parts):
    path = os.path.join(TMP, *parts)
    if os.path.isdir(path):
        shutil.rmtree(path)
    os.makedirs(path)
    return path


class Client:
    """The service, called the way the shell calls it - one request object
    at a time through rpc.handle - in this process."""

    def __init__(self):
        self.service = rpc.Service()
        self.n = 0

    def raw(self, method, **params):
        self.n += 1
        response = rpc.handle(self.service, {"jsonrpc": "2.0", "id": self.n,
                                             "method": method, "params": params})
        # what goes on the wire must be JSON, strictly
        json.dumps(response, allow_nan=False)
        return response

    def request(self, name, params):
        """call() for params that clash with its own argument names."""
        self.n += 1
        response = rpc.handle(self.service, {"jsonrpc": "2.0", "id": self.n,
                                             "method": name, "params": params})
        if "error" in response:
            raise AssertionError(f"{name} failed: {json.dumps(response['error'])[:2000]}")
        return response["result"]

    def call(self, method, **params):
        response = self.raw(method, **params)
        if "error" in response:
            raise AssertionError(f"{method} failed: {json.dumps(response['error'])[:2000]}")
        return response["result"]


def cards(flow):
    return {c["id"]: c for c in flow["cards"]}


def load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
