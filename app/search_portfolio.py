"""Bounded multistart repair. All availability constraints remain mandatory."""
import time
from .interval_search import solve_intervals
from .analytics import analyze


def search(config,seconds,random_seed=42,seed_entries=None):
    started=time.monotonic();attempts=[]
    # Search complete time assignments with pooled interchangeable rooms first;
    # exact room allocation and the independent audit follow every candidate.
    for index,aligned in enumerate((False,True,False)):
        remaining=seconds-(time.monotonic()-started)
        if remaining<=.01:break
        budget=remaining/(3-index)
        result=solve_intervals(config,budget,random_seed+index*31,aligned_labs=aligned,seed_entries=seed_entries)
        if result is None:return None
        attempts.append({'seed':random_seed+index*31,'aligned_labs':aligned,'status':result['status']})
        if result['status']=='feasible':
            audit=analyze({'config':config.model_dump(),'result':result})
            if not audit['hard_conflicts']:
                result['search_attempts']=attempts
                return result
        # Aligned lab starts are a heuristic, so their infeasibility never proves
        # the full problem infeasible. Other seeds may still help a timed search.
    return {'status':'timeout','entries':[],'search_attempts':attempts}
