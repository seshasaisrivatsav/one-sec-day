# Media Toolkit

A Windows desktop toolkit with three tabs: Monthly Summary, Utilities, and Media Organizer. This is separate from the one-second-per-day editor.

## Start

Double-click `Start-Media-Toolkit.cmd` (the older `Start-Monthly-Summary.cmd` also works) in this folder. It uses the repository's existing Python environment, PySide6, Pillow/HEIF support, FFmpeg and FFprobe. If setting up a fresh checkout, run the root `Setup.cmd`, then install `editor/requirements.txt` into `.venv`.

1. Choose a phone folder and/or camera folder. Their photo and video subfolders are scanned recursively. Individual photo/video folder inputs remain available.
2. Click **Scan media**. All media in the selected folders is included by default; optionally enable **Filter to month**. The table shows actual export order and proposed names; warnings and unreadable/undated files appear below it.
3. Click **Rename listed files** to apply the preview. This intentionally changes source filenames. Original content and metadata remain untouched. Rename journals are saved under the repository's `runtime/monthly-summary/` folder. A partial failure stops renaming; scan again before continuing.
4. Click **Export monthly video**, then choose the destination. Existing output files are never overwritten. You may export without renaming: the same capture-date ordering is used.

Export defaults: **3840 x 2160 (4K), 30 fps**, full-length videos with original audio and five-second photos with a gentle zoom. Photo duration, zoom and resolution can be changed. By default, phone/camera photos and videos are interleaved in one alphabetical timestamp-filename list. Select **Videos first, then photos** to use the previous ordering. No clip scoring, screen-recording exclusion, shutter trimming or one-second selections are performed.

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

Add `-Apply` to rename, and optionally `-Recurse` to include subfolders. Omit `-Month` to process all dated media in the supplied folder. The UI filters by month only when **Filter to month** is checked.

The metadata engine uses FFprobe for videos and Pillow/EXIF for photos, replacing the original hard-coded ExifTool locations. It preserves explicit capture offsets and camera-local timestamps. UTC-only mobile timestamps use the repository's private `configs/travel-timezones.local.json` when available, otherwise America/Chicago with daylight saving. Existing timestamp filenames are a fallback when capture metadata is absent. File creation/modified dates are NOT treated as capture dates. Unknown dates are reported and skipped. Camera clocks must have been set correctly at capture.

Collision suffixes are allocated without overwriting; already-correct names remain unchanged on repeat runs. Sources changed after scanning must be rescanned. All files are retained; no content deduplication is performed.

## Export files and progress

The UI shows per-file rename progress and FFmpeg encoding progress. The ordered filenames can be saved as a text file. Export defaults to your Windows Videos folder, but you choose the actual destination in the save dialog. Work files and an exact input manifest are kept in `.monthly-summary-work/<run-id>` beside the chosen output, separate from the final MP4. These intermediate MOVs can be large. Keep the app open until the operation finishes; closing during an active job is blocked. Pause/Resume and Stop controls are available during jobs. Retry the same export with the same files and settings to reuse completed segments.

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

Utilities supports phone/camera capture-date renaming and moving Dump media into matching year/month folders. Choose the operation, folder, and timezone, then preview and apply. While a job is running, tab switching and app closure are disabled so a move cannot race with an export in this window.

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


## Utilities and timezone review

Choose one of the four adapted phone/camera photo/video rename tools, or move phone/camera media from Dump into its archive year/month folders. Move mode can route to a different year alongside the current year; the original Media Organizer tab retains its same-year behavior. Existing destinations are never overwritten.

Auto timezone mode keeps embedded capture offsets and applies the configured travel profile to UTC phone video timestamps. Camera local clocks and dates without offsets remain unchanged, with an explicit note when the timezone is unknown. Select or type an IANA zone (for example America/Chicago or Asia/Kolkata) to override: known instants are converted to that zone; naive local clocks are assigned the zone without shifting the clock. This changes proposed names/folders, not embedded media metadata. Preview shows timestamps including available offsets and the reason used. Changing settings invalidates the preview.

