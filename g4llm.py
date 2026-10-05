"""
g4llm.py - talking to a language model running on this machine.

The interview asks a lot of small questions whose answers a user often already
has in one paragraph of prose: what the thing is, what it is made of, what they
are worried about. This module is the pipe that lets a local model read that
paragraph. It knows nothing about studies, bodies or physics - it sends
messages, insists on JSON coming back, and gives up loudly rather than quietly.

Local only, deliberately. Two server shapes cover nearly everything anyone runs
on their own machine:

    ollama      POST /api/chat        Ollama's own protocol
    openai      POST /v1/chat/...     llama.cpp, LM Studio, vLLM, TGI, LocalAI

Both are spoken with `urllib`. There is no third-party dependency here and
nothing is written or contacted on import, which is the same rule the rest of
the app follows - a machine with no model installed opens the app exactly as
before and only finds out when it asks.


Getting JSON out of a small model
---------------------------------
The whole point of this pipe is structured output, and a 7B model is bad at it
in three specific, predictable ways: it wraps the object in a ```json fence, it
narrates before and after it, and a reasoning model emits a <think> block first.
So the server is asked for JSON in whatever way it supports - Ollama's `format`
takes a whole JSON schema, OpenAI's `response_format` takes at least
`json_object` - and then `extract_json` cleans up after it anyway. Belt and
braces, because the failure is not rare enough to treat as an error.

What is not tolerated is a *wrong* answer. Nothing here checks that a model's
JSON means anything; that is g4autofill's job, and it is the more important
half. This module's contract stops at "well-formed JSON came back".
"""

import http.client
import json
import os
import ipaddress
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

MODULE_VERSION = 1

# Beside the app, like detector_config.json - one machine, one set of settings.
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "llm_config.json")

# Local servers worth looking for, and what they call themselves. Ordered by how
# likely a given port is to be the one the user actually meant.
KNOWN_SERVERS = [
    ("ollama", "http://127.0.0.1:11434", "Ollama"),
    ("openai", "http://127.0.0.1:1234/v1", "LM Studio"),
    ("openai", "http://127.0.0.1:8080/v1", "llama.cpp server"),
    ("openai", "http://127.0.0.1:8000/v1", "vLLM or TGI"),
    ("openai", "http://127.0.0.1:5000/v1", "text-generation-webui"),
    ("openai", "http://127.0.0.1:4891/v1", "GPT4All"),
]

PROVIDERS = ["ollama", "openai"]


class LLMError(Exception):
    """Anything that stops an answer coming back, phrased for a dialog.

    `status` is the HTTP status where the server answered with one, so a
    caller reads what it was rather than searching the words for it (F9)."""

    def __init__(self, message="", status=None):
        super().__init__(message)
        self.status = status


# The statuses that mean "this request's shape was not accepted": the only
# ones a simpler `format` can help with. A refused key (401, 403), a missing
# model or path (404), a busy server (429) are the same answer three times.
FORMAT_REFUSED = (400, 422)


class Cancelled(LLMError):
    """The user stopped it. Distinct so a caller can stay quiet about it."""


def is_local_url(url):
    """True only for a server on this computer."""
    try:
        host = urllib.parse.urlparse(url).hostname
        if host == "localhost":
            return True
        return bool(host and ipaddress.ip_address(host).is_loopback)
    except ValueError:
        return False


# ===========================================================================
# Settings
# ===========================================================================

