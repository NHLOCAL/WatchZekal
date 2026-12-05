import tempfile
import unittest
from pathlib import Path

from split_pair import (AudioEnvelope, Cue, Measure, read_srt, timings, use_patch, write_srt)


class SplitPairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metric = Measure()

    def pair(self, source, target, duration=4000):
        return [Cue(12, 1000, 1000+duration, source)], [Cue(12, 1000, 1000+duration, target)]

    def test_short_pair_handles_legacy_linewrap_without_new_time(self):
        src, tgt = self.pair("Shalom\nYerushalayim", "שלום\nירושלים")
        a,b,info = use_patch(src,tgt,[],{},self.metric)
        self.assertEqual(a,[Cue(1,1000,5000,"Shalom Yerushalayim")])
        self.assertEqual(b,[Cue(1,1000,5000,"שלום ירושלים")])
        self.assertEqual(info["summary"]["split_parents"],0)

    def test_reviewed_pairs_and_timing_preserve_text_and_dual_ids(self):
        src,tgt = self.pair("A promise in quiet dawn; the promise outlived winter",
                            "הבטחה בבוקר שקט; ההבטחה נשארה אחרי החורף")
        a,b,info = use_patch(src,tgt,[],{12:{5:(2750,"reviewed")}},self.metric,{12:((5,3),)},True)
        self.assertEqual([x.end for x in a],[2750,5000])
        self.assertEqual([(x.num,x.start,x.end) for x in a],[(x.num,x.start,x.end) for x in b])
        self.assertEqual(" ".join(x.text for x in a),src[0].text)
        self.assertEqual(" ".join(x.text for x in b),tgt[0].text)
        self.assertEqual(info["summary"]["reviewed_pair_parents"],1)
        self.assertEqual(info["summary"]["reviewed_boundaries"],1)
        self.assertLessEqual(info["summary"]["max_source_px"],1088)
        self.assertLessEqual(info["summary"]["max_hebrew_px"],1088)

    def test_raw_source_anchor_requires_adjacent_text(self):
        src,tgt=self.pair("In winter the snow falls; in spring the small birds sing",
                          "בחורף יורד השלג; באביב הציפורים שרות")
        before=Cue(10,1000,2800,"In winter the snow falls;")
        after=Cue(11,2800,5000,"in spring the small birds sing")
        args=(src,tgt,[before,after],{},self.metric,{12:((5,3),)},True)
        a,b,info=use_patch(*args)
        self.assertEqual(a[1].start,2800)
        self.assertEqual(info["summary"]["prior_source_boundaries"],1)
        unmatched=Cue(10,1000,2800,"In winter the snow covers")
        a,b,info=use_patch(src,tgt,[unmatched,after],{},self.metric,{12:((5,3),)},True)
        self.assertEqual(info["summary"]["prior_source_boundaries"],0)
        self.assertEqual(info["summary"]["estimated_boundaries"],1)

    def test_draft_reports_automatic_phrase_pairs_for_review(self):
        src,tgt = self.pair("A promise in quiet dawn; the promise outlived winter",
                            "הבטחה בבוקר שקט; ההבטחה נשארה אחרי החורף")
        _,_,info = use_patch(src,tgt,[],{},self.metric)
        self.assertEqual(info["summary"]["unreviewed_phrase_pairs"],[12])

    def test_strict_requires_review_for_pixel_overflow(self):
        src,tgt = self.pair("A promise in quiet dawn; the promise outlived winter",
                            "הבטחה בבוקר שקט; ההבטחה נשארה אחרי החורף")
        with self.assertRaisesRegex(ValueError,"overflow requires reviewed phrase pair"):
            use_patch(src,tgt,[],{},self.metric,strict_pairs=True)
        with self.assertRaisesRegex(ValueError,"reviewed phrase pair still too wide"):
            use_patch(src,tgt,[],{},self.metric,phrase_pairs={12:((2,2),)})

    def test_acoustic_estimate_is_bounded_and_distinct_from_review(self):
        db=[-47]*500
        db[253:]=[-21]*247
        env=AudioEnvelope(values=db)
        got=env.pick(2360,1600,3450)
        self.assertIsNotNone(got)
        at,label,evidence=got
        self.assertTrue(2480<=at<=2570,(at,label,evidence))
        self.assertEqual(label,"acoustic_onset_estimate")
        self.assertLessEqual(abs(evidence["acoustic_shift_ms"]),340)
        self.assertIsNone(env.pick(2000,1600,3450))
        self.assertIsNone(env.pick(2360,1600,2200))

    def test_exact_reviewed_time_is_reserved_before_prior_candidate(self):
        source=Cue(8,1000,5000,"one two three")
        parts=((1,1,"one","אחד",10,10),
               (2,2,"two","שתיים",10,10),
               (3,3,"three","שלוש",10,10))
        got,evidence=timings(source,source.text.split(),parts,
                             {1:(2900,"prior_source_cue"),2:(3350,"reviewed")})
        self.assertEqual(got[2],(3350,"reviewed"))
        self.assertEqual(got[1][1],"estimated_phrase")
        self.assertLessEqual(got[1][0],2500)
        self.assertEqual(evidence,{})

    def test_invalid_or_mismatched_times_do_not_silently_render(self):
        src,tgt=self.pair("words","מילים")
        with self.assertRaisesRegex(ValueError,"identical ordered cue IDs"):
            use_patch(src,[Cue(12,1000,4500,"מילים")],[],{},self.metric)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"srt"
            out.write_text(write_srt(src),encoding="utf-8")
            self.assertEqual(read_srt(out),src)


if __name__=="__main__":
    unittest.main()
