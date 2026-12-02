"""Thread-safe cooperative job control, including the active FFmpeg child."""
import threading,os,signal,ctypes
from contextlib import contextmanager
_local=threading.local()
class Cancelled(Exception):pass
class Control:
    def __init__(self):self.condition=threading.Condition();self.paused=False;self.stopped=False;self.process=None;self.processes=set()
    def checkpoint(self):
        with self.condition:
            while self.paused and not self.stopped:self.condition.wait()
            if self.stopped:raise Cancelled('Stopped by user. Completed segments are retained for retry.')
    def _suspend(self,resume=False,p=None):
        p=p or self.process
        if p is None or p.poll() is not None:return
        if os.name=='nt':
            fn=getattr(ctypes.WinDLL('ntdll'),'NtResumeProcess' if resume else 'NtSuspendProcess')
            fn.argtypes=[ctypes.c_void_p];fn.restype=ctypes.c_long
            if fn(int(p._handle))!=0:raise OSError('Could not change renderer pause state')
        else:os.kill(p.pid,signal.SIGCONT if resume else signal.SIGSTOP)
    def pause(self):
        with self.condition:
            if not self.stopped and not self.paused:
                suspended=[]
                try:
                    for p in list(self.processes):self._suspend(p=p);suspended.append(p)
                except OSError:
                    for p in suspended:self._suspend(True,p)
                    raise
                self.paused=True
    def resume(self):
        with self.condition:
            if self.paused:
                for p in list(self.processes):self._suspend(True,p)
                self.paused=False;self.condition.notify_all()
    def stop(self):
        with self.condition:
            self.stopped=True;self.paused=False
            for p in list(self.processes):
                if p.poll() is None:p.kill()
            self.condition.notify_all()
    def attach(self,p):
        with self.condition:
            self.process=p;self.processes.add(p)
            if self.stopped:p.kill()
            elif self.paused:self._suspend(p=p)
    def detach(self,p=None):
        with self.condition:
            self.processes.discard(p or self.process);self.process=next(iter(self.processes),None)
@contextmanager
def active(control):
    _local.control=control
    try:yield
    finally:_local.control=None
def current():return getattr(_local,'control',None)
def checkpoint():
    c=current()
    if c:c.checkpoint()