class Settings:
    """Where the model lives and how it is to be asked."""

    FIELDS = ("provider", "base_url", "model", "temperature", "timeout",
              "num_ctx", "api_key")

    def __init__(self, provider="ollama", base_url="http://127.0.0.1:11434",
                 model="", temperature=0.1, timeout=180, num_ctx=8192,
                 api_key=""):
        self.provider = provider if provider in PROVIDERS else "ollama"
        self.base_url = base_url
        self.model = model
        # Low by default and low on purpose: this is an extraction task, and a
        # creative temperature here shows up as invented body names.
        self.temperature = float(temperature)
        self.timeout = float(timeout)
        self.num_ctx = int(num_ctx)
        self.api_key = api_key

    def to_dict(self):
        return {f: getattr(self, f) for f in self.FIELDS}

    @classmethod
    def from_dict(cls, data):
        return cls(**{f: data[f] for f in cls.FIELDS if f in (data or {})})

    def copy(self):
        return Settings.from_dict(self.to_dict())

    def describe(self):
        return f"{self.model or 'no model'} on {self.base_url}"

    def __repr__(self):
        return f"<Settings {self.provider}:{self.describe()}>"


def load_settings(path=None):
    """Whatever was configured last, or a first-run default."""
    try:
        with open(path or CONFIG_PATH, encoding="utf-8") as fh:
            return Settings.from_dict(json.load(fh))
    except (OSError, ValueError, TypeError):
        return Settings()


def save_settings(settings, path=None):
    target = path or CONFIG_PATH
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(settings.to_dict(), fh, indent=2)
    return target


# ===========================================================================
# The wire
# ===========================================================================

def _url(base, suffix):
    return base.rstrip("/") + suffix


def _request(url, payload=None, timeout=30.0, api_key="", method=None,
             cancel=None):
    """
    One HTTP call, with the server's own error text preserved.

    With `cancel`, the call is made on a worker thread and Stop is looked at
    every tenth of a second, so it is answered while the answer is still on
    its way (F8) - not when it arrives. The server is not told: a local model
    may finish generating, and that answer is dropped when it comes. An
    answer from the model is therefore asked with `_stream`, not here.
    """
    if cancel is None:
        return _request_now(url, payload, timeout, api_key, method)
    box = {}

    def work():
        try:
            box["value"] = _request_now(url, payload, timeout, api_key, method)
        except BaseException as e:            # carried to the caller as is
            box["error"] = e

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    while worker.is_alive():
        worker.join(0.1)
        if worker.is_alive() and cancel():
            raise Cancelled("stopped while the model was answering; the server "
                            "may finish its answer, which is dropped.")
    if "error" in box:
        raise box["error"]
    return box["value"]


def _request_now(url, payload=None, timeout=30.0, api_key="", method=None):
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=method or ("POST" if data else "GET"))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:400]
        except Exception:
            pass
        raise LLMError(f"the server answered {e.code} {e.reason}"
                       + (f": {detail}" if detail.strip() else ""),
                       status=e.code) from None
    except urllib.error.URLError as e:
        raise LLMError(f"could not reach {url}: {e.reason}") from None
    except OSError as e:
        raise LLMError(f"could not reach {url}: {e}") from None
    try:
        return json.loads(body)
    except ValueError:
        raise LLMError(f"{url} did not answer with JSON: {body[:200]}") from None


