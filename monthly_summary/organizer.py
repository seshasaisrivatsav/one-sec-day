"""Preview and apply bounded, non-overwriting moves from Dump to its year folder."""
from pathlib import Path
from datetime import datetime
import calendar,json,os,re,shutil,subprocess
from monthly_summary import core

VIDEO=core.reel.VIDEO|{'.wmv','.webm','.mpg','.mpeg'}
PHOTO=core.reel.PHOTO|core.reel.RAW

def beneath(path,root):
    return path==root or root in path.parents

def capture(path,source):
    if path.suffix.lower() not in core.reel.RAW:
        config=core.apply_profile(dict(type=source,timezone='America/Chicago',video_clock='utc' if source=='mobile' else 'local'))
        row=core.reel.describe(path,config)
        return row['capture_local'],row.get('warnings','')
    tool=shutil.which('exiftool')
    if not tool:
        candidate=Path.home()/'Downloads/exiftool-13.32_64/exiftool-13.32_64/exiftool.exe'
        if candidate.exists():tool=str(candidate)
    if tool:
        result=subprocess.run([tool,'-json','-DateTimeOriginal','-CreateDate','-OffsetTimeOriginal',str(path)],capture_output=True,check=True,timeout=60)
        metadata=json.loads(result.stdout)[0]
        for key in ['DateTimeOriginal','CreateDate']:
            dt=core.reel.parse_time(metadata.get(key))
            if dt:return dt.isoformat(),'RAW '+key+'; camera local clock'
    stamp,_,warning=core.reel.filename_date(path)
    return stamp,warning or 'RAW filename timestamp fallback'

def month_directory(yearroot,month):
    names={calendar.month_abbr[month].lower(),calendar.month_name[month].lower()}
    candidates=[]
    for p in yearroot.iterdir():
        if not p.is_dir() or p.name.lower()=='dump':continue
        words=re.findall(r'[a-z]+|\d+',p.name.lower())
        if any(len(w)==4 and w.isdigit() and w!=yearroot.name for w in words):continue
        if re.match(rf'^0?{month}(?:\D|$)',p.name) or names.intersection(words) or re.match(rf'^{yearroot.name}[-_]0?{month}(?:\D|$)',p.name):candidates.append(p)
    if len(candidates)>1:raise ValueError('Multiple matching month folders: '+', '.join(str(p) for p in candidates))
    return candidates[0] if candidates else yearroot/f'{month} {calendar.month_abbr[month]} {yearroot.name}'

def media_directory(month,kind):
    aliases={'photo':{'photo','photos','pic','pics','pictures','images'},'video':{'video','videos','vid','vids'}}[kind]
    matches=[p for p in month.iterdir() if p.is_dir() and p.name.lower() in aliases] if month.exists() else []
    if len(matches)>1:raise ValueError('Multiple '+kind+' folders: '+', '.join(str(p) for p in matches))
    return matches[0] if matches else month/('Photos' if kind=='photo' else 'Videos')

