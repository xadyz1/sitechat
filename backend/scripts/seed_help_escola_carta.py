#!/usr/bin/env python3
"""Seed the Escola Carta Help Center (site 1c2944f11314) with bilingual PT/EN content.

Idempotent: upserts by (site_id, slug, locale) so re-runs update content in place
without duplicating articles or categories. Also ensures the site's
help_center config exposes both locales.

Usage:
    MONGODB_URL="mongodb://..." MONGODB_DB="sitechat" \
    python scripts/seed_help_escola_carta.py
"""

import os
import re
import sys
from datetime import datetime, timezone

try:
    from pymongo import MongoClient
except ImportError:
    sys.exit("pymongo required — run with backend venv: venv/bin/python scripts/seed_help_escola_carta.py")

SITE_ID = "1c2944f11314"
APP = "https://escola-carta.pt"


def steps(*items: str) -> str:
    return "<ol>" + "".join(f"<li>{i}</li>" for i in items) + "</ol>"


def bullets(*items: str) -> str:
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def sec(title: str, body: str) -> str:
    return f"<h2>{title}</h2>{body}"


# ---------------------------------------------------------------- categories
# Each category exists once per locale, sharing the same slug.

CATEGORIES = [
    {
        "slug": "primeiros-passos", "icon": "🚀",
        "pt": {"name": "Primeiros Passos", "description": "Criar conta, associar a escola e começar a estudar."},
        "en": {"name": "Getting Started", "description": "Create an account, link your school and start studying."},
    },
    {
        "slug": "area-do-aluno", "icon": "🎓",
        "pt": {"name": "Área do Aluno", "description": "Painel, lições, sinais, glossário e estatísticas."},
        "en": {"name": "Student Area", "description": "Dashboard, lessons, road signs, glossary and statistics."},
    },
    {
        "slug": "testes-e-exames", "icon": "📝",
        "pt": {"name": "Testes e Exames", "description": "Modos de teste, categorias A/B, resultados e evolução."},
        "en": {"name": "Tests & Exams", "description": "Test modes, A/B categories, results and progress."},
    },
    {
        "slug": "instrutores", "icon": "🧑‍🏫",
        "pt": {"name": "Instrutores", "description": "Acompanhar alunos, resultados e ferramentas de ensino."},
        "en": {"name": "Instructors", "description": "Track students, results and teaching tools."},
    },
    {
        "slug": "escolas-de-conducao", "icon": "🏫",
        "pt": {"name": "Escolas de Condução", "description": "Configuração, equipa, convites, viaturas e desempenho."},
        "en": {"name": "Driving Schools", "description": "Setup, team, invites, vehicles and performance."},
    },
    {
        "slug": "simulador-3d", "icon": "🚗",
        "pt": {"name": "Simulador 3D", "description": "Treino prático virtual: controlos, modos e resolução de problemas."},
        "en": {"name": "3D Simulator", "description": "Virtual driving practice: controls, modes and troubleshooting."},
    },
    {
        "slug": "conta-e-suporte", "icon": "🛟",
        "pt": {"name": "Conta e Suporte", "description": "Recuperação de acesso, perfil, privacidade e contactos."},
        "en": {"name": "Account & Support", "description": "Access recovery, profile, privacy and contacts."},
    },
    {
        "slug": "novidades", "icon": "✨",
        "pt": {"name": "Novidades da Plataforma", "description": "Novas funcionalidades, melhorias e notas de versão."},
        "en": {"name": "Product Updates", "description": "New features, improvements and release notes."},
    },
]

# ------------------------------------------------------------------ articles
# slug is shared between locales; each locale has its own title/html/excerpt.

