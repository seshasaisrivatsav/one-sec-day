"""Optional measured selection between one and two render workers."""
from pathlib import Path
import hashlib,json,os,platform,tempfile,time,statistics
from monthly_summary import core,pipeline,job_control
from monthly_summary.paths import runtime_dir

def profile_key(root,size,encoder):
    root=Path(root).resolve();device=root.stat().st_dev if root.exists() else str(root.anchor)
    return hashlib.sha256(json.dumps([platform.node(),os.cpu_count(),device,size,encoder,1]).encode()).hexdigest()

def choose_workers(root,size,encoder):
    if encoder not in {'h264_nvenc','h264_qsv'}:return 1
    try:
        report=json.loads((runtime_dir()/'render-tuning.json').read_text())
        value=int(report[profile_key(root,size,encoder)]['workers'])
        return value if value in (1,2) else 2
    except (OSError,ValueError,KeyError):return 2

def benchmark(root,size,progress):
    root=Path(root);root.mkdir(parents=True,exist_ok=True);encoder=core.choose_encoder(size)
    if encoder=='libx264':return dict(workers=1,encoder=encoder,explanation='CPU mode uses one worker.')
    samples={1:[],2:[]}
    with tempfile.TemporaryDirectory(prefix='.media-benchmark-',dir=root) as tmp:
        base=Path(tmp)
        for i,color in enumerate(('red','blue')):core.reel.Image.new('RGB',(1920,1080),color).save(base/f'2026-01-01_12-00-0{i}.jpg')
        video=base/'2026-01-01_12-00-02.mp4'
        core.run_ffmpeg(['-f','lavfi','-i','testsrc2=s=1280x720:r=30','-t','3','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',video],base,3,lambda f:None)
        rows,issues=core.scan([dict(path=str(base),type='camera',kind='auto')],'',filename_dates=True)
        if len(rows)!=3:raise RuntimeError('Benchmark fixture could not be read: '+str(issues))
        for trial in range(2):
            for workers in (1,2):
                job_control.checkpoint();trial_root=base/f'trial-{trial}-{workers}';trial_root.mkdir();work=trial_root/'job';work.mkdir()
                progress(trial*2+workers-1,4,f'Benchmarking {workers} worker(s), trial {trial+1}')
                started=time.monotonic()
                pipeline.render_segments(rows,trial_root/'benchmark.mp4',size,1,True,lambda *a:None,work,encoder,workers_override=workers)
                samples[workers].append(time.monotonic()-started)
    medians={k:statistics.median(v) for k,v in samples.items()}
    workers=2 if medians[2]<medians[1]*.9 else 1
    report=dict(workers=workers,encoder=encoder,seconds=medians,samples=samples,measured_at=time.time(),note='Synthetic mixed-media sample; real month performance varies.')
    path=runtime_dir()/'render-tuning.json'
    try:profiles=json.loads(path.read_text())
    except (OSError,ValueError):profiles={}
    profiles[profile_key(root,size,encoder)]=report;core.reel.write_json(path,profiles)
    return report
