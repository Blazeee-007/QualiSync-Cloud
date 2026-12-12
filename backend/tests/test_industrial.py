from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.industrial import Inspection


@pytest.fixture
def inspection():
    return {
        "correlation_id": str(uuid4()), "inspection_id": str(uuid4()),
        "factory": "Alpha", "machine": "Alpha-CMM", "batch_id": "A01", "product_id": "shaft",
        "measured_at": datetime.now(timezone.utc), "nominal": 25, "actual": 25,
        "lower": 24, "upper": 26, "unit": "mm", "temperature": 20,
        "equipment_status": "online", "operator_reference": "synthetic",
    }


@pytest.mark.parametrize(("actual", "result"), [(24, "PASS"), (26, "PASS"), (26.001, "FAIL")])
def test_quality_boundaries(inspection, actual, result):
    inspection["actual"] = actual
    assert Inspection.model_validate(inspection).record()["quality_result"] == result


@pytest.mark.parametrize(("field", "value"), [
    ("machine", "Gamma-CMM"), ("lower", 26), ("actual", float("nan")),
    ("measured_at", "2025-03-01T00:00:00"), ("unit", "inches"),
])
def test_invalid_input(inspection, field, value):
    inspection[field] = value
    with pytest.raises(ValidationError):
        Inspection.model_validate(inspection)