ARTICLES = [
    # ---- Primeiros Passos / Getting Started
    {
        "slug": "como-criar-conta", "cat": "primeiros-passos",
        "pt": {
            "title": "Como criar uma conta",
            "excerpt": "Regista-te na Escola Carta em menos de um minuto — só precisas de email e palavra-passe.",
            "html":
                sec("Criar a tua conta", "<p>A conta na Escola Carta é gratuita e dá acesso a lições, sinais de trânsito, glossário e testes de código.</p>"
                    + steps(
                        f"Abre <a href='{APP}/registar'>{APP}/registar</a>.",
                        "Preenche o teu nome, email e uma palavra-passe (mínimo 8 caracteres).",
                        "Confirma os dados — ficas logo autenticado.",
                    )
                    + "<p>Se uma escola de condução te deu um <b>código de escola</b> (formato EC-XXXX-XXXX), usa a página de registo da escola — vê <a href='associar-conta-a-escola'>Como associar a conta a uma escola</a>.</p>")
                + sec("Se já tens conta", f"<p>Entra em <a href='{APP}/entrar'>{APP}/entrar</a> com o teu email e palavra-passe. Esqueceste-te da palavra-passe? Usa <b>Recuperar acesso</b> no formulário de entrada.</p>"),
        },
        "en": {
            "title": "How to create an account",
            "excerpt": "Sign up to Escola Carta in under a minute — all you need is an email and a password.",
            "html":
                sec("Create your account", "<p>An Escola Carta account is free and gives you access to lessons, road signs, the glossary and theory tests.</p>"
                    + steps(
                        f"Open <a href='{APP}/registar'>{APP}/registar</a>.",
                        "Fill in your name, email and a password (at least 8 characters).",
                        "Confirm — you're signed in straight away.",
                    )
                    + "<p>If a driving school gave you a <b>school code</b> (EC-XXXX-XXXX format), register through the school's own page — see <a href='associar-conta-a-escola'>Linking your account to a school</a>.</p>")
                + sec("Already have an account", f"<p>Sign in at <a href='{APP}/entrar'>{APP}/entrar</a>. Forgot your password? Use <b>Recover access</b> on the sign-in form.</p>"),
        },
    },
    {
        "slug": "associar-conta-a-escola", "cat": "primeiros-passos",
        "pt": {
            "title": "Como associar a conta a uma escola",
            "excerpt": "Com o código ou convite da tua escola de condução, a tua conta fica ligada à escola e ao teu instrutor.",
            "html":
                sec("Duas formas de associação", bullets(
                    "<b>Página da escola</b> — cada escola tem uma página própria (ex.: escola-carta.pt/louletana). Regista-te ou entra aí e a associação é automática.",
                    "<b>Código de convite</b> — a escola pode enviar-te um link de convite por email. Abre o link e segue os passos.",
                ))
                + sec("O que muda quando estás associado", bullets(
                    "A escola e o instrutor acompanham o teu progresso e resultados.",
                    "Vês apenas as categorias de formação que a escola oferece.",
                    "Recebes os avisos e aulas teóricas da tua escola.",
                ))
                + "<p><b>Nota:</b> só podes pertencer a uma escola de cada vez. Para mudar de escola, fala com a nova escola ou com o suporte.</p>",
        },
        "en": {
            "title": "Linking your account to a school",
            "excerpt": "With your driving school's code or invite, your account is linked to the school and your instructor.",
            "html":
                sec("Two ways to link", bullets(
                    "<b>The school's page</b> — each school has its own page (e.g. escola-carta.pt/louletana). Sign up or sign in there and the link is automatic.",
                    "<b>Invite link</b> — the school can email you an invite. Open the link and follow the steps.",
                ))
                + sec("What changes once you're linked", bullets(
                    "The school and your instructor can follow your progress and results.",
                    "You only see the training categories your school offers.",
                    "You receive your school's notices and theory classes.",
                ))
                + "<p><b>Note:</b> you can only belong to one school at a time. To switch schools, talk to the new school or to support.</p>",
        },
    },
    {
        "slug": "navegar-na-plataforma", "cat": "primeiros-passos",
        "pt": {
            "title": "Como navegar na plataforma",
            "excerpt": "Mapa rápido das secções: Início, Aprender, Testes, Sinais e o teu perfil.",
            "html":
                "<p>A Escola Carta organiza-se em secções acessíveis pela barra inferior (mobile) ou superior (desktop):</p>"
                + bullets(
                    "<b>Início</b> — resumo do teu progresso e atalhos para continuar a estudar.",
                    "<b>Aprender</b> — lições por tema, glossário e sinais de trânsito.",
                    "<b>Testes</b> — todos os modos de teste e o exame simulado, com seletor de categoria.",
                    "<b>Sinais</b> — catálogo completo de sinais de trânsito portugueses.",
                    "<b>Mais</b> — estatísticas, favoritos, revisão, simuladores, mensagens e definições.",
                )
                + "<p>Em qualquer página, o assistente <b>Instrutor Virtual</b> (canto inferior) responde a dúvidas e sugere o que estudar a seguir.</p>",
        },
        "en": {
            "title": "Getting around the platform",
            "excerpt": "A quick map of the sections: Home, Learn, Tests, Signs and your profile.",
            "html":
                "<p>Escola Carta is organised into sections reachable from the bottom bar (mobile) or top bar (desktop):</p>"
                + bullets(
                    "<b>Home</b> — your progress summary and shortcuts to keep studying.",
                    "<b>Learn</b> — lessons by topic, glossary and road signs.",
                    "<b>Tests</b> — every test mode and the mock exam, with a category selector.",
                    "<b>Signs</b> — the full catalogue of Portuguese road signs.",
                    "<b>More</b> — statistics, favourites, revision, simulators, messages and settings.",
                )
                + "<p>On any page, the <b>Virtual Instructor</b> assistant (bottom corner) answers questions and suggests what to study next.</p>",
        },
    },
    {
        "slug": "acompanhar-progresso", "cat": "primeiros-passos",
        "pt": {
            "title": "Como acompanhar o teu progresso",
            "excerpt": "Onde veres testes feitos, taxa de acerto, temas a rever e evolução ao longo do tempo.",
            "html":
                sec("Onde está o teu progresso", bullets(
                    "<b>Início</b> — resumo rápido: testes recentes e sugestões de estudo.",
                    f"<b>Estatísticas</b> (<a href='{APP}/estatisticas'>/estatisticas</a>) — taxa de acerto global e por tema, evolução e histórico de testes.",
                    f"<b>Revisão</b> (<a href='{APP}/revisao'>/revisao</a>) — as perguntas que já erraste, prontas a repetir.",
                ))
                + sec("Como interpretar", "<p>Cada resposta errada conta para o tema respetivo — os temas com mais erros são os que deves rever primeiro. A <b>taxa de acerto</b> mostra quanto estás preparado: para o exame oficial precisas de pelo menos 27/30 (90%).</p>"),
        },
        "en": {
            "title": "Tracking your progress",
            "excerpt": "Where to see completed tests, pass rate, topics to review and your evolution over time.",
            "html":
                sec("Where your progress lives", bullets(
                    "<b>Home</b> — quick summary: recent tests and study suggestions.",
                    f"<b>Statistics</b> (<a href='{APP}/estatisticas'>/estatisticas</a>) — overall and per-topic pass rate, evolution and test history.",
                    f"<b>Revision</b> (<a href='{APP}/revisao'>/revisao</a>) — the questions you've got wrong, ready to retry.",
                ))
                + sec("How to read it", "<p>Each wrong answer counts towards its topic — the topics with most errors are the ones to review first. Your <b>pass rate</b> shows how ready you are: the official exam requires at least 27/30 (90%).</p>"),
        },
    },
    # ---- Área do Aluno / Student Area
    {
        "slug": "licoes-e-temas", "cat": "area-do-aluno",
        "pt": {
            "title": "Conteúdos de aprendizagem: lições e temas",
            "excerpt": "As lições estão organizadas por temas do código da estrada — lê, ouve o áudio e testa cada tema.",
            "html":
                sec("Como estudar um tema", steps(
                    f"Abre <a href='{APP}/aprender'>Aprender</a> e escolhe um tema (ex.: prioridades, velocidade, sinalização).",
                    "Dentro do tema tens lições curtas em texto — algumas com áudio para ouvires.",
                    "No fim do tema, faz o teste desse tema para consolidar.",
                ))
                + "<p>As lições cobrem a matéria do exame teórico do IMT, escritas em português europeu com exemplos de condução em Portugal.</p>",
        },
        "en": {
            "title": "Learning content: lessons and topics",
            "excerpt": "Lessons are organised by Highway Code topics — read them, listen to the audio and test each topic.",
            "html":
                sec("How to study a topic", steps(
                    f"Open <a href='{APP}/aprender'>Learn</a> and pick a topic (e.g. priorities, speed, signage).",
                    "Each topic has short text lessons — some with audio you can listen to.",
                    "At the end of the topic, take its test to consolidate.",
                ))
                + "<p>Lessons cover the IMT theory-exam syllabus, written in European Portuguese with Portuguese driving examples.</p>",
        },
    },
    {
        "slug": "sinais-de-transito", "cat": "area-do-aluno",
        "pt": {
            "title": "Sinais de trânsito",
            "excerpt": "O catálogo completo de sinais portugueses, por família, com flashcards para memorizar.",
            "html":
                sec("Explorar sinais", "<p>Em <a href='" + APP + "/sinais'>Sinais</a> encontras todos os sinais do código português organizados por família: perigo, cedência, proibição, obrigação, indicação e painéis adicionais.</p>"
                    + "<p>Cada sinal tem imagem oficial, nome e descrição.</p>")
                + sec("Flashcards", "<p>O modo <b>flashcards</b> mostra o sinal e esconde o nome — toca para virar e confirma se sabias. É a forma mais rápida de memorizar os sinais antes do exame.</p>"),
        },
        "en": {
            "title": "Road signs",
            "excerpt": "The complete catalogue of Portuguese signs by family, with flashcards to memorise them.",
            "html":
                sec("Browse signs", "<p>Under <a href='" + APP + "/sinais'>Signs</a> you'll find every sign in the Portuguese code organised by family: danger, priority, prohibition, mandatory, indication and supplementary panels.</p>"
                    + "<p>Each sign has its official image, name and description.</p>")
                + sec("Flashcards", "<p><b>Flashcards</b> mode shows the sign and hides its name — tap to flip and check yourself. It's the fastest way to memorise signs before the exam.</p>"),
        },
    },
    {
        "slug": "glossario", "cat": "area-do-aluno",
        "pt": {
            "title": "Glossário do código",
            "excerpt": "Definições oficiais dos termos do Código da Estrada — de 'automóvel pesado' a 'via reservada'.",
            "html":
                "<p>O <a href='" + APP + "/aprender/glossario'>Glossário</a> reúne as definições legais dos termos usados no exame (tipos de veículos, vias, manobras, sinalização).</p>"
                + "<p>Muitas perguntas do IMT testam exatamente estas definições — convém lê-las com atenção, sobretudo as classificações de veículos e de vias.</p>",
        },
        "en": {
            "title": "Highway Code glossary",
            "excerpt": "Official definitions of Highway Code terms — from 'heavy vehicle' to 'reserved lane'.",
            "html":
                "<p>The <a href='" + APP + "/aprender/glossario'>Glossary</a> collects the legal definitions of the terms used in the exam (vehicle types, road types, manoeuvres, signage).</p>"
                + "<p>Many IMT questions test exactly these definitions — read them carefully, especially vehicle and road classifications.</p>",
        },
    },
    {
        "slug": "favoritos-e-revisao", "cat": "area-do-aluno",
        "pt": {
            "title": "Favoritos e revisão de erros",
            "excerpt": "Guarda perguntas difíceis como favoritas e repete só as que erraste.",
            "html":
                sec("Favoritos", "<p>Em qualquer teste podes marcar uma pergunta como favorita. Ficam todas em <a href='" + APP + "/favoritos'>Favoritos</a> e podes fazer um teste só com elas.</p>")
                + sec("Revisão de erros", "<p>Cada resposta errada entra automaticamente na tua lista de revisão (<a href='" + APP + "/revisao'>/revisao</a>). O modo <b>Teste de erros</b> em /testes cria um teste só com essas perguntas — quando acertares, saem da lista.</p>"),
        },
        "en": {
            "title": "Favourites and error revision",
            "excerpt": "Bookmark hard questions and retake only the ones you got wrong.",
            "html":
                sec("Favourites", "<p>In any test you can mark a question as a favourite. They're all under <a href='" + APP + "/favoritos'>Favourites</a> and you can take a test with just those.</p>")
                + sec("Error revision", "<p>Every wrong answer automatically joins your revision list (<a href='" + APP + "/revisao'>/revisao</a>). The <b>Error test</b> mode in /testes builds a test with only those — once you get them right they leave the list.</p>"),
        },
    },
    {
        "slug": "preparar-exame-oficial", "cat": "area-do-aluno",
        "pt": {
            "title": "Como te preparares para o exame oficial",
            "excerpt": "Estratégia recomendada: dominar os temas, treinar erros e simular o exame várias vezes.",
            "html":
                sec("Plano de estudo sugerido", steps(
                    "Estuda os temas em <b>Aprender</b>, começando pelos que têm mais peso no exame (prioridades, sinalização, velocidade).",
                    "Faz testes por tema até acertares consistentemente.",
                    "Repete o <b>Teste de erros</b> até a lista ficar vazia.",
                    "Faz o <b>Exame simulado</b> várias vezes — procura passar 3 vezes seguidas com margem (29-30/30).",
                ))
                + sec("No dia do exame", "<p>O exame teórico IMT tem 30 perguntas em 30 minutos e precisas de 27 respostas certas. Se passares consistentemente nos simulados com folga, estás pronto.</p>"),
        },
        "en": {
            "title": "Preparing for the official exam",
            "excerpt": "Recommended strategy: master the topics, drill your errors and simulate the exam repeatedly.",
            "html":
                sec("Suggested study plan", steps(
                    "Study the topics under <b>Learn</b>, starting with the heaviest exam topics (priorities, signage, speed).",
                    "Take per-topic tests until you pass consistently.",
                    "Repeat the <b>Error test</b> until the list is empty.",
                    "Take the <b>Mock exam</b> several times — aim to pass 3 times in a row with margin (29-30/30).",
                ))
                + sec("On exam day", "<p>The IMT theory exam has 30 questions in 30 minutes and you need 27 correct answers. If you're consistently passing mock exams with margin, you're ready.</p>"),
        },
    },
    # ---- Testes e Exames / Tests & Exams
    {
        "slug": "como-iniciar-teste", "cat": "testes-e-exames",
        "pt": {
            "title": "Como iniciar um teste",
            "excerpt": "Escolhe o modo — exame simulado, aleatório, por tema, erros, favoritos ou intensivo.",
            "html":
                sec("Modos disponíveis", "<p>Em <a href='" + APP + "/testes'>/testes</a> tens vários modos:</p>"
                    + bullets(
                        "<b>Exame simulado</b> — 30 perguntas, 30 minutos, condições iguais ao IMT.",
                        "<b>Aleatório</b> — perguntas de todos os temas.",
                        "<b>Por tema</b> — treina um tema específico com o número de perguntas à tua escolha.",
                        "<b>Teste de erros</b> — só as perguntas que já falhaste.",
                        "<b>Favoritos</b> — as perguntas que guardaste.",
                        "<b>Intensivo</b> — focado nas tuas maiores dificuldades.",
                    ))
                + sec("Interromper e retomar", "<p>Se saíres a meio, o teste fica em curso e aparece em /testes para continuares onde paraste.</p>"),
        },
        "en": {
            "title": "How to start a test",
            "excerpt": "Pick a mode — mock exam, random, by topic, errors, favourites or intensive.",
            "html":
                sec("Available modes", "<p>Under <a href='" + APP + "/testes'>/testes</a> you have several modes:</p>"
                    + bullets(
                        "<b>Mock exam</b> — 30 questions, 30 minutes, same conditions as the IMT.",
                        "<b>Random</b> — questions from every topic.",
                        "<b>By topic</b> — drill a specific topic with the number of questions you choose.",
                        "<b>Error test</b> — only the questions you've failed.",
                        "<b>Favourites</b> — the questions you bookmarked.",
                        "<b>Intensive</b> — focused on your biggest difficulties.",
                    ))
                + sec("Pause and resume", "<p>If you leave mid-test, it stays in progress and shows up in /testes so you can pick up where you left off.</p>"),
        },
    },
    {
        "slug": "escolher-categoria", "cat": "testes-e-exames",
        "pt": {
            "title": "Como escolher a categoria do teste",
            "excerpt": "Em /testes escolhes entre Categoria B (automóveis) e Categoria A (motociclos) antes de começar.",
            "html":
                sec("Onde escolher", "<p>No topo de <a href='" + APP + "/testes'>/testes</a> estão os cartões de categoria. Toca na categoria pretendida — fica ativa para <b>todos</b> os modos abaixo (exame, aleatório, temas, erros).</p>")
                + sec("Categorias disponíveis", bullets(
                    "<b>Categoria B</b> — automóveis ligeiros. A categoria principal da plataforma.",
                    "<b>Categoria A</b> — motociclos. Em expansão: o banco de perguntas específico está a crescer.",
                ))
                + "<p><b>Alunos de escola:</b> só aparecem as categorias que a tua escola tem autorizadas — se não vês a Categoria A, fala com a escola.</p>",
        },
        "en": {
            "title": "How to pick a test category",
            "excerpt": "In /testes you choose between Category B (cars) and Category A (motorcycles) before starting.",
            "html":
                sec("Where to pick", "<p>At the top of <a href='" + APP + "/testes'>/testes</a> there are category cards. Tap the one you want — it stays active for <b>all</b> modes below (exam, random, topics, errors).</p>")
                + sec("Available categories", bullets(
                    "<b>Category B</b> — light passenger vehicles. The platform's main category.",
                    "<b>Category A</b> — motorcycles. Expanding: the dedicated question bank is growing.",
                ))
                + "<p><b>School students:</b> you only see the categories your school is authorised for — if Category A isn't showing, ask your school.</p>",
        },
    },
    {
        "slug": "diferencas-entre-categorias", "cat": "testes-e-exames",
        "pt": {
            "title": "Diferenças entre categorias",
            "excerpt": "O que muda entre Categoria B (automóvel) e Categoria A (motociclo) nos testes.",
            "html":
                sec("Formato do exame", "<p>A estrutura é a mesma — 30 perguntas, 30 minutos, aprovação com 27 certas. O que muda é o conteúdo: cada categoria tem perguntas específicas do veículo respetivo.</p>")
                + sec("Conteúdo específico", bullets(
                    "<b>Categoria A</b> inclui regras próprias de motociclos: posicionamento, equipamento, passageiros, limites por cilindrada e idade (A1/A2/A).",
                    "<b>Categoria B</b> foca-se em automóveis ligeiros: reboques, lotação, regras de circulação de veículos de 4 rodas.",
                    "As <b>regras gerais de trânsito</b> (sinais, prioridades, conduta) são comuns a ambas.",
                ))
                + "<p>Os resultados e estatísticas guardam a categoria de cada teste — consegues acompanhar a evolução em cada uma separadamente.</p>",
        },
        "en": {
            "title": "Differences between categories",
            "excerpt": "What changes between Category B (car) and Category A (motorcycle) tests.",
            "html":
                sec("Exam format", "<p>The structure is the same — 30 questions, 30 minutes, pass with 27 correct. What changes is the content: each category has vehicle-specific questions.</p>")
                + sec("Category-specific content", bullets(
                    "<b>Category A</b> includes motorcycle-specific rules: positioning, equipment, passengers, engine-size and age limits (A1/A2/A).",
                    "<b>Category B</b> focuses on light passenger vehicles: trailers, occupancy, four-wheeler driving rules.",
                    "<b>General traffic rules</b> (signs, priorities, conduct) are shared by both.",
                ))
                + "<p>Results and statistics store each test's category — you can track progress in each one separately.</p>",
        },
    },
    {
        "slug": "como-funciona-exame-simulado", "cat": "testes-e-exames",
        "pt": {
            "title": "Como funciona o exame simulado",
            "excerpt": "30 perguntas, 30 minutos, mínimo 27 certas — as mesmas condições do exame teórico IMT.",
            "html":
                sec("As regras", bullets(
                    "<b>30 perguntas</b> aleatórias da categoria escolhida.",
                    "<b>30 minutos</b> — o temporizador corre no topo do ecrã.",
                    "<b>Aprovação com 27+ respostas certas</b> (máximo 3 erros).",
                ))
                + "<p>As condições replicam o exame teórico do IMT (RHLC, DL n.º 138/2012).</p>"
                + sec("Durante o teste", "<p>Podes navegar entre perguntas, marcar favoritas e voltar atrás. No fim vês o resultado por pergunta com a resposta correta e a explicação.</p>"),
        },
        "en": {
            "title": "How the mock exam works",
            "excerpt": "30 questions, 30 minutes, at least 27 correct — the same conditions as the IMT theory exam.",
            "html":
                sec("The rules", bullets(
                    "<b>30 random questions</b> from the chosen category.",
                    "<b>30 minutes</b> — the timer runs at the top of the screen.",
                    "<b>Pass with 27+ correct answers</b> (maximum 3 errors).",
                ))
                + "<p>Conditions mirror the IMT theory exam (RHLC, Decree-Law 138/2012).</p>"
                + sec("During the test", "<p>You can move between questions, bookmark favourites and go back. At the end you see per-question results with the correct answer and explanation.</p>"),
        },
    },
    {
        "slug": "interpretar-resultados", "cat": "testes-e-exames",
        "pt": {
            "title": "Como interpretar os resultados",
            "excerpt": "No fim de cada teste vês a pontuação, as perguntas erradas e a explicação de cada uma.",
            "html":
                sec("O ecrã de resultado", bullets(
                    "Pontuação final (ex.: 27/30) e indicação de aprovado/reprovado.",
                    "Lista de perguntas com a tua resposta vs. a correta.",
                    "Explicação e referência legal de cada pergunta.",
                ))
                + sec("Depois do resultado", bullets(
                    "As perguntas erradas entram para a tua <b>revisão de erros</b>.",
                    "Podes repetir o teste ou ir estudar o tema onde falhaste.",
                    "Nas <b>estatísticas</b> acompanhas a evolução por tema e categoria.",
                )),
        },
        "en": {
            "title": "How to read your results",
            "excerpt": "At the end of each test you see the score, the wrong answers and each question's explanation.",
            "html":
                sec("The results screen", bullets(
                    "Final score (e.g. 27/30) and a pass/fail indication.",
                    "Question list with your answer vs. the correct one.",
                    "Explanation and legal reference for each question.",
                ))
                + sec("After the result", bullets(
                    "Wrong answers join your <b>error revision</b> list.",
                    "You can retake the test or go study the topic you failed.",
                    "Under <b>statistics</b> you track evolution by topic and category.",
                )),
        },
    },
    # ---- Instrutores
    {
        "slug": "aceder-area-instrutor", "cat": "instrutores",
        "pt": {
            "title": "Como aceder à área de instrutor",
            "excerpt": "Entra com a tua conta de instrutor — a área de instrutor mostra os teus alunos e ferramentas de acompanhamento.",
            "html":
                sec("Primeiro acesso", steps(
                    "A escola cria a tua conta de instrutor ou envia-te um convite por email.",
                    f"Entra em <a href='{APP}/entrar'>{APP}/entrar</a> com as tuas credenciais.",
                    "A tua área fica em <b>/instrutor</b> — alunos atribuídos, resultados e testes criados.",
                ))
                + "<p>Se entrares e não vires a área de instrutor, confirma com a escola que a tua conta foi criada com o papel de instrutor.</p>",
        },
        "en": {
            "title": "Accessing the instructor area",
            "excerpt": "Sign in with your instructor account — the instructor area shows your students and tracking tools.",
            "html":
                sec("First access", steps(
                    "The school creates your instructor account or emails you an invite.",
                    f"Sign in at <a href='{APP}/entrar'>{APP}/entrar</a> with your credentials.",
                    "Your area lives at <b>/instrutor</b> — assigned students, results and created tests.",
                ))
                + "<p>If you sign in and don't see the instructor area, check with the school that your account was created with the instructor role.</p>",
        },
    },
    {
        "slug": "acompanhar-alunos", "cat": "instrutores",
        "pt": {
            "title": "Como acompanhar os teus alunos",
            "excerpt": "Vê os alunos que te foram atribuídos, o progresso de cada um e onde precisam de ajuda.",
            "html":
                sec("Lista de alunos", "<p>Em <b>/instrutor/alunos</b> tens os alunos que a escola te atribuiu. Cada ficha mostra testes feitos, taxa de acerto e temas mais fracos.</p>")
                + sec("Criar testes para alunos", "<p>Em <b>/testes</b> tens o painel de treino: escolhes o aluno, o tema (ou disciplina) e o número de perguntas — o teste fica disponível na área do aluno. As categorias disponíveis são as autorizadas à escola.</p>")
                + "<p><b>Nota:</b> só vês os alunos que a tua escola te atribuiu — alunos de outros instrutores ou escolas não são visíveis.</p>",
        },
        "en": {
            "title": "Tracking your students",
            "excerpt": "See your assigned students, each one's progress and where they need help.",
            "html":
                sec("Student list", "<p>Under <b>/instrutor/alunos</b> you'll find the students the school assigned to you. Each profile shows completed tests, pass rate and weakest topics.</p>")
                + sec("Creating tests for students", "<p>In <b>/testes</b> there's a training panel: pick the student, the topic (or subject) and the question count — the test appears in the student's area. Available categories are the ones authorised to the school.</p>")
                + "<p><b>Note:</b> you only see students your school assigned to you — other instructors' or schools' students aren't visible.</p>",
        },
    },
    {
        "slug": "resultados-e-estatisticas-instrutor", "cat": "instrutores",
        "pt": {
            "title": "Consultar resultados e estatísticas",
            "excerpt": "Analisa os resultados dos teus alunos por tema para preparares melhor as aulas.",
            "html":
                sec("O que podes ver", bullets(
                    "Testes feitos por cada aluno: pontuação, data e categoria.",
                    "Temas com mais erros — onde focar a próxima aula.",
                    "Evolução ao longo do tempo.",
                ))
                + sec("Usar nas aulas", "<p>Se um aluno falha sistematicamente num tema (ex.: prioridades), cria-lhe um teste dirigido desse tema e revê a matéria correspondente na próxima aula.</p>"),
        },
        "en": {
            "title": "Viewing results and statistics",
            "excerpt": "Analyse your students' results per topic to better prepare your lessons.",
            "html":
                sec("What you can see", bullets(
                    "Each student's completed tests: score, date and category.",
                    "Topics with the most errors — where to focus next lesson.",
                    "Evolution over time.",
                ))
                + sec("Using it in lessons", "<p>If a student keeps failing a topic (e.g. priorities), assign them a targeted test on that topic and review the material in the next lesson.</p>"),
        },
    },
    # ---- Escolas de Condução
    {
        "slug": "configurar-escola", "cat": "escolas-de-conducao",
        "pt": {
            "title": "Como configurar a escola",
            "excerpt": "Dados da escola, horário de funcionamento e aulas teóricas — tudo em Definições do portal.",
            "html":
                sec("Onde configurar", "<p>No portal da escola (<b>/escola</b>), entra em <b>Definições da escola</b>. Aí geres:</p>"
                    + bullets(
                        "<b>Dados gerais</b> — nome, email, telefone, morada, NIF, contacto principal.",
                        "<b>Horário de funcionamento</b> — os períodos em que a escola está aberta, por dia da semana.",
                        "<b>Aulas teóricas de código</b> — horários semanais com instrutor, sala e tema.",
                    ))
                + sec("Localização no mapa", "<p>Se preencheres latitude e longitude, a página pública da escola mostra um mapa com a localização — ajuda alunos novos a encontrarem-te.</p>"),
        },
        "en": {
            "title": "Setting up your school",
            "excerpt": "School details, operating hours and theory classes — all under Settings in the portal.",
            "html":
                sec("Where to configure", "<p>In the school portal (<b>/escola</b>), open <b>School settings</b>. There you manage:</p>"
                    + bullets(
                        "<b>General details</b> — name, email, phone, address, tax number, main contact.",
                        "<b>Operating hours</b> — the periods the school is open, per weekday.",
                        "<b>Theory classes</b> — weekly schedules with instructor, room and topic.",
                    ))
                + sec("Map location", "<p>If you fill in latitude and longitude, the school's public page shows a map — helps new students find you.</p>"),
        },
    },
    {
        "slug": "personalizar-identidade", "cat": "escolas-de-conducao",
        "pt": {
            "title": "Personalizar a identidade visual",
            "excerpt": "Logótipo e imagem de capa aparecem na página pública da escola e no login dos alunos.",
            "html":
                sec("Logótipo e capa", "<p>Em <b>Definições da escola</b> podes carregar:</p>"
                    + bullets(
                        "<b>Logótipo</b> — aparece na página da escola, no portal e no login personalizado dos alunos (formato quadrado, PNG ou JPG).",
                        "<b>Imagem de capa</b> — foto de destaque no topo da página pública da escola.",
                    ))
                + "<p>A página pública da escola fica em <code>escola-carta.pt/teu-slug</code> — partilha-a com os alunos para se registarem já associados.</p>",
        },
        "en": {
            "title": "Customising your branding",
            "excerpt": "Logo and cover image appear on the school's public page and on the students' login.",
            "html":
                sec("Logo and cover", "<p>Under <b>School settings</b> you can upload:</p>"
                    + bullets(
                        "<b>Logo</b> — shown on the school page, the portal and the students' branded login (square format, PNG or JPG).",
                        "<b>Cover image</b> — a header photo at the top of the school's public page.",
                    ))
                + "<p>Your public page lives at <code>escola-carta.pt/your-slug</code> — share it with students so they sign up already linked to you.</p>",
        },
    },
    {
        "slug": "gerir-instrutores", "cat": "escolas-de-conducao",
        "pt": {
            "title": "Como gerir instrutores",
            "excerpt": "Cria contas de instrutor, atribui alunos e gere quem tem acesso.",
            "html":
                sec("Criar contas", "<p>Em <b>/escola/instrutores</b> crias a conta com nome, email e palavra-passe — ou envias um <b>convite de instrutor</b> em /escola/convites e a pessoa regista-se sozinha.</p>")
                + sec("Atribuir alunos", "<p>Na ficha de cada aluno (<b>/escola/alunos</b>) escolhes o instrutor responsável — é esse instrutor que acompanha o progresso e pode criar testes dirigidos.</p>")
                + sec("Desativar acessos", "<p>Podes desativar um instrutor sem apagar a conta — o histórico preserva-se e podes reativar quando quiseres.</p>"),
        },
        "en": {
            "title": "Managing instructors",
            "excerpt": "Create instructor accounts, assign students and manage who has access.",
            "html":
                sec("Creating accounts", "<p>Under <b>/escola/instrutores</b> you create the account with name, email and password — or send an <b>instructor invite</b> from /escola/convites and the person self-registers.</p>")
                + sec("Assigning students", "<p>On each student's profile (<b>/escola/alunos</b>) you pick the responsible instructor — that's who tracks their progress and can create targeted tests.</p>")
                + sec("Deactivating access", "<p>You can deactivate an instructor without deleting the account — history is preserved and you can reactivate anytime.</p>"),
        },
    },
    {
        "slug": "convidar-alunos", "cat": "escolas-de-conducao",
        "pt": {
            "title": "Como convidar alunos",
            "excerpt": "Convites por email ou a página pública da escola — os alunos ficam associados automaticamente.",
            "html":
                sec("Duas vias", bullets(
                    "<b>Página pública</b> — o aluno regista-se em escola-carta.pt/teu-slug e fica associado de imediato.",
                    "<b>Convite por email</b> — em <b>/escola/convites</b> geras um convite com email e nome; o aluno recebe o link e cria a conta associada.",
                ))
                + sec("Gerir convites", "<p>Na mesma página vês convites pendentes, usados e expirados — podes revogar ou regenerar um convite (novo código/link) a qualquer momento.</p>"),
        },
        "en": {
            "title": "Inviting students",
            "excerpt": "Email invites or the school's public page — students get linked automatically.",
            "html":
                sec("Two paths", bullets(
                    "<b>Public page</b> — the student registers at escola-carta.pt/your-slug and is linked straight away.",
                    "<b>Email invite</b> — under <b>/escola/convites</b> you create an invite with email and name; the student gets the link and creates a linked account.",
                ))
                + sec("Managing invites", "<p>On the same page you see pending, used and expired invites — you can revoke or regenerate an invite (new code/link) anytime.</p>"),
        },
    },
    {
        "slug": "registar-viaturas", "cat": "escolas-de-conducao",
        "pt": {
            "title": "Como registar e gerir viaturas",
            "excerpt": "A frota da escola fica em /escola/veiculos — automóveis, motociclos e outros veículos de formação.",
            "html":
                sec("Registar uma viatura", steps(
                    "Abre <b>Viaturas</b> no menu do portal da escola.",
                    "Preenche tipo (automóvel/motociclo/outro), marca, modelo e matrícula — os campos obrigatórios.",
                    "Opcionalmente: ano, combustível, transmissão, categoria de formação, cor, fotografia e notas (seguro, revisão…).",
                ))
                + sec("Categoria de formação", "<p>Cada viatura tem uma categoria (B, A, A1, A2…). Só podes registar viaturas das categorias que a escola tem autorizadas — para ativar uma nova categoria, contacta a administração da plataforma.</p>")
                + sec("Estados", bullets(
                    "<b>Ativa</b> — disponível para aulas.",
                    "<b>Manutenção</b> — temporariamente fora de serviço.",
                    "<b>Inativa</b> — retirada; só viaturas inativas podem ser removidas, para preservar o histórico.",
                )),
        },
        "en": {
            "title": "Registering and managing vehicles",
            "excerpt": "The school fleet lives at /escola/veiculos — cars, motorcycles and other training vehicles.",
            "html":
                sec("Registering a vehicle", steps(
                    "Open <b>Vehicles</b> in the school portal menu.",
                    "Fill in type (car/motorcycle/other), brand, model and registration plate — the required fields.",
                    "Optionally: year, fuel, transmission, training category, colour, photo and notes (insurance, service…).",
                ))
                + sec("Training category", "<p>Each vehicle has a category (B, A, A1, A2…). You can only register vehicles in categories the school is authorised for — to enable a new category, contact the platform administration.</p>")
                + sec("Statuses", bullets(
                    "<b>Active</b> — available for lessons.",
                    "<b>Maintenance</b> — temporarily out of service.",
                    "<b>Inactive</b> — retired; only inactive vehicles can be deleted, to preserve history.",
                )),
        },
    },
    {
        "slug": "acompanhar-desempenho-escola", "cat": "escolas-de-conducao",
        "pt": {
            "title": "Acompanhar o desempenho dos alunos",
            "excerpt": "Dashboard, resultados e atividade — a visão global da escola sobre o estudo dos alunos.",
            "html":
                sec("As três vistas", bullets(
                    "<b>Visão geral</b> (/escola/dashboard) — totais de alunos, atividade recente e indicadores.",
                    "<b>Resultados</b> (/escola/resultados) — testes dos alunos com pontuações e categorias.",
                    "<b>Atividade</b> (/escola/atividade) — registo cronológico do que acontece na escola.",
                ))
                + "<p>Na ficha de cada aluno vês o detalhe: testes, taxa de acerto, temas fracos e instrutor atribuído.</p>",
        },
        "en": {
            "title": "Tracking student performance",
            "excerpt": "Dashboard, results and activity — the school's global view of student study.",
            "html":
                sec("The three views", bullets(
                    "<b>Overview</b> (/escola/dashboard) — student totals, recent activity and indicators.",
                    "<b>Results</b> (/escola/resultados) — student tests with scores and categories.",
                    "<b>Activity</b> (/escola/atividade) — a chronological log of what happens in the school.",
                ))
                + "<p>On each student's profile you see the detail: tests, pass rate, weak topics and assigned instructor.</p>",
        },
    },
    # ---- Simulador 3D
    {
        "slug": "iniciar-simulador", "cat": "simulador-3d",
        "pt": {
            "title": "Como iniciar o simulador",
            "excerpt": "O Centro de Treino 3D treina condução real — estacionamento, trânsito e cenários.",
            "html":
                sec("Onde está", "<p>Abre <b>Centro de Treino</b> (<a href='" + APP + "/centro-de-treino'>/centro-de-treino</a>) e escolhe o modo. Há também o <a href='" + APP + "/simulador-estacionamento'>simulador de estacionamento</a> dedicado.</p>")
                + sec("Modos", bullets(
                    "<b>Guiado</b> — manobras passo a passo com instruções.",
                    "<b>Livre</b> — conduz livremente no cenário.",
                    "<b>Exame</b> — sequência de manobras avaliada, como num exame prático.",
                ))
                + "<p>As tuas sessões ficam registadas com as métricas reais da simulação (colisões, correções, tempo).</p>",
        },
        "en": {
            "title": "Starting the simulator",
            "excerpt": "The 3D Training Centre practices real driving — parking, traffic and scenarios.",
            "html":
                sec("Where it is", "<p>Open the <b>Training Centre</b> (<a href='" + APP + "/centro-de-treino'>/centro-de-treino</a>) and pick a mode. There's also a dedicated <a href='" + APP + "/simulador-estacionamento'>parking simulator</a>.</p>")
                + sec("Modes", bullets(
                    "<b>Guided</b> — step-by-step manoeuvres with instructions.",
                    "<b>Free</b> — drive freely in the scenario.",
                    "<b>Exam</b> — a graded sequence of manoeuvres, like a practical exam.",
                ))
                + "<p>Your sessions are recorded with real simulation metrics (collisions, corrections, time).</p>",
        },
    },
    {
        "slug": "controlos-simulador", "cat": "simulador-3d",
        "pt": {
            "title": "Controlos do simulador",
            "excerpt": "Teclado no desktop, controlos táteis no telemóvel — e as vistas de câmara disponíveis.",
            "html":
                sec("No telemóvel/tablet", "<p>Controlos táteis no ecrã: volante virtual, acelerador e travão. Vira o dispositivo na horizontal para mais espaço.</p>")
                + sec("No desktop", "<p>Usa as teclas de direção/setas para conduzir e a câmara alterna-se nos botões de vista.</p>")
                + sec("Vistas de câmara", "<p>O automóvel tem várias vistas (exterior, interior, capot…); o motociclo tem vistas próprias. Experimenta durante o modo livre.</p>"),
        },
        "en": {
            "title": "Simulator controls",
            "excerpt": "Keyboard on desktop, touch controls on mobile — plus the available camera views.",
            "html":
                sec("On mobile/tablet", "<p>On-screen touch controls: virtual steering wheel, accelerator and brake. Rotate the device to landscape for more room.</p>")
                + sec("On desktop", "<p>Use the arrow keys to drive and switch cameras with the view buttons.</p>")
                + sec("Camera views", "<p>The car has several views (exterior, interior, bonnet…); the motorcycle has its own. Try them in free mode.</p>"),
        },
    },
    {
        "slug": "resolucao-problemas-simulador", "cat": "simulador-3d",
        "pt": {
            "title": "Resolução de problemas do simulador",
            "excerpt": "Simulador lento ou não carrega? Passos rápidos para o voltar a pôr a funcionar.",
            "html":
                sec("Se o simulador não carrega ou está lento", steps(
                    "Fecha outras abas e apps — o 3D usa bastante memória.",
                    "Atualiza o browser (Chrome, Safari ou Firefox recentes).",
                    "Em mobile, liga a Wi-Fi e vira para horizontal.",
                    "Limpa a cache se o problema persistir e volta a entrar.",
                ))
                + "<p>O simulador corre melhor em dispositivos recentes. Se continuar lento, usa o <b>simulador de estacionamento</b> — é mais leve.</p>",
        },
        "en": {
            "title": "Simulator troubleshooting",
            "excerpt": "Simulator slow or not loading? Quick steps to get it working again.",
            "html":
                sec("If the simulator won't load or is slow", steps(
                    "Close other tabs and apps — 3D uses a lot of memory.",
                    "Update your browser (recent Chrome, Safari or Firefox).",
                    "On mobile, use Wi-Fi and rotate to landscape.",
                    "Clear the cache if it persists and sign back in.",
                ))
                + "<p>The simulator runs best on recent devices. If it stays slow, use the <b>parking simulator</b> — it's lighter.</p>",
        },
    },
    # ---- Conta e Suporte
    {
        "slug": "recuperar-palavra-passe", "cat": "conta-e-suporte",
        "pt": {
            "title": "Recuperar a palavra-passe",
            "excerpt": "Esqueceste-te da palavra-passe? Recebe um link de recuperação por email.",
            "html":
                steps(
                    f"Abre <a href='{APP}/entrar'>{APP}/entrar</a>.",
                    "Toca em <b>Recuperar acesso</b> no formulário.",
                    "Introduz o teu email — recebes um link para definir uma nova palavra-passe.",
                    "Segue o link do email e escolhe a nova palavra-passe (mínimo 8 caracteres).",
                )
                + "<p>Se o email não chegar, verifica o spam. Continuas sem acesso? Contacta o suporte.</p>",
        },
        "en": {
            "title": "Recovering your password",
            "excerpt": "Forgot your password? Get a recovery link by email.",
            "html":
                steps(
                    f"Open <a href='{APP}/entrar'>{APP}/entrar</a>.",
                    "Tap <b>Recover access</b> on the form.",
                    "Enter your email — you'll receive a link to set a new password.",
                    "Follow the email link and choose a new password (minimum 8 characters).",
                )
                + "<p>If the email doesn't arrive, check spam. Still locked out? Contact support.</p>",
        },
    },
    {
        "slug": "gerir-perfil", "cat": "conta-e-suporte",
        "pt": {
            "title": "Gerir o teu perfil",
            "excerpt": "Nome, fotografia, palavra-passe e preferências da conta.",
            "html":
                "<p>Em <b>Perfil</b> (<a href='" + APP + "/perfil'>/perfil</a>) podes atualizar o teu nome, fotografia e outros dados da conta, e alterar a palavra-passe.</p>"
                + "<p>A tua fotografia aparece nas áreas onde interages — escola, instrutor e mensagens.</p>",
        },
        "en": {
            "title": "Managing your profile",
            "excerpt": "Name, photo, password and account preferences.",
            "html":
                "<p>Under <b>Profile</b> (<a href='" + APP + "/perfil'>/perfil</a>) you can update your name, photo and other account details, and change your password.</p>"
                + "<p>Your photo shows wherever you interact — school, instructor and messages.</p>",
        },
    },
    {
        "slug": "privacidade-e-cookies", "cat": "conta-e-suporte",
        "pt": {
            "title": "Privacidade e cookies",
            "excerpt": "Como tratamos os teus dados e como gerir o consentimento de cookies.",
            "html":
                "<p>As políticas completas estão publicadas:</p>"
                + bullets(
                    f"<a href='{APP}/politica-de-privacidade'>Política de Privacidade</a> — que dados guardamos e porquê.",
                    f"<a href='{APP}/politica-de-cookies'>Política de Cookies</a> — cookies usados e finalidades.",
                )
                + "<p>Podes rever o teu consentimento de cookies a qualquer momento através da opção <b>Gerir cookies</b> no rodapé do site.</p>",
        },
        "en": {
            "title": "Privacy and cookies",
            "excerpt": "How we handle your data and how to manage cookie consent.",
            "html":
                "<p>The full policies are published:</p>"
                + bullets(
                    f"<a href='{APP}/politica-de-privacidade'>Privacy Policy</a> — what data we store and why.",
                    f"<a href='{APP}/politica-de-cookies'>Cookie Policy</a> — the cookies we use and their purposes.",
                )
                + "<p>You can review your cookie consent anytime through <b>Manage cookies</b> in the site footer.</p>",
        },
    },
    {
        "slug": "contactar-suporte", "cat": "conta-e-suporte",
        "pt": {
            "title": "Contactar o suporte",
            "excerpt": "Dúvidas que estes artigos não resolvem? Fala connosco.",
            "html":
                bullets(
                    "<b>Instrutor Virtual</b> — o assistente na app responde a dúvidas de estudo e da plataforma.",
                    f"<b>Email</b> — <a href='mailto:info@escola-carta.pt'>info@escola-carta.pt</a> para problemas de conta, acesso ou faturação.",
                    "<b>Alunos de escola</b> — para questões de aulas, instrutores e agenda, fala primeiro com a tua escola.",
                )
                + "<p>Ao reportar um problema, indica o que estavas a fazer e o que aconteceu — ajuda-nos a resolver mais depressa.</p>",
        },
        "en": {
            "title": "Contacting support",
            "excerpt": "Questions these articles don't answer? Talk to us.",
            "html":
                bullets(
                    "<b>Virtual Instructor</b> — the in-app assistant answers study and platform questions.",
                    f"<b>Email</b> — <a href='mailto:info@escola-carta.pt'>info@escola-carta.pt</a> for account, access or billing issues.",
                    "<b>School students</b> — for lessons, instructors and scheduling, talk to your school first.",
                )
                + "<p>When reporting a problem, tell us what you were doing and what happened — it helps us fix it faster.</p>",
        },
    },
    # ---- Novidades / Product Updates
    {
        "slug": "categoria-a-motociclos", "cat": "novidades",
        "pt": {
            "title": "Novo: testes de Categoria A (motociclos)",
            "excerpt": "A plataforma passou a suportar testes de motociclo — em expansão, com o banco de perguntas a crescer.",
            "html":
                "<p><b>Versão:</b> expansão de categorias · <b>Estado:</b> em crescimento</p>"
                + sec("O que é", "<p>Além da Categoria B (automóveis), podes agora fazer testes de <b>Categoria A — motociclos</b>. O seletor de categoria aparece no topo de /testes.</p>")
                + sec("O que está incluído", bullets(
                    "Perguntas específicas de motociclos validadas, mais as regras gerais de trânsito comuns.",
                    "Exame simulado e todos os modos de treino na nova categoria.",
                    "Resultados e estatísticas guardam a categoria de cada teste.",
                ))
                + sec("Para escolas", "<p>As escolas veem apenas as categorias autorizadas — a administração da plataforma ativa a Categoria A por escola. O banco de perguntas específico continua a crescer com novas validações.</p>"),
        },
        "en": {
            "title": "New: Category A tests (motorcycles)",
            "excerpt": "The platform now supports motorcycle tests — expanding, with the question bank growing.",
            "html":
                "<p><b>Version:</b> category expansion · <b>Status:</b> growing</p>"
                + sec("What it is", "<p>Besides Category B (cars), you can now take <b>Category A — motorcycle</b> tests. The category selector sits at the top of /testes.</p>")
                + sec("What's included", bullets(
                    "Validated motorcycle-specific questions plus shared general traffic rules.",
                    "Mock exam and every training mode in the new category.",
                    "Results and statistics store each test's category.",
                ))
                + sec("For schools", "<p>Schools only see authorised categories — the platform administration enables Category A per school. The dedicated question bank keeps growing with new validations.</p>"),
        },
    },
    {
        "slug": "gestao-de-viaturas", "cat": "novidades",
        "pt": {
            "title": "Novo: gestão de viaturas para escolas",
            "excerpt": "Cada escola regista e gere a sua frota de formação — automóveis, motociclos e outros.",
            "html":
                "<p><b>Versão:</b> portal da escola · <b>Disponível para:</b> gestores de escola</p>"
                + sec("O que é", "<p>Nova secção <b>Viaturas</b> no portal da escola (/escola/veiculos) para registar os veículos usados nas aulas práticas.</p>")
                + sec("O que permite", bullets(
                    "Registar automóveis, motociclos e outros veículos com matrícula, marca, modelo e detalhes.",
                    "Associar cada viatura a uma categoria de formação (B, A, A1, A2…).",
                    "Gerir o estado: ativa, em manutenção, inativa — com fotografia e notas.",
                ))
                + "<p>Base para futuras integrações: atribuição de viaturas a aulas práticas e histórico de utilização.</p>",
        },
        "en": {
            "title": "New: vehicle management for schools",
            "excerpt": "Each school registers and manages its training fleet — cars, motorcycles and more.",
            "html":
                "<p><b>Version:</b> school portal · <b>Available to:</b> school managers</p>"
                + sec("What it is", "<p>A new <b>Vehicles</b> section in the school portal (/escola/veiculos) to register the vehicles used in practical lessons.</p>")
                + sec("What it does", bullets(
                    "Register cars, motorcycles and other vehicles with plate, brand, model and details.",
                    "Link each vehicle to a training category (B, A, A1, A2…).",
                    "Manage status: active, maintenance, inactive — with photo and notes.",
                ))
                + "<p>Foundation for future integrations: assigning vehicles to practical lessons and usage history.</p>",
        },
    },
]


