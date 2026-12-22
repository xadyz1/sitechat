import pytest

from app.services.instructor import (
    parse_agent_actions,
    quick_test_intent,
    explain_system_prompt,
    event_user_text,
    instructor_enabled,
)


# ---- parse_agent_actions ----

def test_parse_quicktest_marker():
    answer, actions = parse_agent_actions("Vamos lá! [[quicktest:count=5|topic=prioridades]]")
    assert "quicktest" not in answer
    assert answer.strip() == "Vamos lá!"
    assert actions == [{"type": "quick_test", "count": 5, "topic": "prioridades"}]


def test_parse_quicktest_clamps_count():
    _, actions = parse_agent_actions("[[quicktest:count=7]]")
    assert actions[0]["count"] == 5
    _, actions = parse_agent_actions("[[quicktest:count=10]]")
    assert actions[0]["count"] == 10
    _, actions = parse_agent_actions("[[quicktest:count=30]]")
    assert actions[0]["count"] == 10


def test_parse_nav_marker():
    answer, actions = parse_agent_actions(
        "Sugiro [[nav:/aprender/prioridades|Estudar agora|Tiveste erros aqui]]"
    )
    assert actions == [{
        "type": "navigate",
        "path": "/aprender/prioridades",
        "label": "Estudar agora",
        "reason": "Tiveste erros aqui",
    }]
    assert "nav:" not in answer


def test_nav_marker_requires_relative_path():
    answer, actions = parse_agent_actions("vai [[nav:https://evil.com|clica]]")
    assert actions == []
    assert "https://evil.com" in answer  # malformed marker stays as text


def test_unterminated_marker_is_stripped():
    answer, actions = parse_agent_actions("texto [[quicktest:count=5")
    assert "quicktest" not in answer
    assert actions == []


# ---- quick_test_intent ----

@pytest.mark.parametrize("msg,count,topic", [
    ("Quero um teste rápido de 5 perguntas", 5, None),
    ("faz-me cinco perguntas", 5, None),
    ("testa-me sobre sinais", 5, "sinais"),
    ("Quero treinar prioridades", 5, "prioridades"),
    ("Faz perguntas sobre ultrapassagem", 5, "ultrapassagem"),
    ("Quero um teste como o exame", 10, None),
    ("quero um teste de 10 perguntas", 10, None),
    ("Quero repetir as perguntas erradas", 5, None),
])
def test_intent_positive(msg, count, topic):
    action = quick_test_intent(msg)
    assert action is not None and action["type"] == "quick_test"
    assert action["count"] == count
    assert action.get("topic") == topic


@pytest.mark.parametrize("msg", [
    "Explica porque errei",
    "Quais foram os temas em que falhei?",
    "explica a regra da ultrapassagem",
    "olá, como estás?",
    "o que significa este sinal?",
])
def test_intent_negative(msg):
    assert quick_test_intent(msg) is None


# ---- explain prompt / events / config ----

def test_explain_prompt_restricts_scope():
    p = explain_system_prompt("Escola Carta")
    assert "PROIBIDO" in p
    assert "quicktest" in p
    assert "PT-PT" in p or "português europeu" in p


def test_event_quiz_completed_synthesizes_user_text():
    text = event_user_text({"type": "quiz_completed", "score": 4, "total": 5,
                            "weak_topics": [{"name": "Prioridades"}]})
    assert "4/5" in text
    assert "Prioridades" in text


def test_event_unknown_returns_none():
    assert event_user_text({"type": "whatever"}) is None
    assert event_user_text({}) is None


def test_instructor_enabled_gate():
    assert instructor_enabled({}) == {}
    assert instructor_enabled({"instructor": {"enabled": False}}) == {}
    assert instructor_enabled({"instructor": {"enabled": True}})["enabled"] is True
