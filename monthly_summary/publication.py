"""Publish a verified render across drives without exposing an incomplete final file."""
from pathlib import Path
import hashlib,os,shutil,uuid
from monthly_summary import job_control

def publish(source,destination,progress):
    source=Path(source);destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists():raise ValueError('Output already exists; refusing overwrite.')
    if source.stat().st_dev==destination.parent.stat().st_dev:
        source.rename(destination);return
    return copy_verified(source,destination,progress)

def copy_verified(source,destination,progress):
    source=Path(source);destination=Path(destination)
    if destination.exists():raise ValueError('Output already exists; refusing overwrite.')
    size=source.stat().st_size
    if shutil.disk_usage(destination.parent).free<size+100*1024**2:raise ValueError('Final output drive has insufficient free space; working video retained.')
    temp=destination.with_name('.'+destination.name+'.'+uuid.uuid4().hex+'.partial')
    digest=hashlib.sha256();done=0
    try:
        with source.open('rb') as src,temp.open('xb') as dst:
            while True:
                job_control.checkpoint();chunk=src.read(8*1024**2)
                if not chunk:break
                if shutil.disk_usage(destination.parent).free<len(chunk)+100*1024**2:raise ValueError('Final drive is nearly full; working video retained.')
                dst.write(chunk);digest.update(chunk);done+=len(chunk);progress(done,size*2,'Copying final video')
            dst.flush();os.fsync(dst.fileno())
        verified=hashlib.sha256()
        with temp.open('rb') as check:
            while True:
                job_control.checkpoint();chunk=check.read(8*1024**2)
                if not chunk:break
                verified.update(chunk);done+=len(chunk);progress(done,size*2,'Verifying copied video')
        if verified.digest()!=digest.digest():raise ValueError('Final copy checksum failed; working video retained.')
        if destination.exists():raise ValueError('Output appeared during export; refusing overwrite.')
        job_control.checkpoint();temp.rename(destination);source.unlink()
    finally:temp.unlink(missing_ok=True)
