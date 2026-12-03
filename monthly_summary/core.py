"""Capture-date rename planning and full-length monthly rendering."""
import argparse
from datetime import datetime
import json, math, os, re, subprocess, sys, uuid, hashlib, shutil, time
from contextlib import contextmanager,ExitStack
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from monthly_summary.paths import runtime_dir
from monthly_summary import job_control
import daily_reel as reel
from capture_timezones import apply_profile
SIZES={'1080p':(1920,1080),'2K':(2560,1440),'4K':(3840,2160)}

def scan(sources,month,recursive=False,progress=lambda *a:None,timezone_override=None,modified_fallback=False,allow_unreadable_fallback=False,filename_dates=False,ordering='videos_first'):
    if month: datetime.strptime(month,'%Y-%m')
    files=[];seen=set()
    for source in sources:
        root=Path(source['path']).resolve()
        if not root.is_dir(): raise ValueError('Folder unavailable: '+str(root))
        parts={p.lower() for p in root.parts}
        if 'mobile_uploads' in parts and source['type'] not in {'mobile','auto'}:raise ValueError('Phone folder entered in a Camera field. Use Auto-detect archive month.')
        if 'camera_uploads' in parts and source['type'] not in {'camera','auto'}:raise ValueError('Camera folder entered in a Phone field. Use Auto-detect archive month.')
        expected='video' if root.name.lower() in {'video','videos','vid','vids'} else 'photo' if root.name.lower() in {'photo','photos','pic','pics','pictures','images'} else None
        if expected and source['kind'] not in {expected,'auto'}:raise ValueError(f'This is a {expected} folder in the wrong field. Use Auto-detect archive month.')
        extensions=reel.PHOTO | reel.RAW if source['kind']=='photo' else reel.VIDEO | {'.wmv','.webm','.mpg','.mpeg'}
        if source['kind']=='auto':extensions=reel.PHOTO | reel.RAW | reel.VIDEO | {'.wmv','.webm','.mpg','.mpeg'}
        def error(e): raise e
        for folder,dirs,names in os.walk(root,onerror=error):
            dirs[:]=sorted(d for d in dirs if not d.startswith('.')) if recursive else []
            for name in sorted(names):
                if name.startswith('._'):continue # AppleDouble metadata is not a media file.
                path=Path(folder)/name;key=str(path.resolve()).casefold()
                if path.suffix.lower() not in extensions or key in seen: continue
                seen.add(key);files.append((path,source))
    rows=[];issues=[];excluded=0;found_months=set()
    def read_one(item):
        path,source=item
        job_control.checkpoint()
        try:
            detected=source['type']; detection_note=''
            try:
                if detected=='auto':
                    from monthly_summary.detection import detect
                    detected,detection_note=detect(path)
                from monthly_summary.metadata import describe
                record=describe(path,detected,timezone_override,modified_fallback)
                if detection_note:record['warnings']=detection_note+' | '+record.get('warnings','')
            except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired) as error:
                if not (modified_fallback and allow_unreadable_fallback):raise
                from zoneinfo import ZoneInfo
                zone=ZoneInfo(timezone_override or 'America/Chicago')
                fallback_stamp=datetime.fromtimestamp(path.stat().st_mtime,zone)
                kind='photo' if path.suffix.lower() in reel.PHOTO | reel.RAW else 'video'
                record=dict(path=str(path),source='unknown',kind=kind,duration=0,
                    capture_local=fallback_stamp.isoformat(),date_source='filesystem Date modified fallback',
                    warnings=f'{kind.title()} / device unknown. UNREADABLE / UNVERIFIED MEDIA — DATE MODIFIED FALLBACK ({zone.key}). Renaming only; file contents are not repaired. Metadata error: {error}')
            if detected=='unknown' and record.get('date_source')=='container creation_time':
                raise ValueError('Phone/camera unknown: container clock may be UTC or camera local. Select a phone/camera utility to specify the source.')
            if filename_dates and re.fullmatch(r'\d{4}-\d{2}-\d{2}[_-]\d{2}-\d{2}-\d{2}(?:_\d+)?',path.stem):
                stamp=datetime.strptime(path.stem[:19],'%Y-%m-%d_%H-%M-%S' if path.stem[10]=='_' else '%Y-%m-%d-%H-%M-%S')
                original=reel.parse_time(record['capture_local'])
                if original and original.replace(tzinfo=None)==stamp:stamp=stamp.replace(tzinfo=original.tzinfo)
                record.update(capture_local=stamp.isoformat(),day=stamp.date().isoformat(),date_source='timestamp filename')
            captured=reel.parse_time(record['capture_local'])
            if not captured: raise ValueError('No trustworthy capture date; filesystem dates are not used.')
            if month and captured.strftime('%Y-%m')!=month:return ('excluded',captured.strftime('%Y-%m'))
            stamp=captured.strftime('%Y-%m-%d_%H-%M-%S');stat=path.stat()
            name=path.name if re.fullmatch(re.escape(stamp)+r'(?:_\d+)?',path.stem) else stamp+path.suffix.lower()
            record.update(proposed_name=name,size=stat.st_size,mtime_ns=stat.st_mtime_ns);return ('row',record)
        except job_control.Cancelled:raise
        except Exception as e:return ('issue',dict(path=str(path),reason=str(e)))
    from concurrent.futures import ThreadPoolExecutor
    control=job_control.current() or job_control.Control()
    def worker(item):
        with job_control.active(control):return read_one(item)
    with ThreadPoolExecutor(max_workers=2,thread_name_prefix='media-scan') as pool:
        for i,(kind,value) in enumerate(pool.map(worker,files)):
            job_control.checkpoint();progress(i+1,len(files),'Reading '+files[i][0].name)
            if kind=='row':rows.append(value);found_months.add(value['capture_local'][:7])
            elif kind=='excluded':excluded+=1;found_months.add(value)
            else:issues.append(value)
    reserved={str(p).casefold() for p,_ in files}
    for row in rows:
        p=Path(row['path']);candidate=p.with_name(row['proposed_name']);base=candidate.stem;counter=1
        while candidate!=p and (candidate.exists() or str(candidate).casefold() in reserved):
            candidate=p.with_name(f'{base}_{counter}{p.suffix.lower()}');counter+=1
        row['proposed_name']=candidate.name;reserved.add(str(candidate).casefold())
    rows.sort(key=lambda x:((x['kind']!='video') if ordering=='videos_first' else False,Path(x['path']).name.casefold() if filename_dates else x['proposed_name'],x['source'],x['path']))
    if excluded:issues.append(dict(path='Month filter',reason=f'{excluded} media excluded by {month}; found months: '+', '.join(sorted(found_months))))
    progress(len(files),len(files),f'Ready: {len(rows)} media; {len(issues)} issues')
    return rows,issues

