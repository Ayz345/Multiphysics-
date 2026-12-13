"""The helper process: the model loop on stdin/stdout (assistant/PROTOCOL.md).

    python -I -B desktop/assistant/helper_main.py --provider perfect --set <directives.json>
    python -I -B .../helper_main.py --provider replay --replay <steps.json>

    python -I -B .../helper_main.py --provider claude --model <name from settings>     (the hosted path)

The scripted providers touch no network and no key. The hosted path is the one
that does, and only when the person picked it. No disk but `--log` (types,
tool names, counts, timings) on any path.
"""

import argparse
import io
import json
import sys

from .log import Log
from .loop import Loop
from .providers import make


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mphelper")
    ap.add_argument("--provider", required=True, choices=["perfect", "careless", "replay", "claude", "local"])
    ap.add_argument("--set", help="the evaluation set (perfect, careless)")
    ap.add_argument("--replay", help="a JSON file of recorded steps (replay)")
    ap.add_argument("--model", help="the model's name, from settings (claude, local)")
    ap.add_argument("--endpoint", help="the local model server's address on this computer (local)")
    ap.add_argument("--log", help="the helper's own log file (no words of the person)")
    ap.add_argument("--max-steps", type=int, default=80)
    ap.add_argument("--refusal-limit", type=int, default=2)
    args = ap.parse_args(argv)
    reader = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", newline="\n")
    writer = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n", write_through=True)
    try:
        provider = make(args.provider, set_path=args.set, replay_path=args.replay, model=args.model,
                        endpoint=args.endpoint)
    except Exception as error:      # noqa: BLE001 - said by type only, never by its words
        # the hosted path's client library is not installed here, or the local server is not there / not
        # this computer / lacks the model (ImportError, ServerUnavailable, NotThisComputer, ModelMissing)
        writer.write(json.dumps({"type": "error", "code": "provider", "detail": type(error).__name__}) + "\n")
        raise SystemExit(3)
    Loop(provider, reader, writer, log=Log(args.log), max_steps=args.max_steps,
         refusal_limit=args.refusal_limit).serve()


if __name__ == "__main__":
    main()
