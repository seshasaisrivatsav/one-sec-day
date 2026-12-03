"""Consume FFmpeg progress without blocking stall checks on a silent pipe."""
import queue,threading,time,subprocess
from pathlib import Path

class StalledError(Exception):pass

def lines(proc,control,output,timeout,diagnose):
    messages=queue.Queue()
    def reader():
        try:
            for line in proc.stdout:messages.put(line)
        finally:messages.put(None)
    thread=threading.Thread(target=reader,daemon=True);thread.start()
    last=time.monotonic();values={};signature=None;eof=False
    try:
        while True:
            paused=bool(control and control.paused)
            before_check=time.monotonic()
            if control:control.checkpoint()
            if paused or time.monotonic()-before_check>.1:last=time.monotonic()
            try:line=messages.get(timeout=.05 if eof else .25)
            except queue.Empty:line=''
            if line is None:eof=True;line=''
            if eof:
                try:proc.wait(timeout=.05);break
                except subprocess.TimeoutExpired:pass
            if line:
                key,sep,value=line.strip().partition('=')
                if key in {'out_time_us','frame','total_size'}:
                    try:
                        current=int(value)
                        if current>values.get(key,-1):values[key]=current;last=time.monotonic()
                    except ValueError:pass
            if output:
                try:
                    stat=Path(output).stat();now=(stat.st_size,stat.st_mtime_ns)
                    if now!=signature:signature=now;last=time.monotonic()
                except OSError:pass
            if proc.poll() is None and time.monotonic()-last>=timeout:
                diagnose();raise StalledError(f'No measurable FFmpeg progress for {timeout/60:g} minutes. Renderer stopped; completed clips are retained. Use Retry last export. Diagnostics were saved beside ffmpeg.log.')
            if line:yield line
    except BaseException:
        if proc.poll() is None:proc.kill();proc.wait()
        raise
    finally:
        # The caller terminates the process on error; the daemon then exits on EOF.
        if proc.poll() is not None:thread.join(1)
