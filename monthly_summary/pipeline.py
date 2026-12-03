"""Content-addressed media caches and bounded parallel rendering."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib,json,math,os,shutil,threading
from monthly_summary import core,job_control
from PIL import UnidentifiedImageError

class PhotoDecodeError(ValueError):pass

def digest(data):return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

def source_key(row):
    return {k:row[k] for k in ('path','size','mtime_ns','kind')}

def clip_key(row,size,seconds,zoom,encoder,gpu_hdr=False):
    from monthly_summary.summary_services import timestamp
    return digest(dict(version=1,source=source_key(row),duration=row['duration'] if row['kind']=='video' else seconds,
        caption=timestamp(row['capture_local']),size=size,zoom=zoom if row['kind']=='photo' else False,encoder=encoder,gpu_hdr=gpu_hdr))

def prepared_photo(row,w,h,cache_root):
    key=digest(dict(version=1,source=source_key(row),width=w,height=h))
    folder=Path(cache_root)/'.monthly-summary-photos'/key;folder.mkdir(parents=True,exist_ok=True)
    target=folder/'photo.png'
    with core.export_lock(folder):
        core.unchanged(row)
        if target.exists():
            try:
                with core.reel.Image.open(target) as image:
                    image.load()
                    if image.size==(w,h):return target
            except (OSError,ValueError):pass
        try:photo=core.reel.open_photo(row['path'])
        except (OSError,ValueError) as error:
            if isinstance(error,UnidentifiedImageError) or any(s in str(error).lower() for s in ('truncated','broken data stream','cannot identify image')):
                raise PhotoDecodeError('Unreadable photo: '+row['path']+' — '+str(error)) from error
            raise
        core.reel.ImageOps.pad(photo,(w,h),method=core.reel.Image.Resampling.LANCZOS,color='black').save(folder/'photo.partial.png')
        core.unchanged(row);(folder/'photo.partial.png').replace(target)
    return target

def render_segments(rows,output,size,seconds,zoom,progress,work,encoder,gpu_hdr=False,skip_bad_photos=False,preflight_skipped=None,workers_override=None):
    counts=[max(1,math.ceil((r['duration'] if r['kind']=='video' else seconds)*30-1e-7)) for r in rows]
    weights=[n/30 for n in counts];total=sum(weights);budget=total
    done=[0.0]*len(rows);guard=threading.RLock();control=job_control.current() or job_control.Control()
    cache=Path(output).parent/'.monthly-summary-clips';cache.mkdir(parents=True,exist_ok=True)
    groups={};skipped=dict(preflight_skipped or {})
    for i,row in enumerate(rows):
        if i in skipped:done[i]=1;continue
        groups.setdefault(clip_key(row,size,seconds,zoom,encoder,gpu_hdr),[]).append(i)
    def report(indices,fraction,text):
        with guard:
            for i in indices:done[i]=max(done[i],min(1,fraction))*1.0
            progress(sum(w*f for w,f in zip(weights,done)),budget,text)
    def render(key,indices):
        with job_control.active(control):
            control.checkpoint();i=indices[0];row=rows[i];core.unchanged(row)
            folder=cache/key;folder.mkdir(parents=True,exist_ok=True)
            with core.export_lock(folder):
                target=folder/'00000.mov';old=work/f'{i:05}.mov'
                # Adopt validated segments from the previous export layout.
                if not target.exists() and old.exists() and core.valid_segment(old,counts[i],size):
                    try:os.link(old,target)
                    except OSError:shutil.copy2(old,target)
                if target.exists() and core.valid_segment(target,counts[i],size):
                    report(indices,1,f'Reusing verified segment {i+1}/{len(rows)}: '+Path(row['path']).name)
                else:
                    def step(n,t,text):
                        report(indices,min(1,n),f'[{encoder}] Exporting {i+1}/{len(rows)}: '+Path(row['path']).name+' — '+text)
                    options={'gpu_hdr':True} if gpu_hdr else {}
                    try:core.render_one(row,size,seconds,zoom,step,folder,encoder,**options)
                    except PhotoDecodeError as error:
                        if not skip_bad_photos:raise
                        with guard:
                            for index in indices:skipped[index]=dict(path=rows[index]['path'],reason=str(error))
                            core.reel.write_json(work/'skipped-photos.json',list(skipped.values()))
                        report(indices,1,'SKIPPED unreadable photo: '+str(error))
                        return key
                    core.unchanged(row);report(indices,1,'Rendered '+Path(row['path']).name)
                for index in indices:
                    alias=work/f'{index:05}.mov'
                    if alias.exists():
                        if core.valid_segment(alias,counts[index],size):continue
                        alias.unlink()
                    try:os.link(target,alias)
                    except OSError:shutil.copy2(target,alias)
            return key
    from monthly_summary.tuning import choose_workers
    workers=workers_override or choose_workers(Path(output).parent,size,encoder)
    with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='media-render') as pool:
        futures=[pool.submit(render,key,indices) for key,indices in groups.items()]
        try:
            for future in as_completed(futures):future.result()
        except BaseException:
            control.stop()
            for future in futures:future.cancel()
            raise
    return [work/f'{i:05}.mov' for i in range(len(rows)) if i not in skipped],[c for i,c in enumerate(counts) if i not in skipped]
