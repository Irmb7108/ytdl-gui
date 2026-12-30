# YTDL GUI · 3.1 RC2

A compact YouTube downloader for Linux by [IR-MB](https://github.com/Irmb7108). Queue videos and playlists, choose an audio or video preset, and follow each transfer without leaving your desktop.

**Release candidate** · Python 3.10+ · PyQt6 · [yt-dlp](https://github.com/yt-dlp/yt-dlp) · [FFmpeg](https://ffmpeg.org/)

![YTDL GUI 3.1 RC2 on KDE Plasma with the Arch theme, showing a video transfer at 50 percent](docs/screenshots/ytdl-gui-3.1.png)

## Quick start on Arch Linux

Install the dependencies. The first command also performs a full system upgrade.

```bash
sudo pacman -Syu --needed git python python-pyqt6 yt-dlp ffmpeg deno
git clone https://github.com/Irmb7108/ytdl-gui.git
cd ytdl-gui
python main.py
```

If you downloaded the source archive, extract it and run `python main.py` from the directory containing both `main.py` and `extras.py`. Run the app as your normal desktop user, not with `sudo`.

On other Linux distributions, install Python 3.10 or later with PyQt6, a current yt-dlp with its YouTube JavaScript support, Deno, FFmpeg and ffprobe. The pause and resume controls use Linux process groups.

## Your first download

1. Paste a YouTube link. Choose **Single video** to ignore an attached playlist, or **Playlist** to download from a list.
2. Select the output folder and preset. **Preview** requests the first public video's title and thumbnail without browser cookies.
3. Click **Start download**. For multiple jobs, use **+ Queue** for each batch, then **Run queue**.
4. Use **Play latest** to open the latest confirmed file, or double-click a **History** entry to open its folder.

### Queue different formats together

Queue a video at 1080p, switch to **Audio only**, and queue a second link as MP3. Each queued job keeps the settings it had when added. Jobs run one at a time. Use **Move up** or **Remove** to edit waiting jobs.

**Pause** freezes the active process group, including FFmpeg. Long pauses can cause network connections to expire. **Cancel** stops the current transfer and holds the remaining queue until you click **Run queue**. Waiting jobs are not saved on exit.

## Download options

| Control | What it does |
| --- | --- |
| Video / MP4 | Best available, 2160p, 1440p, 1080p, 720p, 480p or 360p. Each resolution is an upper limit, not an upscale. |
| Audio only | MP3 at a requested 320 kbps, M4A/AAC, Opus or FLAC. Conversion cannot restore quality lost in the source. |
| Playlist items | Leave blank for all items. Enter `1,3,5-8` for positions 1, 3 and 5 through 8. |
| Speed limit | Unlimited, 512K, 1M, 2M, 5M or 10M per second. Limits depend on the download protocol. |
| Subtitles | Request Persian, English or both as separate SRT files. Availability depends on the video; the app does not translate speech. |
| Desktop | Arch, Matrix, Dracula, Tokyo Night and Catppuccin themes. Tray controls and notifications depend on desktop support. |

The progress bar tracks the **current stream**, not the entire playlist. It can restart when the audio stream begins. **Files ready** counts confirmed outputs, including files already present. MP4 is a container; remuxing does not guarantee H.264 playback compatibility.

## What's new in 3.1 RC2

- Compact, single-row playback and download controls that stay the same width as the window grows.
- A minimum window size that adapts to smaller displays. Extra space goes to the queue, history and log.
- Playlist positions appear only in Playlist mode. The app draws its own tray icon.
- Existing 3.0 settings and local history are reused.

## Privacy and local data

Browser cookies are optional and off by default. Enabling them lets yt-dlp use the selected local browser session for the batch you add. The checkbox resets after enqueueing. Use only a session you control.

History stores up to 300 unique file paths and timestamps in a local SQLite database under Qt's application data directory. **Erase history** removes the records, not your media files. Review logs and screenshots for private URLs, usernames and paths before sharing them.

Only download content you have permission to save. Respect copyright and applicable service terms.

## Optional: local Arch package

With `base-devel` installed, review `PKGBUILD` and run the following from the source directory as a regular user:

```bash
makepkg -si
ytdl-gui-rc
```

This is a local package recipe, not an AUR installation. If you edit a packaged source file, review the changes and update the checksums before rebuilding.

## Tests and troubleshooting

```bash
python -m unittest -v
python main.py --self-test
```

The unit tests exercise URL validation, command construction, progress parsing, process controls and history. The second command requires PyQt6 and runs an offscreen two-job queue with temporary mock executables. Neither test contacts YouTube. The self-test needs a temporary directory that permits execution.

- **Missing program:** check `command -v yt-dlp ffmpeg ffprobe deno` and confirm `python -c 'import PyQt6'` works.
- **Download failed:** check the **Log** tab. Update yt-dlp and its runtime dependencies through your package manager before retrying.
- **KDE icon theme warning:** if the window opens and transfers work, a missing desktop icon theme is separate from the download process.

[Report a bug](https://github.com/Irmb7108/ytdl-gui/issues) with your distribution, desktop environment, app version, `yt-dlp --version`, steps to reproduce and a redacted log. Never include browser cookies or private links.

