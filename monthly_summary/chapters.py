"""Frame-accurate week boundaries, plus paste-ready YouTube timestamps."""
from datetime import datetime
from pathlib import Path
import json

def timestamp(seconds):
    seconds=int(seconds);hours,seconds=divmod(seconds,3600);minutes,seconds=divmod(seconds,60)
    return f'{hours}:{minutes:02}:{seconds:02}' if hours else f'{minutes:02}:{seconds:02}'

def build(rows,counts):
    if len(rows)!=len(counts):raise ValueError('Chapter rows/counts mismatch')
    groups=[];frame=0
    for row,count in zip(rows,counts):
        date=datetime.fromisoformat(row['capture_local']);key=(date.strftime('%Y-%m'),(date.day-1)//7+1)
        if not groups or groups[-1]['key']!=key:groups.append(dict(key=key,start_frame=frame,kinds=set()))
        groups[-1]['kinds'].add(row['kind']);frame+=count
    months={g['key'][0] for g in groups};seen=set();chapters=[]
    for group in groups:
        month,week=group['key'];title=(month+' ' if len(months)>1 else '')+f'Week {week}'
        if group['key'] in seen:title+=' ('+('/'.join(sorted(k+'s' for k in group['kinds'])))+' continued)'
        seen.add(group['key']);start=group['start_frame']//30
        chapters.append(dict(timestamp=timestamp(start),start_seconds=start,start_frame=group['start_frame'],title=title))
    warnings=[]
    if len(chapters)<3:warnings.append('YouTube chapters require at least three timestamps.')
    ends=[c['start_seconds'] for c in chapters[1:]]+[frame/30]
    if any(end-c['start_seconds']<10 for c,end in zip(chapters,ends)):warnings.append('Some chapters are under 10 seconds; YouTube may not enable chapters. The log preserves the actual week boundaries.')
    return dict(fps=30,total_frames=frame,chapters=chapters,warnings=warnings)

def write(output,report):
    output=Path(output);text=output.with_suffix('.chapters.txt');details=output.with_suffix('.chapters.json')
    # User-authored chapter files are never silently overwritten.
    if text.exists() or details.exists():raise FileExistsError('Chapter sidecar already exists; refusing overwrite.')
    content='\n'.join(c['timestamp']+' '+c['title'] for c in report['chapters'])+'\n'
    with details.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    with text.open('x',encoding='utf-8') as f:f.write(content)
    return text
