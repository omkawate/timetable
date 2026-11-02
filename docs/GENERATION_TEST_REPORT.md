# Lab-only allowance validation

All eight divisions successfully generated with the explicitly authorized 45-minute lab-only allowance. The saved result has 289 sessions, zero hard conflicts and zero internal student gaps. Every lecture remains within recorded faculty working hours. Practical duration is unchanged at two hours.

Three repeated all-eight API generations with `continue_latest=false` and a five-second search limit passed in approximately 2.7 seconds each using independently revalidated placements. Academic identities, session counts and recorded faculty availability match the original backup. The new policy is the only substantive configuration change.

One practical uses the allowance: Pallavi M. N., Friday 15:45–17:45, SE A/A2, lab 703. No lecturer arrival/departure record was extended. Tests cover both requested boundary examples (09:00–11:00 and 15:45–17:45 for 09:45–17:00 faculty), rejection beyond 45 minutes, strict lectures/tutorials/projects, solver placement with blocked periods, disabling the policy, and export/import retention.

The allowance does not prove the original no-exception eight-division problem feasible. The historical development report ORIGINAL_TIMINGS_SEARCH.md describes that earlier search stage only; this result relies on the newly approved lab policy.

Final verification: all 20 automated tests passed (42.68 seconds). Chromium browser checks passed for the saved timetable, visible exception details, horizontally merged practicals, saving the allowance control, and no JavaScript errors. PDF page one was rendered and visually checked; all-eight PDF and Excel are included in verified_exports.
