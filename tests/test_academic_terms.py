import shutil
from pathlib import Path
import pytest
from app import storage, terms

@pytest.fixture
def database(monkeypatch, tmp_path):
    shutil.copyfile(Path(__file__).resolve().parents[1]/'data/unisched.db',tmp_path/'test.db')
    monkeypatch.setenv('UNISCHED_DB',str(tmp_path/'test.db'))
    storage.initialize()
    return storage.get_config()

def test_term_round_trip_and_history(database):
    original=database['configuration']
    history=storage.generations()
    terms.switch('2026–2027','Even',database['revision'])
    current=storage.get_config()
    assert not current['configuration']['subjects']
    assert not current['configuration']['offerings']
    assert not storage.generations()
    assert all(g['semester']%2==0 for g in current['configuration']['groups'])
    terms.switch('2026–2027','Odd',current['revision'])
    assert storage.get_config()['configuration']==original
    assert storage.generations()==history

def test_shared_changes_and_dependency_protection(database):
    terms.switch('2026–2027','Even',database['revision'])
    current=storage.get_config()
    current['configuration']['teachers'][0]['name']='Shared name'
    storage.save_config(current['configuration'],current['revision'])
    terms.switch('2026–2027','Odd',storage.get_config()['revision'])
    assert storage.get_config()['configuration']['teachers'][0]['name']=='Shared name'
    terms.switch('2026–2027','Even',storage.get_config()['revision'])
    current=storage.get_config()
    current['configuration']['teachers']=[]
    with pytest.raises(storage.RevisionConflict):
        storage.save_config(current['configuration'],current['revision'])
    assert storage.get_config()['revision']==current['revision']

def test_reject_stale_and_invalid_year(database):
    with pytest.raises(ValueError):terms.switch('2026–2029','Odd',database['revision'])
    with pytest.raises(storage.RevisionConflict):terms.switch('2026–2027','Even',database['revision']-1)

def test_clear_active_term_preserves_shared_and_archive(database):
    terms.switch('2026–2027','Even',database['revision'])
    current=storage.get_config()
    storage.reset_academic_data(current['revision'],True)
    assert storage.get_config()['configuration']['teachers']==database['configuration']['teachers']
    terms.switch('2026–2027','Odd',storage.get_config()['revision'])
    assert storage.get_config()['configuration']==database['configuration']
