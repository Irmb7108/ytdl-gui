#!/usr/bin/env python3
"""IR-MB 3.1 RC2 | Linux desktop front end for yt-dlp."""
import json
import sqlite3
import tempfile
from extras import History, options, THEMES, SUBS, RATES
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlsplit

VIDEO = {'Best available': 0, '2160p / 4K': 2160, '1440p': 1440,
         '1080p': 1080, '720p': 720, '480p': 480, '360p': 360}
AUDIO = {'MP3 / 320 kbps': 'mp3', 'M4A / AAC': 'm4a', 'Opus': 'opus', 'FLAC': 'flac'}
BROWSERS = ['firefox', 'brave', 'chrome', 'chromium']
HOSTS = {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be'}


def validate(url, playlist):
    u = urlsplit(url)
    if (u.scheme not in ('http', 'https') or u.netloc.lower() not in HOSTS
            or re.search(r'[\s\x00-\x1f\\]', url)):
        raise ValueError('Enter a YouTube or youtu.be link.')
    q = parse_qs(u.query)
    path = u.path.strip('/')
    if u.hostname == 'youtu.be':
        vid = path
    elif path == 'watch':
        vid = q.get('v', [''])[0]
    elif path.startswith(('shorts/', 'embed/', 'live/')):
        vid = path.split('/', 1)[1]
    else:
        vid = ''
    if path == 'playlist' and q.get('list') and u.hostname != 'youtu.be':
        if not playlist:
            raise ValueError('Choose Playlist to download this list.')
    elif not re.fullmatch('[a-zA-Z0-9_-]{11}', vid):
        raise ValueError('Use a video, Shorts, live or playlist link.')
    if playlist and not q.get('list'):
        raise ValueError('No playlist ID found. Choose Single video.')


def command(url, folder, quality, playlist=False, browser=None):
    validate(url, playlist)
    name = '%(title).145B [%(id)s]'
    if playlist:
        name = '%(playlist_title,playlist_id).120B/%(playlist_index)03d - ' + name
    progress = 'download:@DL ' + ' '.join('%(progress.' + key + ')s' for key in
        ('downloaded_bytes', 'total_bytes', 'total_bytes_estimate', 'speed', 'eta',
         'fragment_index', 'fragment_count', 'status')) + ' %(info.format_id)s'
    a = ['yt-dlp', '--ignore-config', '--no-simulate', '--quiet', '--progress',
         '--newline', '--color', 'never', '--encoding', 'utf-8', '--continue',
         '--no-mtime', '--no-overwrites', '--abort-on-unavailable-fragments',
         '--yes-playlist' if playlist else '--no-playlist', '-P', str(folder),
         '--progress-template', progress, '--progress-template', 'postprocess:@POST %(progress.status)s',
         '--print', 'before_dl:@ITEM %(playlist_index)s %(playlist_count,n_entries)s %(title)j',
         '--print', 'after_move:@FILE %(filepath)j']
    if browser:
        if browser not in BROWSERS:
            raise ValueError('Unknown browser')
        a += ['--cookies-from-browser', browser]
    if quality in VIDEO:
        h = VIDEO[quality]
        cap = f'[height<={h}]' if h else ''
        a += ['-f', f'bv*{cap}+ba/b{cap}', '--merge-output-format', 'mp4',
              '--remux-video', 'mp4']
        tag = f'{h}p' if h else 'best'
    else:
        tag = AUDIO[quality]
        a += ['-f', 'ba/b', '-x', '--audio-format', tag]
        if tag == 'mp3':
            a += ['--audio-quality', '320K']
    return a + ['-o', name + f' [{tag}].%(ext)s', '--', url]


def number(s):
    try:
        n = float(s)
        return n if 0 <= n < 1e24 else 0
    except ValueError:
        return 0


def size(n):
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if n < 1024 or unit == 'TiB':
            return f'{n:.1f} {unit}'
        n /= 1024


def parse_progress(line):
    _, done, total, estimate, speed, eta, frag, count, state, track = line.split(maxsplit=9)
    done, total, estimate, speed, frag, count = map(number, (done, total, estimate, speed, frag, count))
    ratio = None
    if count and frag < count:
        ratio = frag / count
    elif total or estimate:
        ratio = done / (total or estimate)
    if state == 'finished':
        ratio = 1
    percent = None if ratio is None else max(0, min(99, int(100 * ratio)))
    minutes, secs = divmod(int(number(eta)), 60)
    return (track, percent, size(done), size(speed) + '/s' if speed else '--',
            f'{minutes:02}:{secs:02}' if eta not in ('NA', 'None') else '--')


class Job:
    """Separate process group; drain bounded chunks without blocking Qt."""
    def __init__(self, args):
        self.buf = b''
        self.paused = False
        self.cancelled = False
        self.deadline = None
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, start_new_session=True)
        os.set_blocking(self.proc.stdout.fileno(), False)

    def send(self, sig):
        try:
            os.killpg(self.proc.pid, sig)
            return True
        except ProcessLookupError:
            return False

    def toggle(self):
        if not self.cancelled and self.send(signal.SIGCONT if self.paused else signal.SIGSTOP):
            self.paused = not self.paused

    def cancel(self):
        if not self.cancelled:
            self.cancelled = True
            if self.paused:
                self.send(signal.SIGCONT)
                self.paused = False
            self.send(signal.SIGINT)
            self.deadline = time.monotonic() + 3

    def read(self):
        if self.deadline and time.monotonic() >= self.deadline:
            self.send(signal.SIGKILL)
            self.deadline = None
        try:
            data = os.read(self.proc.stdout.fileno(), 65536)
        except BlockingIOError:
            return [], None
        lines = (self.buf + data).split(b'\n')
        self.buf = lines.pop() if data else b''
        code = None if data else self.proc.poll()
        if code is not None:
            self.proc.stdout.close()
        return [s.decode('utf-8', 'replace').strip() for s in lines if s], code


