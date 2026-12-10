"""Domain-neutral execution receipts for trusted, explicitly supplied local adapters.

An isolated directory with immutable copied inputs is not an OS security sandbox.
No arbitrary shell/code-generation adapter or original-agent connection is provided.
"""
from pathlib import Path
import json
import re
from time import perf_counter
from .store import dump,digest,now
from .insights import signature


def freeze(root, *, input_files, conditions, specification, authorization):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    path=root/'protocol.json'
    if path.exists():raise ValueError('Protocol already frozen')
    if not isinstance(authorization,str) or not authorization.strip():raise ValueError('Explicit execution authorization required')
    if not input_files or not isinstance(conditions,dict) or not conditions:raise ValueError('Copied inputs and frozen conditions required')
    manifest=[]
    for name in input_files:
        p=(root/name).resolve()
        if not p.is_relative_to(root) or not p.is_file():raise ValueError('Every input must be a file inside the isolated directory')
        manifest.append({'path':str(p.relative_to(root)),'sha256':digest(p.read_bytes())})
    protocol={'created_at':now(),'inputs':manifest,'conditions':conditions,'specification':specification,
        'authorization':authorization,'original_integration_permitted':False,'os_security_sandbox':False}
    protocol['sha256']=signature(protocol)
    with path.open('x',encoding='utf-8') as f:f.write(dump(protocol))
    return protocol


def checked_protocol(root):
    root=Path(root).resolve();p=json.loads((root/'protocol.json').read_text(encoding='utf-8'))
    if signature({k:v for k,v in p.items() if k!='sha256'})!=p['sha256']:raise ValueError('Protocol changed')
    for row in p['inputs']:
        path=(root/row['path']).resolve()
        if not path.is_relative_to(root) or digest(path.read_bytes())!=row['sha256']:raise ValueError('Copied input changed')
    return p


def run(root, attempt_id, adapter):
    """Execute one trusted adapter once and preserve errors as well as receipts."""
    if not isinstance(attempt_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',attempt_id):raise ValueError('Safe attempt identifier required')
    root=Path(root).resolve();p=checked_protocol(root)
    runs=root/'runs';runs.mkdir(exist_ok=True)
    path=runs/(attempt_id+'.json')
    receipt={'attempt_id':attempt_id,'started_at':now(),'status':'running','protocol_sha256':p['sha256'],
        'conditions':p['conditions'],'adapter':'trusted_local_callable','os_security_sandbox':False,
        'original_integration_permitted':False,'external_api_calls':0}
    with path.open('x',encoding='utf-8') as f:f.write(dump(receipt))
    started=perf_counter()
    try:
        output=adapter(root,p,attempt_id)
        if not isinstance(output,dict) or not isinstance(output.get('metrics'),dict) or not output.get('artifact_paths'):
            raise ValueError('Adapter must return measured metrics and output artifacts')
        artifacts=[]
        for name in output['artifact_paths']:
            asset=Path(name).resolve()
            if not asset.is_relative_to(root) or not asset.is_file() or asset==path or str(asset.relative_to(root)) in {x['path'] for x in p['inputs']}:
                raise ValueError('Adapter output artifacts must be inside the isolated directory and distinct from inputs')
            artifacts.append({'path':str(asset),'sha256':digest(asset.read_bytes())})
        checked_protocol(root)
        receipt.update(status='completed',output=output,artifacts=artifacts,inputs_unchanged=True)
    except BaseException as exc:
        receipt.update(status='failed',error_type=type(exc).__name__)
        raise
    finally:
        receipt.update(finished_at=now(),seconds=perf_counter()-started)
        receipt['receipt_sha256']=signature(receipt)
        path.write_text(dump(receipt),encoding='utf-8')
    return receipt


def checked_receipt(root,attempt_id):
    if not isinstance(attempt_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',attempt_id):raise ValueError('Safe attempt identifier required')
    root=Path(root).resolve()
    p=checked_protocol(root)
    r=json.loads((Path(root)/'runs'/(attempt_id+'.json')).read_text(encoding='utf-8'))
    if signature({k:v for k,v in r.items() if k!='receipt_sha256'})!=r['receipt_sha256'] or r['protocol_sha256']!=p['sha256'] or r['status']!='completed':
        raise ValueError('Completed unchanged receipt required')
    for row in r['artifacts']:
        asset=Path(row['path']).resolve()
        if not asset.is_relative_to(root) or digest(asset.read_bytes())!=row['sha256']:raise ValueError('Execution artifact changed')
    return r


def record_exploration_result(store,family_id,root,attempt_id):
    from . import exploration as ex
    r=checked_receipt(root,attempt_id);o=r['output']
    return ex.record_result(store,family_id,attempt_id=attempt_id,metrics=o['metrics'],conditions=r['conditions'],
        implementation_valid=o['implementation_valid'],provenance=str(Path(root).resolve()/'runs'/(attempt_id+'.json')),
        observations=o['observations'],limitations=o['limitations'],data_nature='reported_real_experiment',
        usage_ids=[],artifact_paths=[a['path'] for a in r['artifacts']]+[str(Path(root).resolve()/'runs'/(attempt_id+'.json'))],
        combination_measurements=o.get('combination_measurements'))
