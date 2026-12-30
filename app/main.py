from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from collections import deque
import json
import time
import sys
import platform
from zipfile import BadZipFile
from xml.etree.ElementTree import ParseError
from typing import Literal
from fastapi import Request, FastAPI, File, HTTPException, UploadFile, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError, field_validator
from . import storage
from .domain import Configuration, COLLEGE, DAYS, PERIODS, parse_csv, configuration_csv
from .scheduler import generate, preflight
from .exports import pdf, excel, REPORT_NAMES, workload_export, report_zip
from .exchange import configuration_csv_v2, configuration_excel, parse_upload
from .analytics import analyze
from .demo import presentation_config, OFFICIAL_CSV
from .calendar import Settings
from .editing import edit_result
from . import assistant, chat_queries

ROOT = Path(__file__).resolve().parent.parent
generation_lock = Lock()
process_started = time.monotonic()
request_times = deque(maxlen=500)

@asynccontextmanager
async def lifespan(app):
    storage.initialize()
    try:studio.snapshot(daily=True)
    except (OSError,studio.sqlite3.Error) as exc:print("Startup backup failed",exc)
    if storage.get_config()['revision'] == 0:
        sample = presentation_config()
        try:
            storage.save_config(sample.model_dump(), 0)
        except storage.RevisionConflict:
            pass
    yield

app = FastAPI(title='SmartSched API', version='2.0.0', lifespan=lifespan)
from . import studio
app.include_router(studio.router)
from .copilot_api import router as copilot_router
app.include_router(copilot_router)

@app.middleware('http')
async def measure_requests(request, call_next):
    started = time.monotonic()
    response = await call_next(request)
    request_times.append((time.monotonic()-started)*1000)
    return response

class ConfigUpdate(BaseModel):
    revision: int = Field(ge=0)
    configuration: Configuration

class GenerateRequest(BaseModel):
    name: str = Field(default='Odd semester timetable', min_length=1, max_length=80)
    time_limit: int = Field(default=120, ge=5, le=300)
    department_id: str | None = None
    semester: int | None = Field(default=None, ge=1, le=8)
    group_ids: list[str] | None = Field(default=None, max_length=30)
    base_generation_id: int | None = Field(default=None, ge=1)
    coordinated: bool = False
    minimize_changes: bool = False
    revision: int | None = None
    fast_search: bool = False
    continue_latest: bool = True
    college_rules: bool = True
    balanced_days: bool = False
    start_at_opening: bool = False
    classroom_run_length: int | None = Field(default=None, ge=2, le=3, strict=True)

    final_year_from_ten: bool = True
    final_labs_by_1545: bool = True
    start_time: Literal['09:00','10:00'] | None = None
    # Accept old clients without allowing them to bypass room eligibility.
    flexible_practicals: bool = False

    @field_validator('name')
    @classmethod
    def printable_name(cls, value):
        if any(ord(char) < 32 for char in value):
            raise ValueError('Timetable names cannot contain control characters or line breaks.')
        return value

class ChatTurn(BaseModel):
    role: Literal['user','assistant']
    content: str = Field(max_length=900)

class AssistantRequest(BaseModel):
    history: list[ChatTurn] = Field(default_factory=list,max_length=6)
    question: str = Field(min_length=1, max_length=1500)
    generation_id: int | None = Field(default=None, ge=1)
    entry_index: int | None = Field(default=None, ge=0)
    mode: Literal['local','qwen'] = 'local'
    explain: bool = False

@app.get('/api/assistant/status')
def assistant_status():
    return assistant.status()