Renaming may optionally filter by YYYY-MM. Move mode requires a Dump folder directly beneath a year folder and uses every dated file's resulting year/month. Include subfolders as needed. Preview does not change media; Apply performs the listed changes with a journal. Files with unknown dates, unsupported sidecars, or decoding errors stay untouched and appear in the issues list.

Windows FFprobe, FFmpeg and ExifTool child processes run without console windows.


## Optional Date modified fallback

All three tabs offer **Use Date modified when capture date is missing**, off by default. Embedded dates and existing filename/folder date fallbacks retain priority. Only when those yield no usable date does this use the filesystem modification timestamp. Preview notes explicitly label DATE MODIFIED FALLBACK. Auto displays filesystem timestamps in America/Chicago; Utilities applies the selected timezone override if any. Filesystem timestamps do not use the travel profile. This does not repair unreadable media or bypass decoding failures, and does not rewrite embedded metadata.


## Rename all media automatically

Utilities defaults to **Rename all media — auto-detect phone/camera**. It scans supported photos, RAW photos, and videos together and proposes YYYY-MM-DD_HH-MM-SS.ext, with numeric collision suffixes. Device make/model metadata takes priority, then MOBILE_UPLOADS/CAMERA_UPLOADS ancestry. Ambiguous devices are explicitly marked unknown; ambiguous video container clocks are skipped until a manual phone/camera utility is selected. Date modified remains an optional last fallback for missing dates; unsupported and unreadable files stay untouched. Preview notes show media type, device classification, its basis, and date warnings.

The source script `renameAllMedia.ps1 -Folder 'G:\media' -ModifiedFallback` previews; add `-Apply` to rename, `-Recurse` for subfolders, and optionally `-Timezone America/Chicago` or `-Month 2026-07`.


### Unreadable media in rename utilities

With Date modified fallback enabled, rename utilities and the rename CLI can propose names even if image/video metadata inspection fails. Preview notes mark UNREADABLE / UNVERIFIED MEDIA and include the failure. Classification in this case is extension-based with unknown device. Renaming does not repair media. Without fallback these files remain skipped. Monthly Summary and Media Organizer retain validation and do not bypass decoding errors.


## Pause, resume and stop

Both Monthly Summary and Media Organizer have **Pause / Resume** and **Stop** controls. During export, Pause suspends the active FFmpeg process; Resume continues the same segment. Stop terminates the active renderer, releases the export lock and leaves completed segments for retry. An incomplete segment is re-rendered on the next export; completed segments are reused when inputs/settings match.

Scanning and file operations pause/stop between files; an in-flight metadata read or atomic move can finish first. Completed renames and moves are not rolled back. Rescan/re-preview after stopping those operations. Stop also works while paused. The app stays open, and closing an active job is blocked until you stop it.

Recognizable phone/camera and Photos/Videos folder mismatches are rejected with guidance to use Auto-detect archive month. This prevents silently omitting media or applying the wrong source clock rules.

## Monthly Summary review workflow

1. Select a phone month folder and/or camera month folder. Photos and videos in their subfolders are read together. **Use individual photo / video folders** reveals the original four-input workflow and archive detection. Month filtering is optional and disabled by default. A year parent also works, but reading all its media takes longer.
2. Scan, then review the **Use** checkboxes. Search filters the visible list only; unchecked items are excluded from export and **Save file list**. Rename is optional and still applies to all scanned files, regardless of export checkboxes.
3. **Find exact duplicates** hashes same-size files locally (no upload). It flags byte-identical copies but does not delete or automatically exclude them. Screenshot/screen-recording flags are filename or available metadata hints, not visual AI detection. **Exclude flagged** is optional; review the results.
4. Export at 4K / 30 fps by default. Included media plays in the displayed filename order; the videos-first ordering is optional. Estimates show selected counts, duration, content-dependent output-size range, approximate working-space needs, and available space. These are estimates, not hard limits. Existing final files are not overwritten.

Folders, month, photo duration, output folder and export settings are remembered locally. **Save project** stores settings, exact scanned records and inclusion choices in JSON. **Open project** restores them without renaming or scanning again. Keep the original media available; export verifies recorded file size and modification time and asks you to rescan changed sources. A project contains local file paths, not copies of your media.

