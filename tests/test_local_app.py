import json
import pytest
from research_knowledge.local_app import load_local_app_settings


def settings(tmp_path):
    config=tmp_path/"configs"/"policies";config.mkdir(parents=True)
    (config/"model_policy.yaml").write_text('high_cost:\n  provider: openai\n  api: responses\n  model: gpt-5.5\nlow_cost:\n  model: do-not-use\n',encoding="utf-8")
    (tmp_path/"credentials.json").write_text(json.dumps({"openai_api_key":"fixture-secret-do-not-log","kaggle_key":"never-read"}),encoding="utf-8")
    return tmp_path


def test_explicit_read_only_bridge_and_no_environment_mutation(tmp_path,monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY","unrelated")
    root=settings(tmp_path)
    before={p:p.read_bytes() for p in root.rglob("*") if p.is_file()}
    loaded=load_local_app_settings(root)
    assert loaded.model=="gpt-5.5" and loaded.api_key=="fixture-secret-do-not-log"
    assert "fixture-secret" not in repr(loaded) and "fixture-secret" not in json.dumps(loaded.public())
    import os
    assert os.environ["OPENAI_API_KEY"]=="unrelated"
    assert all(p.read_bytes()==data for p,data in before.items())


def test_cli_info_does_not_print_key(tmp_path,capsys):
    from research_knowledge.cli import main
    root=settings(tmp_path/"app")
    assert main(["--data",str(tmp_path/"knowledge"),"local-app-info","--local-app-data",str(root)])==0
    output=capsys.readouterr().out
    assert "gpt-5.5" in output and "fixture-secret" not in output and "never-read" not in output


@pytest.mark.parametrize("contents",['{broken', '{}', '{"openai_api_key":23}'])
def test_invalid_credentials_are_sanitized(tmp_path,contents):
    root=settings(tmp_path);(root/"credentials.json").write_text(contents,encoding="utf-8")
    with pytest.raises(ValueError) as caught:load_local_app_settings(root)
    assert contents not in str(caught.value)

def test_environment_source_is_explicit_and_does_not_fall_back(tmp_path,monkeypatch):
    root=settings(tmp_path);monkeypatch.setenv("OPENAI_API_KEY","explicit-environment-fixture")
    assert load_local_app_settings(root).api_key=="fixture-secret-do-not-log"
    chosen=load_local_app_settings(root,credential_source="environment")
    assert chosen.api_key=="explicit-environment-fixture" and chosen.public()["credential_source"]=="environment"
    assert "explicit-environment-fixture" not in repr(chosen)
    monkeypatch.delenv("OPENAI_API_KEY")
    with pytest.raises(ValueError):load_local_app_settings(root,credential_source="environment")
