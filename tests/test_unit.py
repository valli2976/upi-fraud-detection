import json

import pytest

from api.security import check_password, hash_password
from fraud.data import generate
from fraud.features import FEATURES, to_matrix
from fraud.model import FraudModel


def test_data_is_repeatable_and_imbalanced():
    rows = generate(5000)
    assert rows == generate(5000)
    assert 0 < sum(r["is_fraud"] for r in rows) / len(rows) < 0.05


def test_feature_shape():
    assert to_matrix(generate(10)).shape == (10, len(FEATURES))


def test_password_hashing():
    stored = hash_password("a-long-password")
    assert check_password("a-long-password", stored)
    assert not check_password("wrong-password", stored)


def test_saved_model_meets_minimum_quality():
    model = FraudModel()
    rows = generate(3000, seed=123)
    flagged = [r for r in rows if model.risk(model.score(r)) == "High"]
    caught = sum(r["is_fraud"] for r in flagged)
    assert caught / sum(r["is_fraud"] for r in rows) > 0.7
    assert caught / len(flagged) > 0.7


def test_shap_values_add_up_to_the_score():
    model = FraudModel()
    txn = generate(1)[0]
    total = sum(c["impact"] for c in model.contributions(txn))
    base = model._predict(model.background).mean()
    assert total == pytest.approx(model.score(txn) - base, abs=0.01)


def test_pipeline_parse():
    pytest.importorskip("apache_beam")
    from gcp.pipeline import parse

    assert len(list(parse(json.dumps(generate(1)[0]).encode()))) == 1
    assert list(parse(b"not json")) == []
