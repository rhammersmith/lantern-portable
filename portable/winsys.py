"""Small Windows helpers (ctypes only): single-instance mutex, kill-on-close job object, RAM, filesystem type.
Each has a harmless fallback on other systems so the app can be developed and tested on Linux too."""
import ctypes, hashlib, os, subprocess

IS_WIN = os.name == "nt"
if IS_WIN:
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class SingleInstance:
    """One Lantern per drive folder. Returns acquired=False when another copy already runs from this folder."""
    def __init__(self, base):
        self.base, self.handle, self.fh = base, None, None
        tag = hashlib.sha1(os.path.normcase(os.path.abspath(base)).encode()).hexdigest()[:16]
        if IS_WIN:
            k32.CreateMutexW.restype = wintypes.HANDLE
            k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
            self.handle = k32.CreateMutexW(None, False, f"Local\\LanternPortable-{tag}")
            self.acquired = bool(self.handle) and ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
        else:
            import fcntl
            self.fh = open(os.path.join(base, "data", ".lantern.lock"), "w")
            try:
                fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB); self.acquired = True
            except OSError:
                self.acquired = False

    def release(self):
        if IS_WIN and self.handle:
            k32.CloseHandle(wintypes.HANDLE(self.handle)); self.handle = None
        if self.fh:
            self.fh.close(); self.fh = None


class KillOnCloseJob:
    """Child processes are put in a job object that Windows kills when Lantern exits, even if Lantern crashes."""
    def __init__(self):
        self.h = None
        if not IS_WIN:
            return
        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("a", "b", "c", "d", "e", "f")]
        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]
        class EXTENDED(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO_COUNTERS), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        h = k32.CreateJobObjectW(None, None)
        if not h:
            return
        info = EXTENDED()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if k32.SetInformationJobObject(h, 9, ctypes.byref(info), ctypes.sizeof(info)):
            self.h = h

    def add(self, proc: subprocess.Popen):
        if self.h and IS_WIN:
            try:
                k32.AssignProcessToJobObject(self.h, wintypes.HANDLE(int(proc._handle)))
            except Exception:
                pass


def total_ram_bytes():
    if IS_WIN:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MEMORYSTATUSEX(); m.dwLength = ctypes.sizeof(m)
        return m.ullTotalPhys if k32.GlobalMemoryStatusEx(ctypes.byref(m)) else 0
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return 0


def filesystem_type(path):
    """'exFAT', 'NTFS', 'FAT32', ... ('' if unknown)."""
    if IS_WIN:
        root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
        buf = ctypes.create_unicode_buffer(64)
        ok = k32.GetVolumeInformationW(ctypes.c_wchar_p(root), None, 0, None, None, None, buf, len(buf))
        return buf.value if ok else ""
    try:
        best, fs = "", ""
        with open("/proc/mounts") as f:
            for line in f:
                dev, mnt, typ = line.split()[:3]
                if os.path.abspath(path).startswith(mnt) and len(mnt) > len(best):
                    best, fs = mnt, typ
        if fs:
            return fs
    except OSError:
        pass
    if sys_platform_darwin():
        try:
            out = subprocess.check_output(["mount"], text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return ""
        best, fs = "", ""
        target = os.path.abspath(path)
        for line in out.splitlines():
            # /dev/disk2s1 on /Volumes/USB (exfat, local, nodev, nosuid, noowners)
            if " on " not in line or " (" not in line:
                continue
            mnt = line.split(" on ", 1)[1].rsplit(" (", 1)[0]
            typ = line.rsplit(" (", 1)[1].split(",", 1)[0].strip()
            if target.startswith(mnt) and len(mnt) > len(best):
                best, fs = mnt, typ
        return fs
    return ""


def sys_platform_darwin():
    return os.uname().sysname == "Darwin" if hasattr(os, "uname") else False


def has_vulkan():
    if not IS_WIN:
        return False
    return os.path.exists(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "vulkan-1.dll"))


NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW
