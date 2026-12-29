import sys
import time
import unittest
from main import command, parse_progress, validate, Job, VIDEO, AUDIO

URL = 'https://youtu.be/abcdefghijk'


class Tests(unittest.TestCase):
    def test_links(self):
        for u in [URL, 'https://www.youtube.com/watch?v=abcdefghijk',
                  'https://youtube.com/shorts/abcdefghijk?si=test']:
            validate(u, False)

    def test_bad_links(self):
        for u in ['--help', 'https://youtube.com.other.test/watch?v=abcdefghijk',
                  'https://x@youtube.com/watch?v=abcdefghijk', 'file:///tmp/a', '']:
            with self.assertRaises(ValueError):
                validate(u, False)

    def test_playlist(self):
        link = 'https://youtube.com/playlist?list=PL123'
        with self.assertRaises(ValueError):
            validate(link, False)
        self.assertIn('--yes-playlist', command(link, '.', '720p', True))
        self.assertIn('--no-playlist', command(URL+'?list=PL123', '.', '720p'))

    def test_formats(self):
        for key in [*VIDEO, *AUDIO]:
            args = command(URL, '/tmp/a b', key)
            self.assertEqual(args[-2:], ['--', URL])
            self.assertNotIn('--cookies-from-browser', args)
            self.assertIn('after_move:@FILE %(filepath)j', args)
            self.assertIn('--remux-video' if key in VIDEO else '-x', args)
        self.assertIn('320K', command(URL, '.', 'MP3 / 320 kbps'))
        self.assertIn('firefox', command(URL, '.', '720p', browser='firefox'))

    def test_progress(self):
        self.assertEqual(parse_progress('@DL 512 1024 NA 1024 63 NA NA downloading 137')[1:],
                         (50, '512.0 B', '1.0 KiB/s', '01:03'))
        self.assertEqual(parse_progress('@DL 12 12 NA NA NA 2 10 downloading 1')[1], 20)
        self.assertIsNone(parse_progress('@DL 42 NA NA NA NA NA NA downloading 2')[1])
        self.assertEqual(parse_progress('@DL 42 42 NA NA NA NA NA finished 1')[1], 99)

    def test_split_utf8(self):
        job = Job([sys.executable, '-c', "import os,time;os.write(1,b'\\xd8');time.sleep(.05);os.write(1,b'\\xa7\\nend')"])
        result = []
        for _ in range(300):
            lines, code = job.read()
            result.extend(lines)
            if code is not None:
                break
            time.sleep(.01)
        self.assertEqual(result, ['\u0627', 'end'])
        self.assertEqual(code, 0)

    def test_pause_resume_cancel(self):
        job = Job([sys.executable, '-c', 'import time;print(123,flush=True);time.sleep(20)'])
        try:
            for _ in range(200):
                if job.read()[0]:
                    break
                time.sleep(.01)
            job.toggle()
            time.sleep(.05)
            with open(f'/proc/{job.proc.pid}/status') as f:
                self.assertIn('T (stopped)', f.read())
            job.toggle()
            self.assertFalse(job.paused)
            job.toggle()
            job.cancel()
            for _ in range(500):
                _, code = job.read()
                if code is not None:
                    break
                time.sleep(.01)
            self.assertIsNotNone(code)
            self.assertTrue(job.cancelled)
        finally:
            if job.proc.poll() is None:
                job.proc.kill()
                job.proc.wait()
            job.proc.stdout.close()


if __name__ == '__main__':
    unittest.main()
