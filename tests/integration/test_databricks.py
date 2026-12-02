"""Read-only checks against a deployment after both policy batches."""

import os
import re
from decimal import Decimal

import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import ExecuteStatementRequestOnWaitTimeout


@pytest.fixture(scope="module")
def query():
    client = WorkspaceClient()
    warehouse = os.environ["DATABRICKS_WAREHOUSE_ID"]
    catalog = os.environ["DEMO_CATALOG"]
    prefix = os.environ["DEMO_POLICY_SCHEMA_PREFIX"]
    for value in (catalog, prefix):
        if not re.fullmatch(r"[a-zA-Z0-9_]+", value):
            raise ValueError("Use unquoted catalog and schema prefix identifiers")

    def execute(layer, statement):
        response = client.statement_execution.execute_statement(
            warehouse_id=warehouse,
            catalog=catalog,
            schema=f"{prefix}_{layer}",
            statement=statement,
            wait_timeout="50s",
            on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CANCEL,
        )
        assert response.status and response.status.state.value == "SUCCEEDED", response.status
        assert response.result is not None
        return response.result.data_array or []

    return execute


def test_bronze_file_counts(query):
    assert query("bronze", """
        SELECT source_file, count(*) FROM policy_events
        GROUP BY source_file ORDER BY source_file
    """) == [["001.jsonl", "2"], ["002.jsonl", "5"]]


def test_silver_current_and_history(query):
    current = query("silver", "SELECT policy_id, annual_premium FROM policy_current ORDER BY policy_id")
    assert [(key, Decimal(premium)) for key, premium in current] == [
        ("P100", Decimal("650")), ("P300", Decimal("475")),
    ]
    assert query("silver", """
        SELECT policy_id, __START_AT, __END_AT FROM policy_history
        ORDER BY policy_id, __START_AT
    """) == [
        ["P100", "10", "20"], ["P100", "20", "30"], ["P100", "30", None],
        ["P200", "10", "20"], ["P300", "10", None],
    ]


def test_gold_portfolio(query):
    (county, count, total, rate), = query("gold", """
        SELECT county_fips, policy_count, annual_premium_total, flood_insurance_take_up_rate
        FROM policy_portfolio_by_county
    """)
    assert (county, count, Decimal(total)) == ("48201", "2", Decimal("1125"))
    assert Decimal("0") <= Decimal(rate) <= Decimal("1")
