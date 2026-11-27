"""Necessary capacity bound for equal-duration practicals sharing rooms."""
from collections import defaultdict
from .resources import eligible_rooms, teacher_available, year_available


def conflicts(config):
    settings = config.settings
    periods = settings.periods()
    duration = settings.lab_slots
    groups = {g.id: g for g in config.groups}
    teachers = {t.id: t for t in config.teachers}
    pools = defaultdict(list)
    for assignment in config.offerings:
        if not assignment.labs:
            continue
        rooms = tuple(sorted(r.id for r in eligible_rooms(config, assignment, 'lab')))
        group = groups[assignment.group_id]
        teacher = teachers.get(assignment.teacher_id)
        starts = {(d, p) for d in range(len(settings.days)) for p in settings.available(d)
                  if settings.fits(d, p, duration)
                  and year_available(settings, group, periods[p][0], periods[p+duration-1][1])
                  and teacher_available(config, teacher, 'lab', periods[p][0], periods[p+duration-1][1])}
        if starts and rooms:
            latest = max(p + duration - 1 for d, p in starts)
            pools[rooms].append((latest, assignment.labs, starts))
    for rooms, bookings in pools.items():
        for cutoff in sorted({last for last, _, _ in bookings}):
            required = 0
            starts = set()
            for last, count, options in bookings:
                if last <= cutoff:
                    required += count
                    starts.update(options)
            # Earliest finish maximizes the number of equal-length, disjoint intervals.
            next_free = defaultdict(int)
            capacity = 0
            for day, slot in sorted(starts):
                if slot >= next_free[day]:
                    next_free[day] = slot + duration
                    capacity += len(rooms)
            if required > capacity:
                yield (f'{required} practical sessions must finish by {periods[cutoff][1]}. '
                       f'Their {len(rooms)} eligible rooms can fit at most {capacity} per week '
                       f'within faculty and academic year hours.')
                break
