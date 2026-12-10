import re
from pathlib import Path
from research_knowledge.wiki import export_wiki
from research_knowledge.analysis import analyze
from research_knowledge.cli import main


def test_wiki_links_and_user_notes_preserved(store,seeded,context,tmp_path):
    p,e,r=seeded
    analyze(store,p["id"],r["id"],context)
    vault=tmp_path/"vault"
    export_wiki(store,vault)
    note=vault/"user_notes"/"mine.md";note.write_text("Keep my notes",encoding="utf-8")
    export_wiki(store,vault)
    assert note.read_text(encoding="utf-8")=="Keep my notes"
    for path in vault.rglob("*.md"):
        for target in re.findall(r"\[\[([^\]]+)\]\]",path.read_text(encoding="utf-8")):
            assert (vault/(target+".md")).exists(), target
    assert "not_analyzed" in next((vault/"analyses").glob("*.md")).read_text(encoding="utf-8")


def test_cli_agent_request_and_user_decision(tmp_path,capsys):
    import json
    data=str(tmp_path/"data")
    assert main(["--data",data,"request","--operation","search","--question","Find papers","--reason","No viable axis"])==0
    req=json.loads(capsys.readouterr().out)
    assert req["status"]=="pending"
    assert main(["--data",data,"approve",req["id"],"--note","User approves the stated scope"])==0
    assert json.loads(capsys.readouterr().out)["status"]=="approved"


def test_cli_invalid_no_instruction(tmp_path,capsys):
    assert main(["--data",str(tmp_path),"request","--origin","user","--operation","search","--question","q","--reason","r"])==2
    assert "blocked_or_invalid" in capsys.readouterr().err


def test_windows_legacy_stdout_is_utf8(store,seeded):
    import os, subprocess, sys
    paper,evidence,req=seeded
    evidence["text"] += " Label smoothing epsilon ϵ = 0.1"
    store.save_paper(paper,[evidence])
    env=dict(os.environ,PYTHONIOENCODING="cp949",PYTHONPATH=str(Path("src").resolve()))
    proc=subprocess.run([sys.executable,"-m","research_knowledge","--data",str(store.root),"search","epsilon"],
                        capture_output=True,encoding="utf-8",env=env,timeout=20)
    assert proc.returncode==0,proc.stderr
    assert "ϵ" in proc.stdout
