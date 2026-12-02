"""Build an onedir Windows executable with FFmpeg; no media/profile is published."""
import argparse,os,shutil,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--ffmpeg-bin');p.add_argument('--console',action='store_true');p.add_argument('--dist-dir',default=str(root/'dist'));args=p.parse_args()
dist=Path(args.dist_dir).resolve()
ffdir=Path(args.ffmpeg_bin) if args.ffmpeg_bin else Path(shutil.which('ffmpeg') or root/'bin'/'ffmpeg.exe').parent
for name in ['ffmpeg.exe','ffprobe.exe']:
    if not (ffdir/name).is_file():raise SystemExit('Missing '+str(ffdir/name))
command=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--console' if args.console else '--windowed','--onedir','--name','MediaToolkit',
    '--paths',str(root),'--distpath',str(dist),'--workpath',str(root/'runtime'/'packaging'),
    '--specpath',str(root/'runtime'/'packaging'),'--collect-all','pillow_heif','--collect-data','tzdata']
for file in [ffdir/'ffmpeg.exe',ffdir/'ffprobe.exe',*ffdir.glob('*.dll')]:
    command+=['--add-binary',str(file)+os.pathsep+'bin']
license=ffdir.parent/'LICENSE.txt'
if license.exists():command+=['--add-data',str(license)+os.pathsep+'licenses/ffmpeg']
command.append(str(root/'monthly_summary'/'desktop_entry.py'))
# Exclude unrelated application DLLs (e.g. Poppler ICU) from build resolution.
# Qt uses Windows' ICU; picking another application's ICU breaks QtWidgets.
env=dict(os.environ)
env['PATH']=os.pathsep.join([str(Path(os.environ.get('WINDIR','C:/Windows'))/'System32'),
    os.environ.get('WINDIR','C:/Windows'),str(Path(sys.executable).parent),str(ffdir)])
subprocess.run(command,cwd=root,env=env,check=True)
profile=root/'configs'/'travel-timezones.local.json'
if profile.exists():
    dest=dist/'MediaToolkit'/'configs';dest.mkdir(exist_ok=True);shutil.copy2(profile,dest/profile.name)
print('Executable: '+str(dist/'MediaToolkit'/'MediaToolkit.exe'))
