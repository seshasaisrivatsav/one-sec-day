"""Projects, preferences, review flags, estimates, and bounded cache cleanup."""
from pathlib import Path
from datetime import datetime
import hashlib,json,math,re,shutil
from monthly_summary import core,job_control
from monthly_summary.paths import runtime_dir

def save_json(path,data):core.reel.write_json(Path(path),data)
def preferences_path():return runtime_dir()/'monthly-summary'/'preferences.json'
def load_preferences():
    try:
        data=json.loads(preferences_path().read_text(encoding='utf-8'))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}
def save_project(path,settings,rows,issues):
    save_json(path,dict(format='media-toolkit-summary',version=1,settings=settings,rows=rows,issues=issues))
def load_project(path):
    data=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict) or data.get('format')!='media-toolkit-summary' or data.get('version')!=1 or not isinstance(data.get('settings'),dict):raise ValueError('Not a supported Monthly Summary project.')
    if not isinstance(data.get('rows'),list) or not isinstance(data.get('issues'),list):raise ValueError('Project file is incomplete.')
    for row in data['rows']:
        if not isinstance(row,dict) or not all(k in row for k in ('path','kind','source','capture_local','size','mtime_ns','duration','proposed_name')):raise ValueError('Project contains incomplete media records.')
        if row['kind'] not in {'video','photo'} or not core.reel.parse_time(row['capture_local']):raise ValueError('Invalid media record in project.')
    return data

def timestamp(text):
    dt=core.reel.parse_time(text)
    if not dt:return text
    suffix='local time'
    if dt.tzinfo is not None:
        from capture_timezones import localize_container
        config=core.apply_profile(dict(timezone='America/Chicago'))
        local,_=localize_container(dt,config)
        suffix=local.tzname() if local.utcoffset()==dt.utcoffset() else 'UTC'+dt.strftime('%z')[:3]+':'+dt.strftime('%z')[3:]
    return dt.strftime('%b %d, %Y').replace(' 0',' ')+ ' · '+dt.strftime('%I:%M %p').lstrip('0')+' '+suffix

def flags(row):
    result=[];name=Path(row['path']).name.lower()
    if row.get('screen_recording_reason') or re.search(r'screen[ _-]?(record|recording|capture)',name):result.append('Screen recording?')
    if re.search(r'screen[ _-]?shot|snip',name):result.append('Screenshot?')
    if row.get('duplicate_of'):result.append('Exact duplicate')
    return result

def find_duplicates(rows,progress=lambda *args:None):
    groups={};result={}
    for row in rows:groups.setdefault(row['size'],[]).append(row)
    candidates=[r for g in groups.values() if len(g)>1 for r in g]
    hashes={}
    for i,row in enumerate(candidates):
        progress(i,len(candidates),'Checking duplicates: '+Path(row['path']).name);core.unchanged(row)
        sha=hashlib.sha256()
        with Path(row['path']).open('rb') as f:
            while True:
                job_control.checkpoint();chunk=f.read(4*1024*1024)
                if not chunk:break
                sha.update(chunk)
        core.unchanged(row);digest=sha.hexdigest()
        if digest in hashes:result[row['path']]=hashes[digest]
        else:hashes[digest]=row['path']
    return result

def selected(rows):return [r for r in rows if r.get('included',True)]
def render_rows(rows):return [{k:v for k,v in r.items() if k not in {'included','duplicate_of'}} for r in selected(rows)]
def estimate(rows,size,photo_seconds):
    rows=selected(rows);videos=sum(r['kind']=='video' for r in rows);photos=len(rows)-videos
    seconds=sum(math.ceil((float(r['duration']) if r['kind']=='video' else photo_seconds)*30-1e-7)/30 for r in rows)
    # Content-dependent VBR estimate, deliberately presented as a range.
    mbps={'1080p':(6,18),'2K':(12,35),'4K':(25,80)}[size]
    low=seconds*(mbps[0]*1e6+192000)/8;high=seconds*(mbps[1]*1e6+192000)/8
    working=2*high+seconds*192000 # intermediate video + final copy + PCM stereo
    return dict(videos=videos,photos=photos,seconds=seconds,low=low,high=high,working=working)
def duration(seconds):
    seconds=max(0,round(seconds));return f'{seconds//3600:d}:{seconds%3600//60:02d}:{seconds%60:02d}'
def bytes_text(value):return f'{value/1024**3:.1f} GB' if value>=1024**3 else f'{value/1024**2:.0f} MB'
def completed_caches(output_dir):
    root=Path(output_dir).resolve()/'.monthly-summary-work';found=[]
    if not root.exists() or root.is_symlink() or getattr(root,'is_junction',lambda:False)():return []
    for folder in root.iterdir():
        if not re.fullmatch('[0-9a-f]{64}',folder.name) or folder.resolve().parent!=root or folder.is_symlink():continue
        if not (folder/'completed.json').is_file():continue
        items=list(folder.iterdir())
        if any(not p.is_file() or p.is_symlink() for p in items):continue
        found.append((folder,sum(p.stat().st_size for p in items)))
    return found

def clear_completed(output_dir,progress=lambda *args:None):
    caches=completed_caches(output_dir);freed=0;skipped=0
    for i,(folder,_) in enumerate(caches):
        progress(i,len(caches),'Clearing completed cache '+folder.name[:8])
        try:
            with core.export_lock(folder):
                # Revalidate immediately before deleting, and never touch the final MP4.
                valid=dict(completed_caches(output_dir))
                if folder not in valid:continue
                files=[p for p in folder.iterdir() if p.name not in {'export.lock','completed.json'}]
                for p in files:freed+=p.stat().st_size;p.unlink()
                (folder/'completed.json').unlink()
        except RuntimeError:skipped+=1
    return dict(freed=freed,skipped=skipped)