Progress includes the current file, active elapsed time (excluding pauses), approximate remaining time, and reused-segment count. Remaining time is based on progress so far and can vary substantially for mixed-length clips or cache reuse.

Captions show friendly local capture time, such as `Oct 1, 2026 · 11:17 AM CDT`, for the first five seconds (or the whole item if shorter). Explicit source offsets are preserved. Unknown local zones are labeled `local time`; an offset that cannot be matched safely to the configured timezone is shown as `UTC±HH:MM`.

**Clear completed cache** shows the size eligible for cleanup and asks before removing it. It removes only this version's marked completed render caches beside the selected output folder. Exported MP4s, interrupted caches, and older unmarked caches are preserved. Completed export caches are now automatically deleted after successful publication; interrupted caches remain for recovery. Preferences are in `runtime/monthly-summary/preferences.json` for source runs, or `%LOCALAPPDATA%/MediaToolkit/runtime/monthly-summary/preferences.json` in the executable. Source and packaged preferences are independent.

## Combined-folder scan fix

Monthly Summary now defaults to **all media in the selected folders**, recursively, with **All media by filename date** ordering. Phone and camera photos/videos are interleaved in one alphabetical filename list. Canonical `YYYY-MM-DD_HH-MM-SS` names supply the capture date; other filenames retain metadata dates. You can still choose **Videos first, then photos** explicitly.

**Filter to month** is optional and off by default, including when loading preferences created by older builds. Its labeled control is beside the ordering selector. When enabled, skipped dates are reported in the scan notes instead of silently disappearing. The export filename derives from the actual media month, or `combined_summary.mp4` for multiple months. The page scrolls on smaller screens so controls remain reachable.

AppleDouble files beginning `._` are ignored. Unreadable/empty media files are listed separately and do not prevent the remaining valid files from exporting. Scanning reads metadata; the mandatory export preflight performs the deeper checks described below.


## Faster rendering

Auto GPU mode now attempts NVIDIA hardware decoding for supported H.264, HEVC, AV1 and VP9 inputs when NVENC is selected. CPU filters use a bounded 2–8 threads. The timestamp image is cropped to its visible bounds, decoded once, and held by the overlay filter instead of repeatedly decoding a full-frame PNG. Caption position, five-second visibility, resolution, frame rate, zoom and NVENC quality settings are preserved.

If hardware decoding fails, the same clip is retried with software decoding and GPU encoding before trying CPU encoding. CPU-only mode stays available. The existing render-cache version remains compatible, so completed segments are reusable. GPU encoding does not mean all filters are on the GPU: zoom, padding, overlays and HDR tone mapping still use CPU processing.

A local 4K sample improved from 10.7 to 5.1 seconds for an eight-second video and from 3.5 to 2.6 seconds for a one-second photo. These are single-run timings during another export, not a guaranteed whole-project speedup. The video outputs had identical frame counts and 30 fps, with SSIM 0.999983 in this sample.

To build alongside a running app without replacing its files, pass `--dist-dir dist/performance` to `build_exe.py`. The resulting executable is `dist/performance/MediaToolkit/MediaToolkit.exe`. A currently running export continues using its original executable until it finishes; improvements apply when launching the new build.

## Staged pipeline improvements

- **Independent clip cache:** `.monthly-summary-clips/<content-key>/00000.mov` beside the output folder. The key covers source identity/size/mtime, caption, duration, resolution, zoom and encoder/HDR policy. Reordering or excluding clips can reuse other completed clips. Timestamp-named job segments use hard links where supported, otherwise copies. Existing valid segments in the matching older job cache can be adopted.
- **Bounded concurrency:** two segment workers with NVENC/QSV, one with CPU encoding. Workers have isolated temporary files; final joining retains the exact selected order. Pause/Resume/Stop control every active FFmpeg child. On a worker failure, other workers are stopped and completed segments remain reusable.
- **Prepared photo cache:** `.monthly-summary-photos/<source-and-resolution-key>/photo.png` stores decoded, color-managed, padded photos. Changing photo duration, caption or zoom can reuse preparation. Source changes invalidate it.
- **Duration-based progress:** rendering is weighted by normalized output seconds, with a 10% joining allowance. ETA discounts cached progress; it remains approximate because HDR, photos and different codecs have different processing costs.
- **GPU filtering:** compatible, non-rotated SDR video uses CUDA resizing when its dimensions differ from the target. Unsupported aspect ratios and rotated footage use the reference path. GPU filter failures fall back to compatible CPU filters before decoder/encoder fallback. Captions, padding, photo zoom and some other operations still run on CPU; this is not a wholly GPU-resident graph.
- **Optional GPU HDR:** choose **GPU + HDR tone mapping (experimental)** to use Vulkan/libplacebo Hable tone mapping. It can change brightness/color relative to CPU zscale/Hable and may be slower for short clips due to startup cost. Standard Auto mode preserves the existing HDR tone mapping. The option has a separate clip-cache identity.