@app.post('/api/assistant/ask')
def ask_assistant(payload: AssistantRequest):
    if not payload.question.strip():
        raise HTTPException(422,'Enter a timetable question.')
    if payload.entry_index is not None and payload.generation_id is None:
        raise HTTPException(422,'Select one timetable before selecting a session.')
    try:
        ids=chat_queries.resolve(payload.question,payload.generation_id)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    if not ids:
        ids=[r['id'] for r in storage.generations() if r['status']=='feasible'][:1]
    if not ids:
        raise HTTPException(422,'Generate a timetable first.')
    entry=payload.entry_index if ids==[payload.generation_id] else None
    try:
        answer,facts=chat_queries.checked_answer(ids,payload.question.strip(),entry,payload.history)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    response={'versions':ids,'answer':answer,'local_answer':answer,'facts':facts,'mode':'local','online_error':None}
    if payload.mode=='qwen' and (not facts.get('direct_check') or payload.explain):
        try:
            response['answer']=assistant.explain_with_qwen(facts.get('resolved_question',payload.question),answer,[turn.model_dump() for turn in payload.history] if ids==[payload.generation_id] else [])
            response['mode']='qwen'
        except ValueError as exc:
            response['online_error']=str(exc)
    return response

@app.post('/api/assistant/interpret')
def interpret_request(payload: AssistantRequest):
    from .chat_tools import interpret
    if not payload.generation_id or not payload.question.strip():
        raise HTTPException(422,'Choose a timetable and ask a question.')
    return interpret(payload.generation_id,payload.question,payload.history)

@app.get('/favicon.ico',include_in_schema=False)
def favicon():
    return FileResponse(ROOT/'static'/'favicon.svg',media_type='image/svg+xml')


@app.get('/api/health')
def health():
    with storage.connect() as db:
        db.execute('SELECT 1').fetchone()
    return {'status': 'ok', 'database': 'sqlite'}

@app.get('/api/meta')
def meta():
    config = Configuration(**storage.get_config()['configuration'])
    return {'college': COLLEGE, **config.settings.meta(), 'recess': ['13:00','13:45']}

@app.get('/api/config')
def configuration():
    return storage.get_config()

def combined_enrollment(config):
    if config.settings.combined_electives is not None:
        return {b.id+"/"+o.subject_id:o.students for b in config.settings.combined_electives for o in b.options}
    if config.settings.combined_elective_students:
        return config.settings.combined_elective_students
    # Compatibility with the bundled curriculum, whose older database predates
    # explicit combined enrollment. Other curricula use their own assignments.
    legacy = {'IS':60, 'STQA':60}
    subjects = {s.id:s for s in config.subjects}
    pairs = {}
    for group in config.groups:
        if group.semester == 7 and group.division.upper() in ('A','B'):
            pairs.setdefault(group.department_id, []).append(group)
    for groups in pairs.values():
        if len(groups)!=2 or sum(g.strength for g in groups)!=120:
            continue
        if all(set(legacy) <= {subjects[o.subject_id].code for o in config.offerings
                               if o.group_id==g.id and o.lectures} for g in groups):
            return legacy
    return {}


@app.put('/api/config')
def save_configuration(payload: ConfigUpdate):
    from .resources import effective_limits
    calculation=payload.configuration.model_copy(deep=True)
    calculation.settings.combined_elective_students=combined_enrollment(calculation)
    calculated=effective_limits(calculation)
    for teacher in payload.configuration.teachers:
        if teacher.auto_workload:
            limits=next(t for t in calculated.teachers if t.id==teacher.id)
            teacher.max_hours=limits.max_hours;teacher.max_daily_slots=limits.max_daily_slots
    try:
        revision = storage.save_config(payload.configuration.model_dump(), payload.revision)
    except storage.RevisionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return {'revision': revision, 'configuration': payload.configuration.model_dump()}

@app.get('/api/faculty-workload')
def faculty_workload_report():
    from .resources import faculty_workload,effective_limits
    config=Configuration(**storage.get_config()['configuration'])
    config.settings.combined_elective_students=combined_enrollment(config)
    return faculty_workload(effective_limits(config))

@app.get('/api/faculty-workload/breakdown')
def faculty_breakdown(generation_id: int | None = None):
    from .workload import breakdown
    if generation_id is None:
        config = Configuration(**storage.get_config()['configuration'])
        config.settings.combined_elective_students = combined_enrollment(config)
        return {'rows': breakdown(config), 'scope': 'All divisions in current Academic setup'}
    record = storage.get_generation(generation_id)
    if record is None or record['result']['status'] != 'feasible':
        raise HTTPException(404, 'Choose a successful saved timetable.')
    config = Configuration(**record['config'])
    entries = record['result']['entries']
    scheduled = {e['group_id'] for e in entries}
    return {'rows': breakdown(config, entries),
            'scope': f'{len(scheduled)} of {len(config.groups)} divisions in this saved timetable'}


