# 2026–2027 Even semester import

Imported from `EVEN SEM DATA.docx`, with the faculty identities, timings, and teaching durations subsequently confirmed by the user. The active term is 2026–2027 · Even. Existing odd-term subjects, assignments, elective combinations, and saved timetable snapshots are retained. Faculty records are shared across terms, so the user-confirmed name/code/timing updates apply to the editable shared faculty list.

## Verified data

- 30 subjects; 184 assignments; eight divisions; 24 batches.
- 179 documented theory, batch-practical and tutorial assignments, plus five independent project assignments.
- 29 retained/shared faculty records, including newly added Kavita Badke, Satyam Kanawade, and Dr. Namita Shah.
- KJ and KAJ both resolve to Krushna Jadhav, without creating a duplicate professor.
- HKV resolves to Harshali Vihire; RJ resolves to Reshma Jore (the former RZ record, updated using the supplied name).
- No combined-elective groups were specified for this even term. The odd-term IS/STQA combination is not carried into it.

| Semester | Theory sessions | Two-hour batch labs | One-hour batch tutorials | Four-hour independent project blocks |
|---|---:|---:|---:|---:|
| 4 | 60 | 54 | 9 | 0 |
| 6 | 51 | 54 | 0 | 3 |
| 8 | 24 | 12 | 0 | 6 |
| Total | 135 | 120 | 9 | 9 |

## Interpretations used

- Each listed batch practical is one two-hour session per week. Lectures are one hour, using the existing calendar.
- Subjects explicitly marked NOL 2 retain two lectures; the other theory subjects have three.
- SE Programming Paradigm retains the theory and batch faculty allocations explicitly supplied in the document.
- TE Innovation Lab is one independent four-hour block per division per week. BE Major Project is three independent four-hour blocks per division per week, totalling 12 hours. These reserve student time without faculty or rooms.
- Existing division strengths (60) and batch strengths (20), room inventory, and unlisted faculty timings are retained.
- The document omitted official codes for Financial Literacy, Innovation Lab and Major Project. Internal identifiers `PENDING-FL-S4`, `INNOVATION-S6` and `MAJOR-PROJECT-S8` are used; these are not claimed to be official subject codes.

## Timing updates

| Professor | Arrival | Departure |
|---|---|---|
| Aditi Dhage | 08:45 | 16:45 |
| Harshali Vihire | 09:00 | 17:00 |
| Reshma Jore | 09:00 | 17:00 |
| Kavita Badke | 09:45 | 17:45 |
| Satyam Kanawade | 09:45 | 17:45 |
| Namita Shah | 08:45 | 16:45 |

## Generation validation

The saved timetable contains 273 entries and zero hard conflicts. All assignment counts, teacher/room/batch overlaps, faculty arrivals, lecture departure limits, two-hour labs, one-hour tutorials, and independent project blocks were checked. Labs use only the existing six laboratories; classroom 604 is absent. Labs may extend at most 45 minutes after faculty departure and never start before arrival, as previously agreed. Faculty workload caps remain disabled.

The first complete search took about 241 seconds. A repeat generation from the saved plan took about 2.1 seconds in the cloud test environment; these times are not a guarantee for other computers or changed data.

Finishing all SE/TE practicals by 16:45 is not possible with this room inventory: those 108 practicals exceed the 90 available bookings in that window. The existing flexible-hours fallback was used. Consequently some SE/TE sessions finish at 17:45. Final-year classes start at or after 10:00. The optional final-year lab cutoff at 15:45 was not enabled.

The six laboratories are fully occupied across the available weekly lab periods. Adding more labs or tighter time restrictions requires a fresh feasibility check.

## Files

- `verified_exports/Even-2026-2027.pdf`: eight division timetables.
- `verified_exports/Even-2026-2027.xlsx`: editable spreadsheet export of the same timetable.
- `verified_exports/Even-2026-2027-Academic-Data.xlsx`: imported academic records for review/import.
- `data/unisched.db`: application data, both academic terms, and saved timetables.

No dummy faculty changes or test generations were saved in the delivered application database.

## Confirmed room allocation

The latest saved odd-semester reference (generation 17) was checked. Its tutorials use 710 at batch-day edges. The corrected even-semester timetable (generation 19) follows that same tutorial rule.

The newer explicit classroom requirement overrides the odd timetable’s backup-room permission:

- Second-year lectures: 705, 709, 303 only.
- Third- and final-year lectures: 801, 803, 809 only.
- Every Maths tutorial: 710 only, at the start or end of that batch’s day.

Seven lecture sessions changed time to satisfy the strict classroom allocation. Lab, tutorial and project times were retained. All 273 sessions passed independent validation with zero conflicts. Repeat generation using the corrected saved plan took about 2 seconds in the test environment. The PDF, timetable workbook and academic-data workbook now contain this corrected version. Historical saved plans are retained for reference.
