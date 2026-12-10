"""A saved successful paid result must also be printable on Windows consoles."""
import os
import subprocess
import sys
from pathlib import Path
from research_knowledge.store import dump,digest


def test_plan_runner_preview_supports_paper_unicode_on_cp949(tmp_path):
    prepared={'scope':{'sample_source_symbols':'ﬁ ∈ ϵ'}}
    prepared['manifest_sha256']=digest(dump(prepared).encode())
    (tmp_path/'prepared.json').write_text(dump(prepared),encoding='utf-8')
    runner=Path('scripts/run_bike_experiment_plan.py').resolve()
    code="import runpy,sys; from pathlib import Path; ns=runpy.run_path(sys.argv[1]); ns['main'].__globals__['OUT']=Path(sys.argv[2]); ns['main']([])"
    env=dict(os.environ,PYTHONIOENCODING='cp949',PYTHONPATH=str(Path('src').resolve()))
    proc=subprocess.run([sys.executable,'-c',code,str(runner),str(tmp_path)],capture_output=True,encoding='utf-8',env=env,timeout=20)
    assert proc.returncode==0,proc.stderr
    assert 'ﬁ ∈ ϵ' in proc.stdout and 'preview_no_network' in proc.stdout
    assert not (tmp_path/'execution-started.json').exists()