class ResetRequest(BaseModel):
    revision: int
    confirmation: Literal['DELETE ALL DATA']
    delete_history: bool = False

@app.post('/api/reset-academic-data')
def reset_academic_data(payload: ResetRequest):
    if not generation_lock.acquire(blocking=False):raise HTTPException(409,'Wait for generation to finish before clearing data.')
    try:
        return storage.reset_academic_data(payload.revision,payload.delete_history)
    except storage.RevisionConflict as exc:
        raise HTTPException(409,str(exc)) from exc
    finally:generation_lock.release()

@app.get('/api/config.csv')
def export_configuration():
    body = configuration_csv_v2(Configuration(**storage.get_config()['configuration']))
    return Response('\ufeff'+body, media_type='text/csv', headers={'Content-Disposition': 'attachment; filename="unisched-academic-data.csv"'})

@app.get('/api/sample.csv')
def sample_csv():
    return FileResponse(OFFICIAL_CSV, media_type='text/csv', filename=OFFICIAL_CSV.name)

def scheduling_policy(config):
    """Apply operational rules to a copy; imported academic records stay intact."""
    settings = config.settings.model_copy(update={
        'year_hours': True,
        'enforce_faculty_caps': False,
        'flexible_year_hours': False,
        'final_labs_by_1545': False,
        'lab_availability_allowance_minutes': 45,
    })
    settings.combined_elective_students=combined_enrollment(config)
    return config.model_copy(update={'settings': settings})


def default_plan(config):
    from .college import prepare
    defaults=config.settings.generation_defaults
    config=scheduling_policy(config)
    if defaults.get('college_rules',True):config=prepare(config)
    else:
        from .college import classroom_labs
        classroom_labs(config)
    config.settings.final_year_from_ten = True
    config.settings.final_labs_by_1545 = True
    config.settings.start_at_opening = False
    config.settings.balanced_days = False
    for name in ('final_year_from_ten','final_labs_by_1545','balanced_days','start_at_opening','fast_search'):
        if name in defaults:setattr(config.settings,name,defaults[name])
    return config


@app.post('/api/import/preview')
async def import_preview(file: UploadFile = File(...)):
    try:
        config = parse_upload(await file.read(1_000_001), file.filename or 'data.csv')
    except (ValueError, ValidationError, KeyError, TypeError, BadZipFile, ParseError, StopIteration) as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        await file.close()
    return {'configuration': config.model_dump(), 'counts': {k: len(v) for k,v in config.model_dump().items() if isinstance(v,list)},
            'issues': preflight(default_plan(config))}

@app.get('/api/validate')
def validate_configuration():
    config = Configuration(**storage.get_config()['configuration'])
    return {'issues': preflight(default_plan(config))}

@app.post('/api/calendar/preview')
def preview_calendar(settings: Settings):
    return settings.meta()

@app.get('/api/generations')
def generation_list():
    return storage.generations()

_generation_phase = ''

@app.get('/api/generation-progress')
def generation_progress():
    return {'phase':_generation_phase}