def upsert(coll, query, doc):
    res = coll.update_one(query, {"$set": doc, "$setOnInsert": {"created_at": doc["updated_at"]}}, upsert=True)
    return "created" if res.upserted_id else "updated"


def main() -> None:
    mongo_url = os.environ.get("MONGODB_URL", "mongodb://localhost:27017")
    db_name = os.environ.get("MONGODB_DB", "sitechat")
    db = MongoClient(mongo_url)[db_name]
    now = datetime.now(timezone.utc)

    # ---- site config: expose both locales + portal copy
    db.sites.update_one(
        {"site_id": SITE_ID},
        {"$set": {
            "config.help_center.locales": ["pt", "en"],
            "config.help_center.default_locale": "pt",
            "config.help_center.portal_name": "Escola Carta",
            "config.help_center.portal_title": "Escola Carta | Centro de Ajuda",
            "config.help_center.header_text": "Centro de Ajuda",
            "config.help_center.home_page_link": APP,
            "config.help_center.slug": "escola-carta",
            "config.help_center.enabled": True,
            "updated_at": now,
        }},
    )
    print("site config: locales pt+en, portal titles set")

    # ---- categories
    for cat in CATEGORIES:
        for locale in ("pt", "en"):
            c = cat[locale]
            doc = {
                "site_id": SITE_ID, "slug": cat["slug"], "name": c["name"],
                "locale": locale, "icon": cat.get("icon"), "icon_url": None,
                "description": c["description"], "updated_at": now,
            }
            r = upsert(db.help_categories, {"site_id": SITE_ID, "slug": cat["slug"], "locale": locale}, doc)
            print(f"  cat [{locale}] {cat['slug']}: {r}")

    # ---- articles
    for art in ARTICLES:
        for locale in ("pt", "en"):
            a = art[locale]
            doc = {
                "site_id": SITE_ID, "slug": art["slug"], "title": a["title"],
                "locale": locale, "category_slug": art["cat"],
                "content_html": a["html"], "excerpt": a["excerpt"],
                "url": None, "updated_at": now,
            }
            r = upsert(db.help_articles, {"site_id": SITE_ID, "slug": art["slug"], "locale": locale}, doc)
            print(f"  art [{locale}] {art['slug']}: {r}")

    # ---- refresh counts
    pipeline = [{"$match": {"site_id": SITE_ID}}, {"$group": {"_id": {"slug": "$category_slug", "locale": "$locale"}, "n": {"$sum": 1}}}]
    counts = {(d["_id"]["slug"], d["_id"].get("locale")): d["n"] for d in db.help_articles.aggregate(pipeline)}
    for cat in db.help_categories.find({"site_id": SITE_ID}):
        n = counts.get((cat.get("slug"), cat.get("locale")), counts.get((cat.get("slug"), "pt"), 0))
        if cat.get("article_count") != n:
            db.help_categories.update_one({"_id": cat["_id"]}, {"$set": {"article_count": n}})

    total_c = db.help_categories.count_documents({"site_id": SITE_ID})
    total_a = db.help_articles.count_documents({"site_id": SITE_ID})
    print(f"done: {total_c} categories, {total_a} articles @ {mongo_url}/{db_name}")


if __name__ == "__main__":
    main()
