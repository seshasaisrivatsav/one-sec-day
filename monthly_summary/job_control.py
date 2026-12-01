"""Thread-safe cooperative job control, including the active FFmpeg child."""
import threading,os,signal,ctypes
from contextlib import contextmanager
_local=threading.local()
class Cancelled(Exception):pass
class Control:
    def __init__(self):self.condition=threading.Condition();self.paused=False;self.stopped=False;self.process=None
    def checkpoint(self):
        with self.condition:
            while self.paused and not self.stopped:self.condition.wait()
            if self.stopped:raise Cancelled('Stopped by user. Completed segments are retained for retry.')
    def _suspend(self,resume=False):
        p=self.process
        if p is None or p.poll() is not None:return
        if os.name=='nt':
            fn=getattr(ctypes.WinDLL('ntdll'),'NtResumeProcess' if resume else 'NtSuspendProcess')
            fn.argtypes=[ctypes.c_void_p];fn.restype=ctypes.c_long
            if fn(int(p._handle))!=0:raise OSError('Could not change renderer pause state')
        else:os.kill(p.pid,signal.SIGCONT if resume else signal.SIGSTOP)
    def pause(self):
        with self.condition:
            if not self.stopped and not self.paused:self._suspend();self.paused=True
    def resume(self):
        with self.condition:
            if self.paused:self._suspend(True);self.paused=False;self.condition.notify_all()
    def stop(self):
        with self.condition:
            self.stopped=True;self.paused=False
            if self.process is not None and self.process.poll() is None:self.process.kill()
            self.condition.notify_all()
    def attach(self,p):
        with self.condition:
            self.process=p
            if self.stopped:p.kill()
            elif self.paused:self._suspend()
    def detach(self):
        with self.condition:self.process=None
@contextmanager
def active(control):
    _local.control=control
    try:yield
    finally:_local.control=None
def current():return getattr(_local,'control',None)
def checkpoint():
    c=current()
    if c:c.checkpoint()
