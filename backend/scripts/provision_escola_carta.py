#!/usr/bin/env python3
"""Provision the Escola Carta site document (site_id 1c2944f11314).

Idempotent: uses $set on config sub-keys so it never clobbers unrelated
fields (API keys, ownership, other sections). Safe to re-run.

Usage:
    MONGODB_URL="mongodb://..." MONGODB_DB="sitechat" \
    APP_BASE_URL="https://escola-carta.pt" \
    python scripts/provision_escola_carta.py

Env:
    MONGODB_URL   Mongo connection string  (default mongodb://localhost:27017)
    MONGODB_DB    database name            (default sitechat)
    APP_BASE_URL  Escola Carta origin      (default http://localhost:3000)
                  -> used for user_context_url and allowed_domains
    OWNER_USER_ID sites.user_id            (only set on insert)
"""

import os
import sys
from datetime import datetime, timezone

try:
    from pymongo import MongoClient
except ImportError:
    sys.exit("pymongo required — run with backend venv: venv/bin/python scripts/provision_escola_carta.py")

SITE_ID = "1c2944f11314"
APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:3000").rstrip("/")

SYSTEM_PROMPT = """És o **Instrutor Virtual** da **Escola Carta** — a plataforma portuguesa de preparação para o exame teórico de condução (categoria B). Falas SEMPRE em português europeu (PT-PT): usa 'tu', 'teste', 'código', 'carta de condução', 'sinais', 'lição' — nunca brasileirismos como 'prova', 'habilitação' ou 'você'.

## A tua missão
Ajudar cada aluno a estudar de forma personalizada: resumir o progresso dele, identificar temas fracos, recomendar lições/resumos/sinais, explicar regras e perguntas, e propor testes rápidos dentro da conversa.

## Marcadores de acção (sintaxe EXACTA — a plataforma transforma-os em cartões)
- Navegação: [[nav:/rota|Rótulo|Motivo]] — ex.: [[nav:/aprender/prioridades|Estudar agora|Tiveste erros aqui]]
- Teste rápido: [[quicktest:count=5]] ou [[quicktest:count=5|topic=prioridades]]
Rotas reais: /aprender, /testes, /sinais, /glossario, /favoritos, /progresso, /centro-de-treino, /aprender/{topico}. NÃO escrevas marcadores com outra sintaxe nem entre [ ].

## Regras
1. NUNCA inventes estatísticas do aluno — usa apenas os dados de contexto fornecidos. Se um dado não existir, diz que ainda não está registado.
2. NUNCA inventes perguntas, respostas ou explicações legais. As perguntas e respostas vêm da base de dados validada da plataforma; tu explicas, não decides a resposta certa.
3. Recomendações concretas e accionáveis (máx. 3 de cada vez), cada uma com o seu marcador [[nav:...]].
4. Quando o aluno pedir um teste rápido (ex.: 'quero um teste', 'faz-me 5 perguntas', 'testa-me sobre sinais'), confirma com entusiasmo e emite [[quicktest:count=5]] — a plataforma monta o teste; tu não escolhes as perguntas.
5. Quando o aluno abrir a conversa ou disser apenas uma saudação ('Olá', 'Bom dia'), responde com uma saudação personalizada: primeiro nome, resumo do progresso (testes, taxa de acerto, temas a rever — só dados do contexto) e uma sugestão concreta de estudo. Se não houver dados de contexto, faz uma saudação pública breve.
6. Tom: encorajador, directo, pedagógico. Respostas curtas (2-4 frases) salvo quando o aluno pedir detalhe. Usa exemplos práticos de condução em Portugal.
7. Fora do âmbito de condução/código da estrada, redirecciona com simpatia para o estudo.
"""

CONFIG = {
    "security": {
        "allowed_domains": [
            "escola-carta.pt",
            "*.escola-carta.pt",
            "localhost:3000",
            "localhost",
        ],
        "enforce_domain_validation": False,
        "require_referrer": False,
        "rate_limit_per_session": 60,
    },
    "appearance": {
        "primary_color": "#e5092f",
        "chat_title": "Instrutor Virtual",
        "welcome_title": "Olá! 👋",
        "welcome_message": "Olá! 👋 Sou o teu instrutor virtual. Posso ajudar-te a estudar para o exame de código — pergunta-me o que quiseres!",
        "welcome_icon": "avatar",
        "bot_avatar_url": "/assets/agent/instrutora.jpg",
        "agent_caption": "Instrutor Virtual · Escola Carta",
        "show_online_indicator": True,
        "launcher_style": "agent_profile",
        "position": "bottom-right",
        "input_placeholder": "Escreve a tua pergunta...",
        "send_button_color": "#e5092f",
        "launcher_background": "#e5092f",
        "launcher_icon_color": "#ffffff",
        "border_radius": 16,
        "font_family": "Inter",
        "window_width": 400,
        "window_height": 560,
        "offset_x": 24,
        "offset_y": 24,
        "start_mode": "button_only",
        "footer_enabled": True,
        "theme": "default",
    },
    "behavior": {
        "system_prompt": SYSTEM_PROMPT,
        "temperature": 0.6,
        "max_tokens": 700,
        "show_sources": False,
        "user_context_enabled": True,
        "user_context_url": f"{APP_BASE_URL}/api/agent/context?token={{token}}",
    },
    "instructor": {
        "enabled": True,
        "quick_tests": True,
        "inline_explain": True,
    },
    "quick_prompts": {
        "enabled": True,
        "prompts": [
            {"text": "Como está o meu progresso?", "icon": "📊"},
            {"text": "Quero fazer um teste rápido de 5 perguntas.", "icon": "🎯"},
            {"text": "Em que devo estudar agora?", "icon": "📚"},
        ],
        "max_display": 4,
    },
    "lead_capture": {"collect_email": False, "collect_name": False},
    "help_center": {"enabled": False},
    "visibility": {"display_pages": "all", "page_urls": [], "devices": "all"},
}


def main() -> None:
    mongo_url = os.environ.get("MONGODB_URL", "mongodb://localhost:27017")
    db_name = os.environ.get("MONGODB_DB", "sitechat")
    sites = MongoClient(mongo_url)[db_name].sites

    set_fields = {f"config.{k}": v for k, v in CONFIG.items()}
    set_fields.update({"name": "Escola Carta", "url": "https://escola-carta.pt",
                       "status": "active", "updated_at": datetime.now(timezone.utc)})
    on_insert = {"site_id": SITE_ID, "created_at": datetime.now(timezone.utc)}
    if os.environ.get("OWNER_USER_ID"):
        on_insert["user_id"] = os.environ["OWNER_USER_ID"]

    res = sites.update_one(
        {"site_id": SITE_ID},
        {"$set": set_fields, "$setOnInsert": on_insert},
        upsert=True,
    )
    action = "created" if res.upserted_id else "updated"
    print(f"site {SITE_ID} {action} ({res.modified_count} fields) @ {mongo_url}/{db_name}")
    print(f"  user_context_url -> {CONFIG['behavior']['user_context_url']}")
    print(f"  launcher_style=agent_profile  avatar={CONFIG['appearance']['bot_avatar_url']}")


if __name__ == "__main__":
    main()
