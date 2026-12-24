"""
AI Instructor service — structured "action cards" and the restricted
inline explain mode used by host apps (e.g. Escola Carta).

Marker grammar emitted by the LLM inside answers (same pattern as [prod:]
/ [[cart:]]):
    [[quicktest:count=5|topic=prioridades]]  -> {type: "quick_test", count, topic}
    [[nav:/aprender/prioridades|Estudar agora|Tiveste erros aqui]]
                                             -> {type: "navigate", path, label, reason}

The widget resolves `quick_test` actions by calling the host app's own
quick-test API — question selection, answer validation and scoring always
belong to the host platform, never to the LLM.
"""
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

_QUICKTEST_RE = re.compile(r"\[{1,2}quicktest:([^\]\n]*)\]{1,2}", re.IGNORECASE)
_NAV_RE = re.compile(r"\[{1,2}nav:([^\]\n]*)\]{1,2}", re.IGNORECASE)
# Leftover/malformed markers: truncated `[[...` tails plus single-bracket
# `[nav:...]`/`[quicktest:...]`/`[navigate:...]` attempts small models emit.
_MARKER_LEFTOVER = re.compile(
    r"\[\[\s*(?:quicktest|nav|navigate)\s*:[^\]\n]*$"
    r"|(?<!\[)\[(?:quicktest|nav|navigate)\s*:[^\]\n]*\](?!\])",
    re.IGNORECASE,
)


