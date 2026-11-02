# Lab-only faculty availability allowance

Enabled in this delivery: **up to 45 minutes before recorded arrival and up to 45 minutes after recorded departure, for practical lab sessions only**. Recorded faculty arrival/departure values are unchanged.

For faculty working 09:45–17:00, a 09:00–11:00 practical or 15:45–17:45 practical is allowed. Lectures, tutorials and supervised project sessions still fit fully within recorded faculty working hours. The allowance does not permit collisions, crossing recess, shortened practicals or combined batches. A practical must have its professor available for its full duration under this explicitly approved lab policy.

## Verified eight-division plan

Open Timetables and select **All 8 divisions - approved lab-only 45-minute allowance**. All eight divisions, all 24 batches and all 289 required sessions are present. Independent audit: zero hard conflicts and zero internal student gaps. All lectures fit within original faculty timings; every practical remains two hours.

This saved plan uses one allowance: **Pallavi M. N., Friday, 15:45–17:45, SE A batch A2, Mini-Project - Full Stack Java Programming, lab 703**. Her recorded hours remain 09:00–17:00; this practical uses the approved 45-minute extension. No professor–subject mapping, session count, batch or room was changed.

The website lists allowance sessions, and their timetable cells carry `*`. Website, PDF and Excel headings explain the lab-only policy. Ready-to-view PDF and Excel files for all eight divisions are in `verified_exports`.

## Controls and repeat generation

College timings → **Lab-only faculty timing allowance** → choose 45 minutes or Disabled. Saving affects future generations; existing saved versions retain the policy under which they were generated. Disabling the allowance invalidates this plan under the stricter rules and may require a new search. The original no-exception eight-division feasibility issue is not represented as solved.

Keep the supplied 09:00 start, balanced days, flexible student arrival and two-period classroom continuity when reproducing the verified full plan. Repeated all-eight API requests with a five-second search limit passed in approximately 2.7 seconds per request on this workspace. Compatible placements are revalidated and saved as new drafts, not randomly rebuilt each time. Changing data or preferences can require a fresh search; this timing is not a guarantee for arbitrary datasets.

Automatic daily caps include usable lab-only edge periods for faculty with practical assignments. Weekly teaching hours continue to be calculated from the same unchanged assignments. The general free-faculty list remains conservative about recorded working hours; all manual edits are audited using the lab policy.

## Installation

Back up your current folder, stop the server, and extract this ZIP into a new folder. Use the included `data/unisched.db` to retain the enabled policy and verified saved timetable. Refresh the browser with Ctrl+F5. If you use your own database instead, enable the allowance in College timings before generating; exact data changes can invalidate the cached plan.

The previous original-hours database is retained as `data/backups/before-eight-division-demo.db`. The only substantive current configuration change relative to it is this lab allowance setting; recorded faculty timings and academic assignments are preserved. The earlier five-person availability extension is not active.
