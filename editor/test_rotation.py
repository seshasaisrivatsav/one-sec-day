import io
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image,ImageDraw
from editor import core


class RotationTests(unittest.TestCase):
    def test_rotated_photo_video_and_export_progress(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);photo=root/'2020-02-02.png';video=root/'2020-02-01.mp4'
            image=Image.new('RGB',(160,160));draw=ImageDraw.Draw(image)
            colors=[(255,0,0),(0,255,0),(0,0,255),(255,255,0)]
            for box,color in zip([(0,0,79,79),(80,0,159,79),(0,80,79,159),(80,80,159,159)],colors):draw.rectangle(box,fill=color)
            image.save(photo)
            core.reel.run([core.reel.tool('ffmpeg'),'-v','error','-loop','1','-i',str(photo),'-t','2',
                           '-r','30','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-y',str(video)],timeout=30)
            source=dict(path=str(root),type='mobile',timezone='America/Chicago',video_clock='utc')
            project=core.fresh();project.update(month='2020-02',sources=[source])
            cfg=core.config(project,'2020-02',root/'output',(320,180));cfg['photo_zoom']=0
            for path in [photo,video]:
                rec=core.reel.describe(path,source)
                for angle,order in [(90,[2,0,3,1]),(180,[3,2,1,0]),(270,[1,3,0,2])]:
                    rec['rotation']=angle;row=core.reel.row_from(rec)
                    if rec['kind']=='photo':
                        frame=next(core.reel.photo_frames(row,cfg))
                    else:
                        output=root/f'rotation-{angle}.mkv'
                        core.reel.render_video(row,cfg,output,core.reel.probe(path))
                        raw=core.reel.run([core.reel.tool('ffmpeg'),'-v','error','-i',str(output),'-frames:v','1','-f','image2pipe','-vcodec','png','pipe:1'],timeout=30)
                        frame=Image.open(io.BytesIO(raw)).convert('RGB')
                    for point,index in zip([(120,50),(200,50),(120,120),(200,120)],order):
                        self.assertLess(max(abs(a-b) for a,b in zip(frame.getpixel(point),colors[index])),40,(path,angle,point))
                project['records'].append(rec);core.select(project,rec)
            updates=[]
            movie=core.render_month(project,'2020-02',root/'month',(320,180),updates.append)
            core.reel.check_video(movie,29*30)
            self.assertTrue(updates[0].startswith('Rendered 0 of 29'))
            self.assertTrue(any(m.startswith('Rendered 29 of 29') for m in updates))
            self.assertIn('Assembling the monthly video…',updates)
            self.assertIn('Verifying the finished video…',updates)
            self.assertEqual(updates[-1],'Export complete')
            rows=core.reel.read_rows(root/'month'/'selection.csv')
            self.assertEqual(rows[0]['rotation'],'270')


if __name__=='__main__':unittest.main()
