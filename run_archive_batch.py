"""Bounded parallel year jobs; final directory contains only YYYY_MM.mp4 movies."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import hashlib
import sqlite3

import daily_reel as r
import highlights
from capture_timezones import apply_profile,localize_container,conversion_warning


def sources_for(year,profile_path=None):
    paths=([('camera',Path('D:/')/str(year)),('mobile',Path('F:/MOBILE_UPLOADS')/str(year))] if year<2024 else
           [('camera',Path('G:/HOME_MEDIA_POST_2024/CAMERA_UPLOADS')/str(year)),
            ('mobile',Path('G:/HOME_MEDIA_POST_2024/MOBILE_UPLOADS')/str(year))])
    return [apply_profile(dict(type=kind,path=str(path),timezone='America/Chicago',video_clock='utc' if kind=='mobile' else 'local'),profile_path)
            for kind,path in paths if path.is_dir()]


def seed_metadata(previous,year,cfg):
    """Reuse unchanged file metadata, recalculating UTC-derived dates under the new rules."""
    old=Path(previous)/'years'/str(year)
    if not (old/'config.json').exists() or not (old/'metadata-cache.sqlite').exists():return 0
    old_cfg=json.loads((old/'config.json').read_text(encoding='utf-8'))
    source_db=sqlite3.connect(f'{(old/"metadata-cache.sqlite").as_uri()}?mode=ro',uri=True)
    target_db=sqlite3.connect(str(Path(cfg['output'])/'metadata-cache.sqlite'))
    count=0
    try:
        target_db.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY,payload TEXT)')
        for old_key,payload in source_db.execute('SELECT key,payload FROM cache'):
            try:
                record=json.loads(payload);path=Path(record['path']);stat=path.stat()
                old_source=next(s for s in old_cfg['sources'] if s['type']==record['source'] and r.beneath(path,s['path']))
                expected=hashlib.sha256(json.dumps([r.VERSION,str(path),stat.st_size,stat.st_mtime_ns,old_source],sort_keys=True).encode()).hexdigest()
                if old_key!=expected:continue
                new_source=next(s for s in cfg['sources'] if s['path']==old_source['path'] and s['type']==old_source['type'])
                if record['date_source']=='container creation_time' and old_source['video_clock']=='utc':
                    instant=r.parse_time(record['capture_local'])
                    if not instant or instant.tzinfo is None:continue
                    local,zone=localize_container(instant,new_source)
                    record.update(capture_local=local.isoformat(),day=local.date().isoformat(),warnings=conversion_warning(local,zone,new_source))
                    if record.get('screen_recording_reason'):record['warnings']+=' | '+record['screen_recording_reason']
                key=hashlib.sha256(json.dumps([r.VERSION,str(path),stat.st_size,stat.st_mtime_ns,new_source],sort_keys=True).encode()).hexdigest()
                target_db.execute('INSERT OR REPLACE INTO cache VALUES (?,?)',(key,json.dumps(record)));count+=1
            except (OSError,KeyError,StopIteration,ValueError):continue
        target_db.commit()
    finally:source_db.close();target_db.close()
    return count


def verify_movie(path,month,width=2560,height=1440):
    info=r.probe(path);video=r.video_stream(info)
    if not video or (video['width'],video['height'])!=(width,height):raise ValueError('Unexpected video dimensions')
    if Fraction(video['avg_frame_rate'])!=30:raise ValueError('Unexpected frame rate')
    expected=len(r.month_days(month))
    if abs(float(info['format']['duration'])-expected)>.15:raise ValueError('Unexpected month duration')
    return dict(width=width,height=height,fps=30,seconds=expected,bytes=Path(path).stat().st_size)


def publish(movie,month,output,work):
    """Stage and validate outside the clean output folder; never silently discard an older movie."""
    output=Path(output);work=Path(work);output.mkdir(parents=True,exist_ok=True)
    staging=work/'publish-staging';staging.mkdir(parents=True,exist_ok=True)
    name=month.replace('-','_')+'.mp4';temp=staging/name
    shutil.copy2(movie,temp);validation=verify_movie(temp,month)
    target=output/name;prior=None
    if target.exists():
        backups=work/'previous-videos';backups.mkdir(parents=True,exist_ok=True)
        prior=backups/(target.stem+'-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.mp4')
        target.rename(prior)
    try:temp.replace(target)
    except Exception:
        if prior and not target.exists():prior.rename(target)
        raise
    return validation


def run_year(manifest,year):
    root=Path(manifest['work']);folder=root/'years'/str(year);folder.mkdir(parents=True,exist_ok=True)
    first=f'{year}-01';last=f'{year}-{9 if year==2026 else 12:02d}'
    state=dict(year=year,pid=os.getpid(),stage='starting',months={},started_at=datetime.now(timezone.utc).isoformat())
    if manifest.get('resume') and (folder/'status.json').exists():
        previous=json.loads((folder/'status.json').read_text(encoding='utf-8-sig'))
        for month,item in previous.get('months',{}).items():
            if item.get('stage')=='complete':
                try:
                    verify_movie(Path(manifest['output'])/(month.replace('-','_')+'.mp4'),month)
                    state['months'][month]=item
                except Exception:pass
    def report(stage,**extra):
        state.update(stage=stage,updated_at=datetime.now(timezone.utc).isoformat(),**extra)
        r.write_json(folder/'status.json',state);r.emit(f'{year}: {stage} {extra}')
    try:
        if all(month in state['months'] for month in r.months_between(first,last)):
            report('complete');return 0
        cfg=dict(sources=manifest['sources'][str(year)],output=str(folder),start_month=first,end_month=last,
                 priority='video-first',width=2560,height=1440,fps=30,photo_zoom=.04,crf=18,audio=True)
        r.write_json(folder/'config.json',cfg);cfg=r.load_config(folder/'config.json')
        if manifest.get('previous_work'):
            report('updating_cached_dates',reused_records=seed_metadata(manifest['previous_work'],year,cfg))
        report('scanning');records=r.scan(cfg);rows=r.make_plan(cfg,records,reset=not manifest.get('resume',False))
        report('planned',candidates=len(records),missing_days=sum(row['kind']=='missing' for row in rows))
        for month in r.months_between(first,last):
            if month in state['months']:continue
            try:
                report('scoring',current_month=month)
                highlights.main(cfg,days=set(r.month_days(month)))
                report('rendering',current_month=month);r.render(cfg,month)
                report('publishing',current_month=month)
                validation=publish(folder/str(year)/(month+'.mp4'),month,manifest['output'],root)
                selected=[row for row in r.read_rows(folder/'selection.csv') if row['day'].startswith(month)]
                state['months'][month]=dict(stage='complete',**validation,
                     missing_days=sum(row['kind']=='missing' for row in selected),
                     videos=sum(row['kind']=='video' for row in selected),photos=sum(row['kind']=='photo' for row in selected))
                report('month_ready',current_month=month)
            except Exception as error:
                import traceback
                traceback.print_exc();state['months'][month]=dict(stage='failed',error=str(error));report('month_failed',current_month=month)
        failed=any(v['stage']!='complete' for v in state['months'].values())
        report('failed' if failed else 'complete');return 1 if failed else 0
    except Exception as error:
        import traceback
        traceback.print_exc();report('failed',error=str(error));return 1


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--work',required=True);parser.add_argument('--output')
    parser.add_argument('--workers',type=int,default=4);parser.add_argument('--year',type=int);parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--resume',action='store_true');parser.add_argument('--timezone-profile');parser.add_argument('--previous-work')
    args=parser.parse_args();root=Path(args.work).resolve();root.mkdir(parents=True,exist_ok=True)
    if args.year:
        manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8'));raise SystemExit(run_year(manifest,args.year))
    if not args.output:raise ValueError('--output required for batch coordinator')
    if not 1<=args.workers<=8:raise ValueError('Use 1 through 8 workers')
    output=Path(args.output).resolve()
    if root==output or output in root.parents or root in output.parents:raise ValueError('Work and video directories must be separate')
    sources={str(year):sources_for(year,args.timezone_profile) for year in range(2009,2027)}
    if any(not values for values in sources.values()):raise ValueError('At least one source directory is required per year')
    manifest=dict(output=str(output),work=str(root),sources=sources,width=2560,height=1440,fps=30,months=213,
                  priority='video-first (mobile before camera)',workers=args.workers,previous_work=args.previous_work)
    if args.resume:
        previous=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
        if any(previous.get(k)!=manifest.get(k) for k in ('sources','output','width','height','fps','priority')):
            raise ValueError('Resume requires unchanged sources, timezone profile, output and render settings')
    manifest['resume']=args.resume
    r.write_json(root/'manifest.json',manifest)
    if args.prepare:print(json.dumps(manifest,indent=2));return
    # Exclusive lock prevents a second live coordinator from writing the same outputs.
    lock=root/'batch.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.write(fd,str(os.getpid()).encode());os.close(fd)
    state=dict(pid=os.getpid(),stage='running',years={str(y):'queued' for y in range(2009,2027)})
    mutex=threading.Lock();logs=root/'logs';logs.mkdir(exist_ok=True)
    def update(year,stage):
        with mutex:
            state['years'][str(year)]=stage;state['updated_at']=datetime.now(timezone.utc).isoformat();r.write_json(root/'status.json',state)
    def worker(year):
        update(year,'running')
        with (logs/f'{year}.log').open('a',encoding='utf-8') as log:
            code=subprocess.run([sys.executable,'-u',str(Path(__file__).resolve()),'--work',str(root),'--year',str(year)],stdout=log,stderr=subprocess.STDOUT).returncode
        update(year,'complete' if code==0 else 'failed')
    try:
        # Start the refreshed 2026 media immediately alongside early archive years.
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures=[pool.submit(worker,y) for y in [2026]+list(range(2009,2026))]
            for future in as_completed(futures):future.result()
        state['stage']='complete' if all(s=='complete' for s in state['years'].values()) else 'failed'
        r.write_json(root/'status.json',state)
    finally:lock.unlink()


if __name__=='__main__':main()
