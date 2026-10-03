# Media Toolkit

A Windows desktop toolkit with three tabs: Monthly Summary, Utilities (reserved), and Media Organizer. This is separate from the one-second-per-day editor.

## Start

Double-click `Start-Media-Toolkit.cmd` (the older `Start-Monthly-Summary.cmd` also works) in this folder. It uses the repository's existing Python environment, PySide6, Pillow/HEIF support, FFmpeg and FFprobe. If setting up a fresh checkout, run the root `Setup.cmd`, then install `editor/requirements.txt` into `.venv`.

1. Choose any combination of phone videos, camera videos, phone photos and camera photos. Each input accepts one folder. Enable **Include subfolders** when needed.
2. Select the month and click **Scan / preview names**. Nothing is renamed during scanning. The table shows the actual export order and proposed names; warnings and unreadable/undated files appear below it. Media outside the selected month are excluded.
3. Click **Rename listed files** to apply the preview. This intentionally changes source filenames. Original content and metadata remain untouched. Rename journals are saved under the repository's `runtime/monthly-summary/` folder. A partial failure stops renaming; scan again before continuing.
4. Click **Export monthly video**, then choose the destination. Existing output files are never overwritten. You may export without renaming: the same capture-date ordering is used.

Export defaults: **3840 x 2160 (4K), 30 fps**, full-length videos with original audio, then five-second photos with a gentle zoom. Photo duration, zoom and resolution can be changed. Camera and phone videos are interleaved chronologically; photos are separately interleaved and appended after ALL videos. No clip scoring, screen-recording exclusion, shutter trimming or one-second selections are performed.

Capture timestamp is shown at the bottom for the first five seconds of EACH item, including photos longer than five seconds. Shorter items show it throughout. Silent videos and photos receive silence. Aspect ratio is preserved with black padding. Photo zoom may crop a small amount at the edges. HDR video is tone-mapped to SDR; unsupported wide-gamut tagging produces an error rather than silently incorrect colors.

The exporter creates constant 30 fps timestamps and checks segment and final frame counts/duration. Low-frame-rate footage still needs repeated frames; no motion interpolation or stabilization is applied. Resolution upscaling does not create new detail.

## Adapted rename scripts

The four entry points retain your existing script names but share the corrected engine in `core.py`. Your Desktop originals are unchanged:

- `phone_video_rename.ps1`: mobile videos.
- `renameByDateSingleFolder.ps1`: camera VIDEOS (corrected from the original JPG-only filter).
- `phone_photo_rename.ps1`: mobile photos.
- `nameMediaWithDate.ps1`: camera photos, using each photo's capture metadata instead of folder creation time.

Preview in PowerShell:

```powershell
.\phone_video_rename.ps1 -Folder 'G:\path\to\videos' -Month '2026-07'
```

Add `-Apply` to rename, and optionally `-Recurse` to include subfolders. Omit `-Month` to process all dated media in the supplied folder. The UI always filters by its selected month.

The metadata engine uses FFprobe for videos and Pillow/EXIF for photos, replacing the original hard-coded ExifTool locations. It preserves explicit capture offsets and camera-local timestamps. UTC-only mobile timestamps use the repository's private `configs/travel-timezones.local.json` when available, otherwise America/Chicago with daylight saving. Existing timestamp filenames are a fallback when capture metadata is absent. File creation/modified dates are NOT treated as capture dates. Unknown dates are reported and skipped. Camera clocks must have been set correctly at capture.

Collision suffixes are allocated without overwriting; already-correct names remain unchanged on repeat runs. Sources changed after scanning must be rescanned. All files are retained; no content deduplication is performed.

## Export files and progress

The UI shows per-file rename progress and FFmpeg encoding progress. The ordered filenames can be saved as a text file. Export defaults to your Windows Videos folder, but you choose the actual destination in the save dialog. Work files and an exact input manifest are kept in `.monthly-summary-work/<run-id>` beside the chosen output, separate from the final MP4. These intermediate MOVs can be large. Keep the app open until the operation finishes; closing during an active job is blocked. There is no cancel button. Retry the same export with the same files and settings to reuse completed segments.

