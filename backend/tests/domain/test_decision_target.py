"""Alvo mostrado = valor de referência do grupo usado na decisão (correcção de 18/12/2026)."""

from decimal import Decimal

from aeq.services.evaluator import decision_target


def test_todos_usa_media_de_todos_os_metodos() -> None:
    metrics = {"all": {"x": "16.2", "sd": "3.1", "n": 41}}
    assert decision_target("todos", Decimal("13.8"), metrics) == Decimal("16.2")


def test_peer_ou_sem_grupo_usa_alvo_do_organizador() -> None:
    metrics = {"all": {"x": "16.2"}}
    assert decision_target("peer", Decimal("13.8"), metrics) == Decimal("13.8")
    assert decision_target(None, Decimal("13.8"), metrics) == Decimal("13.8")


def test_todos_sem_media_publicada_fica_vazio() -> None:
    assert decision_target("todos", Decimal("13.8"), None) is None
    assert decision_target("todos", Decimal("13.8"), {"all": {}}) is None
