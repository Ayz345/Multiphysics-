"""HOST side (the app's shell later; the evaluation runner now): the service,
and the one guarded entry the assistant's calls go through.

`ServiceTools.apply(tool, input, text)` -> {ok, digest, refused, marks, opened, result}

The service engineer is adding `assistant.apply` (the locks inside the
service). Until it is there, `apply` composes today's methods: the locks
here (source on every number; `stated` re-read from the quote with
assistant.check_stated; materials through assistant.check_material;
`proposed` never for a heat-loss coefficient or a path; never the title or a
goal's question), then the card's own edit with `source`. It probes once for
`assistant.apply` and uses it when the service has it.

The helper never imports this module: it never talks to the service.
"""

import json
import os
import queue
import re
import subprocess
import sys
import threading

from .. import fields
from ..providers.translate import num_kind

SERVICE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), "service")
NEVER_PROPOSED = {"h", "path"}
NO_CATALOGUE = {"h"}
CARD = {"part": "system", "contact": "system", "effect": "effects", "study": "question", "goal": "question",
        "question": "model", "model": "model", "phenomenon": "model", "solver": "model", "link": "model"}


class RpcError(Exception):
    """The service's error by its codes only: its message can hold the person's words (a part's name)."""

    def __init__(self, error):
        error = error if isinstance(error, dict) else {}
        self.code = error.get("code")
        data = error.get("data") if isinstance(error.get("data"), dict) else {}
        self.data_code = data.get("code") if isinstance(data.get("code"), str) else None
        super().__init__(f"rpc error {self.code}" + (f" ({self.data_code})" if self.data_code else ""))


def scratch_env(root):
    """The service's roots, all under `root` (never the person's own folders)."""
    env = {"GEANT4APP_CATALOG": os.path.join(root, "catalog", "catalog.json"),
           "MPSERVICE_RUNS": os.path.join(root, "runs"), "MPSERVICE_CACHE": os.path.join(root, "cache"),
           "GEANT4APP_RUNS": os.path.join(root, "core_runs"), "MPSERVICE_WORKDIR": os.path.join(root, "work"),
           "PYTHONDONTWRITEBYTECODE": "1"}
    for key in ("MPSERVICE_RUNS", "MPSERVICE_CACHE", "GEANT4APP_RUNS", "MPSERVICE_WORKDIR"):
        os.makedirs(env[key], exist_ok=True)
    os.makedirs(os.path.dirname(env["GEANT4APP_CATALOG"]), exist_ok=True)
    return env


class InProcess:
    """The service in this process (the tests' way): set the roots BEFORE the first import."""

    def __init__(self, root):
        os.environ.update(scratch_env(root))
        sys.dont_write_bytecode = True
        if SERVICE_DIR not in sys.path:
            sys.path.insert(0, SERVICE_DIR)
        from mpservice import rpc
        self.rpc = rpc
        self.service = rpc.Service()
        self.n = 0

    def raw(self, method, params):
        self.n += 1
        return self.rpc.handle(self.service, {"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})

    def close(self):
        pass


class Subprocess:
    """The service as the shell starts it: `python -I -B mpservice_main.py`, JSON-RPC over stdio."""

    def __init__(self, root, timeout=300):
        env = dict(os.environ)
        env.update(scratch_env(root))
        self.proc = subprocess.Popen([sys.executable, "-I", "-B", os.path.join(SERVICE_DIR, "mpservice_main.py")],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     env=env, cwd=env["MPSERVICE_WORKDIR"])
        self.out = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        self.n = 0
        self.timeout = timeout

    def _pump(self):
        for line in self.proc.stdout:
            self.out.put(line)
        self.out.put(None)

    def raw(self, method, params):
        self.n += 1
        line = json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) + "\n"
        self.proc.stdin.write(line.encode("utf-8"))
        self.proc.stdin.flush()
        while True:
            got = self.out.get(timeout=self.timeout)
            if got is None:
                raise RpcError({"code": -1, "message": "service ended"})
            response = json.loads(got.decode("utf-8"))
            if response.get("id") == self.n:
                return response

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=20)
        except Exception:
            self.proc.kill()