Local four-item 4K benchmark: serial 9.05 seconds, parallel 5.34 seconds, reordered cached export 1.14 seconds. This is a small workload, not a guaranteed full-month speedup. A 1.23-second HDR sample took 2.41 seconds with CPU filters and 2.86 seconds with GPU filters, which is why HDR acceleration is opt-in.

Shared clip/photo caches are reused during interrupted exports. After success, automatic cleanup removes completed job folders and shared caches when no interrupted jobs remain in that output directory. Projects in different output folders use different caches. The older manual Clear completed cache button only clears completed job contents.


## Export preflight and damaged files

Every export now completes preflight before starting new segment rendering:

- Validate selected source identity, duration, output settings, output availability and encoder availability.
- Fully decode and prepare uncached photos; fully decode uncached video/audio streams with FFmpeg errors treated as failures. Unchanged, previously validated video sources and verified completed rendered segments can reuse their cache.
- Collect per-file failures into `preflight.json` in the matching `.monthly-summary-work/<job>` directory. Blocking failures prevent rendering.
- Recheck free space after preparation against an estimated additional-space budget for intermediates and final output. Bitrate and filesystem behavior vary, so this is an estimate, not a disk reservation.
- Serialize duplicate source validation and keep concurrency bounded. Pause/Stop also control validation FFmpeg processes.

**Skip damaged photos (report)** is off by default. Enable it to omit photos that cannot be decoded, without changing or repairing originals. Every omission is recorded in `skipped-photos.json`, displayed in the log and counted in the completion status. Other errors, including permissions and video decode failures, still block export. A retry retains original segment indices and reuses good completed clips.

The first full preflight can take time, especially for uncached video; its progress is separate from rendering. Validation cannot prevent a drive disconnect, a subsequent source change, a full disk caused by another app, or every encoder failure. Runtime checks, resumable caches and final frame-count/duration validation remain in place. The final MP4 is published only after successful joining and verification.


## Automatic cleanup after success

After publishing and verifying the final MP4, the default export removes `.monthly-summary-work`, `.monthly-summary-clips` and `.monthly-summary-photos` when they contain no unfinished jobs. Originals and exported videos are never cleanup targets. Failed/stopped jobs retain recovery data; if another unfinished job shares the output directory, its shared caches are preserved. Programmatic callers can explicitly set `cleanup_on_success=False` when they intentionally want to keep caches for repeated edits.

Small manifests, preflight results and skipped-photo reports are copied into the app runtime's `export-reports/<job>` folder before deletion (source runs: repository `runtime`; packaged app: `%LOCALAPPDATA%/MediaToolkit/runtime`). These diagnostic records and tiny persistent coordination locks are app data, not rendered-media caches. Same-output-directory exports are serialized with an OS lock, and cleanup locks every cache entry before removing it. Unknown folders, junctions and symbolic links are rejected. If cleanup fails, the completed video remains valid and the UI log reports which temporary files remain.


## Power-user workflow

