"""Portable, privacy-conscious machine metadata."""
import ctypes
import importlib.metadata
import os
import platform
from pathlib import Path
import subprocess
import sys


def _read_command(args):
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL,
                                       timeout=4).strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def _cpu():
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    if sys.platform == "darwin":
        return _read_command(["sysctl", "-n", "machdep.cpu.brand_string"]) or platform.processor() or None
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or None


def _ram():
    try:
        if sys.platform == "win32":
            value = ctypes.c_ulonglong()
            if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(value)):
                return value.value * 1024
        if sys.platform == "darwin":
            value = _read_command(["sysctl", "-n", "hw.memsize"])
            return int(value) if value else None
        if sys.platform.startswith("linux"):
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, AttributeError):
        pass
    return None


def _git():
    root = Path(__file__).resolve().parents[2]
    if not (root / ".git").exists():
        return {"commit": None, "dirty": None}
    commit = _read_command(["git", "-C", str(root), "rev-parse", "HEAD"])
    status = _read_command(["git", "-C", str(root), "status", "--porcelain"])
    return {"commit": commit, "dirty": bool(status) if status is not None else None}


def metadata():
    import psutil
    physical = psutil.cpu_count(logical=False)
    versions = {}
    for pkg in ("laserbench", "numpy", "scipy", "pyscf", "h5py", "threadpoolctl", "psutil"):
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            versions[pkg] = None
    wsl = sys.platform.startswith("linux") and (
        "microsoft" in platform.release().lower() or bool(os.environ.get("WSL_DISTRO_NAME"))
    )
    return {
        "system": platform.system(), "release": platform.release(),
        "architecture": platform.machine(), "cpu_model": _cpu(),
        "logical_cpus": os.cpu_count(), "ram_bytes": _ram(),
        "wsl": wsl, "python": platform.python_version(), "packages": versions,
        "physical_cpus": physical, "power_mode": None,
        "ram_measurement": "installed" if sys.platform == "win32" else "OS-reported",
        "git": _git(),
    }


def peak_rss():
    try:
        import resource
        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform == "darwin":
            return {"bytes": int(value), "method": "getrusage_self_bytes"}
        if sys.platform.startswith("linux"):
            return {"bytes": int(value) * 1024, "method": "getrusage_self_kib"}
    except (ImportError, OSError):
        pass
    if sys.platform == "win32":
        try:
            import psutil
            value = psutil.Process().memory_info().peak_wset
            return {"bytes": int(value), "method": "windows_peak_working_set"}
        except (ImportError, AttributeError, OSError):
            pass
    return {"bytes": None, "method": None}
