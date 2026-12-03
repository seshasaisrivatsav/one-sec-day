"""Inspect and explicitly discard interrupted jobs in a chosen working directory."""
from pathlib import Path
import json,re
from monthly_summary import core,cleanup

def jobs(directory):
    root=Path(directory).resolve()/'.monthly-summary-work';result=[]
    if not root.exists():return result
    if not cleanup.safe_directory(root,root.parent):raise ValueError('Unsafe recovery root')
    for folder in root.iterdir():
        if not re.fullmatch('[0-9a-f]{64}',folder.name) or not cleanup.safe_directory(folder,root):continue
        manifest=folder/'manifest.json'
        if not manifest.is_file():continue
        data=json.loads(manifest.read_text(encoding='utf-8'))
        request=json.loads((folder/'request.json').read_text(encoding='utf-8')) if (folder/'request.json').exists() else {}
        files=list(folder.iterdir())
        result.append(dict(folder=str(folder),manifest=data,request=request,complete=(folder/'completed.json').exists(),bytes=sum(p.stat().st_size for p in files if p.is_file()),modified=max(p.stat().st_mtime for p in files)))
    return sorted(result,key=lambda x:x['modified'],reverse=True)

def discard(directory,folder):
    root=Path(directory).resolve();folder=Path(folder)
    with cleanup.output_lock(root):
        allowed={j['folder'] for j in jobs(root)}
        if str(folder) not in allowed:raise ValueError('Unknown recovery job')
        items=list(folder.iterdir())
        if any(not p.is_file() or p.is_symlink() for p in items):raise ValueError('Unexpected recovery contents')
        with core.export_lock(folder):
            for p in items:
                if p.name!='export.lock':p.unlink()
        (folder/'export.lock').unlink(missing_ok=True);folder.rmdir()
        return cleanup.clear_successful(root)