def _stream(url, payload, timeout=30.0, api_key="", cancel=None,
            provider="ollama"):
    """
    One exchange with the model, asked as a stream and returned in the shape
    a plain request returns - so what is stored, replayed and read of it is
    unchanged.

    Why a stream: Stop, or the per-call timeout, closes the connection, and a
    closed stream is how a local server learns to stop generating. Measured
    on Ollama (stop_probe.log): a plain request dropped at 1 s kept it busy
    about 90 s, so the next ask waited behind an answer nobody would read; a
    closed stream, 0.2 s. The timeout is on the whole answer, as it was when
    the answer came in one piece.

    A stream that does not end the way its provider ends one - no last chunk,
    a chunk that is not JSON, the server's own error, the connection lost -
    is an LLMError naming which: never a shorter answer taken for a whole
    one. A server that ignores `stream` and answers whole is read whole.
    """
    parts = urllib.parse.urlsplit(url)
    kind = (http.client.HTTPSConnection if parts.scheme == "https"
            else http.client.HTTPConnection)
    conn = kind(parts.hostname, parts.port, timeout=timeout)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    body = json.dumps(dict(payload, stream=True)).encode("utf-8")
    headers = {"Content-Type": "application/json",
               "Accept": "application/x-ndjson, text/event-stream, "
                         "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    box = {}

    def work():
        try:
            box["value"] = _read_stream(conn, path, body, headers, url,
                                        provider, box)
        except BaseException as e:            # carried to the caller as is
            box["error"] = e
        finally:
            conn.close()

    worker = threading.Thread(target=work, daemon=True)
    asked = time.monotonic()
    worker.start()
    while worker.is_alive():
        worker.join(0.1)
        if not worker.is_alive():
            break
        if cancel is not None and cancel():
            _hang_up(conn, box)
            raise Cancelled("stopped while the model was answering; the "
                            "connection to the server was closed.")
        if time.monotonic() - asked > timeout:
            _hang_up(conn, box)
            raise LLMError(f"no whole answer came from {url} within "
                           f"{timeout:g} s (the per-call timeout); the "
                           f"connection was closed.")
    if "error" in box:
        raise box["error"]
    return box["value"]


def _hang_up(conn, box):
    """Close a stream from outside the thread reading it: the read in
    progress ends at once, and the server sees the connection go."""
    box["hung_up"] = True
    sock = conn.sock
    if sock is not None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    try:
        conn.close()
    except Exception:
        pass


def _read_stream(conn, path, body, headers, url, provider, box):
    try:
        conn.request("POST", path, body, headers)
        response = conn.getresponse()
    except (OSError, http.client.HTTPException) as e:
        raise LLMError(f"could not reach {url}: {e}") from None
    if response.status >= 400:
        detail = ""
        try:
            detail = response.read().decode("utf-8", "replace")[:400]
        except Exception:
            pass
        raise LLMError(f"the server answered {response.status} "
                       f"{response.reason}"
                       + (f": {detail}" if detail.strip() else ""),
                       status=response.status)
    kind = (response.getheader("Content-Type") or "").lower()
    try:
        if "ndjson" not in kind and "event-stream" not in kind:
            text = response.read().decode("utf-8", "replace")
            try:
                return json.loads(text)
            except ValueError:
                raise LLMError(f"{url} did not answer with JSON: "
                               f"{text[:200]}") from None
        lines = _lines(response, box)
        return (_openai_stream(lines) if provider == "openai"
                else _ollama_stream(lines))
    except (OSError, http.client.HTTPException) as e:
        raise LLMError(f"the connection to {url} was lost mid-answer "
                       f"({type(e).__name__}: {e}); what had arrived is not "
                       f"taken as an answer.") from None


def _lines(response, box):
    while not box.get("hung_up"):
        raw = response.readline()
        if not raw:
            # A connection reset raises; one closed quietly mid-body reads
            # as an end. http.client clears `chunk_left` only on a chunked
            # body's own last chunk, so a number left there is a body cut
            # short. That only names it: without it the provider's missing
            # last chunk refuses the answer all the same.
            if response.chunked and getattr(response, "chunk_left",
                                            None) is not None:
                raise http.client.IncompleteRead(b"")
            return
        yield raw.decode("utf-8", "replace")


_NO_END = ("the answer ended without its last chunk, so it may be cut short; "
           "it is not taken as a whole answer.")


def _malformed(number, line):
    return LLMError(f"chunk {number} of the answer was not JSON of the "
                    f"expected shape ({line.strip()[:120]!r}); the answer is "
                    f"not taken.")


def _ollama_stream(lines):
    """Ollama's NDJSON: one object a line, the last with "done": true."""
    text = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            chunk = json.loads(line)
        except ValueError:
            raise _malformed(number, line) from None
        if not isinstance(chunk, dict):
            raise _malformed(number, line)
        if chunk.get("error"):
            raise LLMError(f"the server stopped the answer with an error: "
                           f"{chunk['error']}")
        message = chunk.get("message") or {}
        piece = message.get("content") if isinstance(message, dict) else 0
        if piece is not None and not isinstance(piece, str):
            raise _malformed(number, line)
        text.append(piece or "")
        if chunk.get("done") is True:
            return {"message": {"role": "assistant", "content": "".join(text)},
                    "done": True, "done_reason": chunk.get("done_reason")}
    raise LLMError(_NO_END)


def _openai_stream(lines):
    """Server events: "data: {...}" lines, ended by "data: [DONE]". A server
    that ends after its finish_reason without the [DONE] line has still sent
    its last chunk."""
    text, finished, number = [], None, 0
    for line in lines:
        line = line.rstrip("\r\n")
        if not line.startswith("data:"):
            continue                    # blank separators, comments, event:
        data = line[5:].strip()
        number += 1
        if data == "[DONE]":
            if finished is None and not text:
                raise LLMError(_NO_END)
            return _openai_whole(text, finished)
        try:
            chunk = json.loads(data)
        except ValueError:
            raise _malformed(number, data) from None
        if not isinstance(chunk, dict):
            raise _malformed(number, data)
        if chunk.get("error"):
            raise LLMError(f"the server stopped the answer with an error: "
                           f"{chunk['error']}")
        choices = chunk.get("choices") or []
        if not choices:
            continue
        first = choices[0]
        if not isinstance(first, dict):
            raise _malformed(number, data)
        delta = first.get("delta") or {}
        piece = delta.get("content") if isinstance(delta, dict) else 0
        if piece is not None and not isinstance(piece, str):
            raise _malformed(number, data)
        text.append(piece or "")
        finished = first.get("finish_reason") or finished
    if finished:
        return _openai_whole(text, finished)
    raise LLMError(_NO_END)


def _openai_whole(text, finished):
    return {"choices": [{"message": {"role": "assistant",
                                     "content": "".join(text)},
                         "finish_reason": finished}]}


class Client:
    """One configured model, asked one question at a time."""

    def __init__(self, settings=None):
        self.settings = settings or load_settings()
        self._rung = 0          # how much structure this server would accept

    # -- what is there -------------------------------------------------------
    def models(self):
        """The model names this server will accept, newest-looking first."""
        s = self.settings
        if not is_local_url(s.base_url):
            raise LLMError(
                "the model address must be localhost or a loopback address; "
                "interview text is never sent off this computer.")
        if s.provider == "ollama":
            data = _request(_url(s.base_url, "/api/tags"),
                            timeout=min(s.timeout, 15.0), api_key=s.api_key)
            return [m.get("name", "") for m in data.get("models", [])
                    if m.get("name")]
        data = _request(_url(s.base_url, "/models"),
                        timeout=min(s.timeout, 15.0), api_key=s.api_key)
        return [m.get("id", "") for m in data.get("data", []) if m.get("id")]

    def check(self):
        """Is this settings block usable? Returns a sentence either way."""
        try:
            names = self.models()
        except LLMError as e:
            return False, str(e)
        if not names:
            return False, "the server is up but has no models loaded."
        if self.settings.model and self.settings.model not in names:
            # Not fatal: some servers accept a name they do not advertise.
            return True, (f"reached it, but it does not list "
                          f"{self.settings.model!r}. {len(names)} model(s) "
                          f"offered: {', '.join(names[:4])}")
        return True, f"reached it - {len(names)} model(s), using " \
                     f"{self.settings.model or names[0]}."

    # -- asking --------------------------------------------------------------
    def chat(self, messages, schema=None, temperature=None, cancel=None):
        """
        One exchange, returning the assistant's text.

        `schema` is a JSON schema the answer must match. Where the server can
        enforce it, it does; where it can only manage "some JSON", it gets that
        instead and the schema is still spelled out in the prompt by the caller.
        """
        if cancel is not None and cancel():
            raise Cancelled("stopped before asking.")
        s = self.settings
        if not is_local_url(s.base_url):
            raise LLMError(
                "the model address must be localhost or a loopback address; "
                "interview text is never sent off this computer.")
        if not s.model:
            raise LLMError("no model has been chosen yet.")
        temperature = s.temperature if temperature is None else temperature

        if s.provider == "ollama":
            base = {
                "model": s.model,
                "messages": messages,
                "stream": True,
                "options": {"temperature": temperature, "num_ctx": s.num_ctx},
            }
            data = self._with_fallback(
                _url(s.base_url, "/api/chat"), base, "format",
                self._format_ladder(schema), cancel)
            text = (data.get("message") or {}).get("content", "")
        else:
            base = {
                "model": s.model,
                "messages": messages,
                "stream": True,
                "temperature": temperature,
            }
            data = self._with_fallback(
                _url(s.base_url, "/chat/completions"), base, "response_format",
                self._response_format_ladder(schema), cancel)
            choices = data.get("choices") or []
            if not choices:
                raise LLMError("the server returned no completion.")
            text = (choices[0].get("message") or {}).get("content", "")

        if cancel is not None and cancel():
            raise Cancelled("stopped after asking.")
        if not (text or "").strip():
            raise LLMError("the model returned nothing.")
        return text

    # -- asking for structure, from a server that may not offer it -----------
    #
    # Constrained decoding is worth a great deal here and is the thing least
    # consistently implemented. Ollama took a whole schema only from 0.5;
    # llama.cpp's server has spoken `json_object` for longer than it has spoken
    # `json_schema`, and some builds answer 400 rather than ignoring what they
    # do not know. So each shape is tried in turn, best first, and a rejection
    # is treated as "not supported here" rather than as a failure - the schema
    # is spelled out in the prompt as well, which is what makes that safe.

    @staticmethod
    def _format_ladder(schema):
        if schema is None:
            return [None]
        return [schema, "json", None]

    @staticmethod
    def _response_format_ladder(schema):
        if schema is None:
            return [None]
        return [{"type": "json_schema",
                 "json_schema": {"name": "answer", "strict": False,
                                 "schema": schema}},
                {"type": "json_object"},
                None]

    def _with_fallback(self, url, base, key, ladder, cancel=None):
        # Where the ladder got to last time. A study is four calls, and a
        # server that refused a schema on the first one will refuse it on the
        # other three: remembering that is three wasted round trips saved, and
        # on a laptop those are not free.
        start = self._rung if len(ladder) > 1 else 0
        last = None
        for index in range(start, len(ladder)):
            if index > start and cancel is not None and cancel():
                raise Cancelled("stopped between attempts.")
            payload = dict(base)
            if ladder[index] is not None:
                payload[key] = ladder[index]
            try:
                answer = _stream(url, payload, timeout=self.settings.timeout,
                                 api_key=self.settings.api_key, cancel=cancel,
                                 provider=self.settings.provider)
                if len(ladder) > 1:
                    self._rung = index
                return answer
            except LLMError as e:
                last = e
                # Only a rejection of the request's shape is worth stepping
                # down for. A timeout, a dead socket, a refused key, a missing
                # model or a busy server means trying a simpler `format` three
                # times over, which helps nobody (F9).
                if index + 1 >= len(ladder) or e.status not in FORMAT_REFUSED:
                    raise
        raise last

    def chat_json(self, messages, schema=None, temperature=None, cancel=None,
                  retries=1, log=None):
        """
        `chat`, but the answer has to parse.

        A failed parse is retried with the broken text and the parser's
        complaint handed back to the model, which is worth far more than
        another blind attempt: small models correct a named mistake reliably
        and repeat an unnamed one just as reliably.
        """
        history = list(messages)
        last = ""
        for attempt in range(retries + 1):
            text = self.chat(history, schema=schema, temperature=temperature,
                             cancel=cancel)
            last = text
            try:
                data = extract_json(text)
                # A server given the schema may still not keep to it, and one
                # that refused it never saw it as a schema: the shape is
                # checked here, and a wrong one asked again with what was
                # wrong named - once, on the same budget as a parse (F5).
                problems = (check_schema(data, schema)[1]
                            if schema is not None else [])
                if not problems or attempt >= retries:
                    return data
                if log:
                    log(f"The answer did not have the shape asked for "
                        f"({problems[0]}). Asking again.")
                history = history + [
                    {"role": "assistant", "content": text[:4000]},
                    {"role": "user",
                     "content": "That JSON does not have the shape asked "
                                "for: " + "; ".join(problems[:6])
                                + ". Reply again with the JSON object only, "
                                  "in the shape asked for."},
                ]
                continue
            except ValueError as e:
                if attempt >= retries:
                    break
                if log:
                    log(f"The answer did not parse ({e}). Asking again.")
                history = history + [
                    {"role": "assistant", "content": text[:4000]},
                    {"role": "user",
                     "content": f"That was not valid JSON ({e}). Reply again "
                                f"with the JSON object only - no prose, no "
                                f"code fence, no commentary."},
                ]
        raise LLMError("the model would not produce valid JSON. It last said:\n"
                       + last[:600])


# ===========================================================================
# Holding an answer to its shape
# ===========================================================================

DROP = object()       # what check_schema returns for a value that cannot stay


def _kind(value):
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, dict):
        return "an object"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, str):
        return "text"
    if isinstance(value, (int, float)):
        return "a number"
    return type(value).__name__


