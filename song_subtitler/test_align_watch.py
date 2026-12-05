import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from align_watch import Cue, align, read, write

class TimelineTest(unittest.TestCase):
    def test_numeric_ids_are_not_the_alignment_signal(self):
        src=[Cue(1000,1900,'first'),Cue(2100,3000,'second')]
        he=[Cue(950,1930,'ראשון'),Cue(2070,3010,'שני')]
        a,b,d=align(src,he,3200)
        self.assertEqual([(i.start,i.end) for i in a],[(i.start,i.end) for i in b])
        self.assertEqual([i.text for i in b],['ראשון','שני'])
        self.assertEqual(d['original_cues_retained'],2)
    def test_adjacent_split_can_match_one_phrase(self):
        src=[Cue(1000,3100,'one phrase')]
        he=[Cue(1000,1900,'חלק'),Cue(1900,3100,'והמשך')]
        a,b,d=align(src,he,3400)
        self.assertEqual(b,[Cue(1000,3100,'חלק והמשך')])
    def test_unmatched_cue_is_reported(self):
        src=[Cue(1000,1700,'one'),Cue(3800,4600,'missing')]
        he=[Cue(1030,1690,'אחד')]
        a,b,d=align(src,he,5000)
        self.assertEqual(len(a),1)
        self.assertEqual(d['flags'][-1]['kind'],'missing_translation')
        self.assertEqual(d['flags'][-1]['start_ms'],3800)
    def test_roundtrip_limits_audio_end_and_overlap(self):
        src=[Cue(1000,2000,'א'),Cue(1850,3800,'ב')]
        he=[Cue(1000,2000,'ג'),Cue(1850,3800,'ד')]
        a,b,_=align(src,he,3000)
        self.assertLessEqual(a[0].end,a[1].start)
        self.assertEqual(a[-1].end,3000)
        with TemporaryDirectory() as td:
            p=Path(td)/'sample.srt';write(p,b);self.assertEqual(read(p),b)
if __name__=='__main__':unittest.main()
