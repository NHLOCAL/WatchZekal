import os, unittest
from unittest.mock import patch
from render_watch import Cue
from rhyme_text import payload, validate, request
from lyric_style import safest_break, reading_flags, background

class TestRhymeAndStyle(unittest.TestCase):
 def setUp(self):
  self.c=[Cue(3,1200,4200,"source"),Cue(7,4300,7300,"another")]
 def test_only_text_and_duration_in_payload(self):
  rows=payload(self.c)["requested_cues"]
  self.assertEqual(rows[0],{"id":3,"seconds":3.0,"source":"source"})
  self.assertNotIn("audio",str(rows))
 def test_exact_id_check_and_order(self):
  answer={"cues":[{"id":3,"hebrew":"שורה ראשונה"},{"id":7,"hebrew":"שורה שנייה"}],"review":[]}
  self.assertEqual(list(validate(answer,self.c)[0]),[3,7])
  answer["cues"].reverse()
  with self.assertRaises(ValueError):validate(answer,self.c)
 def test_invalid_lines(self):
  with self.assertRaises(ValueError):
   validate({"cues":[{"id":3,"hebrew":"hello"},{"id":7,"hebrew":"סוף"}]},self.c)
 def test_wrap_keeps_preposition_with_object(self):
  b=safest_break("הלכתי לאט עם המשפחה שלי אל הבית",len,20)
  self.assertNotIn(b[0].split()[-1],{"עם","אל"})
  self.assertLessEqual(max(map(len,b)),20)
 def test_long_word_not_wrapped_by_heuristic(self):
  self.assertIsNone(safest_break("Extraordinarilylongword is here",len,10))
 def test_dual_density_independent_flag(self):
  self.assertIn("dual_above_25_cps",reading_flags("a"*22,"א"*14,1.3,1,1))
 def test_center_not_distracting(self):
  for theme in ("halo","folio"):
   for motif in ("horizon","rings","ridge"):
    im=background(theme,"amber",motif=motif)
    self.assertLess(max(im.getpixel((640,210))),45)
    self.assertLess(max(im.getpixel((640,468))),45)

if __name__=="__main__":unittest.main()