@app.post('/api/generations')
def generate_timetable(payload: GenerateRequest):
    global _generation_phase
    def progress(phase):
        global _generation_phase
        _generation_phase=phase
    if not generation_lock.acquire(blocking=False):
        raise HTTPException(409, 'A timetable is already being generated. Please wait for it to finish.')
    try:
        progress('Checking the active term and division assignments')
        current = storage.get_config()
        config = Configuration(**current['configuration'])
        if payload.revision is not None and payload.revision!=current['revision']:
            raise HTTPException(409,'The term or assignments changed. Reload before generating.')
        settings = scheduling_policy(config).settings.model_dump()
        settings['final_year_from_ten'] = payload.final_year_from_ten
        settings['final_labs_by_1545'] = payload.final_labs_by_1545
        settings['classroom_run_length'] = payload.classroom_run_length or 2
        settings['fast_search']=payload.fast_search and not payload.minimize_changes
        settings['prefer_parallel_batches'] = True
        settings['balanced_days'] = payload.balanced_days
        settings['start_at_opening'] = payload.start_at_opening
        settings['combined_elective_students'] = combined_enrollment(config)
        if payload.start_time is not None and payload.start_time != settings['start']:
            old_periods = config.settings.periods()
            settings['start'] = payload.start_time
            try:
                new_periods = Settings(**{**settings, 'blocked': []}).periods()
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            settings['blocked'] = [{**b, 'slot': new_periods.index(old_periods[b['slot']])}
                                   for b in settings['blocked'] if old_periods[b['slot']] in new_periods]
        try:
            config = Configuration(**{**config.model_dump(), 'settings': settings})
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        from .resources import effective_limits
        if payload.college_rules:
            from .college import prepare
            config=prepare(config)
        else:
            from .college import classroom_labs
            classroom_labs(config)
        config=effective_limits(config)
        groups = [g for g in config.groups if (not payload.department_id or g.department_id == payload.department_id)
                  and (not payload.semester or g.semester == payload.semester)]
        if payload.group_ids is not None:
            if not set(payload.group_ids) <= {g.id for g in groups}:
                raise HTTPException(422,'Selected divisions must belong to the chosen department and semester.')
            groups = [g for g in groups if g.id in payload.group_ids]
        from .combined import blocks
        selected_ids={g.id for g in groups}
        while True:
            expanded=selected_ids|{gid for block in blocks(config) if selected_ids.intersection(block.group_ids) for gid in block.group_ids}
            if expanded==selected_ids:break
            selected_ids=expanded
        groups=[g for g in config.groups if g.id in selected_ids]
        if not groups:
            raise HTTPException(422,'Choose at least one division with academic data.')
        def compatible(record):
            saved_settings=Settings(**record['config']['settings']).model_dump()
            saved_settings['fast_search']=payload.fast_search
            if not payload.college_rules: saved_settings['flexible_year_hours']=False
            return saved_settings==config.settings.model_dump()

        all_ids={g.id for g in config.groups}
        partial=payload.coordinated and selected_ids!=all_ids
        def complete(record):
            return {e['group_id'] for e in record['result']['entries']}==all_ids
        if payload.coordinated:
            missing=[g.division+' (semester '+str(g.semester)+')' for g in config.groups if not any(o.group_id==g.id for o in config.offerings)]
            if missing:
                raise HTTPException(422,'Add assignments first for '+', '.join(missing))
            if selected_ids!=set(payload.group_ids or all_ids):
                raise HTTPException(422,'Combined electives link these divisions. Select the linked divisions together or generate all divisions.')
        progress('Looking for compatible timetable placements')
        base = None
        if payload.base_generation_id:
            base = storage.get_generation(payload.base_generation_id)
            if not base or base['result']['status'] != 'feasible' or base['config_revision'] != current['revision'] or not compatible(base):
                raise HTTPException(409,'The base timetable must be successful and use the current academic data. Generate a fresh complete plan after editing data.')
        elif payload.continue_latest:
            for candidate in storage.generations():
                if candidate['status']=='feasible' and candidate['config_revision']==current['revision']:
                    saved=storage.get_generation(candidate['id'])
                    if compatible(saved) and (not partial or complete(saved)):
                        base=saved
                        break
        if partial and (not base or not complete(base)):
            raise HTTPException(409,'Generate All Divisions first using the same academic data and settings. Other divisions must be locked before a partial run.')
        seed=base
        target_ids={g.id for g in groups}
        if (not seed or not target_ids<={e['group_id'] for e in seed['result']['entries']}):
            # A prior room-allocation setting can seed the selected minimum; validate it again.
            wanted={k:v for k,v in config.settings.model_dump().items() if k not in ('classroom_run_length','prefer_parallel_batches','combined_elective_students')}
            for candidate in storage.generations():
                if candidate['status']=='feasible' and candidate['config_revision']==current['revision']:
                    saved=storage.get_generation(candidate['id'])
                    if target_ids<={e['group_id'] for e in saved['result']['entries']} and {k:v for k,v in saved['config']['settings'].items() if k not in ('classroom_run_length','prefer_parallel_batches','combined_elective_students')}==wanted:
                        seed=saved
                        break
        from .hints import reference_entries
        compatible_seed=bool(seed and compatible(seed))
        prepared=seed['result']['entries'] if compatible_seed else reference_entries(config) or (seed['result']['entries'] if seed else None)
        if not prepared:
            from .hints import preference_seed
            prepared=preference_seed(config)
            compatible_seed=bool(prepared)
        if not prepared and not payload.college_rules:
            from .hints import repair_previous_rooms
            prepared=repair_previous_rooms(config,(storage.get_generation(g['id']) for g in storage.generations() if g['status']=='feasible'))
            compatible_seed=bool(prepared)
        # Use previous placements only after the solver audits all current assignments.
        if payload.college_rules and not compatible_seed:
            for candidate in storage.generations():
                if candidate['status'] != 'feasible':
                    continue
                saved=storage.get_generation(candidate['id'])
                if target_ids <= {e['group_id'] for e in saved['result']['entries']} and saved['config']['settings']['days']==config.settings.days and saved['config']['settings']['start']==config.settings.start:
                    from .college import placement_hint
                    prepared=placement_hint(config,saved)
                    if not prepared:
                        continue
                    seed=saved
                    compatible_seed=True
                    break
        if payload.minimize_changes and not prepared:
            raise HTTPException(409,'No matching previous placements in this term. Disable minimum changes for a first run.')
        started=time.monotonic()
        locked=base['result']['entries'] if base else []
        strict_budget=payload.time_limit if payload.college_rules else min(15, payload.time_limit*0.4)
        result=generate(config, strict_budget, sorted(target_ids), locked,
                        initial_entries=None if partial else prepared, search_entries=prepared if partial else None,
                        reuse_requested=compatible_seed and not partial,progress=progress,minimize_changes=payload.minimize_changes)
        if not partial and not payload.college_rules and result['status']!='feasible':
            config.settings.flexible_year_hours=True
            if not prepared:
                for candidate in storage.generations():
                    if candidate['status']=='feasible' and candidate['config_revision']==current['revision']:
                        record=storage.get_generation(candidate['id'])
                        if target_ids <= {e['group_id'] for e in record['result']['entries']}:
                            prepared=record['result']['entries']
                            seed=record
                            break
            budget=max(0.01,payload.time_limit-(time.monotonic()-started))
            result=generate(config,budget,sorted(target_ids),locked,
                            initial_entries=prepared,reuse_requested=bool(prepared),minimize_changes=payload.minimize_changes)
        result['elapsed_seconds']=round(time.monotonic()-started,3)
        if result['status'] == 'feasible':
            progress('Checking room assignments and locked sessions')
            from .preferences import assign_rooms,report
            if not (payload.college_rules and result['summary'].get('reused_placements')):
                result['entries']=assign_rooms(config,result['entries'],[e for e in base['result']['entries'] if e['group_id'] not in target_ids] if base else [])
            if payload.coordinated:
                def fixed(entries):
                    return sorted((e['group_id'],e['offering_id'],e['kind'],e['day'],e['slot'],str(e['room_id']),str(e['teacher_id']),e['duration']) for e in entries if e['group_id'] not in target_ids)
                if not complete({'result':result}) or fixed(locked)!=fixed(result['entries']):
                    raise HTTPException(409,'The plan was incomplete or moved a locked session. Nothing saved.')
            result['preferences']=report(config,result['entries'])
            from .resources import lab_allowance_sessions
            result['lab_availability_exceptions']=lab_allowance_sessions(config,result['entries'])
            from .classrooms import classroom_metrics
            result['summary']['classroom_optimization'].update(classroom_metrics(config,result['entries']))
            if any(t.preferred_lab_ids for t in config.teachers) or any(r.preferred_years for r in config.rooms):result['summary']['classroom_optimization']['optimal']=False
            progress('Auditing the complete candidate for conflicts')
            audit = analyze({'config': config.model_dump(), 'result': result})
            if audit['hard_conflicts']:
                raise HTTPException(500, 'The generated candidate failed final validation and was not saved: '
                                    + '; '.join(audit['violations']))
        if payload.minimize_changes and result['status']=='feasible':
            def positions(entries):
                return {(e['offering_id'],e['kind'],e['day'],e['slot']) for e in entries if e['group_id'] in target_ids}
            kept=len(positions(prepared)&positions(result['entries']))
            result['solutions'].insert(0,f"Kept {kept} of {len(positions(prepared))} matching session times. The search is time-limited.")
        result['scope']['verified_reference_hint']=bool(prepared and prepared==reference_entries(config))
        result['scope']['seed_generation_id']=seed['id'] if seed else None
        result['scope']['base_generation_id'] = base['id'] if base else None
        result['scheduling_options'] = {'college_rules':payload.college_rules,'start': config.settings.start,
            'practical_hours': config.settings.lab_slots*config.settings.period_minutes/60,
            'source_practical_hours': current['configuration']['settings']['lab_slots']*current['configuration']['settings']['period_minutes']/60,
            'classroom_minimum': config.settings.classroom_run_length,
            'balanced_days': config.settings.balanced_days,
            'start_at_opening': config.settings.start_at_opening,
            'hours_adjustment': 'Original practical durations retained. Every batch reserves its own eligible room and teacher booking.',
            'classroom_practical_codes':config.settings.practical_classroom_codes,
            'project_policy':'Unsupervised Major Project reserves student time only; no teacher or room booking.'}
        try:
            identifier = storage.save_generation(payload.name.strip() or 'Timetable', current['revision'], config.model_dump(), result,require_current=True)
        except storage.RevisionConflict as exc:
            raise HTTPException(409,str(exc)) from exc
        return storage.get_generation(identifier)
    finally:
        _generation_phase=''
        generation_lock.release()

