"""python -I -B -m mpservice  - the desktop service on stdin/stdout."""

import io
import sys

sys.dont_write_bytecode = True


def main(protocol=None):
    """`protocol`: the binary stream the answers go on; default this process's stdout. The launcher
    (launch.py) hands the service proper its own stream, so that no runtime here has the pipe as fd 1."""
    # One JSON object per line, UTF-8 both ways, whatever the console says.
    stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", newline="\n")
    stdout = io.TextIOWrapper(protocol or sys.stdout.buffer, encoding="utf-8", newline="\n",
                              write_through=True)
    sys.stdout = sys.stderr       # nothing else may print onto the protocol
    from .rpc import serve
    serve(stdin, stdout)


if __name__ == "__main__":
    main()
