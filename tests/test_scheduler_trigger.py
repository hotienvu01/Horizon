import copy
from uuid import uuid4

import pytest

from src.services.scheduler_trigger import job_for_run


def test_scheduler_retry_produces_same_job_without_mutating_template():
    template = {"apiVersion": "batch/v1", "kind": "Job", "spec": {"backoffLimit": 0}}
    original = copy.deepcopy(template)
    run_id = str(uuid4())
    job = job_for_run(template, run_id)
    assert job == job_for_run(template, run_id)
    assert job["metadata"]["name"] == f"horizon-{run_id}"
    assert job["metadata"]["labels"] == {"app": "horizon-run"}
    assert template == original


@pytest.mark.parametrize("run_id", ["", "../../jobs", "not-a-uuid"])
def test_rejects_invalid_scheduler_run_ids(run_id):
    with pytest.raises(ValueError):
        job_for_run({}, run_id)
