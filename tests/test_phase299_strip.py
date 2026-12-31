"""The timeline must only read bounded, job-owned samples from the delivered stream."""
from pathlib import Path
import tempfile
import threading
import unittest
from uuid import uuid4

from coresome import creator_media as media
from coresome.creator_queue import CreatorQueue


class Samples(unittest.TestCase):
    def test_subsecond_and_long_geometry(self):
        for size in ((1080,1920),(1920,1080),(840,840),(4096,1024)):
            for rate in (16,24,30,60):
                for count in (1,2,rate*3,rate*120):
                    strip=media.Filmstrip(count,rate,size)
                    self.assertLessEqual(len(strip.samples),48)
                    self.assertTrue(0 in strip.samples and count-1 in strip.samples)
                    self.assertEqual(list(strip.samples),sorted(strip.samples))
                    self.assertEqual(list(strip.samples.values()),list(range(len(strip.samples))))
                    self.assertLessEqual(strip.image.width*strip.image.height,144*72*48)

    def test_pictures_and_access(self):
        from PIL import Image
        import av
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            uid=str(uuid4())
            stage=root/uid
            stage.mkdir()
            path=stage/"filmstrip.png"
            stream=(av.VideoFrame.from_image(Image.new("RGB",(160,90),(i*4,)*3)) for i in range(60))
            meta=media.encode_mp4([],stage/"out.mp4",(160,90),24,lambda:None,
                                  composition=(60,stream),filmstrip=path)
            info=meta["filmstrip"]
            self.assertEqual(len(info["samples"]),10)
            with Image.open(path) as sheet:
                for k,frame in enumerate(info["samples"]):
                    pixel=sheet.getpixel(((k%8)*128+64,(k//8)*72+36))
                    self.assertLess(abs(pixel[0]-frame*4),5)
            with self.assertRaises(FileExistsError):
                media.Filmstrip(2,30,(160,90)).save(path)
            job=dict(state="completed",kind="import",output=meta)
            class Fake:
                lock=threading.Lock()
                staging=root
                def _get(self,key):
                    if key!=uid:
                        raise FileNotFoundError
                    return job
            q=Fake()
            stream,name=CreatorQueue.open_media(q,uid,"filmstrip")
            with stream as f:
                self.assertEqual(f.read(),path.read_bytes())
            self.assertEqual(name,path.name)
            for key,kind in [("state","encoding"),("kind","music"),("output",{"frames":60})]:
                old=job[key]
                job[key]=kind
                with self.assertRaises(FileNotFoundError):
                    CreatorQueue.open_media(q,uid,"filmstrip")
                job[key]=old
            with self.assertRaises(FileNotFoundError):
                CreatorQueue.open_media(q,str(uuid4()),"filmstrip")
            path.rename(stage/"original.png")
            path.symlink_to(stage/"original.png")
            with self.assertRaises((ValueError,OSError)):
                with CreatorQueue.open_media(q,uid,"filmstrip")[0]:
                    self.fail("A symlink must not be served")
