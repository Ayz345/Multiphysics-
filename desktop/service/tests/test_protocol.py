"""The service as the shell starts it: a process, JSON-RPC 2.0, one object
per line on stdin/stdout, logs on stderr."""

import json
import os
import subprocess
import sys
import unittest

import support

LAUNCHER = os.path.join(support.SERVICE, "mpservice_main.py")


class Protocol(unittest.TestCase):
    def test_lines_in_lines_out(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "service.hello"},
            {"jsonrpc": "2.0", "id": 2, "method": "flow.get", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "no.such_method"},
            {"jsonrpc": "2.0", "id": 4, "method": "flow.answer", "params": {"nope": 1}},
            {"jsonrpc": "2.0", "method": "service.hello"},          # a notification: no answer
            {"jsonrpc": "2.0", "id": 5, "method": "study.open", "params": {"path": "relative.json"}},
        ]
        lines = "\n".join(json.dumps(r) for r in requests) + "\nnot json\n"
        env = dict(os.environ)
        done = subprocess.run([sys.executable, "-I", "-B", LAUNCHER], input=lines.encode("utf-8"),
                              capture_output=True, timeout=120, env=env, cwd=support.TMP)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace")[-2000:])
        out = [json.loads(line) for line in done.stdout.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual([r.get("id") for r in out], [1, 2, 3, 4, 5, None])
        self.assertEqual(out[0]["result"]["protocol"], "mpservice/1")
        self.assertFalse(out[0]["result"]["bytecode"])
        self.assertIn("cards", out[1]["result"])
        self.assertEqual(out[2]["error"]["code"], -32601)
        self.assertEqual(out[3]["error"]["code"], -32602)
        self.assertEqual(out[4]["error"]["code"], -32000)
        self.assertEqual(out[4]["error"]["data"]["code"], "relative_path")
        self.assertEqual(out[5]["error"]["code"], -32700)
        self.assertIn("[mpservice] ready", done.stderr.decode("utf-8", "replace"))

    def test_native_prints_never_reach_the_protocol(self):
        """A BREP in mm is written as STEP inside the service (g4cad._restated), and OpenCASCADE's writer
        prints its statistics on its runtime's fd 1. Through the launcher they land on stderr, and every
        line on stdout is one JSON object."""
        work = support.fresh_dir("native_prints")
        brep = os.path.join(work, "box.brep")
        made = subprocess.run(
            [sys.executable, "-I", "-B", "-c",
             "import gmsh, sys; gmsh.initialize(); gmsh.option.setNumber('General.Terminal', 0); "
             "gmsh.model.occ.addBox(0, 0, 0, 30, 20, 10); gmsh.model.occ.synchronize(); "
             "gmsh.write(sys.argv[1]); gmsh.finalize()", brep],
            capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        self.assertEqual(made.returncode, 0, made.stderr.decode("utf-8", "replace")[-2000:])
        requests = [{"jsonrpc": "2.0", "id": 1, "method": "geometry.part_file_look",
                     "params": {"path": brep, "unit": "mm"}},
                    {"jsonrpc": "2.0", "id": 2, "method": "service.hello"}]
        lines = "".join(json.dumps(r) + "\n" for r in requests)
        done = subprocess.run([sys.executable, "-I", "-B", LAUNCHER], input=lines.encode("utf-8"),
                              capture_output=True, timeout=300, env=dict(os.environ), cwd=work)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace")[-2000:])
        out = [json.loads(line) for line in done.stdout.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual([r.get("id") for r in out], [1, 2])
        self.assertEqual(len(out[0]["result"]["solids"]), 1)
        if os.name == "nt":
            # the negative side: the print is there to be kept off the pipe (at 1be4fa7 it was on stdout)
            self.assertIn(b"Statistics on Transfer (Write)", done.stderr)

    def test_schemas_parse_and_fixtures_hold_the_card_fields(self):
        protocol = os.path.join(os.path.dirname(support.SERVICE), "protocol")
        schemas = {}
        for name in ("cards.schema.json", "results.schema.json"):
            with open(os.path.join(protocol, name), encoding="utf-8") as handle:
                schemas[name] = json.load(handle)
        required = schemas["cards.schema.json"]["$defs"]["card"]["required"]
        kinds = schemas["cards.schema.json"]["$defs"]["card"]["properties"]["kind"]["enum"]
        import glob
        for path in glob.glob(os.path.join(protocol, "fixtures", "*.flow.json")):
            with open(path, encoding="utf-8") as handle:
                flow = json.load(handle)
            for card in flow["cards"]:
                for key in required:
                    self.assertIn(key, card, f"{os.path.basename(path)} {card['id']} lacks {key}")
                self.assertIn(card["kind"], kinds)
        status = schemas["results.schema.json"]["$defs"]["run_status"]["required"]
        for name in ("run_tiny_status.json", "run_map_status.json"):
            with open(os.path.join(protocol, "fixtures", name), encoding="utf-8") as handle:
                data = json.load(handle)
            for key in status:
                self.assertIn(key, data, f"{name} lacks {key}")

    def test_every_app_key_in_the_text_table(self):
        import glob
        import re
        from mpservice import texts
        table = texts.table()
        source = ""
        for p in glob.glob(os.path.join(support.SERVICE, "mpservice", "*.py")):
            with open(p, encoding="utf-8") as handle:
                source += handle.read()
        keys = set(re.findall(r'"key":\s*"([A-Za-z0-9_.:]+)"', source))
        keys |= set(re.findall(r'\bapp\("([A-Za-z0-9_.:]+)"', source))
        self.assertEqual(sorted(k for k in keys if k not in table), [])

    def test_every_method_listed_in_the_protocol_document(self):
        from mpservice import rpc
        path = os.path.join(os.path.dirname(support.SERVICE), "protocol", "PROTOCOL.md")
        if not os.path.isfile(path):
            self.skipTest("PROTOCOL.md not written yet")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        for method in rpc.METHODS:
            self.assertIn(f"`{method}`", text, method)


class Captures(unittest.TestCase):
    """How capture.py writes: catalog.examples compact, folders neutral."""

    def test_the_compact_catalog_loads_as_its_indented_twin(self):
        fixtures = os.path.join(os.path.dirname(support.SERVICE), "protocol", "fixtures")
        compact = support.load_json(os.path.join(fixtures, "examples", "catalog.examples.json"))
        twin = support.load_json(os.path.join(fixtures, "catalog_examples.json"))
        self.assertEqual(compact["response"]["result"], twin)
        with open(os.path.join(fixtures, "examples", "catalog.examples.json"), encoding="utf-8") as handle:
            self.assertEqual(handle.read().count("\n"), 1, "written compact, one line")

    def test_neutral_paths_in_every_separator_form(self):
        sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
        import capture
        places = (("D:/work/app/desktop", ("C:", "Multiphysics", "desktop")),
                  ("D:/work/app", ("C:", "Multiphysics")),
                  ("D:/home/someone", ("C:", "Users", "person")))
        said = ('"D:\\\\work\\\\app\\\\studies\\\\a.json" D:/work/app/desktop/x '
                'D:\\home\\someone\\runs d:/work/app2 D:/home/someone.else')
        self.assertEqual(capture.neutral_paths(said, places),
                         '"C:\\\\Multiphysics\\\\studies\\\\a.json" C:/Multiphysics/desktop/x '
                         'C:\\Users\\person\\runs d:/work/app2 D:/home/someone.else')

    def test_the_home_is_read_when_it_runs(self):
        """No folder of a machine is written in capture.py: its own three are found when it runs. Under a
        made-up home, a path there is written as the neutral home."""
        sys.path.insert(0, os.path.join(support.SERVICE, "tools"))
        import capture
        import tempfile
        home = tempfile.mkdtemp(prefix="mp_home_")
        saved = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE")}
        try:
            os.environ["HOME"] = os.environ["USERPROFILE"] = home
            said = json.dumps({"path": os.path.join(home, "Documents", "a.json")})
            self.assertEqual(json.loads(capture.neutral_paths(said))["path"].replace("\\", "/"),
                             "C:/Users/person/Documents/a.json")
            core = json.dumps({"path": os.path.join(capture.CORE, "studies", "b.json")})
            self.assertEqual(json.loads(capture.neutral_paths(core))["path"].replace("\\", "/"),
                             "C:/Multiphysics/studies/b.json")
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            os.rmdir(home)


if __name__ == "__main__":
    unittest.main()
