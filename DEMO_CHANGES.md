# Eight-division demonstration — 1 November 2026

This copy includes a complete, independently validated timetable for all eight divisions: SE A/B/C, TE A/B/C and BE A/B. Open **Timetables** and select **DEMO - All 8 divisions - 5 availability adjustments**. The PDF and Excel files are also in `demo_exports`.

## Five availability adjustments

These are proposed demonstration assumptions, not confirmed college working hours. They need college approval before this timetable is used operationally. The website and exported timetable carry a DEMO notice.

| Faculty | Spreadsheet/current original | Demonstration availability |
|---|---|---|
| Pankaj Rathod | 08:45–16:45 | 08:45–17:45 |
| Pallavi M. N. | 09:00–17:00 | 09:00–17:45 |
| Karishma Shelar | 09:00–17:00 | 09:00–17:45 |
| K. P. Rane | 09:45–17:45 | 09:00–17:45 |
| J. R. Gaidhane | 09:00–17:00 | 09:00–17:45 |

The other faculty availability windows remain unchanged. The search found this five-person adjustment after testing a broader twenty-person alternative; five is not a proven minimum.

No professor–subject mappings, subject names, lecture counts, practical counts, batches or rooms were changed. All eight divisions and all 24 batches remain separate. Practicals remain two hours, lectures one hour. Monday–Friday, 09:00–17:45, the recess, student-gap prevention, practical distribution, tutorial-edge rules and classroom continuity remain enforced. Previously authorized IKS practicals remain Auto classroom.

Automatic daily workload caps follow the usable periods within each adjusted window; weekly teaching hours still follow actual assignments. The app does not silently extend availability when generating future timetables.

## Reliable generation for the supplied demo

Keep the supplied settings: 09:00 start, balanced days enabled, flexible student arrival, two-period classroom continuity. Click Generate for all divisions. A validated complete placement is reused and independently checked against the current data before a new draft is saved. It is intentionally the same valid arrangement, not a promise of a new random layout on every click.

A fresh 121.7-second offline search found the complete adjusted plan. Subsequent app generation uses the verified placements in under a second of solver time in our workspace. Three repeated API calls with a five-second search limit passed. This is demonstrated fast reuse for this dataset, not proof that a fresh search for arbitrary new data will finish in five seconds.

Changes to subjects, timings, counts, preferences, start time or other scheduling requirements may need a fresh search. Incompatible placements are rejected. Restoring the original five faculty windows invalidates this demo plan; the original eight-division timing problem remains unverified.

## Backups and installation

1. Stop your existing server and back up its entire folder.
2. Extract this ZIP into a new folder and run it normally. Use the included `data/unisched.db` to demonstrate the verified eight-division plan. Do not replace it with your older DB for this demo.
3. Press Ctrl+F5 after opening the website.

The complete database from before these five changes is preserved as `data/backups/before-eight-division-demo.db`. It retains the original spreadsheet-based faculty availability and saved history. To restore it later, stop the server, back up the current data folder, then use the backup DB as `data/unisched.db` in a fresh copy of the project. The earlier eight-division timeout limitation applies again to that original dataset.

`docs/demo-availability-changes.json` records the exact differences. `docs/GENERATION_TEST_REPORT.md` and `docs/demo-generation-verification.json` record validation. The spreadsheet source remains in `docs/Faculty-timing-source.xlsx`.