def check_schema(value, schema, path=""):
    """
    (what of `value` fits `schema`, [each problem, named by its field]).

    The subset of JSON schema the planner writes - object, array, string,
    number, integer - and only where a value cannot be used as it stands
    (F5): a container of the wrong kind, an item that is not what the list
    holds, a list or an object where text or a number was asked. A number or
    a duration written as text passes, since its reader parses it ("40
    years"), and a null is an omitted field. Text where a list of text was
    asked is read as a list of one, and said. Keys the schema does not name
    pass through untouched: nothing reads them. Enums are left to the
    caller, which snaps a near miss and says so.
    """
    if not isinstance(schema, dict):
        return value, []
    label = path or "the answer"
    kind = schema.get("type")
    if value is None:
        return DROP, []
    if kind == "object":
        if not isinstance(value, dict):
            return DROP, [f"{label}: expected an object, got {_kind(value)}"]
        out, problems = {}, []
        props = schema.get("properties") or {}
        for key, item in value.items():
            if key not in props:
                out[key] = item
                continue
            clean, found = check_schema(item, props[key],
                                        f"{path}.{key}" if path else key)
            problems += found
            if clean is not DROP:
                out[key] = clean
        return out, problems
    if kind == "array":
        items = schema.get("items")
        if isinstance(value, str) and isinstance(items, dict) \
                and items.get("type") == "string":
            return [value], [f"{label}: expected a list, got text - read as "
                             f"[{value!r}]"]
        if not isinstance(value, list):
            return DROP, [f"{label}: expected a list, got {_kind(value)}"]
        out, problems = [], []
        for index, item in enumerate(value):
            clean, found = check_schema(item, items, f"{label}[{index}]")
            problems += found
            if clean is not DROP:
                out.append(clean)
        return out, problems
    if kind == "string":
        if isinstance(value, (bool, list, dict)):
            return DROP, [f"{label}: expected text, got {_kind(value)}"]
        return value, []
    if kind in ("number", "integer"):
        if isinstance(value, (bool, list, dict)):
            return DROP, [f"{label}: expected a number, got {_kind(value)}"]
        return value, []
    return value, []


