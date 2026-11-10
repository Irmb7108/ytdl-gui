import os
import sys
import re
import subprocess
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QComboBox, QTextEdit, QLabel,
    QFileDialog, QCheckBox, QProgressBar
)
from PyQt6.QtCore import QProcess, QSettings, QUrl, Qt
from PyQt6.QtGui import QDesktopServices, QGuiApplication

def format_size(bytes_size):
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.2f} PB"

class DownloaderApp(QWidget):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("ir_mb", "YouTubeDownloader")

        default_dir = os.path.expanduser("~/Downloads")
        self.save_directory = self.settings.value("save_path", default_dir)
        self.saved_use_cookies = self.settings.value("use_cookies", "false") == "true"
        self.saved_browser = self.settings.value("selected_browser", "firefox")
        self.saved_quality = self.settings.value("selected_quality", "Best Video + Audio (MP4)")

        self.last_downloaded_file = None
        self.process = None
        self.is_paused = False
        self.playlist_current = 0
        self.playlist_total = 0
        self.max_progress = 0.0
        self.total_fragments = 0
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("YouTube Downloader - by IR-MB")
        self.resize(620, 730)
        self.setStyleSheet("""
            QWidget {
                background-color: #0f1117;
                color: #c9d1d9;
                font-family: 'Segoe UI', 'Ubuntu', sans-serif;
                font-size: 13px;
            }
            QLabel {
                font-weight: 600;
                color: #8b949e;
                margin-top: 4px;
            }
            QLabel#creator_badge {
                color: #58a6ff;
                font-family: 'JetBrains Mono', monospace;
                font-size: 11px;
                letter-spacing: 1px;
            }
            QLabel#status_label {
                color: #79c0ff;
                font-size: 12px;
                font-weight: 600;
                margin-top: 2px;
            }
            QLineEdit, QComboBox {
                background-color: #161b22;
                border: 1px solid #30363d;
                border-radius: 8px;
                padding: 9px;
                color: #ffffff;
                selection-background-color: #238636;
            }
            QLineEdit:focus, QComboBox:focus {
                border: 1px solid #388bfd;
            }
            QPushButton {
                background-color: #21262d;
                border: 1px solid #30363d;
                border-radius: 8px;
                padding: 9px 14px;
                font-weight: 600;
                color: #c9d1d9;
            }
            QPushButton:hover {
                background-color: #30363d;
                border-color: #8b949e;
            }
            QPushButton#download_btn {
                background-color: #238636;
                color: #ffffff;
                border: none;
                font-size: 14px;
                padding: 11px;
            }
            QPushButton#download_btn:hover {
                background-color: #2ea043;
            }
            QPushButton#download_btn:disabled {
                background-color: #15321f;
                color: #484f58;
            }
            QPushButton#stop_btn {
                background-color: #da3633;
                color: #ffffff;
                border: none;
                font-size: 14px;
                padding: 11px;
            }
            QPushButton#stop_btn:hover {
                background-color: #f85149;
            }
            QPushButton#stop_btn:disabled {
                background-color: #2e1719;
                color: #484f58;
            }
            QPushButton#play_btn {
                background-color: #1f6feb;
                color: #ffffff;
                border: none;
            }
            QPushButton#play_btn:hover {
                background-color: #388bfd;
            }
            QPushButton#play_btn:disabled {
                background-color: #112239;
                color: #484f58;
            }
            QProgressBar {
                border: 1px solid #30363d;
                border-radius: 8px;
                background-color: #161b22;
                text-align: center;
                color: #ffffff;
                font-weight: bold;
                height: 22px;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(spread:pad, x1:0, y1:0, x2:1, y2:0, stop:0 #1f6feb, stop:1 #2ea043);
                border-radius: 7px;
            }
            QTextEdit {
                background-color: #0b0e14;
                border: 1px solid #21262d;
                border-radius: 8px;
                color: #c9d1d9;
                font-family: 'JetBrains Mono', 'Fira Code', monospace;
                font-size: 11px;
                padding: 12px;
                line-height: 1.6;
            }
            QCheckBox {
                color: #8b949e;
            }
            QCheckBox::indicator:checked {
                background-color: #238636;
                border-radius: 3px;
            }
        """)

        layout = QVBoxLayout()
        layout.setSpacing(10)
        layout.setContentsMargins(20, 16, 20, 16)

        header_layout = QHBoxLayout()
        title_label = QLabel("⚡ YouTube & Playlist Downloader")
        title_label.setStyleSheet("font-size: 15px; font-weight: bold; color: #ffffff;")

        creator_tag = QLabel("Developed by IR-MB")
        creator_tag.setObjectName("creator_badge")

        header_layout.addWidget(title_label)
        header_layout.addStretch()
        header_layout.addWidget(creator_tag)
        layout.addLayout(header_layout)

        self.url_label = QLabel("YouTube Video or Playlist URL")
        layout.addWidget(self.url_label)

        url_box_layout = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste URL here...")
        self.paste_btn = QPushButton("📋 Paste")
        self.paste_btn.clicked.connect(self.paste_url)
        url_box_layout.addWidget(self.url_input)
        url_box_layout.addWidget(self.paste_btn)
        layout.addLayout(url_box_layout)

        self.quality_label = QLabel("Quality & Format")
        self.combo = QComboBox()
        self.combo.addItems([
            "Best Video + Audio (MP4)",
            "1080p (MP4)",
            "720p (MP4)",
            "Audio: MP3 (320kbps - Highest)",
            "Audio: M4A / AAC (Best Quality)",
            "Audio: FLAC (Lossless Audio)",
            "Audio: OPUS (Best Web Codec)"
        ])
        self.combo.setCurrentText(self.saved_quality)
        self.combo.currentTextChanged.connect(lambda t: self.settings.setValue("selected_quality", t))
        layout.addWidget(self.quality_label)
        layout.addWidget(self.combo)

        cookie_layout = QHBoxLayout()
        self.use_cookies = QCheckBox("Use Browser Cookies:")
        self.use_cookies.setChecked(self.saved_use_cookies)
        self.use_cookies.stateChanged.connect(self.save_cookie_state)

        self.browser_combo = QComboBox()
        self.browser_combo.addItems(["firefox", "brave", "chrome", "chromium"])
        self.browser_combo.setCurrentText(self.saved_browser)
        self.browser_combo.currentTextChanged.connect(lambda b: self.settings.setValue("selected_browser", b))

        cookie_layout.addWidget(self.use_cookies)
        cookie_layout.addWidget(self.browser_combo)
        layout.addLayout(cookie_layout)

        self.path_label = QLabel("Download Folder")
        layout.addWidget(self.path_label)

        path_layout = QHBoxLayout()
        self.path_display = QLineEdit(self.save_directory)
        self.path_display.setReadOnly(True)
        self.path_btn = QPushButton("Browse...")
        self.path_btn.clicked.connect(self.select_folder)
        path_layout.addWidget(self.path_display)
        path_layout.addWidget(self.path_btn)
        layout.addLayout(path_layout)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("status_label")
        layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        control_layout = QHBoxLayout()
        self.download_btn = QPushButton("⬇ Download Media")
        self.download_btn.setObjectName("download_btn")
        self.download_btn.clicked.connect(self.start_download)

        self.stop_btn = QPushButton("⏹ Stop")
        self.stop_btn.setObjectName("stop_btn")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.toggle_stop_resume)

        control_layout.addWidget(self.download_btn, stretch=3)
        control_layout.addWidget(self.stop_btn, stretch=1)
        layout.addLayout(control_layout)

        action_layout = QHBoxLayout()
        self.play_btn = QPushButton("▶ Play File")
        self.play_btn.setObjectName("play_btn")
        self.play_btn.setEnabled(False)
        self.play_btn.clicked.connect(self.play_file)
        action_layout.addWidget(self.play_btn)

        self.folder_btn = QPushButton("📁 Show in Folder")
        self.folder_btn.setEnabled(False)
        self.folder_btn.clicked.connect(self.open_folder)
        action_layout.addWidget(self.folder_btn)

        self.clear_btn = QPushButton("🧹 Clear")
        self.clear_btn.clicked.connect(self.clear_fields)
        action_layout.addWidget(self.clear_btn)

        layout.addLayout(action_layout)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        layout.addWidget(self.log_box)

        footer_label = QLabel("IR-MB © 2026")
        footer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_label.setStyleSheet("color: #484f58; font-size: 11px; margin-top: 2px;")
        layout.addWidget(footer_label)

        self.setLayout(layout)

    def log_html(self, text):
        self.log_box.append(text)
        sb = self.log_box.verticalScrollBar()
        sb.setValue(sb.maximum())

    def paste_url(self):
        clipboard = QGuiApplication.clipboard()
        self.url_input.setText(clipboard.text().strip())

    def clear_fields(self):
        self.url_input.clear()
        self.log_box.clear()
        self.progress_bar.setValue(0)
        self.status_label.setText("Ready")
        self.is_paused = False
        self.max_progress = 0.0
        self.total_fragments = 0
        self.stop_btn.setText("⏹ Stop")
        self.stop_btn.setStyleSheet("")
        self.stop_btn.setEnabled(False)
        self.download_btn.setEnabled(True)

    def save_cookie_state(self):
        val = "true" if self.use_cookies.isChecked() else "false"
        self.settings.setValue("use_cookies", val)

    def select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Download Directory", self.save_directory)
        if folder:
            self.save_directory = folder
            self.path_display.setText(self.save_directory)
            self.settings.setValue("save_path", self.save_directory)

    def update_bar_value(self, calculated):
        if calculated < self.max_progress:
            calculated = self.max_progress
        else:
            self.max_progress = calculated

        calculated = max(0, min(100, int(calculated)))
        if self.playlist_total > 1:
            item_share = 100.0 / self.playlist_total
            base_percent = (self.playlist_current - 1) * item_share
            total_calculated = int(base_percent + (calculated * (item_share / 100.0)))
            self.progress_bar.setValue(min(total_calculated, 100))
        else:
            self.progress_bar.setValue(calculated)

    def parse_progress(self, text):
        playlist_match = re.search(r'\[download\] Downloading item (\d+) of (\d+)', text)
        if playlist_match:
            self.playlist_current = int(playlist_match.group(1))
            self.playlist_total = int(playlist_match.group(2))
            self.max_progress = 0.0
            self.total_fragments = 0
            self.log_html(f'<span style="color: #d29922;">● Playlist item:</span> <span style="color: #f0f6fc;">{self.playlist_current} / {self.playlist_total}</span>')

        if "[hlsnative] Total fragments:" in text:
            m = re.search(r'Total fragments:\s*(\d+)', text)
            if m:
                self.total_fragments = int(m.group(1))
                self.log_html(f'<span style="color: #79c0ff;">➜ Stream chunks:</span> <span style="color: #8b949e;">{self.total_fragments} fragments</span>')

        if "[download] Destination:" in text:
            filepath = text.split("[download] Destination:", 1)[1].strip()
            self.last_downloaded_file = filepath
            filename = os.path.basename(filepath)
            self.log_html(f'<span style="color: #58a6ff;">➜ File target:</span> <span style="color: #ffffff; font-weight: 600;">{filename}</span>')

        if "[Merger] Merging formats into" in text:
            filepath = text.split('[Merger] Merging formats into "', 1)[1].rstrip('"').strip()
            self.last_downloaded_file = filepath
            self.status_label.setText("Merging audio and video tracks...")
            self.log_html('<span style="color: #d2a8ff;">⚡ Muxing container (Merging Audio + Video)...</span>')
            self.update_bar_value(99)
            return

        if "[ExtractAudio] Destination:" in text:
            filepath = text.split("[ExtractAudio] Destination:", 1)[1].strip()
            self.last_downloaded_file = filepath
            self.log_html('<span style="color: #7ee787;">🎵 Audio track extracted successfully.</span>')
            self.update_bar_value(99)
            return

        if "[FixupM3u8]" in text:
            raw_path = text.split('container of', 1)[-1].strip().strip('"')
            self.last_downloaded_file = raw_path
            self.update_bar_value(99)
            return

        # نادیده گرفتن دانلود اولیه مانیفست بندانگشتی
        if "100.0% of ~" in text and "KiB" in text and "(frag 0/" in text:
            return

        # محاسبه درصد بر مبنای فرگمنت‌های زنده HLS
        frag_match = re.search(r'\(frag\s+(\d+)/(\d+)\)', text)
        if frag_match:
            cur_frag = int(frag_match.group(1))
            tot_frag = int(frag_match.group(2))
            if tot_frag > 0:
                percent = (cur_frag / tot_frag) * 100.0
                speed_match = re.search(r'at\s+([^\s]+)', text)
                speed = speed_match.group(1) if speed_match else "--"
                eta_match = re.search(r'ETA\s+([^\s]+)', text)
                eta = eta_match.group(1) if eta_match else "--"
                self.status_label.setText(f"Downloading: {percent:.1f}% at {speed} (ETA {eta})")
                self.update_bar_value(percent)
                return

        # درصد خطی دانلود مستقیم
        match = re.search(r'\[download\]\s+(\d{1,3}(?:\.\d+)?)%\s+of\s+~?\s*([\d\.]+[A-Za-z]+)\s+at\s+([^\s]+)\s+ETA\s+([^\s]+)', text)
        if match:
            percent_str, _total_size, speed, eta = match.groups()
            percent = float(percent_str)
            self.status_label.setText(f"Downloading: {percent:.1f}% at {speed} (ETA {eta})")
            self.update_bar_value(percent)

    def filter_and_format_log(self, line):
        if re.search(r'\[download\]\s+\d{1,3}(?:\.\d+)?%', line) or "(frag " in line:
            return

        if "Extracting cookies from" in line:
            browser = line.split("from")[-1].strip()
            self.log_html(f'<span style="color: #8b949e;">● Reading cookies from</span> <span style="color: #79c0ff;">{browser}</span>')
        elif "Extracted" in line and "cookies from" in line:
            self.log_html(f'<span style="color: #3fb950;">✔ {line}</span>')
        elif "[youtube] Extracting URL:" in line:
            url = line.split("URL:", 1)[1].strip()
            self.log_html(f'<span style="color: #58a6ff;">● URL:</span> <span style="color: #79c0ff;">{url}</span>')
        elif "[youtube]" in line and "Downloading webpage" in line:
            self.log_html('<span style="color: #8b949e;">➜ Fetching metadata...</span>')
        elif any(k in line for k in ["Destination:", "Merging formats into", "ExtractAudio", "Downloading item", "[FixupM3u8]", "Total fragments:"]):
            pass
        elif line.startswith("⚠ WARNING:"):
            if "Skipping client \"android\"" in line:
                return
            self.log_html(f'<span style="color: #e3b341;">⚠ {line.replace("WARNING:", "").strip()}</span>')
        elif any(term in line for term in ["[info]", "Downloading player", "Downloading m3u8", "client config", "client API JSON", "Solving JS", "Sleeping"]):
            return
        else:
            self.log_html(f'<span style="color: #6e7681;">{line}</span>')

    def start_download(self):
        url = self.url_input.text().strip()
        if not url:
            self.log_html('<span style="color: #ff7b72;">⚠ Please enter a valid YouTube URL.</span>')
            return

        self.is_paused = False
        self.download_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.stop_btn.setText("⏹ Stop")
        self.stop_btn.setStyleSheet("")
        self.play_btn.setEnabled(False)
        self.folder_btn.setEnabled(False)

        if self.progress_bar.value() == 100:
            self.progress_bar.setValue(0)
            self.max_progress = 0.0

        self.playlist_current = 0
        self.playlist_total = 0
        self.total_fragments = 0
        self.status_label.setText("Connecting...")
        self.log_html('<span style="color: #58a6ff; font-weight: 600;">● Initializing download process...</span>')

        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.handle_stdout)
        self.process.readyReadStandardError.connect(self.handle_stderr)
        self.process.finished.connect(self.process_finished)

        output_template = "%(playlist_title&{}/|)s%(playlist_index&{:02d} - |)s%(title)s.%(ext)s"

        args = [
            "--newline",
            "-P", self.save_directory,
            "-o", output_template,
            "--no-mtime",
            "--yes-playlist",
            "--ignore-errors",
            "-c",
            "--extractor-args", "youtube:player_client=android,web,web_safari"
        ]

        if self.use_cookies.isChecked():
            args.extend(["--cookies-from-browser", self.browser_combo.currentText()])

        quality = self.combo.currentText()
        if quality == "Best Video + Audio (MP4)":
            args += ["-f", "bv*+ba/b", "--merge-output-format", "mp4"]
        elif quality == "1080p (MP4)":
            args += ["-f", "bv*[height<=1080]+ba/b[height<=1080]", "--merge-output-format", "mp4"]
        elif quality == "720p (MP4)":
            args += ["-f", "bv*[height<=720]+ba/b[height<=720]", "--merge-output-format", "mp4"]
        elif quality == "Audio: MP3 (320kbps - Highest)":
            args += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
        elif quality == "Audio: M4A / AAC (Best Quality)":
            args += ["-x", "--audio-format", "m4a"]
        elif quality == "Audio: FLAC (Lossless Audio)":
            args += ["-x", "--audio-format", "flac"]
        elif quality == "Audio: OPUS (Best Web Codec)":
            args += ["-x", "--audio-format", "opus"]

        args.append(url)
        self.process.start("yt-dlp", args)

    def toggle_stop_resume(self):
        if not self.is_paused:
            if self.process and self.process.state() != QProcess.ProcessState.NotRunning:
                self.process.kill()
            self.is_paused = True
            self.status_label.setText("Paused. Click 'Resume' to continue. ⏸")
            self.log_html('<span style="color: #e3b341;">⏸ Download suspended. State preserved.</span>')
            self.stop_btn.setText("▶ Resume")
            self.stop_btn.setStyleSheet("background-color: #1f6feb; color: #ffffff;")
            self.download_btn.setEnabled(True)
        else:
            self.log_html('<span style="color: #58a6ff;">➜ Resuming...</span>')
            self.start_download()

    def handle_stdout(self):
        data = self.process.readAllStandardOutput().data().decode("utf-8", errors="ignore")
        for line in data.splitlines():
            line_str = line.strip()
            if line_str:
                self.parse_progress(line_str)
                self.filter_and_format_log(line_str)

    def handle_stderr(self):
        data = self.process.readAllStandardError().data().decode("utf-8", errors="ignore")
        for line in data.splitlines():
            line_str = line.strip()
            if line_str:
                if "Skipping client \"android\"" in line_str:
                    continue
                self.log_html(f'<span style="color: #e3b341;">⚠ {line_str}</span>')

    def process_finished(self):
        if self.is_paused:
            return

        self.stop_btn.setEnabled(False)
        self.stop_btn.setText("⏹ Stop")
        self.stop_btn.setStyleSheet("")
        self.download_btn.setEnabled(True)

        if self.process.exitCode() == 0:
            self.progress_bar.setValue(100)
            self.max_progress = 100.0

            size_str = ""
            if self.last_downloaded_file and os.path.exists(self.last_downloaded_file):
                size_bytes = os.path.getsize(self.last_downloaded_file)
                size_str = f" • Size: {format_size(size_bytes)}"

            self.status_label.setText(f"Download completed successfully! 🎉{size_str}")
            self.log_html(f'<br><span style="color: #3fb950; font-weight: bold;">✔ Download finished successfully.{size_str}</span>')
            self.play_btn.setEnabled(True)
            self.folder_btn.setEnabled(True)
        else:
            self.status_label.setText("Finished with issues or failed.")
            self.log_html('<br><span style="color: #ff7b72; font-weight: bold;">❌ Download encountered an issue or was terminated.</span>')
            if self.last_downloaded_file:
                self.play_btn.setEnabled(True)
                self.folder_btn.setEnabled(True)

    def play_file(self):
        if self.last_downloaded_file and os.path.exists(self.last_downloaded_file):
            subprocess.Popen(["xdg-open", self.last_downloaded_file])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.save_directory))

    def open_folder(self):
        if self.last_downloaded_file and os.path.exists(self.last_downloaded_file):
            abs_path = os.path.abspath(self.last_downloaded_file)
            file_uri = QUrl.fromLocalFile(abs_path).toString()

            dbus_cmd = [
                "gdbus", "call", "--session",
                "--dest", "org.freedesktop.FileManager1",
                "--object-path", "/org/freedesktop/FileManager1",
                "--method", "org.freedesktop.FileManager1.ShowItems",
                f"['{file_uri}']", '""'
            ]
            try:
                subprocess.Popen(dbus_cmd)
                return
            except Exception:
                pass

            try:
                subprocess.Popen(["dolphin", "--select", abs_path])
                return
            except Exception:
                pass

            subprocess.Popen(["xdg-open", os.path.dirname(abs_path)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.save_directory))

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = DownloaderApp()
    window.show()
    sys.exit(app.exec())
