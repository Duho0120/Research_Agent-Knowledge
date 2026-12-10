"""Build a display-only introduction from records already attached to a graph node."""


def _sentence(value):
    if not isinstance(value, str) or not value.strip():
        return ""
    value = " ".join(value.split())
    return value if value.endswith((".", "?", "!", "다.", "요.")) else value + "."


def reading_view(node):
    document = node["document"]
    node_type = node["type"]
    role = {
        "paper_source": "논문 근거",
        "candidate": "실험 후보",
        "attempt": "실험 결과",
        "experiment_source": "종합 관찰",
    }.get(node_type, "기록")
    view = dict(role=role, title=document["title"], intro="", rows=[])
    if not node["source_current"]:
        return dict(view, title="출처 재확인 필요", intro="연결된 원본의 버전과 내용을 다시 확인해야 합니다.")

    fields = {row["key"]: row["text"] for row in document["record_sections"]}
    parts = []

    def add(*keys):
        parts.extend(fields.get(key) for key in keys)

    def rows(*pairs):
        view["rows"].extend([label, fields[key]] for key, label in pairs if fields.get(key))

    if node_type == "paper_source":
        # The editorial summary is already checked against its source dependencies.
        if document.get("editorial_id"):
            claim = next((row["text"] for row in document["sections"]
                          if row["basis"] == "source_statement"), "")
            parts.extend((claim, document["summary"]))
        else:
            parts.append(document["summary"])
            parts.append("논문의 핵심 주장과 성립 조건은 상세 근거에서 확인할 수 있습니다.")
        reference = document["references"][0]
        if reference.get("page") is not None:
            view["rows"].append(["원문 위치", f"PDF {reference['page']}쪽"])
    elif node_type == "candidate":
        if document.get("editorial_id"):
            parts.append(document["summary"])
        else:
            add("problem" if fields.get("problem") else "question", "why", "change", "mechanism", "comparison")
        rows(("change", "변경 내용"), ("conditions", "적용 조건"), ("comparison", "비교 방법"), ("reject_if", "기각 기준"))
        if not fields.get("comparison"):
            view["rows"].append(["비교 방법", "후보 기록에 비교 기준이 구조화되어 있지 않습니다."])
    elif node_type == "experiment_source":
        add("interpretation", "next_action")
        rows(("conditions", "관찰 조건"), ("limitations", "해석 범위"))
        if not any(parts):
            parts.append("종합 해석이 기록되지 않았습니다. 상세 근거와 관련 기록에서 관찰 내용을 확인할 수 있습니다.")
        elif not fields.get("next_action"):
            view["rows"].append(["후속 판단", "다음에 확인할 조건이 기록되지 않았습니다."])
    elif node_type == "attempt":
        add("change")
        if fields.get("interpretation"):
            add("interpretation")
        else:
            for row in document["comparisons"][:2]:
                parts.append(
                    f"{row['label']}에서 {row['metric']} 기준 {row['result']} "
                    f"({abs(row['gain']):.5f})"
                )
        rows(("conditions", "평가 조건"), ("limitations", "해석 범위"), ("next_action", "후속 확인"))
        if not document["comparisons"] and not fields.get("interpretation"):
            parts.append("비교 수치 또는 결과 해석은 상세 근거에서 확인할 수 있습니다.")

    view["intro"] = " ".join(dict.fromkeys(filter(None, map(_sentence, parts)))) or document["summary"]
    return view
