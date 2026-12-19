"""Weekly faculty contact hours, grouped by physical teaching booking."""
from collections import defaultdict
from .resources import booking_key, session_specs


def breakdown(config, entries=None):
    offerings = {o.id: o for o in config.offerings}
    subjects = {s.id: s for s in config.subjects}
    groups = {g.id: g for g in config.groups}
    batches = {b.id: b.name for b in config.batches}
    minutes = config.settings.period_minutes
    bookings = {}

    def add(o, kind, count, duration, placement):
        if not o.teacher_id or not count:
            return
        key = (booking_key(config, o, kind), placement)
        group = groups[o.group_id]
        scope = f'Sem {group.semester} · Div {group.division}'
        if o.batch_id:
            scope += f' · Batch {batches[o.batch_id]}'
        record = bookings.setdefault(key, (o, kind, count, duration, set()))
        record[-1].add(scope)

    if entries is None:
        for o in config.offerings:
            for kind, count, duration in session_specs(config, o):
                add(o, kind, count, duration, None)
    else:
        for e in entries:
            add(offerings[e['offering_id']], e['kind'], 1, e['duration'],
                (e['day'], e['slot'], e['duration'], e['room_id']))

    faculty = defaultdict(lambda: defaultdict(int))
    for o, kind, count, duration, scope in bookings.values():
        subject = subjects[o.subject_id]
        key = (subject.name, subject.code, kind, tuple(sorted(scope)), duration * minutes)
        faculty[o.teacher_id][key] += count

    rows = []
    for teacher in config.teachers:
        totals = dict.fromkeys(('lecture','lab','tutorial','project'), 0)
        details = []
        for (name, code, kind, scope, length), count in sorted(faculty[teacher.id].items()):
            totals[kind] += count * length
            details.append(dict(subject=name, code=code, kind=kind, scope=scope,
                                count=count, minutes=length, hours=count*length/60))
        rows.append(dict(id=teacher.id, name=teacher.name, details=details,
                         hours={k:v/60 for k,v in totals.items()}, total=sum(totals.values())/60,
                         limit=teacher.max_hours))
    return rows
