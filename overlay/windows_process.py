"""Windows process discovery and job ownership for the DCS supervisor."""
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import uuid


_QUERY = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$processes = @(Get-CimInstance Win32_Process -Filter "Name='DCS.exe' OR Name='DCS_server.exe'")
foreach ($p in $processes) {
    if (-not $p.ExecutablePath -or -not $p.CommandLine -or -not $p.CreationDate) { continue }
    $owner = Invoke-CimMethod -InputObject $p -MethodName GetOwnerSid -ErrorAction SilentlyContinue
    if ($owner.ReturnValue -ne 0) { continue }
    [pscustomobject]@{ pid=$p.ProcessId; created=$p.CreationDate.ToUniversalTime().Ticks.ToString();
        executable=$p.ExecutablePath; commandLine=$p.CommandLine; owner=$owner.Sid } |
        ConvertTo-Json -Compress
}
"""


def _argv(command_line):
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    shell.CommandLineToArgvW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int))
    shell.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    kernel.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel.LocalFree.restype = ctypes.c_void_p
    count = ctypes.c_int()
    argv = shell.CommandLineToArgvW(command_line, ctypes.byref(count))
    if not argv:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return argv[:count.value]
    finally:
        kernel.LocalFree(argv)


def matches_profile(args, selector, *, allow_default=False):
    switches = [index for index, arg in enumerate(args) if arg.lower() == "-w"]
    if not switches:
        return allow_default or not selector
    expected = selector or ("DCS" if allow_default else "")
    return bool(expected and len(switches) == 1 and switches[0] + 1 < len(args)
                and args[switches[0] + 1].casefold() == expected.casefold())


def find_instances(config):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    output = subprocess.check_output(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", _QUERY],
        creationflags=subprocess.CREATE_NO_WINDOW, encoding="utf-8-sig", timeout=8,
        stderr=subprocess.DEVNULL,
    )
    result = []
    for line in output.splitlines():
        row = json.loads(line)
        if (row["owner"] != config["owner"]
                or os.path.normcase(os.path.normpath(row["executable"])) != os.path.normcase(config["dcs_executable"])):
            continue
        args = [arg.lower() for arg in _argv(row["commandLine"])[1:]]
        if Path(row["executable"]).name.lower() == "dcs.exe" and ("--server" in args) != (config["role"] == "server"):
            continue
        # The executable and Windows owner still have to match. For a normal
        # client launch, only the installed profile's authenticated hook can
        # activate the relay, even if DCS defaults to a different profile.
        if matches_profile(args, config["profile_selector"], allow_default=config["role"] == "client"):
            result.append((row["pid"], row["created"]))
    return result


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("per_process_time", ctypes.c_int64), ("per_job_time", ctypes.c_int64),
        ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
        ("max_working_set", ctypes.c_size_t), ("active_process_limit", wintypes.DWORD),
        ("affinity", ctypes.c_size_t), ("priority_class", wintypes.DWORD),
        ("scheduling_class", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits), ("io_counters", ctypes.c_uint64 * 6),
        ("process_memory_limit", ctypes.c_size_t), ("job_memory_limit", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
    ]


def _kernel():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    signatures = {
        "CreateMutexW": ((ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR), wintypes.HANDLE),
        "CreateJobObjectW": ((ctypes.c_void_p, wintypes.LPCWSTR), wintypes.HANDLE),
        "OpenJobObjectW": ((wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR), wintypes.HANDLE),
        "SetInformationJobObject": ((wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD), wintypes.BOOL),
        "AssignProcessToJobObject": ((wintypes.HANDLE, wintypes.HANDLE), wintypes.BOOL),
        "GetCurrentProcess": ((), wintypes.HANDLE),
        "CloseHandle": ((wintypes.HANDLE,), wintypes.BOOL),
    }
    for name, (args, result) in signatures.items():
        function = getattr(kernel, name)
        function.argtypes, function.restype = args, result
    return kernel


def _checked(value):
    if not value:
        raise ctypes.WinError(ctypes.get_last_error())
    return value


@contextmanager
def exclusive_supervisor(role):
    kernel = _kernel()
    ctypes.set_last_error(0)
    mutex = _checked(kernel.CreateMutexW(None, False, f"Global\\Growler-DCS-{role}"))
    already_running = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    try:
        if already_running:
            raise RuntimeError(f"A Growler {role} supervisor is already running")
        yield
    finally:
        kernel.CloseHandle(mutex)


class ChildJob:
    def __init__(self, config, config_path):
        self.kernel = _kernel()
        name = "Local\\GrowlerChild-" + uuid.uuid4().hex
        self.handle = _checked(self.kernel.CreateJobObjectW(None, name))
        limits = _ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        try:
            _checked(self.kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
            self.process = subprocess.Popen(
                [config["python"], "-m", "overlay.supervisor", str(config_path), "--child-job", name],
                cwd=config["working_directory"], stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except BaseException:
            self.kernel.CloseHandle(self.handle)
            raise

    def poll(self):
        return self.process.poll()

    def stop(self):
        try:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=7)
            except subprocess.TimeoutExpired:
                self.kernel.CloseHandle(self.handle)
                self.handle = None
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=2)
        finally:
            if self.handle is not None:
                self.kernel.CloseHandle(self.handle)
                self.handle = None


def join_child_job(name):
    kernel = _kernel()
    job = _checked(kernel.OpenJobObjectW(1, False, name))  # JOB_OBJECT_ASSIGN_PROCESS
    try:
        _checked(kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()))
    finally:
        kernel.CloseHandle(job)
