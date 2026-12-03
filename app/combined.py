"""Term-local combined lecture options, including legacy snapshot compatibility."""
from pydantic import BaseModel, Field, ConfigDict

class CombinedOption(BaseModel):
    model_config=ConfigDict(extra='forbid')
    subject_id: str
    students: int=Field(gt=0,le=2000)

class CombinedBlock(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id: str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    name: str=Field(min_length=1,max_length=100)
    group_ids: list[str]=Field(min_length=1,max_length=30)
    options: list[CombinedOption]=Field(min_length=2,max_length=10)


def blocks(config):
    if config.settings.combined_electives is not None:
        return config.settings.combined_electives
    sizes=config.settings.combined_elective_students
    result=[]
    for dept in config.departments:
        groups=[g for g in config.groups if g.department_id==dept.id and g.semester==7 and g.division.upper() in ('A','B')]
        if len(groups)!=2:continue
        subjects=[s for s in config.subjects if s.department_id==dept.id and s.semester==7 and s.code in sizes]
        if not subjects:continue
        result.append(CombinedBlock.model_construct(id='legacy-'+dept.id,name='Combined electives',group_ids=[g.id for g in groups],options=[CombinedOption(subject_id=s.id,students=sizes[s.code]) for s in subjects]))
    return result


def option_info(config,offering):
    for block in blocks(config):
        if offering.group_id in block.group_ids:
            for option in block.options:
                if option.subject_id==offering.subject_id:
                    return block,option
    return None


def family(config,offering):
    info=option_info(config,offering)
    return info[0].id if info else None


def validate_blocks(config):
    groups={g.id:g for g in config.groups};subjects={s.id:s for s in config.subjects}
    seen=set();ids=set()
    for block in blocks(config):
        if block.id in ids:raise ValueError('Combined elective IDs must be unique.')
        ids.add(block.id)
        if len(set(block.group_ids))!=len(block.group_ids):raise ValueError('Select each division only once.')
        if not set(block.group_ids)<=groups.keys():raise ValueError('A combined elective refers to a missing division.')
        scope={(groups[g].department_id,groups[g].semester) for g in block.group_ids}
        if len(scope)!=1:raise ValueError('Combined divisions must share a department and semester.')
        options=[o.subject_id for o in block.options]
        if len(set(options))!=len(options):raise ValueError('Select different subjects for each option.')
        for sid in options:
            if sid not in subjects or (subjects[sid].department_id,subjects[sid].semester) not in scope:
                raise ValueError('Combined subjects must match the selected divisions’ department and semester.')
            for gid in block.group_ids:
                if (gid,sid) in seen:raise ValueError('A subject and division cannot belong to two combined blocks.')
                seen.add((gid,sid))
        if sum(o.students for o in block.options)!=sum(groups[g].strength for g in block.group_ids):
            raise ValueError('Option student counts must total the selected divisions’ strength.')
    return config
