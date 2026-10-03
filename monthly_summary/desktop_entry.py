"""Frozen desktop entry point, with a packaged-runtime smoke test."""
import os,sys,json,traceback
from pathlib import Path
if getattr(sys,'frozen',False):
    profile=Path(sys.executable).parent/'configs'/'travel-timezones.local.json'
    if profile.exists():os.environ['MEDIA_TOOLKIT_TIMEZONE_PROFILE']=str(profile)
if '--self-test' in sys.argv:os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6 import QtWidgets
from monthly_summary.app import Window,configure_font
from monthly_summary import core

def main():
    app=QtWidgets.QApplication(sys.argv);app.setStyle('Fusion');configure_font(app)
    if '--self-test' in sys.argv:
        target=Path(sys.argv[sys.argv.index('--self-test')+1]);target.mkdir(parents=True,exist_ok=True)
        try:
            window=Window();assert window.tabs.count()==3
            photo=target/'2026-09-01_12-00-00.jpg';core.reel.Image.new('RGB',(320,180),'blue').save(photo)
            rows,issues=core.scan([dict(path=str(target),type='camera',kind='photo')],'2026-09')
            assert len(rows)==1 and not issues
            core.export(rows,target/'smoke.mp4',photo_seconds=1,zoom=False)
            video=core.reel.video_stream(core.reel.probe(target/'smoke.mp4'))
            assert (video['width'],video['height'],int(video['nb_frames']))==(3840,2160,30)
            from capture_timezones import apply_profile
            profile=apply_profile(dict(timezone='America/Chicago'))
            report=dict(ok=True,ffmpeg=core.reel.tool('ffmpeg'),video=video,timezone_profile=profile.get('timezone_profile_version'))
            (target/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8');window.close();return 0
        except Exception:
            (target/'error.txt').write_text(traceback.format_exc(),encoding='utf-8');return 1
    window=Window();window.show();return app.exec()

if __name__=='__main__':sys.exit(main())