def plan(dump,source='camera',recursive=True,progress=lambda *a:None):
    supplied=Path(dump).absolute();root=supplied.resolve()
    if not root.is_dir():raise ValueError('Dump folder not found.')
    if root!=supplied or supplied.is_symlink() or getattr(supplied,'is_junction',lambda:False)():raise ValueError('Choose a real folder, not a linked directory.')
    yearroot=root.parent
    if not re.fullmatch(r'\d{4}',yearroot.name):raise ValueError('Choose a Dump folder directly inside its year folder, for example 2026/Dump.')
    files=[];issues=[]
    def error(e):raise e
    for folder,dirs,names in os.walk(root,onerror=error):
        safe=[]
        for name in dirs:
            p=Path(folder)/name
            if p.is_symlink() or getattr(p,'is_junction',lambda:False)():issues.append(dict(path=str(p),reason='Linked subfolder skipped.'))
            elif recursive and not name.startswith('.'):safe.append(name)
        dirs[:]=safe
        for name in sorted(names):
            p=Path(folder)/name
            if p.is_symlink():issues.append(dict(path=str(p),reason='Linked file skipped.'));continue
            if p.suffix.lower() in PHOTO|VIDEO:files.append(p)
            else:issues.append(dict(path=str(p),reason='Unsupported file left in Dump.'))
    rows=[];reserved=set()
    for i,p in enumerate(files):
        progress(i,len(files),'Reading '+p.name)
        try:
            stamp,warning=capture(p,source);dt=core.reel.parse_time(stamp)
            if not dt:raise ValueError('No trustworthy capture date; left in Dump.')
            if str(dt.year)!=yearroot.name:raise ValueError(f'Capture year {dt.year} differs from destination year {yearroot.name}; left in Dump.')
            kind='photo' if p.suffix.lower() in PHOTO else 'video'
            folder=media_directory(month_directory(yearroot,dt.month),kind)
            resolved=folder.resolve()
            if not beneath(resolved,yearroot) or beneath(resolved,root):raise ValueError('Destination is outside the year folder or inside Dump.')
            dest=folder/p.name;counter=1
            while dest.exists() or str(dest).casefold() in reserved:
                dest=folder/f'{p.stem}_{counter}{p.suffix}';counter+=1
            reserved.add(str(dest).casefold());stat=p.stat()
            rows.append(dict(source=str(p),destination=str(dest),capture=stamp,kind=kind,size=stat.st_size,mtime_ns=stat.st_mtime_ns,warning=warning))
        except Exception as e:issues.append(dict(path=str(p),reason=str(e)))
    rows.sort(key=lambda r:(r['capture'],r['source']))
    progress(len(files),len(files),f'{len(rows)} ready to move; {len(issues)} left for review')
    return dict(dump=str(root),yearroot=str(yearroot),rows=rows,issues=issues)

def move(plan,journal,progress=lambda *a:None):
    root=Path(plan['dump']).resolve();yearroot=Path(plan['yearroot']).resolve()
    if root.parent!=yearroot:raise ValueError('Invalid year destination.')
    # Validate EVERY source and target before moving any files.
    for row in plan['rows']:
        src=Path(row['source']);dst=Path(row['destination'])
        if src.resolve()!=src or not beneath(src.resolve(),root) or not beneath(dst.resolve(),yearroot) or beneath(dst.resolve(),root):raise ValueError('Source/destination path changed or escaped permitted folders.')
        if dst.exists():raise ValueError('Destination appeared since preview; scan again: '+str(dst))
        stat=src.stat()
        if (stat.st_size,stat.st_mtime_ns)!=(row['size'],row['mtime_ns']):raise ValueError('Source changed since preview: '+str(src))
    journal=Path(journal);journal.parent.mkdir(parents=True,exist_ok=True);completed=0
    with journal.open('a',encoding='utf-8') as log:
        for row in plan['rows']:
            src=Path(row['source']);dst=Path(row['destination']);dst.parent.mkdir(parents=True,exist_ok=True)
            if not beneath(dst.parent.resolve(),yearroot) or beneath(dst.parent.resolve(),root) or dst.exists():raise ValueError('Destination changed; preview again.')
            stat=src.stat()
            if not beneath(src.resolve(),root) or (stat.st_size,stat.st_mtime_ns)!=(row['size'],row['mtime_ns']):raise ValueError('Source changed; preview again.')
            event=dict(row,stage='planned');log.write(json.dumps(event)+'\n');log.flush();os.fsync(log.fileno())
            # Same-volume move beneath the year root. No content re-encoding or timestamp renaming.
            if os.name=='nt':src.rename(dst) # Windows refuses an existing destination.
            else:
                os.link(src,dst);src.unlink() # Exclusive creation on POSIX, never replace.
            event['stage']='complete';log.write(json.dumps(event)+'\n');log.flush();completed+=1
            progress(completed,len(plan['rows']),'Moved '+src.name)
    return dict(completed=completed,journal=str(journal),issues=plan['issues'])
