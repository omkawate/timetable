> Historical report, superseded by LAB_TIMING_ALLOWANCE.md. The newly approved lab-only allowance now produces a verified eight-division plan.

# Search repair with original faculty timings

The working database restores the uploaded faculty availability profile from before the demonstration. None of the five demonstration availability extensions are active. Subjects, assignments, batch identities, rooms, lecture counts and two-hour practical durations are unchanged.

Implemented search changes:
- A complete saved plan is used as a placement hint and repair objective. It is not accepted unless it satisfies the current original data.
- Session variables are ordered by faculty load divided by usable availability, with an explicit busiest-first search strategy.
- Interchangeable rooms use cumulative capacity during time search, followed by room allocation and independent validation.
- A bounded portfolio tries different random seeds and both aligned and unrestricted practical start times before the existing general fallback.

These changes do not prove all-eight feasibility. The original-data searches performed so far timed out. Diagnostic candidates with one or more faculty timing violations were rejected, not saved as successful timetables. The earlier demonstration exports are historical examples using adjusted availability, not results for this original profile.

This is a search-development build, not a verified final eight-division solution. Refer to the final conversation status before presenting it as complete.