def unchanged(row):
    stat=Path(row['path']).stat()
    if (stat.st_size,stat.st_mtime_ns)!=(row['size'],row['mtime_ns']): raise ValueError('Source changed; scan again: '+row['path'])

def rename(rows,journal,progress=lambda *a:None):
    journal=Path(journal);journal.parent.mkdir(parents=True,exist_ok=True)
    with journal.open('a',encoding='utf-8') as log:
        for i,row in enumerate(rows):
            unchanged(row);src=Path(row['path']).resolve();dst=src.with_name(row['proposed_name'])
            progress(i,len(rows),'Renaming '+src.name)
            if src!=dst:
                if dst.parent!=src.parent or dst.exists(): raise ValueError('Rename collision: '+str(dst))
                event=dict(source=str(src),destination=str(dst),stage='planned')
                log.write(json.dumps(event)+'\n');log.flush();os.fsync(log.fileno())
                src.rename(dst);row['path']=str(dst)
                event['stage']='complete';log.write(json.dumps(event)+'\n');log.flush()
            progress(i+1,len(rows),'Renamed '+dst.name)
    return rows

def run_ffmpeg(args,folder,duration,progress):
    job_control.checkpoint();control=job_control.current()
    log=Path(folder)/'ffmpeg.log'
    last_space_check=0
    with log.open('ab') as errors:
        proc=subprocess.Popen([reel.tool('ffmpeg'),'-hide_banner','-nostdin','-v','error','-progress','pipe:1','-nostats',*map(str,args)],cwd=folder,stdout=subprocess.PIPE,stderr=errors,text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            if control:control.attach(proc)
            job_control.checkpoint()
            from monthly_summary.watchdog import lines
            timeout=getattr(control,'stall_seconds',300) if control else 300
            if '+faststart' in args:timeout=max(timeout,1800) # large MP4 relocation can be quiet
            target=Path(str(args[-1])) if str(args[-1])!='-' else None
            if target and not target.is_absolute():target=Path(folder)/target
            def diagnose():reel.write_json(Path(folder)/'stall-report.json',dict(timeout_seconds=timeout,pid=proc.pid,args=list(map(str,args)),output=str(target)))
            for line in lines(proc,control,target,timeout,diagnose):
                job_control.checkpoint()
                if time.monotonic()-last_space_check>5:
                    last_space_check=time.monotonic()
                    if shutil.disk_usage(folder).free<100*1024**2:raise RuntimeError('Working drive is nearly full; completed segments retained for retry.')
                if line.startswith('out_time_us='):
                    try: progress(min(1,max(0,int(line.split('=')[1])/1e6/duration)))
                    except ValueError: pass
            code=proc.wait();job_control.checkpoint()
            if code!=0: raise RuntimeError(log.read_text(encoding='utf-8',errors='replace')[-3000:])
        except BaseException:
            if proc.poll() is None: proc.kill();proc.wait()
            raise
        finally:
            if control:control.detach(proc)
            proc.stdout.close()

ENCODERS={
    'h264_nvenc':['-c:v','h264_nvenc','-preset','p5','-rc','vbr','-cq','19','-b:v','0','-profile:v','high'],
    'h264_qsv':['-c:v','h264_qsv','-preset','fast','-global_quality','20','-profile:v','high'],
    'libx264':['-c:v','libx264','-preset','veryfast','-crf','18','-profile:v','high','-threads','2'],
}

def render_threads():
    # Bound CPU use while allowing filters/decoding to feed the hardware encoder.
    return min(8,max(2,(os.cpu_count() or 4)//2))

def caption_image(text,w,h):
    layer=reel.caption_layer(text,w,h)
    box=layer.getbbox()
    if not box:return layer,0,0
    # Even origins preserve chroma alignment relative to the full-frame overlay.
    x,y=box[0]//2*2,box[1]//2*2
    right=min(w,(box[2]+1)//2*2);bottom=min(h,(box[3]+1)//2*2)
    return layer.crop((x,y,right,bottom)),x,y

def choose_encoder(size,mode='auto'):
    if mode=='cpu':return 'libx264'
    if mode not in {'auto','auto_hdr'}:raise ValueError('Encoder mode must be auto, auto_hdr or cpu')
    w,h=SIZES[size]
    for name in ['h264_nvenc','h264_qsv']:
        try:
            reel.run([reel.tool('ffmpeg'),'-v','error','-f','lavfi','-i',f'color=s={w}x{h}:r=30',
                      '-frames:v','3','-pix_fmt','yuv420p',*ENCODERS[name],'-f','null','-'],timeout=30)
            return name
        except (RuntimeError,subprocess.TimeoutExpired):pass
    return 'libx264'

@contextmanager
def export_lock(work):
    # OS lock is released even after a crash; the lock file itself may remain.
    with (work/'export.lock').open('a+b') as lock:
        lock.seek(0);lock.write(b'0');lock.flush();lock.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:raise RuntimeError('This export is already running.')
        try:yield
        finally:
            lock.seek(0)
            if os.name=='nt':msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(lock,fcntl.LOCK_UN)

def valid_segment(path,frames,size):
    try:
        s=reel.video_stream(reel.probe(path))
        return (int(s.get('nb_frames',0))==frames and (s['width'],s['height'])==SIZES[size]
                and s.get('avg_frame_rate')=='30/1' and abs(float(s['duration'])-frames/30)<.04)
    except Exception:return False

def export(rows,output,size='4K',photo_seconds=5,zoom=True,progress=lambda *a:None,encoding_mode='auto',skip_bad_photos=False,cleanup_on_success=True,working_dir=None,generate_chapters=True):
    if not rows:raise ValueError('No media in this month.')
    output=Path(output).resolve()
    if size not in SIZES:raise ValueError('Invalid output resolution.')
    if not 1<=photo_seconds<=30:raise ValueError('Photo duration must be 1-30 seconds.')
    if encoding_mode not in {'auto','auto_hdr','cpu'}:raise ValueError('Invalid encoder mode.')
    if output.exists():raise ValueError('Output already exists; choose a new filename.')
    if output.suffix.lower()!='.mp4':raise ValueError('Choose an MP4 output filename.')
    # Changes to sources, captions, ordering or render settings invalidate the cache.
    fingerprint=dict(version=3,files=rows,size=size,photo_seconds=photo_seconds,zoom=zoom,encoding_mode=encoding_mode)
    key=hashlib.sha256(json.dumps(fingerprint,sort_keys=True).encode()).hexdigest()
    from monthly_summary.cleanup import output_lock,clear_successful
    cache_root=Path(working_dir).resolve() if working_dir else output.parent
    from monthly_summary.summary_services import estimate
    if cache_root!=output.parent and output.parent.exists() and size in {'4K','2K','1080p'}:
        if shutil.disk_usage(output.parent).free<estimate(rows,size,photo_seconds)['high']+100*1024**2:raise ValueError('Final output drive has insufficient estimated space.')
    with ExitStack() as locks:
        for root in sorted({output.parent,cache_root}):locks.enter_context(output_lock(root))
        work=cache_root/'.monthly-summary-work'/key;work.mkdir(parents=True,exist_ok=True)
        with export_lock(work):
            reel.write_json(work/'request.json',dict(output=str(output),working_dir=str(cache_root),encoding_mode=encoding_mode,skip_bad_photos=skip_bad_photos,generate_chapters=generate_chapters))
            result=_export(rows,cache_root/output.name,size,photo_seconds,zoom,progress,work,encoding_mode,skip_bad_photos,destination=output,generate_chapters=generate_chapters)
        if cleanup_on_success:
            progress(1,1,'Cleaning completed export temporary files...')
            try:
                cleaned=clear_successful(cache_root)
                if cleaned['interrupted_jobs_preserved']:progress(1,1,'Cleanup notice: interrupted jobs and their shared recovery caches were preserved.')
            except (OSError,ValueError,RuntimeError) as error:
                progress(1,1,'Cleanup warning: video completed, but some temporary files remain: '+str(error))
        progress(1,1,'Complete: '+str(output))
        return result

def render_one(row,size,photo_seconds,zoom,progress,work,encoder,gpu_hdr=False):
    rows=[row]
    w,h=SIZES[size];counts=[];segments=[]
    for i,row in enumerate(rows):
        unchanged(row);duration=float(row['duration']) if row['kind']=='video' else photo_seconds
        frames=max(1,math.ceil(duration*30-1e-7));duration=frames/30;counts.append(frames)
        started=time.monotonic()
        step=lambda f:progress(i+f,len(rows)+1,f'[{encoder}] Exporting {i+1}/{len(rows)}: {Path(row["path"]).name} | {f*duration/max(.01,time.monotonic()-started):.1f}x realtime')
        target=work/f'{i:05}.mov';segments.append(target)
        if target.exists() and valid_segment(target,frames,size):
            progress(i+1,len(rows)+1,f'Reusing verified segment {i+1}/{len(rows)}: {Path(row["path"]).name}')
            continue
        from monthly_summary.summary_services import timestamp
        step(0);caption,cx,cy=caption_image(timestamp(row['capture_local']),w,h);caption.save(work/'caption.png')
        args=['-y','-filter_complex_threads',str(render_threads()),'-threads',str(render_threads())];color='';hardware_decode=False
        if row['kind']=='video':
            from monthly_summary.media_cache import probe
            info=probe(row['path']);stream=reel.video_stream(info);transfer=stream.get('color_transfer')
            if transfer in {'smpte2084','arib-std-b67'}: color='zscale=t=linear:npl=100,format=gbrpf32le,tonemap=tonemap=hable:desat=0,zscale=p=bt709:t=bt709:m=bt709:r=limited,'
            elif stream.get('color_primaries')=='bt2020': raise ValueError('Export an SDR copy of this wide-gamut clip: '+row['path'])
            hardware_decode=(encoder=='h264_nvenc' and stream.get('codec_name') in {'h264','hevc','av1','vp9'} and stream.get('pix_fmt') in {'yuv420p','yuv420p10le','nv12','p010le'})
            if hardware_decode:args+=['-hwaccel','cuda']
            args+=['-i',row['path']]
            video=f'[0:{stream["index"]}]setpts=PTS-STARTPTS,{color}fps=30,scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1'
            audio='0:a:0' if any(s.get('codec_type')=='audio' for s in info['streams']) else '2:a:0'
        else:
            from monthly_summary.pipeline import prepared_photo
            photo_path=prepared_photo(row,w,h,work.parent.parent)
            args+=['-i',str(photo_path)]
            if zoom:
                t=f'(on/{max(1,frames-1)})'
                video=f"[0:v]scale={w*2}:{h*2},zoompan=z='1+0.04*(3*{t}*{t}-2*{t}*{t}*{t})':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={frames}:s={w}x{h}:fps=30"
            else: video='[0:v]fps=30,setpts=PTS-STARTPTS,setsar=1'
            audio='2:a:0'
        # Decode the static caption once; overlay repeats its last frame.
        args+=['-i','caption.png']
        if audio=='2:a:0': args+=['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
        graph=(video+f',tpad=stop_mode=clone:stop_duration={duration},trim=end_frame={frames},setpts=N/(30*TB)[base];'+f"[base][1:v]overlay={cx}:{cy}:enable='lt(t,5)':eof_action=repeat:repeatlast=1,format=yuv420p[v];"+f'[{audio}]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,apad,atrim=end={duration}[a]')
        partial_segment=work/f'{i:05}.partial.mov'
        args+=['-filter_complex',graph,'-map','[v]','-map','[a]',*ENCODERS[encoder],'-video_track_timescale','30000','-c:a','pcm_s16le','-ar','48000','-ac','2','-t',duration,partial_segment]
        accelerated=None
        if row['kind']=='video' and encoder=='h264_nvenc':
            from monthly_summary.gpu_filters import candidate
            accelerated=candidate(args,stream,w,h,video,allow_hdr=gpu_hdr)
        gpu_done=False
        if accelerated:
            try:
                run_ffmpeg(accelerated,work,duration,step)
                if not valid_segment(partial_segment,frames,size):raise RuntimeError('GPU filter frame-count validation failed')
                gpu_done=True
            except RuntimeError:
                progress(i,len(rows)+1,'GPU filters unavailable; using compatible CPU filters')
        try:
            try:
                if not gpu_done:run_ffmpeg(args,work,duration,step)
            except RuntimeError:
                if not hardware_decode:raise
                progress(i,len(rows)+1,'Hardware decoding failed; retrying software decoding with GPU encoding')
                pos=args.index('-hwaccel');del args[pos:pos+2]
                run_ffmpeg(args,work,duration,step)
        except RuntimeError:
            if encoder=='libx264':raise
            progress(i,len(rows)+1,'GPU encoding failed; retrying this segment on CPU')
            start=args.index('-c:v');end=args.index('-video_track_timescale')
            args[start:end]=ENCODERS['libx264'];encoder='libx264'
            run_ffmpeg(args,work,duration,step)
        if not valid_segment(partial_segment,frames,size):raise RuntimeError('Segment validation failed: '+row['path'])
        partial_segment.replace(target)
    return segments[0]

def _export(rows,output,size,photo_seconds,zoom,progress,work,encoding_mode,skip_bad_photos=False,destination=None,generate_chapters=True):
    if not rows: raise ValueError('No media in this month.')
    if not 1<=photo_seconds<=30: raise ValueError('Photo duration must be 1–30 seconds.')
    output=Path(output).resolve()
    if output.exists(): raise ValueError('Output already exists; choose a new filename.')
    if output.suffix.lower()!='.mp4': raise ValueError('Choose an MP4 output filename.')
    output.parent.mkdir(parents=True,exist_ok=True)
    # A retry to another output is incomplete until its final file is published.
    (work/'completed.json').unlink(missing_ok=True)
    progress(0,len(rows)+1,'Checking GPU encoder availability…')
    encoder=choose_encoder(size,encoding_mode)
    progress(0,len(rows)+1,'Encoder: '+encoder)
    reel.write_json(work/'manifest.json',dict(files=rows,size=size,photo_seconds=photo_seconds,zoom=zoom))
    from monthly_summary.pipeline import render_segments
    (work/'skipped-photos.json').unlink(missing_ok=True)
    from monthly_summary.preflight import check
    skipped=check(rows,output,size,photo_seconds,zoom,encoder,work,progress,skip_bad_photos,encoding_mode=='auto_hdr')
    for item in skipped.values():progress(0,1,'SKIPPED unreadable photo: '+item['path']+' — '+item['reason'])
    segments,counts=render_segments(rows,output,size,photo_seconds,zoom,progress,work,encoder,gpu_hdr=encoding_mode=='auto_hdr',skip_bad_photos=skip_bad_photos,preflight_skipped=skipped)
    if not segments:raise ValueError('No readable media remains to export. See skipped-photos.json in the export cache.')
    listing=work/'concat.txt';listing.write_text(''.join(f"file '{p.name}'\n" for p in segments),encoding='ascii')
    partial=work/'combined.mp4';total=sum(counts)/30
    run_ffmpeg(['-y','-f','concat','-safe','1','-i',listing.name,'-map','0:v:0','-map','0:a:0','-c:v','copy','-video_track_timescale','30000','-c:a','aac','-b:a','192k','-movflags','+faststart',partial],work,total,lambda f:progress(f,1,'Joining and verifying monthly video'))
    stream=reel.video_stream(reel.probe(partial))
    if int(stream.get('nb_frames',0))!=sum(counts) or abs(float(stream['duration'])-total)>.04: raise RuntimeError('Final frame-count or duration check failed')
    if output.exists(): raise ValueError('Output appeared during export; refusing overwrite.')
    job_control.checkpoint()
    from monthly_summary.publication import publish
    destination=Path(destination) if destination else output
    publish(partial,destination,progress)
    if generate_chapters:
        from monthly_summary.chapters import build,write
        report=build([rows[int(p.stem)] for p in segments],counts)
        reel.write_json(work/'chapters.json',report)
        try:
            chapter_path=write(destination,report)
            progress(1,1,'Chapter log: '+str(chapter_path))
            for warning in report['warnings']:progress(1,1,'Chapter notice: '+warning)
        except OSError as error:progress(1,1,'Chapter warning: video completed; chapter log could not be saved: '+str(error))
    reel.write_json(work/'completed.json',dict(output=str(destination),bytes=destination.stat().st_size))
    return str(destination)

def cli():
    p=argparse.ArgumentParser();p.add_argument('--folder',required=True);p.add_argument('--source',choices=['mobile','camera','auto'],required=True);p.add_argument('--kind',choices=['photo','video','auto'],required=True);p.add_argument('--month',default='');p.add_argument('--recursive',action='store_true');p.add_argument('--apply',action='store_true')
    p.add_argument('--modified-fallback',action='store_true');p.add_argument('--timezone')
    a=p.parse_args();progress=lambda n,total,text:print(f'[{n}/{total}] {text}',flush=True)
    rows,issues=scan([dict(path=a.folder,type=a.source,kind=a.kind)],a.month,a.recursive,progress,timezone_override=a.timezone,modified_fallback=a.modified_fallback,allow_unreadable_fallback=True)
    for row in rows: print(Path(row['path']).name+' -> '+row['proposed_name'])
    for issue in issues: print('SKIPPED: '+json.dumps(issue))
    if a.apply:
        journal=runtime_dir()/'monthly-summary'/f'renames-{uuid.uuid4().hex}.jsonl'
        rename(rows,journal,progress);print('Journal: '+str(journal))
if __name__=='__main__':cli()


def detect_folders(month, parents=None, progress=lambda *a:None):
    """Find media by extension beneath month folders; no probing or renaming."""
    from calendar import month_abbr, month_name
    selected=datetime.strptime(month,'%Y-%m');year=selected.year;number=selected.month
    roots=parents or ({'mobile':f'F:/MOBILE_UPLOADS/{year}','camera':f'D:/{year}'} if year<2024 else
        {kind:f'G:/HOME_MEDIA_POST_2024/{label}/{year}' for kind,label in [('mobile','MOBILE_UPLOADS'),('camera','CAMERA_UPLOADS')]})
    found=[];notes=[]
    def matches(name):
        words=re.findall(r'[a-z]+|\d+',name.lower())
        if str(year) in words and any(len(w)==4 and w.isdigit() and w!=str(year) for w in words):return False
        if any(len(w)==4 and w.isdigit() and w!=str(year) for w in words):return False
        return (month_abbr[number].lower() in words or month_name[number].lower() in words or
                bool(re.match(rf'^0?{number}(?:\D|$)',name)) or
                bool(re.match(rf'^{year}[-_]0?{number}(?:\D|$)',name)))
    for source,parent in roots.items():
        root=Path(parent).resolve();progress(0,0,'Detecting '+str(root))
        if not root.is_dir():notes.append('Not available: '+str(root));continue
        children=sorted(p for p in root.iterdir() if p.is_dir() and matches(p.name))
        if root.name==str(year):
            scopes=children
            if not scopes:notes.append(f'No {month} folder found under {root}');continue
        else:scopes=children or [root]
        by_kind={'video':set(),'photo':set()}
        def error(e):raise e
        for scope in scopes:
            for folder,dirs,names in os.walk(scope,onerror=error):
                dirs[:]=[d for d in dirs if not d.startswith('.')]
                progress(0,0,'Checking subfolders: '+folder)
                for name in names:
                    ext=Path(name).suffix.lower()
                    kind='photo' if ext in reel.PHOTO else 'video' if ext in reel.VIDEO|{'.wmv','.webm','.mpg','.mpeg'} else None
                    if kind:by_kind[kind].add(folder)
        for kind,folders in by_kind.items():
            if folders:
                common=os.path.commonpath(sorted(folders));found.append(dict(type=source,kind=kind,path=common))
                notes.append(f'{source} {kind}: {common} ({len(folders)} media subfolders)')
            else:notes.append(f'No {source} {kind} files found for {month}.')
    return found,notes
