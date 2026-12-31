"""Signal the matrix actually used by the RGB compositor. Never guess on YUV imports."""
from pathlib import Path
import tempfile
import unittest
try:
    import av
    import numpy as np
except ImportError:
    av=None


@unittest.skipUnless(av is not None, "requires the Studio media runtime")
class Colour(unittest.TestCase):
    def test_explicit_matrix_preserves_samples_at_hd(self):
        from coresome import creator_media as media
        from scripts.phase299.colour import CHART
        chart=np.array(CHART,dtype=np.uint8).reshape(4,4,3)
        source=np.repeat(np.repeat(chart,270,axis=0),480,axis=1)
        frame=av.VideoFrame.from_ndarray(source,format="rgb24")
        with tempfile.TemporaryDirectory() as work:
            for tagged in (False,True):
                file=Path(work)/f"{tagged}.mp4"
                stream=(frame.reformat(format="yuv420p",dst_colorspace="ITU601") for _ in range(3))
                media.encode_mp4([],file,(1920,1080),24,lambda:None,
                    composition=(3,stream),rgb_composition=tagged)
                with av.open(str(file)) as result:
                    v=result.streams.video[0].codec_context
                    self.assertEqual((v.colorspace,v.color_range,v.color_trc,v.color_primaries),
                                     (6,1,1,1) if tagged else (2,0,2,2))
                    decoded=next(result.decode(video=0))
                    rgb=decoded.to_ndarray(format="rgb24")[135::270,240::480]
                    self.assertLessEqual(abs(rgb.astype(int)-chart).max(),4)
                    yuv=decoded.to_ndarray()
                    if not tagged:
                        control=yuv
                    else:
                        np.testing.assert_array_equal(yuv,control)

    def test_refuse_wrong_provenance(self):
        from coresome import creator_media as media
        with self.assertRaisesRegex(ValueError,"rendered RGB"):
            media.encode_mp4([],None,(1920,1080),24,lambda:None,rgb_composition=True)
