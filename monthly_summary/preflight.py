"""Validate the immutable export manifest before starting any new rendering."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import json,math,shutil,threading,time
from monthly_summary import core,pipeline,job_control
from monthly_summary.watchdog import StalledError

def check(rows,output,size,seconds,zoom,encoder,work,progress,skip_bad_photos=False,gpu_hdr=False):
    if Path(output).exists():raise ValueError('Output already exists; choose a new filename.')
    if size not in core.SIZES or not 1<=seconds<=30:raise ValueError('Invalid output size or photo duration.')
    probe=work/'write-check.tmp';probe.write_bytes(b'ok');probe.unlink()
    free=shutil.disk_usage(Path(output).parent).free
    if free<100*1024**2:raise ValueError('Output drive has less than 100 MB free.')
    control=job_control.current() or job_control.Control();guard=threading.Lock();complete=0;results={}
    w,h=core.SIZES[size]
    # Budget photo preparation before writing any full-resolution PNGs.
    photo_bytes=0
    for row in rows:
        core.unchanged(row)
        if row['kind']=='photo':
            photo_key=pipeline.digest(dict(version=1,source=pipeline.source_key(row),width=w,height=h))
            if not (Path(output).parent/'.monthly-summary-photos'/photo_key/'photo.png').exists():photo_bytes+=w*h*4
    initial_required=photo_bytes+100*1024**2
    for i,row in enumerate(rows):
        duration=float(row['duration']) if row['kind']=='video' else seconds
        if not math.isfinite(duration) or duration<=0:raise ValueError('Invalid duration: '+row['path'])
        key=pipeline.clip_key(row,size,seconds,zoom,encoder,gpu_hdr)
        candidates=(work/f'{i:05}.mov',Path(output).parent/'.monthly-summary-clips'/key/'00000.mov')
        cached=next((p for p in candidates if p.is_file()),None)
        if cached:initial_required+=cached.stat().st_size
        else:initial_required+=duration*({'1080p':18,'2K':35,'4K':80}.get(size,18)*1e6/8+192000)*3
    if free<initial_required:raise ValueError(f'Preflight: estimated additional space {initial_required/1024**3:.1f} GB exceeds available space before preparation.')
    # Serialize duplicate selections within this job; separate jobs retain OS locks.
    source_locks={}
    for row in rows:source_locks.setdefault(row['path'],threading.Lock())
    def validate(i,row):
        with job_control.active(control):
            control.checkpoint();core.unchanged(row)
            duration=float(row['duration']) if row['kind']=='video' else seconds
            if not math.isfinite(duration) or duration<=0:raise ValueError('Invalid duration: '+row['path'])
            frames=max(1,math.ceil(duration*30-1e-7))
            key=pipeline.clip_key(row,size,seconds,zoom,encoder,gpu_hdr)
            folder=Path(output).parent/'.monthly-summary-clips'/key;folder.mkdir(parents=True,exist_ok=True)
            for cached in (work/f'{i:05}.mov',folder/'00000.mov'):
                if cached.exists() and core.valid_segment(cached,frames,size):return dict(status='ready',check='verified rendered clip',path=row['path'],cached_bytes=cached.stat().st_size)
            if row['kind']=='photo':
                pipeline.prepared_photo(row,w,h,Path(output).parent)
                return dict(status='ready',check='full photo decode and preparation',path=row['path'])
            from monthly_summary.media_cache import probe
            info=probe(row['path']);stream=core.reel.video_stream(info)
            if not stream:raise ValueError('No video stream: '+row['path'])
            if stream.get('color_primaries')=='bt2020' and stream.get('color_transfer') not in {'smpte2084','arib-std-b67'}:raise ValueError('Unsupported wide-gamut tagging: '+row['path'])
            with core.export_lock(folder):
                marker=folder/'source-validated.json';identity=pipeline.source_key(row)
                try:
                    if json.loads(marker.read_text())==identity:return dict(status='ready',check='cached full video decode',path=row['path'])
                except (OSError,ValueError):pass
                started=time.monotonic()
                core.run_ffmpeg(['-xerror','-err_detect','explode','-threads',str(core.render_threads()),'-i',row['path'],'-map',f"0:{stream['index']}",'-map','0:a?','-t',str(duration),'-f','null','-'],folder,duration,lambda f:progress(complete+f,len(rows),'Preflight decoding '+Path(row['path']).name+f' ({f:.0%}, {f*duration/max(.01,time.monotonic()-started):.1f}x realtime)'))
                core.unchanged(row);core.reel.write_json(marker,identity)
            return dict(status='ready',check='full video/audio decode',path=row['path'])
    def task(i,row):
        nonlocal complete
        try:
            with source_locks[row['path']]:result=validate(i,row)
        except (job_control.Cancelled,StalledError):raise
        except pipeline.PhotoDecodeError as error:result=dict(status='skipped' if skip_bad_photos else 'blocked',path=row['path'],reason=str(error))
        except Exception as error:result=dict(status='blocked',path=row['path'],reason=str(error))
        with guard:
            results[i]=result;complete+=1
            progress(complete,len(rows),'Preflight '+str(complete)+'/'+str(len(rows))+': '+Path(row['path']).name)
        return i,result
    with ThreadPoolExecutor(max_workers=2,thread_name_prefix='media-preflight') as pool:
        futures=[pool.submit(task,i,row) for i,row in enumerate(rows)]
        try:
            for future in as_completed(futures):future.result()
        except BaseException:
            control.stop()
            for f in futures:f.cancel()
            raise
    report=dict(output=str(output),free_bytes=free,files=[results[i] for i in range(len(rows))])
    core.reel.write_json(work/'preflight.json',report)
    blocked=[r for r in report['files'] if r['status']=='blocked']
    if blocked:raise ValueError(f"Preflight blocked export: {len(blocked)} file(s). First: {blocked[0]['path']} — {blocked[0]['reason']}. Full report: {work/'preflight.json'}")
    skipped={i:r for i,r in results.items() if r['status']=='skipped'}
    if skipped:core.reel.write_json(work/'skipped-photos.json',list(skipped.values()))
    if len(skipped)==len(rows):raise ValueError('No readable media remains after preflight.')
    # Recheck space after preparation. Estimates allow for intermediate PCM and final MP4.
    playable=[(i,r) for i,r in enumerate(rows) if i not in skipped]
    mbps={'1080p':18,'2K':35,'4K':80}.get(size,18)
    final_bytes=0;new_segments=0
    for i,row in playable:
        duration=float(row['duration']) if row['kind']=='video' else seconds
        cached=results[i].get('cached_bytes',0)
        estimate=duration*(mbps*1e6/8+192000)
        final_bytes+=cached or estimate
        if not cached:new_segments+=estimate*2 # permits alias copies on non-hardlink filesystems
    required=int(final_bytes+new_segments+100*1024**2)
    report.update(free_bytes=shutil.disk_usage(Path(output).parent).free,estimated_additional_bytes=required)
    core.reel.write_json(work/'preflight.json',report)
    if report['free_bytes']<required:
        raise ValueError(f"Preflight: estimated additional space {required/1024**3:.1f} GB exceeds free space {report['free_bytes']/1024**3:.1f} GB. Choose another output drive. Report: {work/'preflight.json'}")
    return skipped
