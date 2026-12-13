"""Shared helpers for the helper's tests: stdlib only, scratch under the system temp folder.

The evaluation's directive sets (directives_v3.json, directives.json) are not in the repository: their
folder is named by $MULTIPHYSICS_DIRECTIVES. A test that needs them is skipped, by name, when
they are absent."""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ASSISTANT = os.path.dirname(HERE)
if ASSISTANT not in sys.path:
    sys.path.insert(0, ASSISTANT)

DIRECTIVES = os.environ.get("MULTIPHYSICS_DIRECTIVES", "")
SET = os.path.join(DIRECTIVES, "directives_v3.json") if DIRECTIVES else ""
SET_V2 = os.path.join(DIRECTIVES, "directives.json") if DIRECTIVES else ""
SCRATCH = os.path.join(tempfile.gettempdir(), "mphelper_tests")
FIXTURES = os.path.join(os.path.dirname(ASSISTANT), "protocol", "fixtures")


def fixture(name):
    return os.path.join(FIXTURES, name)


def fresh(*parts):
    path = os.path.join(SCRATCH, *parts)
    if os.path.isdir(path):
        shutil.rmtree(path)
    os.makedirs(path)
    return path


def write_steps(path, steps):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"steps": steps}, handle)
    return path


def directions():
    if not os.path.isfile(SET):
        raise unittest.SkipTest("the directive set directives_v3.json is absent (MULTIPHYSICS_DIRECTIVES)")
    with open(SET, encoding="utf-8") as handle:
        data = json.load(handle)
    return {d["id"]: d for d in data["directives"]}, data["library_materials"]["names"]


TOOLS = [{"name": "effect.set", "input_schema": {"type": "object", "properties": {}}},
         {"name": "part.add", "input_schema": {"type": "object", "properties": {}}},
         {"name": "ask_person", "input_schema": {"type": "object", "properties": {}}}]
