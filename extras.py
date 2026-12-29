import re
import sqlite3
from pathlib import Path

RATES = ['Unlimited','512K','1M','2M','5M','10M']
SUBS = {'No subtitles':'', 'Persian':'fa.*', 'English':'en.*', 'FA + EN':'fa.*,en.*'}
THEMES = {'Arch':('#0a1018','#55bcff','#68e7bd'), 'Matrix':('#05100b','#49d987','#8fffa4'),
          'Dracula':('#211e30','#bd93f9','#ff92ce'), 'Tokyo Night':('#161725','#7aa2f7','#9ece6a'),
          'Catppuccin':('#1e1e2e','#cba6f7','#94e2d5')}


def options(playlist, selection, rate, sub):
    args = []
    if playlist and selection.strip():
        spans = []
        for token in selection.split(','):
            if not re.fullmatch(r'[1-9][0-9]{0,5}(?:-[1-9][0-9]{0,5})?', token.strip()):
                raise ValueError('Use playlist positions like 1,3,5-8')
            parts = token.strip().split('-')
            if int(parts[0]) > int(parts[-1]):
                raise ValueError('Range must be ascending')
            spans.append(':'.join(parts))
        args += ['--playlist-items', ','.join(spans)]
    if rate not in RATES or sub not in SUBS:
        raise ValueError('Invalid preset')
    if rate != RATES[0]:
        args += ['--limit-rate', rate]
    if SUBS[sub]:
        args += ['--write-subs','--write-auto-subs','--sub-langs',SUBS[sub], '--convert-subs','srt']
    return args


class History:
    def __init__(self, folder):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(folder / 'history.db', timeout=0.3)
        self.db.execute('CREATE TABLE IF NOT EXISTS files(path TEXT UNIQUE, stamp TEXT)')

    def record(self, path):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO files VALUES (?,datetime('now','localtime'))", (str(path),))
            self.db.execute('DELETE FROM files WHERE rowid NOT IN (SELECT rowid FROM files ORDER BY rowid DESC LIMIT 300)')

    def recent(self):
        return [(Path(p), t) for p,t in self.db.execute('SELECT * FROM files ORDER BY rowid DESC')]

    def clear(self):
        with self.db:
            self.db.execute('DELETE FROM files')
