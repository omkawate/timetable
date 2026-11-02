# Original-timings search repair — 2 November 2026

## Current status: not yet a verified eight-division solution

The active database exactly matches the backed-up original faculty/academic configuration. The five demonstration availability extensions have been removed from the active database. No teacher assignments, subject counts, batches, rooms, lecture lengths or two-hour practical durations were changed.

Implemented: complete-plan repair hints, pressure-based faculty ordering, an explicit busiest-first decision strategy, time-first pooled-room search with subsequent allocation, and multiple bounded attempts with different seeds and lab-start strategies. Repair attempts do not force a global weekday load ordering that would interfere with preserving weekday placements. A portion of the budget remains available to the general solver fallback.

All 18 automated regression tests passed after the final search adjustments (22.43 seconds). They include exact original-data preservation and rejection of the deliberately invalid repair seed. Prior tests of preferences, exports, workload and guarded data reset also passed.

Full eight-division searches with original hours remain unverified. Several 90–180-second attempts timed out. A 600-second diagnostic repair still required one faculty availability exception: Pallavi M. N. Its output was rejected under the original data and was not saved as a successful timetable. Fixed-placement diagnostic infeasibility is not proof that the unrestricted original problem is impossible.

Historical demo results with changed availability are not results for this build's active data. The complete original configuration is retained in data/backups/before-eight-division-demo.db. No invalid candidate is served as a verified reference for the original configuration.

The final unrestricted repair attempt without weekday-order symmetry also timed out after 123 seconds. No complete eight-division result under the original hours was saved.
