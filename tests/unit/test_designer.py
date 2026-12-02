import runpy
from pathlib import Path

import yaml


generator = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "scripts" / "generate_designer_canvas.py")
)
MODEL = "model.policy_lineage_pilot.fct_policy"
STAGE = "model.policy_lineage_pilot.stg_policy"
SOURCE = "source.policy_lineage_pilot.silver.policy"


def cell(metadata, body):
    return {
        "source": ['"""\n' + yaml.safe_dump(metadata) + '"""\n' + body],
        "metadata": {generator["CELL_METADATA"]: {}},
    }


def test_generated_join_reads_staging_operator_result(tmp_path):
    template = {
        "metadata": {generator["NOTEBOOK_METADATA"]: {}},
        "cells": [
            cell({"id": "source_0", "template": "source",
                  "config": {"table_source": {"tableName": "old.table"}}},
                 'ctx["source_0.data"] = "old.table"\n'),
            cell({"id": "sql_1", "template": "sql", "config": {},
                  "input": [{"node": "source_0"}]},
                 'config = {}\nconfig["meta_state"] = {}\ninputs = {\n}\n'
                 'if config["meta_state"]["is_disabled"]:\n    pass\n'
                 'ctx["sql_1.result"] = inputs\n'),
        ],
    }
    source = "`catalog`.`silver`.`policy`"
    stage = "`catalog`.`gold`.`stg_policy`"
    (tmp_path / "stage.sql").write_text(f"select * from {source}", encoding="utf-8")
    (tmp_path / "mart.sql").write_text(f"select * from {stage}", encoding="utf-8")
    manifest = {
        "sources": {SOURCE: {"name": "policy", "resource_type": "source", "relation_name": source}},
        "nodes": {
            STAGE: {"name": "stg_policy", "resource_type": "model", "relation_name": stage,
                    "original_file_path": "stage.sql"},
            MODEL: {"name": "fct_policy", "resource_type": "model", "original_file_path": "mart.sql"},
        },
        "parent_map": {MODEL: [STAGE], STAGE: [SOURCE]},
    }

    canvas = generator["generate"](template, manifest, tmp_path)
    assert len(canvas["cells"]) == 3
    metadata, code = generator["split_cell"](canvas["cells"][-1])
    assert metadata["config"]["query"] == "select * from stg_policy"
    assert metadata["input"] == [{"node": "sql_1", "input_port": "data", "output_port": "result"}]
    assert 'ctx["sql_1.result"]' in code
    assert 'ctx["sql_2.result"] = inputs' in code