class ServiceTools:
    def __init__(self, transport):
        self.t = transport
        self._has_apply = None
        self.trace = []          # (method, ok) of every guarded call, for the runner's record

    # -- plain calls -----------------------------------------------------------
    def raw(self, method, **params):
        return self.t.raw(method, params)

    def call(self, method, **params):
        response = self.t.raw(method, params)
        if "error" in response:
            raise RpcError(response["error"])
        return response["result"]

    def has_apply(self):
        if self._has_apply is None:
            response = self.t.raw("assistant.apply", {})
            self._has_apply = not ("error" in response and response["error"].get("code") == -32601)
        return self._has_apply

    def digest(self, card):
        return self.call("thought.digest", card=card)

    def digests(self):
        return {c: self.digest(c) for c in ("system", "effects", "question", "model")}

    # -- the guarded entry -------------------------------------------------------
    def apply(self, tool, input, text, turn=None, dry_run=False):
        input = dict(input or {})
        if self.has_apply() and tool not in fields.READ_TOOLS:
            params = {"tool": tool, "input": input, "text": text}
            if turn:
                params["turn"] = turn
            if dry_run:
                params["dry_run"] = True
            response = self.t.raw("assistant.apply", params)
            if "error" in response:
                return self._error(response["error"])
            r = response["result"]
            return {"ok": bool(r.get("ok")), "digest": r.get("digest"), "refused": r.get("refused"),
                    "marks": r.get("marks"), "opened": r.get("opened")}
        return self.apply_composed(tool, input, text, dry_run)

    def _error(self, error):
        data = error.get("data") or {}
        text = data.get("text") if isinstance(data.get("text"), dict) else {"text": error.get("message")}
        return {"ok": False, "refused": {"code": data.get("code") or f"rpc.{error.get('code')}",
                                         "text": (text or {}).get("text")}}

    def apply_composed(self, tool, input, text, dry_run=False):
        if tool in fields.READ_TOOLS:
            response = self.t.raw(tool, input)
            if "error" in response:
                return self._error(response["error"])
            return {"ok": True, "result": response["result"]}
        if tool not in fields.EDIT_TOOLS:
            return refusal("lock.tool.unknown", "This tool is not one of the card edits.")
        if tool == "study.set_sentence":
            return refusal("assistant.never.sentence", "The title and a goal's question are the person's own words.",
                           "sentence/text")
        lock = self.locks(tool, input, text)
        if lock:
            return lock
        params = {k: v for k, v in input.items() if k != "quotes"}
        if not params.get("source") and not params.get("sources"):
            params["source"] = "stated"       # a word the person named (a part, a quantity): their own
        if dry_run:
            params["dry_run"] = True
        response = self.t.raw(tool, params)
        if "error" in response:
            return self._error(response["error"])
        reply = response["result"]
        card = CARD.get(tool.split(".", 1)[0], "system")
        refused = reply.get("refused")
        out = {"ok": not refused, "refused": None, "digest": self.digest(card),
               "opened": ((reply.get("card") or {}).get("open") or {}).get("row")}
        if refused:
            t = refused.get("text")
            out["refused"] = {"code": refused.get("code") or "thought.refused", "row": refused.get("row"),
                              "text": t.get("text") if isinstance(t, dict) else t}
        if reply.get("consequences"):
            c = reply["consequences"]
            out["consequences"] = [x.get("text") if isinstance(x, dict) else x for x in c.get("items") or []]
        return out

    # -- the locks -------------------------------------------------------------------
    def locks(self, tool, input, text):
        for path, value in fields.written(tool, input):
            fid = path.rsplit("/", 1)[-1].split(":")[-1]
            source = fields.source_of(input, path)
            numbers = numeric_leaves(fid, value)
            is_material = fid == "material"
            if source == "proposed" and fid in NEVER_PROPOSED:
                return refusal("lock.proposed.not_allowed", "This value is never proposed: the person gives it.",
                               path)
            if source == "catalogue" and numbers and not is_material and not catalogue_may_hold(path, fid):
                # a size, a time, a limit, a heat-loss coefficient...: no catalogue entry holds the study's own
                return refusal("lock.catalogue.none", "No catalogue entry holds this value: say it is proposed "
                                                      "(with its origin) or ask the person.", path)
            if (numbers or is_material) and not source:
                return refusal("lock.source.missing", "Every number the assistant writes carries a source.", path)
            if source != "stated":
                continue
            quote = fields.quote_of(input, path)
            if is_material:
                bad = self.check_material(value, quote, text, path)
                if bad:
                    return bad
                continue
            for sub, number, unit, kind in numbers:
                if unit is None:          # a size or a position: its unit is the edit's own
                    holder = input.get("changes") if isinstance(input.get("changes"), dict) else input
                    unit = holder.get("pos_unit" if fid == "position" else "unit") or "cm"
                if not quote:
                    return refusal("lock.stated.no_quote", "A stated value needs the person's words it comes from.",
                                   path)
                got = stated_reads(self, text, quote, number, unit, kind)
                if not got.get("quoted"):
                    return refusal("lock.stated.not_quoted", "These words are not in what the person wrote.", path)
                if not got.get("matches"):
                    why = got.get("why") or "unread"
                    code = "lock.stated.differs" if why == "differs" else "lock.stated.unread"
                    out = refusal(code, f"The person's words do not say this value ({why}).", path)
                    out["refused"]["why"] = why
                    return out
        return None

    def check_material(self, choice, quote, text, path):
        choice = choice if isinstance(choice, dict) else {}
        if not quote:
            return refusal("lock.stated.no_quote", "A stated material needs the person's words it comes from.", path)
        if choice.get("source") == "custom":
            # a recipe: every number of it must be in the quoted words, and the quote in the text
            got = self.call("assistant.check_material", text=text, quote=quote)
            if not got.get("quoted"):
                return refusal("lock.stated.not_quoted", "These words are not in what the person wrote.", path)
            folded = quote.replace(",", ".")
            comps = choice.get("components") or []
            for _name, amount in (comps if len(comps) > 1 else []):    # one substance: no ratio to read
                shown = f"{amount:g}" if isinstance(amount, (int, float)) else str(amount)
                if shown not in folded:
                    return refusal("lock.stated.unread", "The recipe's numbers are not all in the person's words.",
                                   path)
            return None
        got = self.call("assistant.check_material", text=text, quote=quote, material_id=choice.get("name"))
        if not got.get("quoted"):
            return refusal("lock.stated.not_quoted", "These words are not in what the person wrote.", path)
        if got.get("status") != "stated":
            out = refusal("lock.material.ask", "These words do not name this one library material: ask, or "
                                               "propose one of the candidates.", path)
            out["refused"]["candidates"] = got.get("candidates") or []
            out["refused"]["why"] = got.get("why")
            return out
        return None


