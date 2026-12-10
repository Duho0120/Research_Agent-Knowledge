"""Run the fixed audit only after a completed critical review recommends this exact protocol."""
from pathlib import Path
import json
from research_knowledge.store import Store,dump,digest
from research_knowledge.experiment import create_audit_protocol,run_audit
from research_knowledge.wiki import export_wiki
root=Path(__file__).resolve().parents[1];out=root/'output/bike-next-20261027'
if not (out/'analysis-v3.json').is_file() or not (out/'critique.json').is_file():
    raise SystemExit('No completed actual analysis/critique yet; do not train or invent approval')
a=json.loads((out/'analysis-v3.json').read_text(encoding='utf-8'));t=json.loads((out/'critique.json').read_text(encoding='utf-8'))
store=Store(root/'data/bike-next-20261027');spec=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
protocol=create_audit_protocol(store,spec,analysis_id=a['id'],critique_task_id=t['id'])
inputs=store.root/'audit-inputs';inputs.mkdir(exist_ok=True)
source=root/'data/bike-audit-inputs-20261027/train.csv';target=inputs/'train.csv'
raw=source.read_bytes()
if digest(raw)!=spec['dataset_sha256']:raise SystemExit('Input source changed; do not silently rerun')
if target.exists() and digest(target.read_bytes())!=spec['dataset_sha256']:raise SystemExit('Audit input already differs')
if not target.exists():target.write_bytes(raw)
checks=json.loads((root/'output/bike-case/source-manifest.json').read_text(encoding='utf-8'))
originals=[Path(r['source']) for r in checks]+[Path('C:/Users/USER/Desktop/Research_Agent/demo_workspaces/bike-sharing-demand/data/train.csv'),
                                          Path('C:/Users/USER/Desktop/Research_Agent/demo_workspaces/bike-sharing-demand/src/features.py')]
before={str(p):digest(p.read_bytes()) for p in originals}
try:
    result=run_audit(store,protocol['id'],train_csv=target)
    (out/'audit-result.json').write_text(dump(result),encoding='utf-8')
    print(dump(result),flush=True)
finally:
    after={p:digest(Path(p).read_bytes()) for p in before}
    (out/'audit-isolation.json').write_text(dump({'original_files_checked':len(before),'unchanged':before==after,'submissions':0}),encoding='utf-8')
    export_wiki(store,root/'vault-bike-next-20261027')
