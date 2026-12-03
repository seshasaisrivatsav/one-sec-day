# Power-user improvement checkpoint

Requested: implement the reviewed improvements step by step, test, rebuild desktop app, update shortcut and publish to GitHub.

- [x] 1. Validate before creating jobs; distinguish empty attempts from recoverable work.
- [x] 2. Persistent cleanup warnings and Retry cleanup.
- [x] 3. Space check before preparation and runtime monitoring.
- [x] 4. Within-file validation progress and clear phase display.
- [x] 5. Recovery manager: Resume / Discard, size, last activity.
- [x] 6. Bounded parallel scan and unchanged-file metadata reuse.
- [x] 7. Measured, conservative rendering concurrency selection.
- [x] 8. Separate working drive with verified final transfer.
- [x] 9. Model-backed media table and debounced search.
- [x] Final regression tests, packaged smoke test, README and shortcut.
- [x] Source and checkpoint prepared for GitHub publication in this change.

No production export should be started for benchmarking. Preserve source media and existing videos. Credit exhaustion cannot be bypassed by a timer; resume from this checklist when the session is available.

Validation: 62-test full suite passed; final cleanup refinement passed 13 targeted tests. Real G:-to-C: 4K copy/verification/cleanup test passed. Packaged executable exported 3840x2160 at 30 fps and left no media caches. Desktop shortcut targets dist/power-workflow/MediaToolkit/MediaToolkit.exe. Synthetic 4K tuning selected two workers (5.72 s versus 7.84 s median); real workloads vary. No production archive export was launched.


## Preview / stall / chapter follow-up

- [x] Short previews: highlighted included rows or three spread samples, capped at five seconds per item; separate output and no mutation of full monthly selection.
- [x] FFmpeg watchdog, configurable threshold, paused-time exclusion, diagnostic report and explicit Retry last export.
- [x] Frame-based week chapter TXT/JSON beside full exports, repeated-photo-week labels and YouTube eligibility notices.
- [x] Existing November chapter logs generated beside E:/2026_11_summary.mp4 without modifying video.
- [x] 70-test full suite, then 10 targeted tests including two additional real-preview/slow-progress cases. Packaged 4K/30 fps export, chapter log and cleanup passed; shortcut targets dist/preview-chapters/MediaToolkit/MediaToolkit.exe.
- [x] README and source prepared for GitHub publication with this change.