## Verification

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest monthly_summary.test_summary -v
```

Tests cover source-change protection, collisions, repeat renames, date filtering, videos-first ordering, UI defaults, and a real 4K export containing audio, silent video and an animated photo. The export test checks timestamp disappearance after five seconds and decodes the finished MP4.

## Auto-detect folders

Select the month, then click **Auto-detect archive month**. For 2024 onward it looks under `G:\HOME_MEDIA_POST_2024\MOBILE_UPLOADS\YEAR` and `CAMERA_UPLOADS\YEAR`; earlier years use `F:\MOBILE_UPLOADS\YEAR` and `D:\YEAR`. Month folders such as `9 Sep 2026`, `9 September 2026`, and `2026-09` are recognized.

Alternatively, **Detect from phone parent** or **Detect from camera parent** lets you choose that source's month or year folder. Only that source's two inputs are replaced. Detection finds photos/videos recursively by extension, fills the existing inputs, and enables Include subfolders. If media are spread across several child folders, their common parent is used. Scan still filters by actual capture month and deduplicates paths.

Detection only lists directories and filenames: it does not rename, read capture metadata or render. Review the detected paths, then click Scan / preview names as usual. Missing categories are left empty and reported in the log. Manual folder selection remains available. Re-run detection after changing the selected month.


## Media Organizer (third tab)

1. Choose the Dump directory directly inside a four-digit year directory, such as `G:/HOME_MEDIA_POST_2024/CAMERA_UPLOADS/2026/Dump`.
2. Select Camera or Phone. Camera clocks are treated as local; UTC-only phone timestamps use the configured timezone rules. Include subfolders is enabled by default.
3. Click **Preview organization**. Review the source-to-destination table. No source files are moved during preview.
4. Click **Move listed files**. Progress is shown while files are moved into the parent year directory's month and media-type folders.

Existing month folder spelling is preserved (`3 mAR 2026`, `6 June 2026`, etc.). Existing Photos/Pics/Pictures/Images and Videos/Vids folders are reused. Missing destinations are created as `N Mon YYYY/Photos` or `N Mon YYYY/Videos`. If multiple folders match, the affected media are left for review rather than choosing arbitrarily.

Files keep their names; only name collisions receive a numeric suffix. No existing file is overwritten, no media is re-encoded, and Dump is not deleted. Completed moves are recorded in `runtime/media-organizer/moves-<id>.jsonl`. If interrupted, preview the remaining Dump contents before continuing.

Unknown dates, unsupported files, different capture years, and linked files/folders stay in Dump with explanations. RAW photos use ExifTool when available (PATH, or the existing Windows installation), otherwise a timestamp filename. The tool does not use file creation/modified time as a capture date. Source and destination paths, file sizes and modification times are checked again before moves.

Utilities is a placeholder only, as requested. No utility-script execution UI has been implemented yet. While a job is running, tab switching and app closure are disabled so a move cannot race with an export in this window.

Export can also be started directly after choosing folders: **Export monthly video** automatically scans if there is no current file list, then asks for the output filename. Renaming remains optional. If no dated media match the selected month, the tool explains what to check instead of leaving Export silently disabled.


## Faster exports and retry recovery

**Auto GPU / CPU fallback** is the default. A short encode at the selected resolution checks NVIDIA NVENC first, then Intel Quick Sync. If neither works, CPU encoding is used. If GPU encoding fails during a segment, that segment is retried on CPU and the remaining new segments use CPU. Select **CPU only** when needed. Progress shows the active encoder. Decoding, scaling, HDR conversion, overlays and disk I/O can still limit speed; GPU encoding does not accelerate every stage.

Photos are decoded and enlarged once per segment, then animated from that prepared frame. Static photos are held at exactly 30 fps. The timestamp still disappears after five seconds.

Exports now have stable work folders keyed by the source file metadata, ordering, captions and settings. Retry with the same selections/settings and output directory: validated completed segments are reused; interrupted `.partial.mov` files are re-rendered. A changed source requires rescanning and generates a new cache. An OS lock prevents simultaneous exports from modifying the same work folder. Final assembly copies video without re-encoding it.

The reuse feature applies to exports begun with this updated version. Old randomly named work directories are preserved but are not automatically adopted. Cache files remain on disk for retries; there is no automatic deletion. Existing final MP4s are never overwritten.

## Windows executable

The packaged application is `dist/MediaToolkit/MediaToolkit.exe`. The Desktop **Media Toolkit** shortcut points to it. Keep the entire `MediaToolkit` folder together: `_internal` contains Python, Qt, media libraries, FFmpeg and FFprobe. No separate Python installation or terminal is required to run it. This is a Windows executable, not a macOS application.

Build from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r editor\requirements.txt -r monthly_summary\requirements-build.txt
.\.venv\Scripts\python.exe monthly_summary\build_exe.py --ffmpeg-bin 'C:\path\to\ffmpeg\bin'
```

The FFmpeg directory must contain `ffmpeg.exe`, `ffprobe.exe`, and their required DLLs. Its accompanying license is included when present. The local build optionally copies your private timezone profile to `dist/MediaToolkit/configs/`; the entire dist folder is ignored by Git. Do not share that private profile accidentally when distributing your build.

Packaged rename/move journals are stored in `%LOCALAPPDATA%/MediaToolkit/runtime/`. Source-script runs retain repository `runtime/` storage. Export caches remain beside the chosen output. To run the packaged smoke test:

```powershell
.\dist\MediaToolkit\MediaToolkit.exe --self-test C:\path\to\new-test-folder
```

The test constructs all three tabs and exports a one-second 4K video using the bundled FFmpeg, then writes `result.json` or `error.txt`. Binaries are built locally; GitHub contains the source and build instructions, not the private configured executable bundle.
