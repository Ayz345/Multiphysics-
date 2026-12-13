"""The service's launcher: the protocol pipe never sits on any runtime's fd 1 in the service proper.

On Windows the shell starts mpservice_main.py with stdin and stdout as pipes. That process does no
work: it starts the service proper as a child whose stdout IS stderr from birth, and hands it the
protocol pipe as one inherited handle, named on its command line.

Why: native code prints on its own runtime's fd 1. gmsh-4.15.dll's runtime is msvcrt.dll, and
OpenCASCADE's STEP writer prints its transfer statistics there even under General.Terminal 0 - a BREP in
mm or cm is written as STEP inside the service (g4cad._restated). Measured 3 Dec: 42 such lines between
the answers. Repointing fd 1 inside the process (dup2) does not reach msvcrt.dll's own table, which then
writes on a closed handle; a process whose fd 1 is stderr from its start has no such table.

The child ends with this process two ways: a job object that kills it when this process goes, however
it goes, and stdin's EOF, as before. Its own children (run workers, the CAD child) break away from the
job silently: a run outlives the app.

Elsewhere than Windows, and when stdout is not a pipe (someone typing at a console), the service runs
here, in this process, as it always did.
"""

import io
import os
import subprocess
import sys

FLAG = "--protocol-handle"
CREATE_NO_WINDOW = 0x08000000
FILE_TYPE_PIPE = 3
JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK = 0x00001000
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9


def start():
    """mpservice_main.py's one call."""
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == FLAG:
        _service_proper(int(args[1]))
        return
    if os.name != "nt" or not _stdout_is_pipe():
        from .__main__ import main
        main()
        return
    sys.exit(_launcher())


def _kernel32():
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetFileType.argtypes = [wintypes.HANDLE]
    k32.GetFileType.restype = wintypes.DWORD
    k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.SetInformationJobObject.restype = wintypes.BOOL
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k32.AssignProcessToJobObject.restype = wintypes.BOOL
    return k32


def _stdout_is_pipe():
    import msvcrt
    try:
        handle = msvcrt.get_osfhandle(1)
    except OSError:
        return False
    return _kernel32().GetFileType(handle) == FILE_TYPE_PIPE


def _job():
    """A job that kills what is in it when its last handle closes - this process's, at its end."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Counters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in
                    ("Read", "Write", "Other", "ReadBytes", "WriteBytes", "OtherBytes")]

    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", Counters),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32 = _kernel32()
    job = k32.CreateJobObjectW(None, None)
    if not job:
        raise OSError(ctypes.get_last_error(), "CreateJobObjectW")
    info = Extended()
    info.BasicLimitInformation.LimitFlags = (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                                             | JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK)
    if not k32.SetInformationJobObject(job, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                       ctypes.byref(info), ctypes.sizeof(info)):
        raise OSError(ctypes.get_last_error(), "SetInformationJobObject")
    return k32, job


def _launcher():
    import ctypes
    import msvcrt
    sys.stdout.flush()
    pipe = msvcrt.get_osfhandle(1)
    os.set_handle_inheritable(pipe, True)
    info = subprocess.STARTUPINFO()
    info.lpAttributeList = {"handle_list": [pipe]}     # this one handle, beside the child's std handles
    try:
        k32, job = _job()
    except OSError as error:
        k32, job = None, None
        print(f"[mpservice] no job object ({error}); the service ends at stdin's end only", file=sys.stderr)
    child = subprocess.Popen(
        [sys.executable, "-I", "-B", os.path.abspath(sys.argv[0]), FLAG, str(pipe)],
        stdin=None, stdout=sys.stderr.fileno(), stderr=None, close_fds=True,
        startupinfo=info, creationflags=CREATE_NO_WINDOW)
    if job and not k32.AssignProcessToJobObject(job, int(child._handle)):
        print(f"[mpservice] the service is not in the job (error {ctypes.get_last_error()}); "
              f"it ends at stdin's end only", file=sys.stderr)
    return child.wait()


def _service_proper(handle):
    import msvcrt
    os.set_handle_inheritable(handle, False)            # nothing this process starts gets the pipe
    fd = msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY)
    from .__main__ import main
    main(io.open(fd, "wb"))
