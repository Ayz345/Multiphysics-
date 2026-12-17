"""Providers: what takes one step of the loop. Scripted stand-ins (no model)
and the hosted path (`claude.py`, started only when the person picked it);
see README.md "real providers" for what a real one must implement."""

from .base import Provider, Step, ToolCall, View

__all__ = ["Provider", "Step", "ToolCall", "View", "make"]


def make(name, set_path=None, replay_path=None, model=None, endpoint=None):
    if name == "claude":        # the hosted path: only when the person picked it
        from .claude import Claude
        return Claude(model)
    if name == "local":         # a model server on this computer: only when the person picked it
        from .ollama import Ollama
        return Ollama(model, endpoint)
    if name in ("perfect", "careless"):
        from .scripted import Scripted, load_set
        if not set_path:
            raise SystemExit(f"--set is needed for {name}")
        directions, library = load_set(set_path)
        return Scripted(directions, library, careless=(name == "careless"))
    if name == "replay":
        from .replay import Replay
        if not replay_path:
            raise SystemExit("--replay is needed for replay")
        return Replay.from_file(replay_path)
    raise SystemExit(f"unknown provider {name}")
