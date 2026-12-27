"""Energy used by this process on an Apple Silicon Mac, without sudo.

GPU energy comes from the chip's own IOReport counter (whole GPU, not only us).
CPU energy comes from proc_pid_rusage and covers this process only.
"""
import ctypes as C
import os
import time

P = C.c_void_p
UTF8 = 0x08000100
UNITS = {"mJ": 1e-3, "uJ": 1e-6, "nJ": 1e-9}


def _bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


class Meter:
    def __init__(self):
        cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        io = C.CDLL("/usr/lib/libIOReport.dylib")
        self._proc = C.CDLL("/usr/lib/libproc.dylib")
        make = _bind(cf, "CFStringCreateWithCString", P, P, C.c_char_p, C.c_uint32)
        self._text = _bind(cf, "CFStringGetCString", C.c_bool, P, C.c_char_p, C.c_long, C.c_uint32)
        self._get = _bind(cf, "CFDictionaryGetValue", P, P, P)
        self._count = _bind(cf, "CFArrayGetCount", C.c_long, P)
        self._at = _bind(cf, "CFArrayGetValueAtIndex", P, P, C.c_long)
        self._free = _bind(cf, "CFRelease", None, P)
        copy = _bind(cf, "CFDictionaryCreateMutableCopy", P, P, C.c_long, P)
        group = _bind(io, "IOReportCopyChannelsInGroup", P, P, P, C.c_uint64, C.c_uint64, C.c_uint64)
        subscribe = _bind(io, "IOReportCreateSubscription", P, P, P, C.POINTER(P), C.c_uint64, P)
        self._sample = _bind(io, "IOReportCreateSamples", P, P, P, P)
        self._name = _bind(io, "IOReportChannelGetChannelName", P, P)
        self._unit = _bind(io, "IOReportChannelGetUnitLabel", P, P)
        self._value = _bind(io, "IOReportSimpleGetIntegerValue", C.c_int64, P, P)
        self._key = make(None, b"IOReportChannels", UTF8)
        self._channels = copy(None, 0, group(make(None, b"Energy Model", UTF8), None, 0, 0, 0))
        self._sub = subscribe(None, self._channels, C.byref(P()), 0, None)
        if not self._sub:
            raise RuntimeError("this Mac does not expose the Energy Model counters")

    def _str(self, ref):
        buf = C.create_string_buffer(128)
        return buf.value.decode() if ref and self._text(ref, buf, 128, UTF8) else ""

    def gpu_joules(self):
        sample = self._sample(self._sub, self._channels, None)
        try:
            rows = self._get(sample, self._key)
            for i in range(self._count(rows)):
                row = self._at(rows, i)
                if self._str(self._name(row)) == "GPU Energy":
                    return self._value(row, None) * UNITS[self._str(self._unit(row)).strip()]
        finally:
            self._free(sample)
        raise RuntimeError("no GPU Energy channel")

    def cpu_joules(self):
        buf = (C.c_uint64 * 64)()
        if self._proc.proc_pid_rusage(os.getpid(), 6, C.byref(buf)):
            raise RuntimeError("proc_pid_rusage failed")
        return buf[42] * 1e-9  # ri_energy_nj

    def read(self):
        return Reading(time.perf_counter(), self.gpu_joules(), self.cpu_joules())


class Reading:
    def __init__(self, at, gpu, cpu):
        self.at, self.gpu, self.cpu = at, gpu, cpu

    def __sub__(self, start):
        return Used(self.at - start.at, self.gpu - start.gpu, self.cpu - start.cpu)


class Used:
    def __init__(self, seconds, gpu, cpu):
        self.seconds, self.gpu, self.cpu = seconds, gpu, cpu

    @property
    def mwh(self):
        return (self.gpu + self.cpu) / 3.6