# ===========================================================================
# Finding a server
# ===========================================================================

class Found:
    """A local server that answered, and what it has."""

    def __init__(self, provider, base_url, label, models):
        self.provider = provider
        self.base_url = base_url
        self.label = label
        self.models = list(models)

    def settings(self, model=None):
        return Settings(provider=self.provider, base_url=self.base_url,
                        model=model or (self.models[0] if self.models else ""))

    def describe(self):
        return (f"{self.label} at {self.base_url} - "
                + (", ".join(self.models[:6]) if self.models
                   else "no models loaded"))


def discover(timeout=1.5, extra=()):
    """
    Every local server that answers, with its model list.

    Deliberately quick and quiet: a machine running nothing should spend about a
    second finding that out, and say so plainly rather than raising.
    """
    # Every address at once: a port nobody listens on can take the whole
    # timeout to say so, and six of those one after another were 7.5 s (F8).
    servers = list(KNOWN_SERVERS) + list(extra)
    answers = [None] * len(servers)

    def probe(index, provider, base_url, label):
        try:
            models = Client(Settings(provider=provider, base_url=base_url,
                                     timeout=timeout)).models()
        except LLMError:
            return
        answers[index] = Found(provider, base_url, label, models)

    workers = [threading.Thread(target=probe, args=(index,) + tuple(server),
                                daemon=True)
               for index, server in enumerate(servers)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout + 1.0)
    return [found for found in answers if found is not None]