- **Working folder** can point to a local SSD while the final output goes to another drive. Leave blank to use the output directory. A cross-volume final copy is written to a unique partial file, flushed, SHA-256 verified, then published; interruption removes the partial copy and preserves the working render. Same-volume publication uses a rename. Both working and destination directories are locked against another export.
- **Resume / discard** lists jobs in the selected working folder (or output folder), last activity, media count and job-local size. Shared-cache size is not included. Resume restores the exact manifest and saved encoder/skip policy; legacy jobs request a destination. Discard is explicit and confirmed, removes only recovery data, and retains shared caches if another unfinished job needs them.
- **Retry cleanup** retries success-only cleanup without exporting again. Cleanup warnings stay in the final status. Empty rejected attempts no longer block shared-cache cleanup. Small diagnostic reports remain in app runtime storage.
- Disk estimates run before photo preparation, then again after validation. Runtime rendering and cross-drive copying monitor remaining space. These are conservative estimates, not reservations against other apps writing to the drive.
- Validation reports within-video percentage and decode speed. Validation, rendering, joining, copying, verification and cleanup have separate progress/ETA phases. First-time full decode validation remains intentionally thorough.
- Scanning uses two workers and preserves deterministic ordering. A bounded SQLite metadata cache (20,000 records) reuses unchanged source records and source probes; path, size, modification time and relevant timezone policy invalidate records. Cache entries contain metadata only, not images/video. Deliberately modifying file contents without changing size/mtime is outside this identity check.
- **Tune render speed** renders a small synthetic mixed-media fixture twice with one worker and twice with two workers on the chosen working drive. It selects two only if the median is at least 10% faster; CPU encoding stays at one. Results are local and keyed by machine, drive, resolution and encoder. Without a profile, GPU mode retains the conservative two-worker default. Real content can differ; retune after changing hardware/driver/storage. The test cleans up its generated media on normal completion or cancellation.
- The media list uses a Qt data model instead of individual cell widgets. Search waits 200 ms after typing; filtered checkbox edits still target the correct original media item. Filtering never changes export order or silently excludes rows.

Local 4K synthetic benchmark: one-worker median 7.84 s; two-worker median 5.72 s (27% shorter). This is a small local test, not an expected full-month speedup. No archive media was used.


## Short previews, stall recovery and week chapter logs

**Preview selected...** uses highlighted included rows (Ctrl/Shift for multiple), at most ten items. With no highlight it samples up to three included items from the beginning, middle and end. It renders up to five seconds per video and up to five seconds per photo using the chosen resolution, encoder, timestamps, audio and photo zoom. It saves a separate MP4 and never changes the monthly selection. Preview validation decodes the exported excerpt, and its duration-specific cache cannot substitute a short preview for a full-length clip. Previews do not create chapter logs.

**Stall detection** defaults to five minutes without advancing FFmpeg frame/time counters or output-file changes; set 1-30 minutes in the UI. A separate pipe reader lets it detect a silent renderer. Paused time is excluded. Large final MP4 `faststart` relocation has a minimum 30-minute quiet grace period to avoid treating slow disk rewriting as a hang. On a suspected stall the renderer stops, a `stall-report.json` is saved beside its `ffmpeg.log`, and completed clips remain reusable. This watchdog monitors FFmpeg stages, not arbitrary filesystem/OS freezes or photo-library calls. **Retry last export** retries a failed/stopped export or preview with its captured inputs and current stall threshold; after reopening use **Resume / discard...**. There is no unlimited automatic retry loop.

Every successful full export also saves `<video>.chapters.txt` and `<video>.chapters.json` next to the MP4. The text file is ready to paste into a YouTube description; the JSON keeps exact frame positions and eligibility warnings. Weeks mean days 1-7, 8-14, 15-21, 22-28 and 29-month end. Boundaries come from the actual included rendered segments, including frame rounding and skipped files. Empty weeks are omitted. Videos-first ordering can revisit earlier weeks in the photo section, labelled e.g. `Week 1 (photos continued)`; the export order is not changed. Multi-month exports include the month in labels. Whole-second timestamps round down from exact frame positions.

YouTube requires a first timestamp of 00:00, at least three ascending timestamps, and chapters of at least ten seconds: https://support.google.com/youtube/answer/9884579 . Short chapters remain in the accurate log, with a notice that YouTube may not enable chapters. Existing sidecar files are not overwritten. If a sidecar cannot be saved, the video remains completed and the UI reports the problem; a diagnostic chapter record is retained with the export report.
