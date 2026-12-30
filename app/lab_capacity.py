"""Necessary capacity bound for equal-duration practicals sharing rooms."""
from collections import defaultdict
from .resources import eligible_rooms, teacher_available, year_available


def booking_pools(config):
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
                  and year_available(settings, group, periods[p][0], periods[p+duration-1][1],'lab')
                  and teacher_available(config, teacher, 'lab', periods[p][0], periods[p+duration-1][1])}
        if starts and rooms:
            latest = max(p + duration - 1 for d, p in starts)
            pools[rooms].append((latest, assignment.labs, starts, assignment.id))
    return pools


def conflicts(config,pools=None):
    periods = config.settings.periods()
    duration = config.settings.lab_slots
    if pools is None:pools=booking_pools(config)
    for rooms, bookings in pools.items():
        for cutoff in sorted({last for last, _, _, _ in bookings}):
            required = 0
            starts = set()
            for last, count, options, _ in bookings:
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
                       f'within faculty and academic year hours. At least {required-capacity} more lab bookings are needed in that window.')
                break


def excluded_lab_starts(config,pools=None):
    """Rule out a start only if booking it leaves too few slots for earlier labs."""
    excluded = defaultdict(set)
    duration = config.settings.lab_slots

    def max_bookings(slots):
        next_free = 0
        count = 0
        for slot in sorted(slots):
            if slot >= next_free:
                next_free = slot + duration
                count += 1
        return count

    if pools is None:pools=booking_pools(config)
    for rooms, bookings in pools.items():
        for cutoff in sorted({last for last, _, _, _ in bookings}):
            by_day = defaultdict(set)
            required = 0
            for last, count, starts, _ in bookings:
                if last <= cutoff:
                    required += count
                    for day, slot in starts:
                        by_day[day].add(slot)
            capacity = sum(max_bookings(slots) for slots in by_day.values()) * len(rooms)
            # Placing one equal-length booking can displace at most two others.
            if capacity - required >= 2:
                continue
            for last, _, starts, assignment in bookings:
                for day, slot in starts:
                    available = by_day[day]
                    remaining = {p for p in available if p+duration<=slot or slot+duration<=p}
                    lost = max_bookings(available) - max_bookings(remaining)
                    if capacity-lost < required-int(last<=cutoff):
                        excluded[assignment].add((day,slot))
    return excluded


def faculty_conflicts(config,pools=None):
    """Upper bound each faculty member's lab workload after room bottlenecks."""
    if pools is None:pools=booking_pools(config)
    excluded = excluded_lab_starts(config,pools)
    teachers = {t.id: t for t in config.teachers}
    assigned = {o.id: o.teacher_id for o in config.offerings}
    duration = config.settings.lab_slots
    demands = defaultdict(int)
    windows = defaultdict(lambda: defaultdict(set))
    for bookings in pools.values():
        for _, count, starts, assignment in bookings:
            teacher = assigned[assignment]
            if teacher is None:
                continue
            demands[teacher] += count
            for day, slot in starts - excluded.get(assignment, set()):
                windows[teacher][day].add(slot)
    for teacher, required in demands.items():
        capacity = 0
        for slots in windows[teacher].values():
            end = count = 0
            for slot in sorted(slots):
                if slot >= end:
                    count += 1
                    end = slot + duration
            capacity += min(count, teachers[teacher].max_daily_slots // duration) if config.settings.enforce_faculty_caps else count
        if capacity < required:
            yield (f'{teachers[teacher].name} has {required} assigned practicals, '
                   f'but at most {capacity} fit the available faculty and room times.')