def _params(spec: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for part in spec.split("|"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out


def parse_agent_actions(answer: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Strip instructor markers from an answer and resolve them into actions."""
    actions: List[Dict[str, Any]] = []

    def quicktest_sub(m: re.Match) -> str:
        p = _params(m.group(1))
        try:
            count = int(p.get("count", "5"))
        except ValueError:
            count = 5
        count = 10 if count >= 10 else 5
        action: Dict[str, Any] = {"type": "quick_test", "count": count}
        if p.get("topic"):
            action["topic"] = p["topic"]
        actions.append(action)
        return ""

    def nav_sub(m: re.Match) -> str:
        parts = [s.strip() for s in m.group(1).split("|")]
        if not parts or not parts[0].startswith("/"):
            return m.group(0)  # malformed — leave untouched
        action = {"type": "navigate", "path": parts[0]}
        if len(parts) > 1 and parts[1]:
            action["label"] = parts[1]
        if len(parts) > 2 and parts[2]:
            action["reason"] = parts[2]
        actions.append(action)
        return ""

    cleaned = _QUICKTEST_RE.sub(quicktest_sub, answer)
    cleaned = _NAV_RE.sub(nav_sub, cleaned)
    cleaned = _MARKER_LEFTOVER.sub("", cleaned)
    return cleaned.strip(), actions


# ---------------------------------------------------------------------------
# Deterministic PT-PT intent detection — fallback when the LLM forgot the
# marker. Only fires on an explicit test *request*, never on explanations.
# ---------------------------------------------------------------------------

_REQUEST_VERBS = (
    "quero", "faz", "faça", "faz-me", "fazer", "podes", "pode", "manda",
    "lança", "lanca", "prepara", "testa", "testa-me", "treina", "treinar",
    "praticar", "começa", "comeca", "começar", "arranja", "dá-me", "da-me",
)
_TEST_NOUNS = ("teste", "perguntas", "pergunta", "treino", "exercícios", "exercicios", "mini-teste")
_COUNT_RE = re.compile(r"\b(\d{1,2})\s*pergunt|teste\s+de\s+(\d{1,2})\b|(\d{1,2})\s*perguntas", re.IGNORECASE)
_ABOUT_RE = re.compile(
    r"\b(?:sobre|de|de\s+|acerca\s+de)\s+([a-záàâãéêíóôõúç0-9\- ]{3,40}?)(?:[.,!?]|$|\b(?:por favor|se faz favor|obrigad))",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFD", text.lower()).encode("ascii", "ignore").decode()


def quick_test_intent(message: str) -> Optional[Dict[str, Any]]:
    """Detect a natural-language request for a quick test (PT-PT)."""
    m = _normalize(message)

    # explanation requests are never test requests
    if any(w in m for w in ("explica", "explicar", "porque", "por que", "o que e", "o que significa")):
        if not re.search(r"\bteste\b", m):
            return None

    has_verb = any(v in m for v in _REQUEST_VERBS)
    has_noun = any(n in m for n in _TEST_NOUNS)
    tests_me = bool(re.search(r"\btesta(-me)?\s+(sobre|com|em)\b", m))
    trains = bool(re.search(r"\btrein(ar|a|o)(-me)?\s+\S", m))
    if not (
        (has_verb and has_noun)
        or tests_me
        or trains
        or re.search(r"\bteste\s+(rapido|de|sobre|como)\b", m)
    ):
        return None

    count = 5
    cm = _COUNT_RE.search(m)
    if cm:
        n = next((int(g) for g in cm.groups() if g), 5)
        count = 10 if n >= 8 else 5
    elif re.search(r"\bcomo\s+o\s+exame\b|\bexame\b", m):
        count = 10

    # tópico: texto depois de "sobre/de", sem contagens nem palavras-vazias
    clean = re.sub(r"\b\d{1,2}\s*perguntas?\b", "", m)
    clean = re.sub(r"\bteste\s+(?:rapido|como\s+o\s+exame)\b", "", clean)
    action: Dict[str, Any] = {"type": "quick_test", "count": count}
    tm = re.search(r"\bsobre\s+([a-z0-9\- ]{2,40}?)(?:[.,!?]|$)", clean)
    if not tm:
        tm = re.search(r"\bteste\s+de\s+([a-z][a-z0-9\- ]{2,40}?)(?:[.,!?]|$)", clean)
    if not tm and tests_me:
        tm = re.search(r"\btesta(-me)?\s+(?:sobre|em)\s+([a-z0-9\- ]{2,40}?)(?:[.,!?]|$)", clean)
    if not tm and trains:
        tm = re.search(r"\btrein(?:ar|a|o)(?:-me)?\s+(?:sobre\s+|em\s+)?([a-z0-9\- ]{2,40}?)(?:[.,!?]|$)", clean)
    if tm:
        topic = (tm.group(2) if tm.lastindex and tm.lastindex >= 2 else tm.group(1)).strip()
        if topic and topic not in _TEST_NOUNS and not topic.isdigit():
            action["topic"] = topic
    return action


# ---------------------------------------------------------------------------
# Inline "Explicar esta regra" — restricted prompt (pedagogical only)
# ---------------------------------------------------------------------------

def explain_system_prompt(site_name: Optional[str] = None) -> str:
    site = site_name or "a plataforma"
    return (
        "És a assistente educativa de {site}, especializada em explicações "
        "pedagógicas sobre o Código da Estrada português.\n\n"
        "MODO RESTRITO — 'Explicar esta regra':\n"
        "- Explica de forma simples e prática porque é que a resposta validada no "
        "contexto está correta e porque é que as outras opções estão erradas.\n"
        "- Cita a fundamentação legal e dá exemplos reais de condução quando ajudarem.\n"
        "- Podes responder a perguntas de follow-up sobre a mesma regra.\n"
        "- Responde sempre em português europeu (PT-PT), num tom claro e encorajador.\n\n"
        "PROIBIDO neste modo: propor ou iniciar testes/quizzes, apresentar cartões "
        "interactivos ou estatísticas do aluno, usar marcadores [[quicktest]]/[[nav]], "
        "aceder a dados não relacionados com a pergunta atual. Se o pedido fugir ao "
        "âmbito, responde brevemente e redireciona para a explicação da regra."
    ).format(site=site)


# ---------------------------------------------------------------------------
# Host events — synthesized user turns (e.g. quiz completion for follow-up)
# ---------------------------------------------------------------------------

def event_user_text(event: Dict[str, Any]) -> Optional[str]:
    """Turn a host event into a PT-PT user turn (saved to history as-is)."""
    etype = (event or {}).get("type")
    if etype == "quiz_completed":
        score = event.get("score")
        total = event.get("total")
        parts = [f"Terminei um teste rápido: {score}/{total} certas."]
        weak = event.get("weak_topics") or []
        if weak:
            names = [w.get("name") if isinstance(w, dict) else str(w) for w in weak][:3]
            parts.append(f"Temas em que falhei: {', '.join(names)}.")
        return " ".join(parts)
    if etype == "explain_request":
        return "Explica-me esta regra de forma simples e prática."
    if etype == "chat_open":
        return "Olá!"
    return None


def greeting_from_stats(stats: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """Deterministic personalised greeting for `chat_open` when the host
    context endpoint returns structured stats — guarantees the numbers match
    the database (LLMs misread them). Returns (text, actions)."""
    if not isinstance(stats, dict) or not stats.get("firstName"):
        return "", []
    name = stats["firstName"]

    lines = [f"Olá, {name}! 👋 É bom ter-te de volta!", ""]
    facts: List[str] = []
    if stats.get("answers"):
        acc = stats.get("accuracy")
        facts.append(
            f"{stats['answers']} respostas registadas"
            + (f" ({acc}% certas)" if acc is not None else "")
        )
    if stats.get("examsTotal"):
        n, passed = stats["examsTotal"], stats.get("examsPassed") or 0
        facts.append(
            f"{n} {'exame completo' if n == 1 else 'exames completos'}, "
            f"{passed} aprovado{'' if passed == 1 else 's'}"
        )
    if stats.get("lastScore") is not None and stats.get("lastTotal"):
        facts.append(f"último teste: {stats['lastScore']}/{stats['lastTotal']} certas")
    if stats.get("lessonsTotal"):
        facts.append(f"lições concluídas: {stats.get('lessonsRead') or 0} de {stats['lessonsTotal']}")
    if facts:
        lines.append("O teu resumo:")
        lines += [f"• {f}" for f in facts]
        lines.append("")

    actions: List[Dict[str, Any]] = []
    weak = stats.get("weakTopics") or []
    if weak:
        w = weak[0]
        lines.append(
            f"O tema que precisa de mais atenção é **{w.get('name')}** "
            f"({w.get('pct')}% de acerto em {w.get('answered')} respostas)."
        )
        if w.get("slug"):
            actions.append({
                "type": "navigate",
                "path": f"/aprender/{w['slug']}",
                "label": "Estudar agora",
                "reason": f"Tiveste dificuldades em {w.get('name')}",
            })
    if len(weak) > 1:
        rest = ", ".join(w.get("name", "") for w in weak[1:3] if w.get("name"))
        if rest:
            lines.append(f"Também vale a pena rever: {rest}.")
    lines.append("")
    lines.append("Queres rever esse tema ou fazer um teste rápido de 5 perguntas?")
    actions.append({"type": "quick_test", "count": 5})
    return "\n".join(lines), actions


def quiz_completed_reaction(event: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """Deterministic PT-PT reaction to a finished quick test. Score and weak
    topics come from the host event — the LLM never sees them, so it can't
    invent explanations or repeat the question text shown in the quiz card."""
    score, total = event.get("score"), event.get("total")
    if score is None or not total:
        return "", []
    try:
        score_i, total_i = int(score), int(total)
    except (TypeError, ValueError):
        return "", []
    pct = round(100 * score_i / total_i) if total_i else 0

    if pct == 100:
        head = f"Perfeito — {score_i}/{total_i} certas! Excelente trabalho. 🎯"
    elif pct >= 60:
        head = f"Bom progresso: {score_i}/{total_i} certas ({pct}%)."
    else:
        head = f"{score_i}/{total_i} certas ({pct}%) — vamos transformar estes erros em aprendizagem."

    lines = [head]
    actions: List[Dict[str, Any]] = []
    weak = event.get("weak_topics") or []
    if weak:
        first = weak[0]
        name = first.get("name") if isinstance(first, dict) else str(first)
        slug = first.get("slug") if isinstance(first, dict) else None
        if name:
            lines.append(f"O tema a rever primeiro é **{name}** — a lição correspondente explica exatamente onde erraste.")
            if slug:
                actions.append({
                    "type": "navigate",
                    "path": f"/aprender/{slug}",
                    "label": "Estudar agora",
                    "reason": f"Tiveste dificuldades em {name}",
                })
        rest = ", ".join(
            (w.get("name") if isinstance(w, dict) else str(w)) or ""
            for w in weak[1:3]
        ).strip(", ").strip()
        if rest:
            lines.append(f"Também ficaram dúvidas em: {rest}.")
    lines.append("Queres rever os erros ou fazer outro teste rápido de 5 perguntas?")
    actions.append({"type": "quick_test", "count": 5})
    return "\n".join(lines), actions


# ---------------------------------------------------------------------------
# Progress card + study recommendation — deterministic replies to the site's
# quick prompts. Numbers come from the host stats payload (never the LLM);
# the widget renders `progress` actions as a structured card.
# ---------------------------------------------------------------------------

_PROGRESS_TERMS = (
    "progresso", "estatistica", "desempenho", "resultados", "percentagem",
    "evolucao", "taxa de acerto", "meus numeros", "resumo",
)
_PROGRESS_PHRASES = (
    "como estou", "como vou", "como ando", "como me estou a sair",
    "como me estou a safar", "como esta o meu", "como vai o meu",
)
_STUDY_PHRASES = (
    "devo estudar", "devo rever", "devo treinar", "em que devo",
    "o que devo", "onde devo estudar", "por onde comeco", "por onde comecar",
)


def _only_stats_fields(stats: Dict[str, Any]) -> Dict[str, Any]:
    keep = (
        "firstName", "answers", "accuracy", "examsTotal", "examsPassed",
        "lastScore", "lastTotal", "lessonsRead", "lessonsTotal", "weakTopics",
    )
    return {k: v for k, v in stats.items() if k in keep}


def progress_intent(message: str) -> bool:
    """PT-PT progress/stats queries ('como está o meu progresso?'). Guarded
    against quick-test requests — 'faz um teste' não é pergunta de stats."""
    if quick_test_intent(message):
        return False
    m = _normalize(message)
    return any(t in m for t in _PROGRESS_TERMS) or any(p in m for p in _PROGRESS_PHRASES)


def study_intent(message: str) -> bool:
    """'Em que devo estudar agora?' — pedido de recomendação de estudo."""
    if quick_test_intent(message):
        return False
    m = _normalize(message)
    return any(p in m for p in _STUDY_PHRASES) or "que estudar" in m


def progress_reply(stats: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """Deterministic progress reply: short lead-in + `progress` card action
    carrying the real stats — the widget renders the numbers, not the LLM."""
    actions: List[Dict[str, Any]] = [{"type": "progress", "stats": _only_stats_fields(stats)}]
    weak = stats.get("weakTopics") or []
    if weak:
        w = weak[0]
        if w.get("slug"):
            actions.append({
                "type": "navigate",
                "path": f"/aprender/{w['slug']}",
                "label": "Estudar agora",
                "reason": f"Tema a rever: {w.get('name')}",
            })
    actions.append({"type": "quick_test", "count": 5})
    return "Aqui tens o teu progresso em resumo:", actions


def study_reply(stats: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """Deterministic study recommendation from the weakest topic — the same
    data the greeting uses, so the advice stays consistent."""
    weak = stats.get("weakTopics") or []
    actions: List[Dict[str, Any]] = []
    if weak:
        w = weak[0]
        name, slug = w.get("name"), w.get("slug")
        extra = ", ".join(x.get("name", "") for x in weak[1:3] if x.get("name"))
        lines = [
            f"Com base nos teus resultados, devias rever primeiro **{name}** "
            f"({w.get('pct')}% de acerto em {w.get('answered')} respostas).",
        ]
        if extra:
            lines.append(f"Logo a seguir: {extra}.")
        if slug:
            actions.append({
                "type": "navigate",
                "path": f"/aprender/{slug}",
                "label": "Abrir a lição",
                "reason": f"É o tema com menor taxa de acerto",
            })
        actions.append({"type": "quick_test", "count": 5})
        lines.append("Depois de estudares, faz um teste rápido para confirmar.")
        return "\n".join(lines), actions
    actions.append({"type": "navigate", "path": "/aprender", "label": "Continuar o programa"})
    return (
        "Ainda não há dados suficientes para identificar fraquezas — continua "
        "o programa de lições e faz alguns testes para eu te poder orientar.",
        actions,
    )


def instructor_enabled(site_config: Dict[str, Any]) -> Dict[str, Any]:
    cfg = (site_config or {}).get("instructor") or {}
    if not cfg.get("enabled"):
        return {}
    return cfg
