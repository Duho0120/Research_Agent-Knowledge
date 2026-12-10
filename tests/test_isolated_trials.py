import json
import pytest
from research_knowledge import isolated_trials as it


def prepared(tmp_path):
    (tmp_path/'data.csv').write_text('x,y\n1,2\n',encoding='utf-8')
    it.freeze(tmp_path,input_files=['data.csv'],conditions={'evaluation':'fixed'},specification={'test':True},authorization='Synthetic test only')
    return tmp_path


def adapter(root,p,attempt):
    out=root/'prediction.json';out.write_text('{"synthetic":true}',encoding='utf-8')
    return {'metrics':{'score':1.0},'artifact_paths':[str(out)]}


def test_run_receipt_and_no_repeat(tmp_path):
    root=prepared(tmp_path);r=it.run(root,'fixture',adapter)
    assert r['inputs_unchanged'] and r['status']=='completed'
    assert it.checked_receipt(root,'fixture')==r
    with pytest.raises(FileExistsError):it.run(root,'fixture',adapter)


def test_changed_input_blocks_before_adapter(tmp_path):
    root=prepared(tmp_path);(root/'data.csv').write_text('changed',encoding='utf-8')
    with pytest.raises(ValueError):it.run(root,'fixture',lambda *a:pytest.fail('Must not execute'))


def test_adapter_mutation_preserves_failed_receipt(tmp_path):
    root=prepared(tmp_path)
    def bad(root,p,attempt):
        result=adapter(root,p,attempt);(root/'data.csv').write_text('changed',encoding='utf-8');return result
    with pytest.raises(ValueError):it.run(root,'fixture',bad)
    r=json.loads((root/'runs/fixture.json').read_text(encoding='utf-8'))
    assert r['status']=='failed' and r['error_type']=='ValueError'


def test_output_mutation_invalidates_receipt(tmp_path):
    root=prepared(tmp_path);it.run(root,'fixture',adapter)
    (root/'prediction.json').write_text('changed',encoding='utf-8')
    with pytest.raises(ValueError):it.checked_receipt(root,'fixture')


@pytest.mark.parametrize('name',['../outside','a/b',''])
def test_path_escape_blocked(tmp_path,name):
    root=prepared(tmp_path)
    with pytest.raises(ValueError):it.run(root,name,adapter)
    with pytest.raises(ValueError):it.checked_receipt(root,name)