STYLE = '''
QWidget { background:#0a1018; color:#e1eaf4; font-size:13px; }
QLabel { background:transparent; }
QLabel#brand {font-size:19px; font-weight:700;}
QLabel#muted {color:#98adc3; font-size:12px;}
QLabel#mint {color:#68e7bd; font-family:monospace; font-weight:bold;}
QLabel#metric {color:#8dcfff; font-family:monospace; font-size:14px;}
QFrame#panel {background:#111d2a;border:1px solid #24374a;border-radius:9px;}
QLineEdit,QComboBox,QPushButton,QPlainTextEdit {background:#142131; border:1px solid #2b4056; border-radius:6px;padding:3px 8px;}
QLineEdit,QPlainTextEdit {background:#090f17;selection-background-color:#235b7b;}
QPlainTextEdit {font-family:monospace;font-size:12px;color:#acc2d5;}
QPushButton {font-weight:600;padding:3px 11px;}
QPushButton:enabled:hover,QComboBox:enabled:hover {background:#20344a;}
QPushButton#start {background:#68e7bd;color:#061d1b;border-color:#68e7bd;}
QPushButton#start:enabled:hover {background:#95f6d5;}
QPushButton#cancel:enabled {color:#ff999f;}
QPushButton:focus,QLineEdit:focus,QComboBox:focus,QPushButton#start:focus {border:1px solid #64bcff;}
QPushButton:disabled,QComboBox:disabled,QLineEdit:disabled,QPushButton#start:disabled {background:#101925;color:#8398ac;border-color:#203042;}
QComboBox QAbstractItemView {selection-background-color:#255578;color:#ebf2ff;}
QProgressBar {background:#243548;border:none;border-radius:4px;min-height:8px;max-height:8px;}
QProgressBar::chunk {background:#55bcff;border-radius:4px;}
QCheckBox {spacing:6px;}
QCheckBox::indicator:unchecked {border:1px solid #52677d;background:#0b151f;border-radius:3px;width:13px;height:13px;}
QCheckBox::indicator:checked {border:3px solid #21443f;background:#68e7bd;border-radius:3px;width:9px;height:9px;}
QPlainTextEdit {padding:8px;}
QToolTip {background:#21344b;color:white;}
'''