@app.get('/api/generations/{identifier}')
def generation_detail(identifier: int):
    result = storage.get_generation(identifier)
    if result is None:
        raise HTTPException(404, 'Timetable not found.')
    return result

@app.delete('/api/generations/{identifier}')
def delete_timetable(identifier: int, revision: int = Query(ge=0)):
    if not generation_lock.acquire(blocking=False):
        raise HTTPException(409,'A timetable is being generated. Wait for it to finish before deleting.')
    try:
        try:
            removed=storage.delete_generation(identifier,revision)
        except storage.RevisionConflict as exc:
            raise HTTPException(409,str(exc)) from exc
        if not removed:
            raise HTTPException(404,'Timetable not found.')
        return {'deleted':identifier}
    finally:
        generation_lock.release()

class WorkflowUpdate(BaseModel):
    revision: int = Field(ge=0)
    action: Literal['draft','approve','lock','unlock']


class PlacementChange(BaseModel):
    entry_index: int = Field(ge=0, strict=True)
    day: int = Field(ge=0, le=6, strict=True)
    slot: int = Field(ge=0, le=15, strict=True)
    room_id: str | None = Field(default=None,min_length=1,max_length=80)


class ManualEdit(BaseModel):
    revision: int = Field(ge=0)
    changes: list[PlacementChange] = Field(min_length=1,max_length=1200)


