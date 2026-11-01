# Eight-division demo validation — 1 November 2026

## Verified result

All eight divisions generated successfully with the five explicitly documented availability adjustments in `DEMO_CHANGES.md`. The saved timetable contains 289 sessions. Independent audit: **0 hard conflicts and 0 internal student gaps**. Every required assignment is included; counts, durations, professor/subject/batch mappings, room eligibility, workload, working hours in the demo profile, tutorial edges, practical distribution and classroom continuity are checked.

A fresh offline CP-SAT search returned a complete plan in 121.7 seconds. The app then accepted the verified placement after independent validation; the saved generation used 0.576 seconds of solver time. The included placement is scoped by a configuration fingerprint; it is not blindly reused after data changes.

## Repeated generation and preferences

Three independent all-eight API generations with a five-second search limit, and `continue_latest=false`, passed. These reuse compatible verified placements, producing a new draft each time. This demonstrates repeatability for the supplied demo dataset, not general fresh-search performance.

An additional all-eight test with Kadam's laboratory requirement set to **902 only** passed; the full plan was audited and all of her laboratory practicals used 902. That example preference was tested in a disposable database and is not forced into the supplied data.

All 17 automated tests passed (15 existing tests plus two demo regressions). Additional tests cover repeated full-eight generation, required laboratory allocation, unchanged academic assignments, the precise five availability changes, rejection of this hint under the original availability, and demo notices surviving CSV/Excel import and timetable exports.

## Scope of the workaround

This result uses five proposed availability changes, displayed on the website and in PDF/Excel. It does not establish feasibility under the unmodified faculty spreadsheet. All-eight searches under those original hours previously timed out; six divisions were verified under the original hours. No fabricated clash-free status or incomplete timetable is saved as a success.

The original database is retained in `data/backups/before-eight-division-demo.db`. No teacher, subject or batch mapping, assignment count, room, practical duration or lecture duration was altered to obtain the demo result. Only five availability windows and their derived automatic daily caps changed; generation settings match the already-used balanced nine-to-five-forty-five profile.

Chromium browser check passed: the saved timetable opens, its DEMO notice is visible, two-hour practicals are merged horizontally and no JavaScript errors were observed. The first PDF page was rendered and visually inspected for readable layout and its DEMO notice.