def main():
    from PyQt6.QtWidgets import (QListWidget,QListWidgetItem,QTabWidget,QSystemTrayIcon,QMenu)
    from PyQt6.QtCore import QProcess, Qt, QSettings, QTimer, QUrl, QStandardPaths
    from PyQt6.QtGui import QPixmap, QDesktopServices, QPainter, QIcon, QColor, QPen
    from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QFrame, QLineEdit,
        QComboBox, QPushButton, QPlainTextEdit, QVBoxLayout, QHBoxLayout,
        QFileDialog, QMessageBox, QCheckBox, QSizePolicy, QScrollArea)

    def app_icon():
        # Painted in Qt so the tray icon needs no installed icon pack.
        pm = QPixmap(64,64)
        pm.fill(Qt.GlobalColor.transparent)
        paint = QPainter(pm)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor('#122739'))
        paint.drawRoundedRect(1,1,62,62,14,14)
        paint.setPen(QPen(QColor('#68e7bd'), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for coords in [(32,13,32,39),(19,27,32,40),(45,27,32,40)]:
            paint.drawLine(*coords)
        paint.setPen(QPen(QColor('#55bcff'),5))
        paint.drawLine(13,51,51,51)
        paint.end()
        return QIcon(pm)

    def label(text, style='muted'):
        w = QLabel(text)
        w.setTextFormat(Qt.TextFormat.PlainText)
        w.setObjectName(style)
        return w

    def button(text, action, style=''):
        b = QPushButton(text)
        b.setObjectName(style)
        b.setFixedHeight(32)
        b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        b.clicked.connect(action)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        return b

    def combo(items):
        c = QComboBox()
        c.setFixedHeight(32)
        c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        c.addItems(list(items))
        return c

    def row(parent, *items):
        layout = QHBoxLayout()
        layout.setSpacing(7)
        for w in items:
            if w is None:
                layout.addStretch()
            elif isinstance(w, tuple):
                layout.addWidget(*w)
            else:
                layout.addWidget(w)
        parent.addLayout(layout)

    class Window(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle('IR-MB  /  YouTube Downloader 3.1 RC2')
            area = self.screen().availableGeometry()
            # Logical pixels: leave room for panel and window decorations.
            usable_w = max(360, area.width() - 32)
            usable_h = max(320, area.height() - 64)
            self.setMinimumSize(min(780,usable_w), min(580,usable_h))
            self.resize(min(880,usable_w), min(660,usable_h))
            self.settings = QSettings('ir_mb', 'ytdl-gui-v3')
            self.job = self.last = None
            self.closing = self.asking = self.resume_after_prompt = False
            self.timer = QTimer(self)
            self.timer.timeout.connect(self.poll)
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            outer.addWidget(scroll)
            page = QWidget()
            scroll.setWidget(page)
            v = QVBoxLayout(page)
            v.setContentsMargins(18, 13, 18, 13)
            v.setSpacing(8)
            self.theme = combo(THEMES)
            self.theme.setCurrentText(self.settings.value('theme','Arch'))
            self.theme.currentTextChanged.connect(self.skin)
            self.skin(self.theme.currentText())
            self.hide_btn = button('To tray', self.hide)
            row(v, label('>_', 'mint'), label('YouTube Downloader', 'brand'), None,
                label('IR-MB  /  3.1 RC2', 'metric'), self.theme,self.hide_btn)
            self.url = QLineEdit()
            self.url.setPlaceholderText('One or more YouTube links (space separated)')
            self.url.setClearButtonEnabled(True)
            self.url.setMinimumWidth(175)
            self.url.textChanged.connect(lambda: self.preview_box.hide())
            self.url.returnPressed.connect(self.enqueue)
            self.paste = button('Paste', lambda: self.url.setText(' '.join(QApplication.clipboard().text().split())))
            self.mode = combo(['Single video', 'Playlist'])
            v.addWidget(label('01   SOURCE'))
            self.reader = None
            self.peek = button('Preview',self.preview)
            row(v, (self.url, 1), self.paste,self.peek, self.mode, button('+ Queue',self.enqueue))
            self.preview_box = QWidget()
            self.cover = label('')
            self.caption = label('','mint')
            self.caption.setWordWrap(True)
            row(QVBoxLayout(self.preview_box),self.cover,(self.caption,1),button('Hide',self.preview_box.hide))
            v.addWidget(self.preview_box)
            self.preview_box.hide()
            self.selection = QLineEdit()
            self.selection.setPlaceholderText('All items or 1,3,5-8')
            self.selection.setVisible(False)
            self.item_label = label('Items')
            self.item_label.hide()
            self.mode.currentIndexChanged.connect(self.show_items)
            self.rate = combo(RATES)
            self.sub = combo(SUBS)
            row(v,label('Speed limit'),self.rate,label('Subtitles'),self.sub,
                None,self.item_label,(self.selection,1))
            self.kind = combo(['Video / MP4', 'Audio only'])
            self.quality = combo([])
            self.kind.currentIndexChanged.connect(self.formats)
            self.kind.setCurrentIndex(int(self.settings.value('v3/kind', 0)))
            self.formats()
            self.quality.currentTextChanged.connect(self.remember)
            self.cookie = QCheckBox('Browser cookies')
            self.cookie.setToolTip('Optional: use your signed-in browser session for this run. Off at launch.')
            self.browser = combo(BROWSERS)
            self.browser.setCurrentText(self.settings.value('selected_browser', 'firefox'))
            self.browser.setEnabled(False)
            self.cookie.toggled.connect(self.browser.setEnabled)
            v.addWidget(label('02   OUTPUT   /   Video resolution is an upper limit'))
            row(v, self.kind, (self.quality, 1), None, self.cookie, self.browser)
            default = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
            self.path = QLineEdit(str(self.settings.value('save_path', default or str(Path.home() / 'Downloads'))))
            self.path.setReadOnly(True)
            for field in (self.url,self.selection,self.path):
                field.setFixedHeight(32)
            self.quality.setMaximumWidth(225)
            self.browse = button('Browse', self.choose)
            row(v, (self.path, 1), self.browse)
            panel = QFrame()
            panel.setObjectName('panel')
            box = QVBoxLayout(panel)
            box.setContentsMargins(14, 10, 14, 10)
            box.setSpacing(6)
            self.state = label('Ready', 'mint')
            self.percent = label('--', 'metric')
            row(box, self.state, None, self.percent)
            self.title = label('No transfer in progress')
            self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            box.addWidget(self.title)
            from PyQt6.QtWidgets import QProgressBar
            self.bar = QProgressBar()
            self.bar.setTextVisible(False)
            self.bar.setValue(0)
            box.addWidget(self.bar)
            self.metrics = [label('--', 'metric') for _ in range(4)]
            row(box, *((label(x), 1) for x in ['TRANSFERRED', 'SPEED', 'TRACK ETA', 'FILES READY']))
            row(box, *((m, 1) for m in self.metrics))
            v.addWidget(panel)
            self.go = button('Start download', self.start, 'start')
            self.pause = button('Pause', self.toggle)
            self.cancel = button('Cancel', self.stop, 'cancel')
            self.go.setFixedWidth(148)
            self.pause.setFixedWidth(88)
            self.cancel.setFixedWidth(80)
            self.play = button('Play latest', lambda: self.open_path(True))
            self.clear = button('Clear', lambda: self.reset())
            row(v, self.go, self.pause, self.cancel, None, self.play,
                button('Open folder', lambda: self.open_path(False)), self.clear)
            self.logs = QPlainTextEdit()
            self.logs.setReadOnly(True)
            self.logs.setMaximumBlockCount(600)
            self.logs.setMinimumHeight(75)
            self.logs.setPlaceholderText('Warnings and completed files appear here.')
            self.inputs = [self.clear,self.go]
            self.lock(False)
            self.url.setFocus()
            self.pending = []
            self.history = None
            self.tabs = QTabWidget()
            self.tabs.setMinimumHeight(130)
            self.queue = QListWidget()
            self.library = QListWidget()
            for title, widget, controls in [
                ('Queue', self.queue, [button('Move up', self.move_up), button('Remove', self.remove), button('Clear waiting', self.empty)]),
                ('History', self.library, [button('Open location', self.locate), button('Erase history', self.erase)])]:
                tab = QWidget()
                body = QVBoxLayout(tab)
                body.setContentsMargins(6,5,6,5)
                body.setSpacing(5)
                widget.setMinimumHeight(48)
                body.addWidget(widget)
                row(body,None,*controls)
                self.tabs.addTab(tab, title)
            self.tabs.addTab(self.logs, 'Log')
            v.addWidget(self.tabs,1)
            self.library.itemDoubleClicked.connect(self.locate)
            try:
                folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
                self.history = History(folder)
                self.refresh()
            except (sqlite3.Error,OSError) as e:
                self.logs.appendPlainText('History unavailable: '+str(e))
            self.tray = QSystemTrayIcon(app_icon(), self)
            self.setWindowIcon(self.tray.icon())
            self.menu = QMenu(self)
            self.menu.addAction('Show', self.restore)
            self.quit_action = self.menu.addAction('Quit')
            self.quit_action.triggered.connect(self.request_exit)
            app.aboutToQuit.connect(self.tray.hide)
            self.tray.setContextMenu(self.menu)
            self.tray.activated.connect(self.tray_click)
            if '--self-test' not in sys.argv and QSystemTrayIcon.isSystemTrayAvailable():
                self.tray.show()
            else:
                self.hide_btn.hide()
            self.render_queue()
            # Keep controls compact on wide displays; extra space goes to the tabs.
            page.setMinimumWidth(720)

        def show_items(self,index):
            self.item_label.setVisible(bool(index))
            self.selection.setVisible(bool(index))

        def formats(self):
            audio = self.kind.currentIndex() == 1
            self.quality.blockSignals(True)
            self.quality.clear()
            self.quality.addItems(list(AUDIO if audio else VIDEO))
            self.quality.setCurrentText(self.settings.value('v3/audio' if audio else 'v3/video', ''))
            self.quality.blockSignals(False)
            self.remember()

        def remember(self):
            self.settings.setValue('v3/kind', self.kind.currentIndex())
            self.settings.setValue('v3/audio' if self.kind.currentIndex() else 'v3/video', self.quality.currentText())

        def lock(self, busy):
            for w in self.inputs:
                w.setEnabled(not busy)

            self.pause.setEnabled(busy)
            self.cancel.setEnabled(busy)
            self.pause.setText('Pause')
            self.play.setEnabled(bool(self.last))

        def choose(self):
            folder = QFileDialog.getExistingDirectory(self, 'Download folder', self.path.text())
            if folder:
                self.path.setText(folder)
                self.settings.setValue('save_path', folder)


        def open_path(self, play):
            path = self.last if play else (self.last.parent if self.last else Path(self.path.text()))
            if not path or not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                QMessageBox.warning(self, 'Cannot open', 'Check the path and your default application.')

        def reset(self, clear_url=True):
            if self.job:
                return
            if clear_url:
                self.url.clear()
            if clear_url:
                self.logs.clear()
            self.last = None
            self.count = 0
            self.failed = False
            self.play.setEnabled(False)
            self.state.setText('Ready')
            self.title.setText('No transfer in progress')
            self.title.setToolTip('')
            self.progress(0)
            for m in self.metrics:
                m.setText('--')

        def progress(self, value):
            self.bar.setRange(0, 0 if value is None else 100)
            if value is not None:
                self.bar.setValue(value)
            self.percent.setText('--' if value is None else f'{value}%')

        def preview(self):
            links = self.url.text().split()
            try:
                if not links:
                    raise ValueError('Enter a video link first.')
                validate(links[0], False)
                if not shutil.which('yt-dlp'):
                    raise ValueError('Missing yt-dlp')
                self.temp = tempfile.TemporaryDirectory()
            except (ValueError,OSError) as exc:
                QMessageBox.warning(self,'Preview',str(exc))
                return
            self.peek.setEnabled(False)
            self.cover.clear()
            self.caption.setText('Fetching first video without cookies...')
            self.preview_box.show()
            self.reader = QProcess(self)
            self.reader.setWorkingDirectory(self.temp.name)
            self.reader.finished.connect(self.show_preview)
            self.reader.errorOccurred.connect(self.preview_error)
            self.reader.start('yt-dlp',['--ignore-config','--no-playlist','--skip-download',
                '--no-simulate','--socket-timeout','10','--retries','1','--write-thumbnail',
                '--convert-thumbnails','jpg','-o','cover.%(ext)s','--print',
                '%(title)s  /  %(duration_string)s','--',links[0]])
            timeout = QTimer(self.reader)
            timeout.setSingleShot(True)
            timeout.timeout.connect(self.reader.kill)
            timeout.start(45000)

        def preview_error(self,error):
            if error == QProcess.ProcessError.FailedToStart:
                self.show_preview()

        def show_preview(self,*_):
            proc = self.reader
            text = bytes(proc.readAllStandardOutput()).decode('utf8','replace').strip()
            self.caption.setText(text[:180] or 'Preview unavailable. Try a public video URL.')
            image = QPixmap(str(Path(self.temp.name)/'cover.jpg'))
            if not image.isNull():
                self.cover.setPixmap(image.scaled(144,81,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            self.temp.cleanup()
            proc.deleteLater()
            self.reader = None
            self.peek.setEnabled(True)

        def tray_click(self, reason):
            if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                          QSystemTrayIcon.ActivationReason.DoubleClick):
                self.restore()

        def restore(self, *_):
            if self.closing:
                return
            self.showNormal()
            self.raise_()
            self.activateWindow()

        def skin(self, key):
            bg, accent, mint = THEMES[key]
            css = STYLE.replace('#0a1018',bg).replace('#55bcff',accent).replace('#68e7bd',mint).replace('#8dcfff',accent)
            self.setStyleSheet(css + '''
                QTabWidget::pane,QListWidget {border:1px solid #263b52; border-radius:6px;}
                QTabBar::tab {padding:6px 15px; background:#142131;color:#9cb4cb;}
                QTabBar::tab:selected {color:%s; border-bottom:2px solid %s;}
                QListWidget::item {padding:6px;} QListWidget::item:selected {background:#245071;}
                ''' % (mint,accent))
            self.settings.setValue('theme',key)

        def refresh(self):
            self.library.clear()
            for path, stamp in self.history.recent():
                item = QListWidgetItem(stamp + '    ' + path.name)
                item.setData(Qt.ItemDataRole.UserRole,str(path))
                self.library.addItem(item)

        def locate(self,*_):
            item = self.library.currentItem()
            if item:
                folder = Path(item.data(Qt.ItemDataRole.UserRole)).parent
                if not folder.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                    QMessageBox.warning(self,'History','Folder unavailable')

        def erase(self):
            if self.history and QMessageBox.question(self,'Erase history','Clear local records? Media files are kept.') == QMessageBox.StandardButton.Yes:
                try:
                    self.history.clear()
                    self.refresh()
                except sqlite3.Error as e:
                    QMessageBox.warning(self,'History',str(e))

        def render_queue(self):
            self.queue.clear()
            for i,(args, root, caption) in enumerate(self.pending,1):
                self.queue.addItem(f'{i:02}    {caption}')
            self.tabs.setTabText(0, f'Waiting  /  {len(self.pending)}')
            self.go.setText('Run queue' if self.pending else 'Start download')

        def move_up(self):
            i = self.queue.currentRow()
            if i > 0:
                self.pending.insert(i-1,self.pending.pop(i))
                self.render_queue()
                self.queue.setCurrentRow(i-1)

        def remove(self):
            i = self.queue.currentRow()
            if i >= 0:
                self.pending.pop(i)
                self.render_queue()

        def empty(self):
            self.pending.clear()
            self.render_queue()

        def enqueue(self):
            try:
                root = Path(self.path.text()).expanduser().resolve()
                playlist = bool(self.mode.currentIndex())
                extra = options(playlist,self.selection.text(),self.rate.currentText(),self.sub.currentText())
                browser = self.browser.currentText() if self.cookie.isChecked() else None
                batch = []
                for url in dict.fromkeys(self.url.text().split()):
                    quality = self.quality.currentText()
                    args = command(url,root,quality,playlist,browser)
                    args[1:1] = extra
                    desc = '  /  '.join([quality,self.rate.currentText(),self.sub.currentText(),browser or 'guest',url.split('&')[0]])
                    if not any(a == args for a,_,_ in self.pending):
                        batch.append((args,root,desc))
                if not batch:
                    raise ValueError('Add a new link. Identical waiting jobs are skipped.')
                self.pending.extend(batch)
                self.render_queue()
                self.tabs.setCurrentIndex(0)
                self.url.clear()
                self.cookie.setChecked(False)
                return True
            except (OSError,ValueError) as e:
                QMessageBox.warning(self,'Queue',str(e))
                return False

        def start(self):
            if self.job or self.closing:
                return
            if not self.pending and not self.enqueue():
                return
            self.launch()

        def launch(self):
            if self.asking:
                self.resume_after_prompt = True
                return
            if self.job or self.closing or not self.pending:
                return
            try:
                args, self.root, desc = self.pending[0]
                missing = [p for p in ['yt-dlp', 'ffmpeg', 'ffprobe'] if not shutil.which(p)]
                if missing:
                    raise ValueError('Missing: ' + ', '.join(missing))
                self.root.mkdir(exist_ok=True, parents=True)
                if not os.access(self.root, os.W_OK | os.X_OK):
                    raise ValueError('Folder is not writable.')
                job = Job(args)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, 'Cannot start', str(exc))
                return
            self.pending.pop(0)
            self.render_queue()
            self.reset(False)
            self.logs.appendPlainText('Starting: '+desc)
            self.job = job
            self.settings.setValue('selected_browser', self.browser.currentText())
            self.lock(True)
            self.state.setText('Connecting...')
            self.title.setText('Reading metadata')
            self.progress(None)
            self.timer.start(80)

        def toggle(self):
            if self.job:
                self.job.toggle()
                paused = self.job.paused
                self.pause.setText('Resume' if paused else 'Pause')
                self.state.setText('Paused' if paused else 'Resuming...')

        def stop(self):
            if self.job:
                self.job.cancel()
                self.cancel.setEnabled(False)
                self.pause.setEnabled(False)
                self.state.setText('Cancelling...')

        def handle(self, line):
            if line.startswith('@DL '):
                track, pct, *stats = parse_progress(line)
                self.state.setText('Track  /  ' + track[:20])
                self.progress(pct)
                for m, x in zip(self.metrics, stats):
                    m.setText(x)
            elif line.startswith('@ITEM '):
                _, idx, count, raw = line.split(maxsplit=3)
                prefix = f'{idx} / {count}   ·   ' if idx != 'NA' else ''
                title = prefix + json.loads(raw)
                self.title.setText(title)
                self.title.setToolTip('Title: ' + title)
                self.state.setText('Preparing')
                self.progress(None)
                for m in self.metrics[:3]:
                    m.setText('--')
            elif line.startswith('@POST '):
                self.state.setText('Processing media...')
                self.progress(None)
            elif line.startswith('@FILE '):
                path = Path(json.loads(line[6:])).resolve(strict=True)
                if not path.is_relative_to(self.root) or not path.is_file() or path.suffix.lower() not in {'.mp4','.mp3','.m4a','.flac','.opus'}:
                    raise ValueError('Check output format or path')
                self.logs.appendPlainText(f'Saved or already present: {path.name}  /  {size(path.stat().st_size)}')
                if self.history:
                    try:
                        self.history.record(path)
                        self.refresh()
                    except sqlite3.Error as e:
                        self.logs.appendPlainText(str(e))
                self.last = path
                self.count += 1
                self.metrics[3].setText(str(self.count))
                self.play.setEnabled(True)
                self.state.setText('File ready')
                self.progress(99)
            elif line:
                self.failed |= line.startswith('ERROR:')
                self.logs.appendPlainText(line[:2000])

        def poll(self):
            job = self.job
            lines, code = job.read()
            for line in lines:
                try:
                    self.handle(line)
                except (ValueError, TypeError, OSError, RuntimeError) as exc:
                    self.logs.appendPlainText('Cannot read event: ' + str(exc))
                    self.failed |= line.startswith('@FILE ')
            if job.cancelled or job.paused:
                self.state.setText('Cancelling...' if job.cancelled else 'Paused')
            if code is None:
                return
            self.timer.stop()
            self.job = None
            if self.closing:
                self.finish_exit()
                return
            self.lock(False)
            success = not job.cancelled and code == 0 and not self.failed and self.count > 0
            self.progress(100 if success else 0)
            for m in self.metrics[1:3]:
                m.setText('--')
            status = ('Cancelled' if job.cancelled else 'Completed' if success else
                      'Partial result - check log' if self.count else 'No file confirmed - check log')
            self.state.setText(status)
            self.logs.appendPlainText(f'{status}  /  Exit {code}')
            if not success:
                self.tabs.setCurrentIndex(2)
            if self.tray.isVisible() and (not self.pending or not success):
                self.tray.showMessage('IR-MB / ytdl-gui', status)
            if self.pending and not job.cancelled and not self.closing:
                QTimer.singleShot(100,self.launch)

        def request_exit(self, *_):
            if self.closing or self.asking:
                return
            if self.job or self.pending:
                self.restore()
                self.asking = True
                message = ('Cancel the transfer and exit? Waiting jobs will be discarded.'
                           if self.job else 'Discard waiting jobs and exit?')
                try:
                    answer = QMessageBox.question(self, 'Quit YTDL GUI', message,
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No)
                finally:
                    self.asking = False
                if answer != QMessageBox.StandardButton.Yes:
                    if self.resume_after_prompt and not self.job and self.pending:
                        QTimer.singleShot(0, self.launch)
                    self.resume_after_prompt = False
                    return
            self.closing = True
            self.pending.clear()
            self.tray.hide()
            self.hide()
            if self.reader is not None:
                self.reader.kill()
            if self.job:
                self.stop()
                QTimer.singleShot(4500, self.force_shutdown)
            else:
                self.finish_exit()

        def force_shutdown(self):
            if self.job:
                self.timer.stop()
                job, self.job = self.job, None
                if job.proc.poll() is None:
                    job.send(signal.SIGKILL)
                job.proc.stdout.close()
                try:
                    job.proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
            self.finish_exit()

        def finish_exit(self):
            self.timer.stop()
            self.tray.hide()
            self.settings.sync()
            if self.history is not None:
                self.history.db.close()
                self.history = None
            # Exit the event loop even when there was no visible window.
            QTimer.singleShot(0, lambda: app.exit(0))

        def closeEvent(self, event):
            event.ignore()
            self.request_exit()

    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName('ytdl-gui-v3')
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    w = Window()
    w.show()
    if '--self-test' in sys.argv:
        def check():
            if w.job or w.pending:
                QTimer.singleShot(100,check)
                return
            ok = (w.library.count() == 2 and w.bar.value() == 100
                  and w.go.width() == 148 and w.pause.width() == 88
                  and w.minimumWidth() > 0 and w.minimumHeight() > 0)
            print('Window minimum:', w.minimumWidth(), w.minimumHeight(),
                  'Start button:', w.go.width(), w.go.height())
            print('GUI test:', 'PASS' if ok else 'FAIL', w.logs.toPlainText())
            app.exit(0 if ok else 1)
        w.path.setText(os.environ['YTDL_TEST_DIR'])
        w.url.setText('https://youtu.be/abcdefghijk https://youtu.be/abcdefghijl')
        w.start()
        QTimer.singleShot(200,check)
        QTimer.singleShot(12000,lambda: app.exit(2))
    return app.exec()


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        with tempfile.TemporaryDirectory() as d:
            os.environ.update(YTDL_TEST_DIR=d, XDG_DATA_HOME=d, XDG_CONFIG_HOME=d,
                              QT_QPA_PLATFORM='offscreen', PATH=d)
            for program in ['yt-dlp','ffmpeg','ffprobe']:
                f = Path(d)/program
                f.write_text('#!' + sys.executable + '\n' + r"""import sys, json
from pathlib import Path
f = Path(sys.argv[sys.argv.index('-P')+1]) / (sys.argv[-1][-11:] + '.mp4')
f.touch()
print('@ITEM NA NA "Demo"')
print('@DL 500 1000 NA 1024 2 NA NA downloading 18')
print('@FILE '+json.dumps(str(f)))
""")
                f.chmod(0o700)
            sys.exit(main())
    sys.exit(main())