@app.patch('/api/generations/{identifier}/workflow')
def update_workflow(identifier: int, payload: WorkflowUpdate,request:Request=None):
    if request:request.state.event=payload.action
    record=generation_detail(identifier)
    if record['result']['status']!='feasible':
        raise HTTPException(409,'Only successful timetables have draft, approval, and lock controls.')
    if payload.action=='approve':
        audit=analyze(record)
        if audit['hard_conflicts']:
            raise HTTPException(422,'Approval blocked: '+'; '.join(audit['violations']))
    try:
        storage.change_workflow(identifier,payload.revision,payload.action)
    except storage.RevisionConflict as exc:
        raise HTTPException(409,str(exc)) from exc
    return generation_detail(identifier)


@app.post('/api/generations/{identifier}/edits')
def manually_edit(identifier: int, payload: ManualEdit):
    record=generation_detail(identifier)
    if record['result']['status']!='feasible':
        raise HTTPException(409,'Only successful timetables can be edited.')
    workflow=record['workflow']
    if workflow['locked'] or workflow['state']!='draft':
        raise HTTPException(409,'Unlock the timetable and mark it Draft before editing.')
    if workflow['revision']!=payload.revision:
        raise HTTPException(409,'Timetable controls changed in another window. Reload before saving.')
    try:
        result,violations=edit_result(record,payload.changes)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    if violations:
        raise HTTPException(422,'Edit not saved. Fix these conflicts or swap the affected sessions together: '+ '\n• '.join(violations))
    try:
        new_id=storage.save_manual_version(record,payload.revision,(record['name'][:57]+' · Manual draft'),result)
    except storage.RevisionConflict as exc:
        raise HTTPException(409,str(exc)) from exc
    return generation_detail(new_id)