# ===========================================================================
# Prising JSON out of prose
# ===========================================================================

def strip_reasoning(text):
    """Drop the <think>...</think> preamble reasoning models emit."""
    out = text
    for open_tag, close_tag in (("<think>", "</think>"),
                                ("<thinking>", "</thinking>"),
                                ("<reasoning>", "</reasoning>")):
        while True:
            start = out.find(open_tag)
            if start < 0:
                break
            end = out.find(close_tag, start)
            if end < 0:
                # An unterminated block means everything after it is reasoning.
                out = out[:start]
                break
            out = out[:start] + out[end + len(close_tag):]
    return out


def _balanced(text, start):
    """The end index of the JSON value opening at `start`, or -1."""
    opener = text[start]
    closer = {"{": "}", "[": "]"}[opener]
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return index
    return -1


def _drop_trailing_commas(text):
    """`{"a": 1,}` is the single most common thing a small model gets wrong."""
    out = []
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if in_string:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            out.append(char)
            continue
        if char == ",":
            rest = text[index + 1:]
            stripped = rest.lstrip()
            if stripped[:1] in ("}", "]"):
                continue                     # a comma before a closer
        out.append(char)
    return "".join(out)


def extract_json(text):
    """
    The first JSON object or array in whatever the model said.

    Raises ValueError with a readable reason, which `chat_json` hands straight
    back to the model.
    """
    if not text or not text.strip():
        raise ValueError("empty answer")
    cleaned = strip_reasoning(text).strip()

    # A fenced block, if there is one: models put the real answer inside it.
    if "```" in cleaned:
        chunks = cleaned.split("```")
        for chunk in chunks[1:]:
            body = chunk.split("\n", 1)[1] if "\n" in chunk else chunk
            body = body.strip()
            if body[:1] in ("{", "["):
                cleaned = body
                break

    for attempt in (cleaned, _drop_trailing_commas(cleaned)):
        try:
            return json.loads(attempt)
        except ValueError:
            pass

    start = min([i for i in (cleaned.find("{"), cleaned.find("[")) if i >= 0]
                or [-1])
    if start < 0:
        raise ValueError("no JSON object in the answer")
    end = _balanced(cleaned, start)
    if end < 0:
        raise ValueError("the JSON object is unterminated - it was cut short")
    body = cleaned[start:end + 1]
    for attempt in (body, _drop_trailing_commas(body)):
        try:
            return json.loads(attempt)
        except ValueError as e:
            problem = e
    raise ValueError(str(problem))
