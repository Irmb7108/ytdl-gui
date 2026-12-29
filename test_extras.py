from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from extras import History, options

class ExtraTests(unittest.TestCase):
    def test_range(self):
        self.assertEqual(options(True,'1, 3,5-8','Unlimited','No subtitles'),['--playlist-items','1,3,5:8'])

    def test_bad_selection(self):
        for bad in ['0','2-1','4,,5','--help','0:10','1-2-3']:
            with self.assertRaises(ValueError):
                options(True,bad,'Unlimited','English')

    def test_single(self):
        self.assertEqual(options(False,'1-2','Unlimited','No subtitles'),[])

    def test_limits(self):
        self.assertEqual(options(False,'','1M','English')[:2],['--limit-rate','1M'])
        self.assertIn('fa.*,en.*',options(True,'','5M','FA + EN'))
        with self.assertRaises(ValueError):
            options(False,'','-1','English')

    def test_db(self):
        with TemporaryDirectory() as d:
            path = Path(d)/"A's movie.mp4"
            path.touch()
            h = History(Path(d))
            h.record(path)
            h.record(path)
            h.db.close()
            h = History(Path(d))
            self.assertEqual([p for p,_ in h.recent()],[path])
            h.clear()
            self.assertEqual(h.recent(),[])
            self.assertTrue(path.is_file())
            h.db.close()

    def test_history_limit(self):
        with TemporaryDirectory() as d:
            h = History(Path(d))
            for n in range(302):
                h.record(Path(str(n)))
            self.assertEqual(len(h.recent()),300)
            self.assertEqual(h.recent()[0][0],Path('301'))
            h.db.close()
