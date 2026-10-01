"""Read capture metadata and write a collision-safe move plan; never moves media."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import daily_reel as r


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--dump',required=True);parser.add_argument('--plan',required=True)
    args=parser.parse_args();root=Path(args.dump).resolve();files=[]
    for folder,dirs,names in os.walk(root):
        if Path(folder).is_symlink():raise ValueError('Unexpected linked directory')
        for name in names:
            path=Path(folder)/name
            if path.suffix.lower() in r.PHOTO|r.VIDEO:files.append(path)
    source=dict(type='mobile',path=str(root),timezone='America/Chicago',video_clock='utc')
    def inspect(path):
        try:return r.describe(path,source)
        except Exception as error:return dict(path=str(path),error=str(error))
    moves=[];unresolved=[];reserved=set()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for index,rec in enumerate(pool.map(inspect,files),1):
            if index%100==0:print(f'{index}/{len(files)} inspected',flush=True)
            if not rec.get('day'):
                unresolved.append(rec);continue
            captured=r.parse_time(rec['capture_local']);year=captured.year;month=captured.month
            yearroot=(Path('G:/HOME_MEDIA_POST_2024/MOBILE_UPLOADS') if year>=2024 else Path('F:/MOBILE_UPLOADS'))/str(year)
            monthroot=yearroot/f'{month} {captured.strftime("%b")} {year}'
            kind='pics' if rec['kind']=='photo' else 'vids'
            # Reuse the existing photo/video subdirectory when one is present.
            aliases=['pics','photos','pictures'] if kind=='pics' else ['vids','videos','video']
            children={p.name.lower():p for p in monthroot.iterdir() if p.is_dir()} if monthroot.exists() else {}
            destination=next((children[n] for n in aliases if n in children),monthroot/kind)
            original=Path(rec['path']);target=destination/original.name
            count=0
            while target.exists() or str(target).casefold() in reserved:
                count+=1;tag=hashlib.sha256(str(original).encode()).hexdigest()[:8]
                target=destination/f'{original.stem}_dump_{tag}_{count}{original.suffix}'
            reserved.add(str(target).casefold())
            moves.append(dict(source=str(original),destination=str(target),length=original.stat().st_size,
                              capture=rec['capture_local'],date_source=rec['date_source']))
    result=dict(dump=str(root),files=len(files),moves=moves,unresolved=unresolved,
                counts=dict(Counter(m['capture'][:7] for m in moves)))
    r.write_json(args.plan,result)
    print({k:result[k] for k in ['files','counts']},flush=True)
    print(f'{len(moves)} planned; {len(unresolved)} unresolved',flush=True)


if __name__=='__main__':main()