@app.get('/api/generations/{identifier}/analytics')
def generation_analytics(identifier: int):
    return analyze(generation_detail(identifier))

@app.get('/api/config.json')
def export_json():
    return Response(json.dumps(storage.get_config()['configuration'],indent=2),media_type='application/json',
                    headers={'Content-Disposition':'attachment; filename="unisched-academic-backup.json"'})

@app.get('/api/config.xlsx')
def export_excel_data():
    config = Configuration(**storage.get_config()['configuration'])
    return Response(configuration_excel(config),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition':'attachment; filename="unisched-academic-data.xlsx"'})

@app.get('/api/demo/{format}')
def demo_data(format: Literal['json','csv','xlsx']):
    config = presentation_config()
    body = config.model_dump_json(indent=2) if format=='json' else OFFICIAL_CSV.read_bytes() if format=='csv' else configuration_excel(config)
    return Response(body,media_type={'json':'application/json','csv':'text/csv','xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}[format],
                    headers={'Content-Disposition':f'attachment; filename="it_official_data.{format}"'})

@app.get('/api/performance')
def performance():
    rows = storage.generations()
    durations=[]
    solver_rows=[]
    for row in rows:
        record = storage.get_generation(row['id'])
        if record['result'].get('source')=='manual':
            continue
        solver_rows.append(row)
        row['duration'] = record['result'].get('elapsed_seconds',0)
        row['sessions'] = len(record['result']['entries'])
        durations.append(row['duration'])
    rows=solver_rows
    latency = sorted(request_times)
    peak_mb = None
    try:
        import resource
        peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024*1024 if sys.platform=='darwin' else 1024)
    except ImportError:
        if sys.platform=='win32':
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_ = [('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(name,ctypes.c_size_t) for name in
                    ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
            counters=Counters()
            counters.cb=ctypes.sizeof(counters)
            ctypes.windll.kernel32.GetCurrentProcess.restype=wintypes.HANDLE
            ctypes.windll.psapi.GetProcessMemoryInfo.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
            if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(),ctypes.byref(counters),counters.cb):
                peak_mb=counters.PeakWorkingSetSize/(1024*1024)
    return {'python':platform.python_version(),'platform':platform.system(),'uptime_seconds':round(time.monotonic()-process_started),
            'peak_memory_mb':round(peak_mb,1) if peak_mb is not None else None,'active_generation':generation_lock.locked(),
            'average_api_ms':round(sum(latency)/len(latency),2) if latency else None,
            'p95_api_ms':round(latency[min(len(latency)-1,int(len(latency)*.95))],2) if latency else None,
            'request_samples':len(latency),'average_generation_seconds':round(sum(durations)/len(durations),3) if durations else None,
            'success_rate':round(100*sum(r['status']=='feasible' for r in rows)/len(rows),1) if rows else None,
            'fastest_seconds':min(durations) if durations else None,'slowest_seconds':max(durations) if durations else None,
            'runs':rows,'measurement_note':'API latency covers the latest 500 completed requests in this process. Generation metrics cover solver runs among the latest 100 saved versions, including failed and timed-out searches; manual edits are excluded. Memory is peak resident process memory when available.'}

@app.get('/api/generations/{identifier}/layout')
def timetable_layout(identifier: int, view: Literal['group','teacher','classroom','lab']='group', target: str | None = None, batch: str | None = None):
    from .presentation import layouts
    generation=storage.get_generation(identifier)
    if not generation:
        raise HTTPException(404,'Timetable not found.')
    if generation['result']['status']!='feasible':
        raise HTTPException(409,'Only successful timetables have a layout.')
    try:
        return layouts(generation,view,target,batch)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc

@app.get('/api/generations/{identifier}/export/{format}')
def export_generation(identifier: int, format: Literal['pdf','xlsx','zip'], view: Literal['group','teacher','classroom','lab','free','workload']='group', target: str | None = Query(default=None, max_length=80), batch: str | None = Query(default=None,max_length=80)):
    record = generation_detail(identifier)
    if record['result']['status'] != 'feasible':
        raise HTTPException(409, 'Only a successfully generated timetable can be exported.')
    try:
        if format == 'zip':
            return Response(report_zip(record), media_type='application/zip', headers={
                'Content-Disposition': f'attachment; filename="Timetable {identifier} - All Reports.zip"'})
        if view == 'workload':
            if target or batch:
                raise ValueError('Workload covers the whole timetable.')
            body = workload_export(record, format)
        else:
            body = pdf(record, view, target,batch) if format == 'pdf' else excel(record, view, target,batch)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    mime = 'application/pdf' if format == 'pdf' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    import re
    label = REPORT_NAMES[view]
    if target:
        data = record['config']
        key = {'group':'groups','teacher':'teachers','classroom':'rooms','lab':'rooms'}[view]
        item = next(x for x in data[key] if x['id'] == target)
        if view == 'group':
            label = f"Sem {item['semester']} Division {item['division']}"
            if batch:
                label += ' ' + next(b['name'] for b in data['batches'] if b['id'] == batch)
        else:
            label = view.title() + ' ' + item['name']
    label = re.sub(r'[^a-zA-Z0-9 ._-]+', '-', label).strip()
    return Response(body, media_type=mime, headers={'Content-Disposition': f'attachment; filename="{label} - {identifier}.{format}"'})

app.mount('/static', StaticFiles(directory=ROOT/'static'), name='static')

@app.get('/', include_in_schema=False)
def index():
    return FileResponse(ROOT/'static'/'index.html')

@app.get('/api/generations/{identifier}/availability')
def generation_availability(identifier: int, day: int = Query(ge=0,le=6), slot: int = Query(ge=0,le=15), duration: int = Query(default=1,ge=1,le=6)):
    from .availability import free_resources
    try:
        return free_resources(generation_detail(identifier),day,slot,duration)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc

class TermRequest(BaseModel):
    year: str = Field(pattern=r'^20\d{2}–20\d{2}$')
    season: Literal['Odd','Even']
    revision: int

@app.get('/api/academic-terms')
def academic_terms():
    from .terms import listing
    return listing()

@app.post('/api/academic-terms/switch')
def switch_academic_term(payload: TermRequest):
    from .terms import switch
    if not generation_lock.acquire(blocking=False):
        raise HTTPException(409,'Wait for timetable generation to finish.')
    try:
        return switch(payload.year,payload.season,payload.revision)
    except storage.RevisionConflict as exc:
        raise HTTPException(409,str(exc))
    except ValueError as exc:
        raise HTTPException(422,str(exc))
    finally:
        generation_lock.release()

class TermManageRequest(TermRequest):
    name: str=Field(min_length=1,max_length=80)
    delete: bool=False

@app.post('/api/academic-terms/manage')
def manage_academic_term(payload: TermManageRequest):
    from .terms import manage
    if not generation_lock.acquire(blocking=False):raise HTTPException(409,'Wait for timetable generation to finish.')
    try:
        return manage(payload.name,payload.year,payload.season,payload.revision,payload.delete)
    except storage.RevisionConflict as exc:raise HTTPException(409,str(exc))
    except ValueError as exc:raise HTTPException(422,str(exc))
    finally:generation_lock.release()

@app.get('/api/combined-electives')
def combined_elective_list():
    from .combined import blocks
    config=Configuration(**storage.get_config()['configuration'])
    config.settings.combined_elective_students=combined_enrollment(config)
    return [b.model_dump() for b in blocks(config)]

from .smart_import import router as smart_import_router
app.include_router(smart_import_router)

from . import planning
app.include_router(planning.router)
from . import access
app.include_router(access.router)
app.middleware('http')(access.guard)
