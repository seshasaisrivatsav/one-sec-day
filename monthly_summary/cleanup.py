"""Success-only cache lifecycle; never follow links or remove source/output files."""
from pathlib import Path
from contextlib import ExitStack,contextmanager
import hashlib,json,os,re,shutil
from monthly_summary import core
from monthly_summary.paths import runtime_dir

@contextmanager
def output_lock(output_dir):
    root=Path(output_dir).resolve()
    key=hashlib.sha256(os.path.normcase(str(root)).encode()).hexdigest()
    folder=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'.cache')))/'MediaToolkit'/'export-locks'/key
    folder.mkdir(parents=True,exist_ok=True)
    with core.export_lock(folder):yield

def safe_directory(path,parent):
    return path.is_dir() and not path.is_symlink() and not getattr(path,'is_junction',lambda:False)() and path.resolve().parent==parent.resolve()

def clear_successful(output_dir):
    """Caller holds output_lock. Preserve interrupted jobs and their shared cache."""
    parent=Path(output_dir).resolve();roots=[];jobs=[];empty=[];incomplete=False
    for name in ('.monthly-summary-work','.monthly-summary-clips','.monthly-summary-photos'):
        root=parent/name
        if not root.exists():continue
        if not safe_directory(root,parent):raise ValueError('Unsafe cache directory: '+str(root))
        roots.append(root)
        for folder in root.iterdir():
            if not re.fullmatch('[0-9a-f]{64}',folder.name) or not safe_directory(folder,root):raise ValueError('Unexpected cache entry: '+str(folder))
            for item in folder.iterdir():
                if not item.is_file() or item.is_symlink():raise ValueError('Unexpected cache contents: '+str(item))
            if name=='.monthly-summary-work':
                marker=folder/'completed.json'
                if not marker.exists():
                    if all(p.name in {'export.lock','request.json'} for p in folder.iterdir()):empty.append(folder)
                    else:incomplete=True
                    continue
                info=json.loads(marker.read_text())
                if not isinstance(info,dict) or not {'output','bytes'}<=info.keys():raise ValueError('Invalid completion record: '+str(marker))
                output=Path(info['output'])
                if not output.is_absolute() or not output.is_file() or output.stat().st_size!=info['bytes']:
                    raise ValueError('Completed output is missing or changed; preserving cache: '+str(folder))
                jobs.append(folder)
    targets=list(jobs)+empty
    if not incomplete:
        for root in roots:
            if root.name!='.monthly-summary-work':targets.extend(root.iterdir())
    # Acquire every target lock before deleting anything. Older app builds use these locks too.
    with ExitStack() as locks:
        for folder in sorted(targets):locks.enter_context(core.export_lock(folder))
        for folder in jobs:
            report=runtime_dir()/'export-reports'/folder.name;report.mkdir(parents=True,exist_ok=True)
            for name in ('request.json','manifest.json','preflight.json','skipped-photos.json','chapters.json','completed.json'):
                if (folder/name).exists():shutil.copy2(folder/name,report/name)
        removed=0
        for folder in targets:
            for item in folder.iterdir():
                if item.name!='export.lock':item.unlink();removed+=1
    for folder in targets:
        (folder/'export.lock').unlink(missing_ok=True);folder.rmdir()
    for root in roots:
        if not any(root.iterdir()):root.rmdir()
    return dict(files_removed=removed,interrupted_jobs_preserved=incomplete)
