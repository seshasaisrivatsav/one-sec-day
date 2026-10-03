# Full archive batch: January 2009–September 2026

The archive batch renders 213 monthly movies at **2560×1440, 30 fps**, retaining natural audio, eased photo zoom, dated missing-day cards, and timestamp overlays.

```powershell
.venv\Scripts\python.exe run_archive_batch.py --work G:\projects\one-sec-day-output-support\batch-2009-2026-2k-20261001 --output G:\projects\one-sec-day-output --workers 4
```

Do not run a second coordinator while this batch is running. `batch.lock` prevents duplicate starts. The coordinator processes up to four years concurrently, starting 2026 alongside 2009–2011 and scheduling the remaining years as slots become free. Each year has a separate log and status file. Failed months are recorded and other months continue.

The output directory receives **only `YYYY_MM.mp4` files**. Render caches, selection CSVs, reports, and earlier versions stay under `--work`. Existing monthly movies are preserved under `previous-videos` when their verified 2K replacements are ready. Publication verifies resolution, frame rate, and calendar-month duration; the renderer also verifies decoded frame counts.

Source roots are camera years under `D:\` and phone years under `F:\MOBILE_UPLOADS` through 2023; from 2024 they are `G:\HOME_MEDIA_POST_2024\CAMERA_UPLOADS` and `MOBILE_UPLOADS`. Entire year roots are scanned recursively so event subfolders and media stored in the wrong month can still be assigned by capture date. Missing source roots are omitted; a year requires at least one existing source. The initial inventory found no phone root for 2009 and no camera roots for 2014–2016.

Selection is video-first, preferring mobile within media type. A suspected screen recording is excluded whenever another eligible, non-screen video exists on that day, regardless of camera/mobile source. Videos one second or shorter are excluded. Conservative metadata heuristics identify screen recordings; unmarked screen recordings can remain undetected. Highlight selection samples interior windows using the existing quality heuristics and avoids shutter edges where possible.

## Status

- `status.json`: coordinator state and year queue.
- `years\YYYY\status.json`: current stage and each published month's dimensions, frame rate, counts, and missing days.
- `logs\YYYY.log`: scanning, selection, and rendering details.
- `years\YYYY\needs-attention.csv`: undated, unsupported, or unreadable media.

## Dump sorting

`plan_mobile_dump.py --dump PATH --plan PLAN.json` reads capture dates and creates a move plan without changing files. Collision names receive a suffix; originals are never overwritten. Only trustworthy dated files are assigned to month folders. The October 1 run's private plan and completed move journal are under ignored `runtime/`. Undated files remain in Dump for review. The actual moves must be performed with checked absolute source/destination paths before starting the batch.

## Historical timezone correction

The optional private `configs/travel-timezones.local.json` profile is applied to new editor imports and archive batch scans. It contains `version`, `timezone_rules` (each with offset-aware `start_utc`, `end_utc`, and an IANA `timezone`), and optional `travel_review_dates`. Intervals are half-open and must not overlap. IANA zones include historical daylight saving changes.

Only UTC container timestamps are converted. Embedded capture offsets, local EXIF timestamps, and camera clocks configured as local are preserved. Approximate travel boundaries are flagged in record warnings. Existing editor projects need reimporting to update their catalog.

For a corrected batch, use a new work directory and optionally pass `--previous-work OLD_WORK` to reuse unchanged metadata while recalculating UTC-derived dates. `--timezone-profile PATH` selects an explicit profile. Rendering and selection start fresh; old rendered segments are not reused.