def stated_reads(tools, text, quote, number, unit, kind):
    """assistant.check_stated, plus one rule of this adapter: a cube's one length ("10 cm'lik bir küp",
    "a 5 cm cube") states all three sides when the quote reads that one length."""
    got = tools.call("assistant.check_stated", text=text, quote=quote, value=number, unit=unit, kind=kind)
    if kind == "size" and isinstance(number, dict) and not got.get("matches") and got.get("why") != "differs":
        sides = set(number.values())
        if len(sides) == 1 and re.search(r"\b(küp|kübik|cube|cubic)", quote, re.IGNORECASE):
            again = tools.call("assistant.check_stated", text=text, quote=quote, value=sides.pop(), unit=unit,
                               kind="length")
            if again.get("matches"):
                again["by"] = "cube rule (mphelper adapter) + " + str(again.get("by"))
                return again
    return got


def refusal(code, text, field=None):
    out = {"ok": False, "refused": {"code": code, "text": text}}
    if field:
        out["refused"]["field"] = field
    return out


# where a `catalogue` number can come from: a method's or solver's parameter left at the catalogue's value, a
# load's typical value picked as such, water's heat capacity (protocol_assistant.md "Source marks")
CATALOGUE_AMOUNTS = {"power", "rate", "flux", "pressure", "current", "stress", "force", "strain_rate", "cp", "dose"}


def catalogue_may_hold(path, fid):
    row = path.split("/", 1)[0]
    if row.startswith(("phenomenon:", "solver:", "links")):
        return True
    return row.startswith("effect:") and fid in CATALOGUE_AMOUNTS


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def numeric_leaves(fid, value, unit=None, depth=0):
    """[(sub, number, unit, check kind)] for EVERY number a written value holds: inside dicts and lists too
    (layers' thicknesses, a vary range, a repeat, a table's points), so none of them passes unchecked. A
    unit of None means the edit's own (a size's `unit`, a position's `pos_unit`)."""
    if value is None or isinstance(value, bool) or depth > 8:
        return []
    if _num(value):
        u = unit or ""
        return [(fid, value, u, num_kind(u, fid) if u else "")]
    if isinstance(value, list):
        out = []
        for i, v in enumerate(value):
            out += numeric_leaves(f"{fid}[{i}]", v, unit, depth + 1)
        return out
    if not isinstance(value, dict):
        return []
    if fid == "size" and depth == 0:
        dims = {k: v for k, v in value.items() if _num(v)}
        if set(dims) == {"x", "y", "z"} and len(dims) == len(value):
            return [(fid, dims, None, "size")]
        return [(f"size.{k}", v, None, "length") for k, v in dims.items()] + [
            leaf for k, v in value.items() if not _num(v) for leaf in numeric_leaves(f"size.{k}", v, None, depth + 1)]
    if fid == "position" and depth == 0:
        return [(f"position.{k}", v, None, "length") for k, v in value.items() if _num(v)] + [
            leaf for k, v in value.items() if not _num(v)
            for leaf in numeric_leaves(f"position.{k}", v, None, depth + 1)]
    own = value.get("unit") if isinstance(value.get("unit"), str) else unit
    if _num(value.get("value")):
        u = own or ""
        out = [(fid, value["value"], u, num_kind(u, fid))]
        rest = {k: v for k, v in value.items() if k not in ("value", "unit")}
    else:
        out, rest = [], value
    for k, v in rest.items():
        out += numeric_leaves(str(k), v, own, depth + 1)
    return out
