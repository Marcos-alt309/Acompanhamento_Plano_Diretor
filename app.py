import os
import re
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta
from functools import wraps

from flask import (Flask, flash, g, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

# Confiruração 
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "acompanhamento_plano_diretor_metas")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # Limite de upload de arquivo (2 MB)

PASTA_BASE = os.path.dirname(os.path.abspath(__file__))
CAMINHO_BANCO = os.path.join(PASTA_BASE, "database.db")
CAMINHO_SCHEMA = os.path.join(PASTA_BASE, "schema.sql")
PASTA_UPLOADS = os.path.join(PASTA_BASE, "static", "uploads")

EXTENSOES_IMAGEM = { "png", "jpg", "jpeg", "webp"}

STATUS_OPCOES = ["Não iniciada", "Em andamento", "Atenção"]

NOMES_PAPEIS = {
    "superadmin":"Administrador da plataforma",
    "admin_municipio": "Administrador do municipio",
    "secretaria": "Gestor de secretaria",
}

SITUACOES = {
    "concluida": "Concluída",
    "andamento": "Em andamento",
    "atencao": "Atenção",
    "atrasada": "Atrasada",
    'nao_iniciada': "Não iniciada"
}

DIAS_SEM_ATUALIZACAO = 60  # Número de dias para considerar uma meta como "atrasada" sem atualização
ANOS_PADRAO_PLANO = 10
MAX_ANOS_PLANO = 15

TIPOS = {
    "continua": "Período Contínuo",
    "recorrente": "Recorrente",
}

MAX_INTERVALO = 5

ORIGENS = {
    "plano": "Prevista no Diretor",
    "complementar": "Complementar",
}

# BANCO DE DADOS
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(CAMINHO_BANCO)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")  # Ativa a verificação
    return g.db

@app.teardown_appcontext
def fechar_db(erro=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        migrar_banco(db)
        with open(CAMINHO_SCHEMA, "r", encoding="utf-8") as arquivo:
            db.executescript(arquivo.read())
        db.commit()

def colunas_da_tabela(db, tabela):
    return {linha[1] for linha in db.execute(f"PRAGMA table_info({tabela})")}

def migrar_banco(db):
    ano = datetime.now().year

    # Vigencia
    colunas = colunas_da_tabela(db, "municiipios")
    if colunas and "plano_ano_inicio" not in colunas:
        db.execute(f"ALTER TABLE municipios ADD COLUMN plano_ano_inicio INTEGER NOT  NULL DEFAULT {ano}")
        db.execute(f"ALTER TABLE municipios ADD COLUMN plano_ano_fim INTEGER NOT NULL DEFAULT {ano + ANOS_PADRAO_PLANO - 1}")

    # Periodo, origem e retiradas
    colunas = colunas_da_tabela(db, "metas")
    if colunas and "ano_inicio" not in colunas:
        novas = [
            f"ano_inicio INTEGER NOT NULL DEFAULT {ano}",
            f"ano_fim INTEGER NOT NULL DEFAULT {ano}",
            "origem TEXT NOT NULL DEFAULT 'plano'",
            "criado_por INTEGER",
            "criado_em TEXT",
            "retirada_ano INTEGER",
            "retirada_motivo TEXT",
            "retirada_em TEXT",
            "retirada_por INTEGER"
        ]
        for coluna in novas:
            db.execute(f"ALTER TABLE metas ADD COLUMN {coluna}")
            db.execute("""
                UPDATE metas
                SET ano_fim = MAX(ano_inicio, CAST(substr(prazo, 1, 4) AS INTEGER))
                WHERE prazo IS NOT NULL AND prazo != ''
            """)

    # Tipo de programação e intervalo
    colunas = colunas_da_tabela(db, "metas")
    if colunas and "tipo" not in colunas:
        db.execute("ALTER TABLE metas ADD COLUMN tipo TEXT NOT NULL DEFAULT 'continua'")
        db.execute("ALTER TABLE metas ADD COLUMN intervalo INTEGER NOT NULL DEFAULT 1")

# Funções auxiliares

def hoje_iso():
    return date.today().isoformat()

def gerar_slug(texto):
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore"). decode()
    texto = re.sub(r"[^a-zA-Z0-9]+", "-", texto).strip("-").lower()
    return texto or "municipio"

def converter_valor(texto):
    texto = (texto or "").strip().replace("R$", "").replace(" ", "")
    if not texto:
        return 0.0
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        valor = float(texto)
    except ValueError:
        return None
    return valor if valor >= 0 else None

def cor_valida(cor):
    return bool(re.match(r"^#[0-9a-fA-F]{6}$", cor or ""))

def anos_do_plano(municipio):
    return list(range(municipio["plano_ano_inicio"], municipio["plano_ano_fim"] + 1))

def ano_escolhido(municipio):
    ano = request.args.get("ano", date.today().year, type=int)
    if municipio is None:
        return ano
    return min(max(ano, municipio["plano_ano_inicio"]), municipio["plano_ano_fim"])

def anos_da_meta(meta):
    passo = meta["intervalo"] if meta["tipo"] == "recorrente" else 1
    return list(range(meta["ano_inicio"], meta["ano_fim"] + 1, passo))

def eh_ano_programado(meta, ano):
    if not meta["ano_inicio"] <= ano <= meta["ano_fim"]:
        return False
    if meta["tipo"] == "recorrente":
        return(ano -meta["ano_inicio"]) % meta["intervalo"] == 0
    return True

@app.template_filter("periodo")
def texto_periodo(meta):
    inicio, fim = meta["ano_inicio"], meta["ano_fim"]
    if meta["tipo"] == "recorrente":
        if meta["intervalo"] == 1:
            return f"todo ano, {inicio}-{fim}"
        anos = anos_da_meta(meta)
        return f"a cada {meta['intervalo']} anos: " + ", ".join(str(a) for a in anos)
    return str(inicio) if inicio == fim else f"{inicio}-{fim}"

@app.template_filter("periodo_curto")
def texto_periodo_curto(meta):
    if meta["tipo"] == "recorrente":
        return "todo ano" if meta["intervalo"] == 1 else f"a cada {meta['intervalo']} anos"
    return texto_periodo(meta)

app.jinja_env.globals["anos_da_meta"] = anos_da_meta
app.jinja_env.globals["eh_ano_programado"] = eh_ano_programado

def ler_inteiro(texto):
    try:
        return int(texto)
    except (TypeError, ValueError):
        return None

def calcular_situacao(meta, hoje, ano=None):
    if meta["progresso"] >= 100:
        return "concluida"
    if meta["prazo"] and meta["prazo"] < hoje:
        return "atrasada"
    if ano is not None and meta["tipo"] == "continua" and meta["ano_fim"] < ano:
        return "atrasada"
    if meta ["status"] == "Atenção":
        return "atencao"
    if meta["progresso"] > 0 or meta["status"] == "Em andamento":
        return "andamento"
    return "nao_iniciada"

@app.template_filter("moeda")
def filtro_moeda(valor):
    valor = valor or 0
    texto = f"{valor:,.2f}"
    texto = texto.replace(",","X").replace(".",",").replace("X",".")
    return f"R$ {texto}"

@app.template_filter("moeda_curta")
def filtro_moeda_curta(valor):
    valor = valor or 0
    if valor >= 1_000_000:
        return "R$" + f"{valor / 1_000_000:.2f}".replace(".",",") + "mi"
    if valor >= 1_000:
        return f"R$ {valor / 1_000:.0f} mil"
    return filtro_moeda(valor)

@app.template_filter("data_br")
def filtro_data_br(valor):
    if not valor:
        return " "
    try:
        return datetime.fromisoformat(str(valor)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return valor

#USUARIO E MUNICIPIO
def get_usuario_atual():
    if "usuario" in g:
        return g.usuario

    g.usuario = None
    usuario_id = session.get("usuario_id")
    if usuario_id:
        g.usuario = get_db(). execute(
            """
            SELECT u.*, s.nome AS secretaria_nome, s.sigla AS secretaria_sigla
            FROM usuarios u
            LEFT JOIN secretarias s ON s.id = u.secretaria_id
            LEFT JOIN municipios mu ON mu.id = u.municipio_id
            WHERE u.id = ?
                AND u.ativo = 1
                AND (u.papel = 'superadmin' OR mu.ativo = 1)
            """,
            (usuario_id,),
        ) .fetchone()
        return g.usuario

def municipio_em_foco_id(usuario):
    if usuario is None:
        return None
    if usuario["papel"] == "superadmin":
        return session.get("municipio_selecionado")
    return usuario["municipio_id"]

def get_municipio(municipio_id):
    if not municipio_id:
        return None
    return get_db() .execute(
        "SELECT * FROM municipios WHERE id = ?" , (municipio_id, )
    ) .fetchone()

@app.context_processor
def dados_para_todos_os_templates():
    usuario =get_usuario_atual()
    municipios_para_selecao = []
    if usuario and usuario["papel"] == "superadmin":
        municipios_para_selecao = get_db () .execute(
            "SELECT id, nome, uf FROM municipios ORDER BY nome"
        ) .fetchall()
    return {
        "usuario_atual": usuario,
        "municipio_atual": get_municipio(municipio_em_foco_id(usuario)),
        "municipios_para_selecao": municipios_para_selecao,
        "ano_atual": date.today() .year,
        "NOMES_PAPEIS": NOMES_PAPEIS,
        "SITUACOES": SITUACOES,
        "ORIGENS": ORIGENS,
        "TIPOS": TIPOS,
        "MAX_INTERVALO": MAX_INTERVALO,
    }

# PERMISSÕES
def login_obrigatorio(funcao):
    @wraps(funcao)
    def interna(*args, **Kwargs):
        if not get_usuario_atual():
            session.clear()
            flash("Faça login para continuar", "erro")
            return redirect(url_for("login"))
        return funcao(*args, **Kwargs)
    return interna

def papel_obrigatorio(*papeis):
    def decorador(funcao):
        @wraps(funcao)
        def interna(*args, **kwargs):
            usuario = get_usuario_atual()
            if not usuario:
                flash("Faça login para continuar", "erro")
                return redirect(url_for("login"))
            if usuario["papel"] not in papeis:
                flash("Você não tem permissão para acessar essa página", "erro")
                return redirect(url_for("painel"))
            return funcao(*args, **kwargs)
        return interna
    return decorador

def municipio_obrigatorio(funcao):
    @wraps(funcao)
    def interna(*args, **kwargs):
        if not municipio_em_foco_id(get_usuario_atual()):
            flash("Escolha um município no seletor para continuar", "erro")
            return redirect(url_for("plataforma"))
        return funcao(*args, **kwargs)
    return interna

def carregar_meta_com_acesso(meta_id):
    usuario = get_usuario_atual()
    meta = get_db() .execute(
        """
        SELECT m.*, s.nome AS secretaria_nome, s.sigla AS secretaria_sigla
        FROM metas m JOIN secretarias s ON s.id = m.secretaria_id
        WHERE m.id = ?
        """,
        (meta_id,),
    ) .fetchone()
    if meta is None or usuario is None:
        return None
    if usuario["papel"] == "superadmin":
        return meta
    if usuario["papel"] == "admin_municipio" and meta["municipio_id"] == usuario["municipio_id"]:
        return meta
    if usuario["papel"] == "secretaria" and meta["secretaria_id"] == usuario["secretaria_id"]:
        return meta
    return None

def secretaria_do_municipio(secretaria_id, municipio_id):
    return get_db() .execute(
        "SELECT * FROM secretarias WHERE id = ? AND municipio_id = ?",
        (secretaria_id, municipio_id),
    ) .fetchone()

# CONSULTAS DAS METAS E INDICADORES
def filtro_escopo(usuario):
    if usuario["papel"] == "secretaria":
        return "AND m.secretaria_id = ?", [usuario["secretaria_id"]]
    municipio_id = municipio_em_foco_id(usuario)
    if municipio_id:
        return " AND m.municipio_id = ?", [municipio_id]
    return "", []

def consultar_metas(ano, escopo_sql = "", escopo_parametros=(), incluir_fora_do_ano=False):
    linhas = get_db() .execute(
        f"""
        SELECT m.*,
            s.nome AS secretaria_nome,
            s.sigla AS secretaria_sigla,
            a.id AS acompanhamento_id,
            CASE WHEN m.tipo = 'recorrente' THEN COALESCE (a. progresso, 0)
                ELSE COALESCE(a. progresso, (
                    SELECT a2.progresso FROM acompanhamentos a2
                    WHERE a2.meta_id = m. id AND a2.ano < ?
                    ORDER BY a2.ano DESC LIMIT 1
                ), 0)
            END AS progresso,
            (SELECT a3.progresso FROM acompanhamentos a3
             WHERE a3.meta_id = m. id AND a3.ano < ?
             ORDER BY a3.ano DESC LIMIT 1)  AS progresso_ano_anterior,
             COALESCE(a.status, 'Não iniciada')  AS status,
             COALESCE(a.justificativa, '')  AS justificativa,
             a.previsao_conclusao,
             a.data_conclusao,
             COALESCE(a.valor_executado, 0)  AS valor_executado,
             a.atualizado_em
        FROM metas m
        JOIN secretarias s ON s.id = m.secretaria_id
        LEFT JOIN acompanhamentos a ON a.meta_id = m.id AND a.ano = ?
        WHERE 1 = 1 {escopo_sql}
        ORDER BY s.nome, m.codigo
        """,
        [ano, ano, ano, *escopo_parametros],
    ) .fetchall()

    hoje = hoje_iso()
    metas = []
    for linha in linhas:
        meta = dict(linha)
        anterior = meta["progresso_ano_anterior"] or 0
        meta["retirada"] = meta["retirada_ano"] is not None and meta["retirada_ano"] <= ano
        meta["programada_no_ano"] = eh_ano_programado(meta, ano)
        meta["herdada"] = (meta["tipo"] == "continua" and meta["ano_fim"] < ano and anterior < 100)
        meta["no_ano"] = (meta["ano_inicio"] <= ano and not meta["retirada"] and (meta["programada_no_ano"] or meta["herdada"]))
        if not incluir_fora_do_ano and not meta["no_ano"]:
            continue
        
        if meta["acompanhamento_id"] is None and meta["progresso"] > 0:
            meta["status"] = "Em andamento"
        meta["situacao"] = calcular_situacao(meta, hoje, ano)
        metas.append(meta)
    return metas

def consultar_retiradas(ano, escopo_sql="", escopo_parametros=()):
    return get_db() .execute(
        f"""
        SELECT m.*, s.nome AS secretaria_nome, s.sigla AS secretaria_sigla, u.nome AS retirada_por_nome
        FROM metas m
        JOIN secretarias s ON s.id = m.secretaria_id
        LEFT JOIN usuarios u ON u.id = m. retirada_por
        WHERE m.retirada_ano = ? {escopo_sql}
        ORDER BY s.nome, m.codigo
        """,
        [ano, *escopo_parametros],
    ) .fetchall()

def buscar_metas(usuario, ano, incluir_fora_do_ano=False):
    escopo_sql, escopo_parametros = filtro_escopo(usuario)
    return consultar_metas(ano, escopo_sql, escopo_parametros, incluir_fora_do_ano)

def aplicar_filtros(metas, secretaria_id=None, situacao="", busca=""):
    resultado = metas
    if secretaria_id:
        resultado = [m for m in resultado if m["secretaria_id"] == secretaria_id]
    if situacao:
        resultado = [m for m in resultado if m["situacao"] == situacao]
    if busca:
        termo = busca.lower()
        resultado = [m for m in resultado if termo in m ["codigo"] .lower() or termo in m["titulo"] .lower()]
    return resultado

def calcular_indicadores(metas):
    total = len(metas)
    previsto = sum(m["valor_previsto"] or 0 for m in metas)
    executado = sum(m["valor_executado"] or 0 for m in metas)
    return {
        "total": total,
        "media": round(sum(m["progresso"] for m in metas) / total) if total else 0,
        "executadas": sum(1 for m in metas if m["progresso"] == 100),
        "parciais": sum(1 for m in metas if 0 < m["progresso"] < 100),
        "nao_executadas": sum(1 for m in metas if m["progresso"] == 0),
        "atrasadas": sum(1 for m in metas if m["situacao"] == "atrasada"),
        "sem_lancamento": sum(1 for m in metas if not m["atualizado_em"]),
        "complementares": sum(1 for m in metas if m["origem"] == "complementar"),
        "herdadas": sum(1 for m in metas if m.get("herdada")),
        "valor_previsto": previsto,
        "valor_executado": executado,
        "percentual_financeiro": round(executado / previsto * 100) if previsto else 0,
    }

def agrupar_por_secretaria(metas):
    grupos = {}
    for meta in metas:
        grupo = grupos.setdefault(meta["secretaria_id"], {
            "id": meta["secretaria_id"],
            "nome": meta["secretaria_nome"],
            "sigla": meta["secretaria_sigla"],
            "metas": [],
        })
        grupo ["metas"] .append(meta)
    resultado = []
    for grupo in grupos.values():
        grupo["indicadores"] = calcular_indicadores(grupo["metas"])
        resultado .append(grupo)
    
    resultado.sort(key=lambda grupo: grupo["indicadores"]["media"])
    return resultado

def montar_alertas(metas):
    hoje = date.today()
    daqui_30_dias = (hoje + timedelta(days=30)) .isoformat()
    limite_parada = (hoje - timedelta(days=DIAS_SEM_ATUALIZACAO)) .isoformat()

    alertas = []
    for meta in metas:
        if meta["progresso"] == 100:
            continue
        if meta.get("herdada"):
            alertas.append({"meta": meta, "tipo": "atrasada", "texto": f"Programa até {meta['ano_fim']} e não concluída"})
        elif meta["situacao"] == "atrasada":
            alertas.append({"meta": meta, "tipo": "atrasada", "texto": f"Prazo vencido em {filtro_data_br(meta['prazo'])}"})
        elif meta["prazo"] and meta["prazo"] <= daqui_30_dias:
            alertas.append({"meta": meta, "tipo": "prazo", "texto": f"Prazo em {filtro_data_br(meta['prazo'])}"})
        elif not meta["atualizado_em"]:
            alertas.append({"meta": meta, "tipo": "sem_atualizacao", "texto": "Sem lançamento neste ano"})
        elif meta["atualizado_em"][:10] < limite_parada:
            alertas.append({"meta": meta, "tipo": "sem_atualizacao", "texto": f"Sem atualização há mais de {DIAS_SEM_ATUALIZACAO} dias"})
    ordem = {"atrasada": 0, "prazo": 1, "sem_atualizacao": 2}
    alertas.sort(key=lambda alerta: ordem[alerta["tipo"]])
    return alertas

# PRIMEIRO ACESSO, LOGIN E LOGOUT
def existe_superadmin():
    return get_db().execute(
        "SELECT 1 FROM usuarios WHERE papel = 'superadmin' LIMIT 1"
    ).fetchone () is not None

# Cria o administrador master no primeiro acesso
@app.route("/primeiro-acesso", methods=["GET", "POST"])
def primeiro_acesso():
    if existe_superadmin():
        return redirect(url_for("login"))
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        email=request.form.get("email", "").strip() .lower()
        senha = request.form.get("senha", "")

        if not nome or not email or len(senha) < 8:
            flash("Preencha todos os campos. A senha precisa ter pelo menos 8 caracteres", "erro")
            return redirect(url_for("primeiro_acesso"))

        db = get_db()
        db.execute(
            "INSERT INTO usuarios (nome, email, senha_hash, papel) VALUES (?, ?, ?, 'superadmin')", (nome, email, generate_password_hash(senha)),
        )
        db.commit()
        flash("Administrador da plataforma criado. Faça login", "sucesso")
        return redirect(url_for("login"))

    return render_template("primeiro_acesso.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if not existe_superadmin():
        return redirect(url_for("primeiro_acesso"))
    if request.method == "POST":
        email = request.form.get("email", "") .strip() .lower()
        senha = request.form.get("senha", "")
        usuario = get_db() .execute(
            """
            SELECT u.*, mu.ativo AS municipio_ativo
            FROM usuarios u LEFT JOIN municipios mu ON mu.id = u.municipio_id
            WHERE u.email = ?
            """,
            (email,),
        ) .fetchone()

        if usuario and check_password_hash(usuario["senha_hash"], senha):
            if not usuario["ativo"]:
                flash("Seu usuário está desativado. Procure o Administrador.", "erro")
            elif usuario["papel"] !="superadmin" and not usuario["municipio_ativo"]:
                flash("O acesso deste municipio está suspenso", "erro")
            else:
                session.clear()
                session["usuario_id"] = usuario["id"]
                if usuario["papel"] == "superadmin":
                    return redirect(url_for("plataforma"))
                return redirect(url_for("painel"))
        else:
            flash("E-mail ou senha incorretos", "erro")

    return render_template("login.html")

@app.route("/sair")
def sair():
    session.clear()
    flash("Você saiu do sistema", "sucesso")
    return redirect(url_for("login"))

#PAINEL
@app.route("/")
@login_obrigatorio
def painel():
    usuario = get_usuario_atual()

#superadmin
    if usuario["papel"] == "superadmin" and not municipio_em_foco_id(usuario):
        return redirect(url_for("plataforma"))

    municipio = get_municipio(municipio_em_foco_id(usuario))
    ano = ano_escolhido(municipio)
    secretaria_filtro = request.args.get("secretaria_id", type=int)
    situacao_filtro = request.args.get("situacao", "")
    busca = request.args.get("busca", "").strip()

    todas_as_metas = buscar_metas(usuario, ano)
    indicadores = calcular_indicadores(todas_as_metas)
    metas_filtradas = aplicar_filtros(todas_as_metas, secretaria_filtro, situacao_filtro, busca)

    contexto = {
        "ano": ano,
        "anos": anos_do_plano(municipio), 
        "indicadores": indicadores,
        "metas": metas_filtradas,
        "alertas": montar_alertas(todas_as_metas)[:8],
        "filtros": {"secretaria_id": secretaria_filtro, "situacao": situacao_filtro, "busca": busca},
    }

    if usuario["papel"] == "secretaria":
        metas_municipio = consultar_metas(ano, " AND m.municipio_id = ?", [usuario["municipio_id"]])
        contexto["media_municipio"] = calcular_indicadores(metas_municipio)["media"]
        prazos_futuros = sorted(m["prazo"] for m in todas_as_metas if m["prazo"] and m["prazo"] >= hoje_iso() and m["progresso"] < 100)
        contexto["proximo_prazo"] = prazos_futuros[0] if prazos_futuros else None

    else:
        contexto["por_secretaria"] = agrupar_por_secretaria(todas_as_metas)

    return render_template("painel.html", **contexto)

#ATUALIZACAO DE METAS
@app.route("/meta/<int:meta_id>", methods=["GET", "POST"])
@login_obrigatorio
def atualizar_meta(meta_id):
    usuario = get_usuario_atual()

    meta = carregar_meta_com_acesso(meta_id)
    if meta is None:
        flash("Meta não encontrada ou sem permissão de acesso", "erro")
        return redirect(url_for("painel"))

    municipio = get_municipio(meta["municipio_id"])
    ano = ano_escolhido(municipio)

    if ano < meta["ano_inicio"]:
        flash(f"A meta {meta['codigo']} só começa em {meta['ano_inicio']}", "erro")
        return redirect(url_for("atualizar_meta", meta_id=meta_id, ano=meta["ano_inicio"]))

    if meta["tipo"] == "recorrente" and not eh_ano_programado(meta, ano):
        proximos = [a for a in anos_da_meta(meta) if a >= ano] or anos_da_meta(meta) [-1:]
        flash(f"A meta {meta['codigo']} não acontece em {ano}. Ela se repete em: "
              f"{', '.join(str(a) for a in anos_da_meta(meta))}.", "erro")
        return redirect(url_for("atualizar_meta", meta_id=meta_id, ano=proximos[0]))
    retirada = meta["retirada_ano"] is not None and ano >= meta["retirada_ano"]

    db = get_db()
    registro = db.execute(
        "SELECT * FROM acompanhamentos WHERE meta_id = ? AND ano = ?", (meta_id, ano)
    ) .fetchone()

    anterior = None
    if meta["tipo"] == "continua":
        anterior = db.execute(
            """
            SELECT * FROM acompanhamentos
            WHERE meta_id = ? AND ano < ?
            ORDER BY ano DESC LIMIT 1
            """,
            (meta_id, ano)
        ).fetchone()

    if request.method == "POST":
        if retirada:
            flash("Essa meta foi retirada do plano e nao recebe mais lançamentos", "erro")
            return redirect(url_for("atualizar_meta", meta_id=meta_id, ano=ano))

        progresso = request.form.get("progresso", type=int)
        status = request.form.get("status", "")
        justificativa = request.form.get("justificativa", "").strip()
        previsao = request.form.get("previsao_conclusao", "").strip() or None
        valor_executado = converter_valor(request.form.get("valor_executado"))

        erros = []
        if progresso is None or not 0 <= progresso <= 100:
            erros.append("O progresso deve estar entre 0 e 100")
        if valor_executado is None:
            erros.append("Valor executado inválido")
        if progresso is not None and progresso < 100:
            if status not in STATUS_OPCOES:
                erros.append("Escolha um status válido")
            if not justificativa:
                erros.append("A justificativa é obrigatória quando a meta não esta 100% executada")
            if 0 < progresso < 100 and not previsao:
                erros.append("Informe a previsão de conclusão para metas parcialmente executadas")
        if erros:
            for erro in erros:
                flash(erro, "erro")
            return redirect(url_for("atualizar_meta", meta_id=meta_id, ano=ano))

#REGRAS 
        data_conclusao = None
        if progresso == 100:
            status = "Concluída"
            justificativa = ""
            previsao = None

            data_conclusao = (registro["data_conclusao"] if registro and registro["data_conclusao"] else hoje_iso())

        progresso_anterior = (registro["progresso"] if registro
                              else (anterior["progresso"] if anterior else None))

        db.execute(
            """
            INSERT INTO acompanhamentos
                (meta_id, ano, progresso, status, justificativa, previsao_conclusao,
                data_conclusao, valor_executado, atualizado_por)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(meta_id, ano) DO UPDATE SET
                progresso = excluded.progresso,
                status = excluded.status,
                justificativa = excluded.justificativa,
                previsao_conclusao = excluded.previsao_conclusao,
                data_conclusao = excluded.data_conclusao,
                valor_executado = excluded.valor_executado,
                atualizado_por = excluded.atualizado_por,
                atualizado_em = CURRENT_TIMESTAMP
            """,
            (meta_id, ano, progresso, status, justificativa, previsao,
             data_conclusao, valor_executado, usuario["id"]),
        )

#historico
        db.execute(
            """
            INSERT INTO historico
                (meta_id, ano, progresso_anterior, progresso_novo, status, justificativa, usuario_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (meta_id, ano, progresso_anterior, progresso, status, justificativa, usuario["id"]),
        )
        db.commit()
        flash(f"Acompanhamento de {ano} da meta {meta['codigo']} salvo", "sucesso")
        return redirect(url_for("painel", ano=ano))

    historico = db.execute(
        """
        SELECT h.*, u.nome AS usuario_nome
        FROM historico h LEFT JOIN usuarios u ON u.id = h.usuario_id
        WHERE h.meta_id = ?
        ORDER BY h.ano DESC, h.registrado_em DESC, h.id DESC
        LIMIT 30
        """,
        (meta_id,),
    ).fetchall()

    if registro is None:
        registro = {"progresso": anterior["progresso"] if anterior else 0,
                    "status": "Em andamento" if anterior and anterior["progresso"] > 0 else "Não iniciada",
                    "justificativa": "", "previsao_conclusao": "",
                    "valor_executado": 0, "data_conclusao": None}

    lancamentos = {linha["ano"]: linha["progresso"] for linha in db.execute(
        "SELECT ano, progresso FROM acompanhamentos WHERE meta_id = ?", (meta_id,))}

    return render_template(
        "meta.html", meta=meta, registro=registro, ano=ano, anterior=anterior,
        retirada=retirada, historico=historico, status_opcoes=STATUS_OPCOES,
        anos=(anos_da_meta(meta) if meta["tipo"] == "recorrente"
              else [a for a in anos_do_plano(municipio) if a >= meta["ano_inicio"]]),
        lancamentos=lancamentos
    )

#ADMIN MUNICIPIO
@app.route("/administracao")
@papel_obrigatorio("superadmin", "admin_municipio")
@municipio_obrigatorio
def administracao():
    municipio_id = municipio_em_foco_id(get_usuario_atual())
    db = get_db()
    secretarias = db.execute(
        """
        SELECT s.*, COUNT(m.id) AS total_metas
        FROM secretarias s LEFT JOIN metas m ON m.secretaria_id = s.id
        WHERE s.municipio_id = ?
        GROUP BY s.id ORDER BY s.nome
        """,
        (municipio_id,),
    ).fetchall()
    usuarios = db.execute(
        """
        SELECT u.*, s.sigla AS secretaria_sigla
        FROM usuarios u LEFT JOIN secretarias s ON s.id = u.secretaria_id
        WHERE u.municipio_id = ?
        ORDER BY u.papel, u.nome
        """,
        (municipio_id,),
    ).fetchall()
    return render_template("administracao.html", secretarias=secretarias, usuarios=usuarios)

#SECRETARIAS
def ler_formulario_secretaria():
    return{
        "nome": request.form.get("nome", ""). strip(),
        "sigla": request.form.get("sigla", ""). strip() .upper(),
        "responsavel_nome": request.form.get("responsavel_nome", "") .strip(),
        "responsavel_cargo": request.form.get("responsavel_cargo", "") .strip(),
        "responsavel_email": request.form.get("responsavel_email", "") .strip() .lower(),
    }

@app.route("/administracao/secretarias", methods=["POST"])
@papel_obrigatorio("superadmin", "admin_municipio")
@municipio_obrigatorio
def criar_secretaria():
    municipio_id = municipio_em_foco_id(get_usuario_atual())
    dados = ler_formulario_secretaria()
    if not dados["nome"] or not dados["sigla"]:
        flash("Informe o nome e a sigla da secretaria", "erro")
        return redirect(url_for("administracao"))
    try:
        db = get_db()
        db.execute(
            """
            INSERT INTO secretarias
                (municipio_id, nome, sigla, responsavel_nome, responsavel_cargo, responsavel_email)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (municipio_id, dados["nome"], dados["sigla"], dados["responsavel_nome"],
             dados["responsavel_cargo"], dados["responsavel_email"]),
        )
        db.commit()
        flash("Secretaria cadastrada", "sucesso")
    except sqlite3.IntegrityError:
        flash("Já existe uma secretaria com essa sigla neste municipio", "erro")
    return redirect(url_for("administracao"))

@app.route("/administracao/secretaria/<int:secretaria_id>/editar", methods=["GET", "POST"])
@papel_obrigatorio("superadmin", "admin_municipio")
@municipio_obrigatorio
def editar_secretaria(secretaria_id):
    municipio_id = municipio_em_foco_id(get_usuario_atual())
    secretaria = secretaria_do_municipio(secretaria_id, municipio_id)
    if secretaria is None:
        flash("Secretaria não encontrada", "erro")
        return redirect(url_for("administracao"))

    if request.method == "POST":
        dados = ler_formulario_secretaria()
        if not dados["nome"] or not dados["sigla"]:
            flash("Informe o nome e a sigla da secretaria", "erro")
            return redirect(url_for("editar_secretaria", secretaria_id=secretaria_id))
        try:
            db = get_db()
            db.execute(
                """
                UPDATE secretarias
                SET nome = ?, sigla = ?, responsavel_nome = ?, responsavel_cargo = ?, responsavel_email = ?
                Where id = ? AND municipio_id = ?
                """,
                (dados["nome"], dados["sigla"], dados["responsavel_nome"], dados["responsavel_cargo"],
                 dados["responsavel_email"], secretaria_id, municipio_id),
            )
            db.commit()
            flash("Secretaria atualizada", "sucesso")
            return redirect(url_for("administracao"))
        except sqlite3.IntegrityError:
            flash("Já existe uma secretaria com essa sigla neste município", "erro")

    return render_template("editar_secretaria.html", secretaria=secretaria)

#USUARIOS
@app.route("/administracao/usuarios", methods=["POST"])
@papel_obrigatorio("superadmin", "admin_municipio")
@municipio_obrigatorio
def criar_usuario():
    municipio_id = municipio_em_foco_id(get_usuario_atual())
    nome = request.form.get("nome", "") .strip()
    email = request.form.get("email", "") .strip() .lower()
    senha = request.form.get("senha", "")
    papel = request.form.get("papel", "")
    secretaria_id = request.form.get("secretaria_id", type=int)

    if not nome or not email or len(senha) < 8:
        flash("Informe nome, e-mail e uma senha com pelo menos 8 caracteres", "erro")
        return redirect(url_for("administracao"))

    if papel not in ("admin_municipio", "secretaria"):
        flash("Perfil inválido", "erro")
        return redirect(url_for("administracao"))

    if papel == "secretaria":
        if not secretaria_id or not secretaria_do_municipio(secretaria_id, municipio_id):
            flash("Selecione uma secretaria deste municipio para o gestor", "erro")
            return redirect(url_for("administracao"))
    else:
        secretaria_id = None

    try:
        db = get_db()
        db.execute(
            """
            INSERT INTO usuarios (nome, email, senha_hash, papel, municipio_id, secretaria_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (nome, email, generate_password_hash(senha), papel, municipio_id, secretaria_id),
        )
        db.commit()
        flash("Usuário cadastrado", "sucesso")
    except sqlite3.IntegrityError:
        flash("Este e-mail já esta em uso", "erro")
    return redirect(url_for("administracao"))

@app.route("/administracao/usuario/<int:usuario_id>/alterar", methods=["POST"])
@papel_obrigatorio("superadmin", "admin_municipio")
@municipio_obrigatorio
def alternar_usuario(usuario_id):
    usuario_logado = get_usuario_atual()
    municipio_id = municipio_em_foco_id(usuario_logado)
    if usuario_id == usuario_logado["id"]:
        flash("Você não pode desativar o seu proprio usuário", "erro")
        return redirect(url_for("administracao"))
    db = get_db()
    resultado = db.execute(
        "UPDATE usuarios SET ativo = 1 - ativo WHERE id = ? AND municipio_id = ?",
        (usuario_id, municipio_id),
    )
    db.commit()
    if resultado.rowcount:
        flash("Situação do usuario alterada", "sucesso")
    else:
        flash("Usuário não encontrado", "erro")
    return redirect(url_for("administracao"))

#GESTÃO DOS ACESSOS
def eh_admin(usuario):
    return usuario["papel"] in ("superadmin", "admin_municipio")

def carregar_meta_para_gestao(meta_id):
    usuario = get_usuario_atual()
    meta = get_db() .execute(
        """
        SELECT m.*, s.nome AS secretaria_nome, s.sigla AS secretaria_sigla
        FROM metas m JOIN secretarias s ON s.id = m.secretaria_id
        WHERE m.id = ? AND m.municipio_id = ?
        """,
        (meta_id, municipio_em_foco_id(usuario)),
    ).fetchone()
    if meta is None:
        return None
    if usuario["papel"] == "secretaria" and meta["secretaria_id"] != usuario["secretaria_id"]:
        return None
    return meta

def ler_formulario_meta(usuario):
    dados = {
        "codigo": request.form.get("codigo", "") .strip() .upper(),
        "titulo": request.form.get("titulo", "") .strip(),
        "descricao": request.form.get("descricao", "") .strip(),
        "eixo": request.form.get("eixo", "") .strip(),
        "responsavel": request.form.get("responsavel", "") .strip(),
        "ano_inicio": ler_inteiro(request.form.get("ano_inicio")),
        "ano_fim": ler_inteiro(request.form.get("ano_fim")),
        "tipo": request.form.get("tipo", "continua"),
        "intervalo": ler_inteiro(request.form.get("intervalo")) or 1,
        "prazo": request.form.get("prazo", "") .strip() or None,
        "valor_previsto": converter_valor(request.form.get("valor_previsto")),
        "secretaria_id": request.form.get("secretaria_id", type=int),
        "origem": request.form.get("origem", "plano"),
    }

    if usuario["papel"] == "secretaria":
        dados["secretaria_id"] = usuario["secretaria_id"]
        dados["origem"] = "complementar"
    return dados

def validar_meta(dados, municipio):
    if not dados["codigo"] or not dados["titulo"]:
        return "Informe o código e o título da ação"
    if dados["valor_previsto"] is None:
        return "Valor previsto inválido"
    if dados["origem"] not in ORIGENS:
        return "Origem inválida"
    if not dados["secretaria_id"] or not secretaria_do_municipio(dados["secretaria_id"], municipio["id"]):
        return "Selecione uma secretaria deste município"

    inicio, fim = dados["ano_inicio"], dados["ano_fim"]
    vig_inicio, vig_fim = municipio["plano_ano_inicio"], municipio["plano_ano_fim"]
    if inicio is None or fim is None:
        return "Informe o ano de início e o ano de término da ação"
    if not(vig_inicio <= inicio <= vig_fim and vig_inicio <= fim <= vig_fim):
        return f"O período da ação deve ficar dentro da vigência do plano ({vig_inicio}-{vig_fim})"
    if fim < inicio:
        return "O ano de término não pode ser anterior ao ano de início"
    if dados["tipo"] not in TIPOS:
        return "Tipo de programação inválido"
    if dados["tipo"] == "recorrente":
        if not 1 <= dados["intervalo"] <= MAX_INTERVALO:
            return f"O intervalo da repetição deve ser de 1 a {MAX_INTERVALO} anos"
        dados["ano_fim"] = anos_da_meta(dados) [-1]
        dados["prazo"] = None
    else:
        dados["intervalo"] = 1
    if dados["prazo"] and not inicio <= int(dados["prazo"] [:4]) <= fim:
        return "A data limite deve cair dentro do período da ação"
    return None

@app.route("/acoes")
@login_obrigatorio
@municipio_obrigatorio
def acoes():
    usuario = get_usuario_atual()
    municipio = get_municipio(municipio_em_foco_id(usuario))
    ano = ano_escolhido(municipio)
    filtro = request.args.get("filtro", "ativas")
    secretaria_filtro = request.args.get("secretaria_id", type=int)
    busca = request.args.get("busca", "") .strip()

    todas = buscar_metas(usuario, ano, incluir_fora_do_ano=True)
    contagem = {
        "ativas": sum(1 for m in todas if m["retirada_ano"] is None),
        "complementares": sum(1 for m in todas if m["origem"] == "complementar" and m["retirada_ano"] is None),
        "retiradas": sum(1 for m in todas if m["retirada_ano"] is not None),
    }
    if filtro == "retiradas":
        lista = [m for m in todas if m["retirada_ano"] is not None]
    elif filtro == "complementares":
        lista = [m for m in todas if m["origem"] == "complementar" and m["retirada_ano"] is None]
    else:
        filtro = "ativas"
        lista = [m for m in todas if m["retirada_ano"] is None]
    lista = aplicar_filtros(lista, secretaria_filtro, "", busca)

    secretarias = get_db() .execute(
        "SELECT * FROM secretarias WHERE municipio_id = ? ORDER BY nome", (municipio["id"],)
    ) .fetchall()
    return render_template(
        "acoes.html", ano=ano, anos=anos_do_plano(municipio), municipio=municipio,
        metas=lista, contagem=contagem, secretarias=secretarias,
        filtros={"filtro": filtro, "secretaria_id": secretaria_filtro, "busca": busca},
    )

@app.route("/acoes/nova", methods=["POST"])
@login_obrigatorio
@municipio_obrigatorio
def criar_meta():
    usuario = get_usuario_atual()
    municipio = get_municipio(municipio_em_foco_id(usuario))
    dados = ler_formulario_meta(usuario)
    erro = validar_meta(dados, municipio)
    if erro:
        flash(erro, "erro")
        return redirect(url_for("acoes"))
    try:
        db = get_db()
        db.execute(
            """
            INSERT INTO metas
                (municipio_id, secretaria_id, codigo, titulo, descricao, eixo, responsavel,
                ano_inicio, ano_fim, tipo, intervalo, prazo, valor_previsto, origem, criado_por)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (municipio["id"], dados["secretaria_id"], dados["codigo"], dados["titulo"],
            dados["descricao"], dados["eixo"], dados["responsavel"], dados["ano_inicio"],
            dados["ano_fim"], dados["tipo"], dados["intervalo"], dados["prazo"],
            dados["valor_previsto"], dados["origem"], usuario["id"]),
        )
        db.commit()
        flash(f"Ação {dados['codigo']} incluída no plano ({texto_periodo(dados)})", "sucesso")
    except sqlite3.IntegrityError:
        flash("Já existe uma ação com esse código neste município", "erro")
    return redirect(url_for("acoes"))

@app.route("/acoes/<int:meta_id>/editar", methods=["GET", "POST"])
@login_obrigatorio
@municipio_obrigatorio
def editar_meta(meta_id):
    usuario = get_usuario_atual()
    municipio = get_municipio(municipio_em_foco_id(usuario))
    meta = carregar_meta_para_gestao(meta_id)
    if meta is None:
        flash("Ação não encontrada ou sem permissão", "erro")
        return redirect(url_for("acoes"))

    db = get_db()
    if request.method == "POST":
        dados = ler_formulario_meta(usuario)
        if usuario["papel"] == "secretaria":
            dados["origem"] = meta["origem"]
        erro = validar_meta(dados, municipio)
        if erro:
            flash(erro, "erro")
            return redirect(url_for("editar_meta", meta_id=meta_id))
        try:
            db.execute(
                """
                UPDATE metas
                SET secretaria_id = ?, codigo = ?, titulo = ?, descricao = ?, eixo = ?,
                    responsavel = ?, ano_inicio = ?, ano_fim = ?, tipo = ?, intervalo = ?,
                    prazo = ?, valor_previsto = ?, origem = ?
                WHERE id = ? AND municipio_id = ?
                """,
                (dados["secretaria_id"], dados["codigo"], dados["titulo"], dados["descricao"],
                dados["eixo"], dados["responsavel"], dados["ano_inicio"], dados["ano_fim"],
                dados["tipo"], dados["intervalo"], dados["prazo"], dados["valor_previsto"],
                dados["origem"], meta_id, municipio["id"])
            )
            db.commit()
            flash("Ação atualizada", "sucesso")
            return redirect(url_for("acoes"))
        except sqlite3.IntegrityError:
            flash("Já existe uma ação com esse código neste município", "erro")

    secretarias = db.execute(
        "SELECT * FROM secretarias WHERE municipio_id = ? ORDER BY nome", (municipio["id"],)
    ).fetchall()
    return render_template("editar_meta.html", meta=meta, secretarias=secretarias,
                           anos=anos_do_plano(municipio))

@app.route("/acoes/<int:meta_id>/retirar", methods=["POST"])
@login_obrigatorio
@municipio_obrigatorio
def retirar_meta(meta_id):
    usuario = get_usuario_atual()
    municipio = get_municipio(municipio_em_foco_id(usuario))
    meta = carregar_meta_para_gestao(meta_id)
    if meta is None:
        flash("Ação não encontrada ou sem permissão", "erro")
        return redirect(url_for("acoes"))

    ano = ler_inteiro(request.form.get("ano"))
    motivo = request.form.get("motivo", "") .strip()
    if not motivo:
        flash("Informe o motivo da retirada da ação", "erro")
        return redirect(url_for("acoes"))
    if ano is None or not meta["ano_inicio"] <= ano <= municipio["plano_ano_fim"]:
        flash(f" O ano da retirada deve ficar entre {meta['ano_inicio']} e {municipio['plano_ano_fim']}", "erro")
        return redirect(url_for("acoes"))

    db = get_db()
    db.execute(
        """
        UPDATE metas
        SET retirada_ano = ?, retirada_motivo = ?, retirada_em = datetime('now', 'localtime'), retirada_por = ?
        WHERE id = ?
        """,
        (ano, motivo, usuario["id"], meta_id),
    )
    db.commit()
    flash(f"Ação {meta['codigo']} retirada do plano a partir de {ano}. O histórico foi mantido", "sucesso")
    return redirect(url_for("acoes"))

@app.route("/acoes/<int:meta_id>/reincluir", methods=["POST"])
@login_obrigatorio
@municipio_obrigatorio
def reincluir_meta(meta_id):
    meta = carregar_meta_para_gestao(meta_id)
    if meta is None:
        flash ("Ação não encontrada ou sem permissão", "erro")
        return redirect(url_for("acoes"))
    db = get_db()
    db.execute(
        """
        UPDATE metas
        SET retirada_ano = NULL, retirada_motivo = NULL, retirada_em = NULL, retirada_por = NULL
        WHERE id = ?
        """,
        (meta_id,),
    )
    db.commit()
    flash(f"Ação {meta['codigo']} reincluída no plano", "sucesso")
    return redirect(url_for("acoes", filtro="retiradas"))

@app.route("/acoes/<int:meta_id>/excluir", methods=["POST"])
@papel_obrigatorio("superadmin", "admin_municipio")
@municipio_obrigatorio
def excluir_meta(meta_id):
    municipio_id = municipio_em_foco_id(get_usuario_atual())
    db = get_db()
    resultado = db.execute(
        "DELETE FROM metas WHERE id = ? AND municipio_id = ?", (meta_id, municipio_id)
    )
    db.commit()
    flash("Ação excluída definitivamente" if resultado.rowcount else "Ação não encontrada",
        "Sucesso" if resultado.rowcount else "erro")
    return redirect(url_for("acoes", filtro=request.args.get("filtro", "ativas")))

#CRONOGRAMA - 10 ANOS
@app.route("/plano")
@login_obrigatorio
@municipio_obrigatorio
def plano():
    usuario = get_usuario_atual()
    municipio = get_municipio(municipio_em_foco_id(usuario))
    anos = anos_do_plano(municipio)
    secretaria_filtro = request.args.get("secretaria_id", type=int)
    escopo_sql, escopo_parametros = filtro_escopo(usuario)
    if secretaria_filtro and usuario["papel"] != "secretaria":
        escopo_sql += " AND m.secretaria_id = ?"
        escopo_parametros = [*escopo_parametros, secretaria_filtro]
    
    ano_referencia = min(max(date.today().year, anos[0]), anos[-1])
    metas = consultar_metas(ano_referencia, escopo_sql, escopo_parametros, incluir_fora_do_ano=True)

    ids = [m["id"] for m in metas] or [0]
    marcadores = ",".join("?" * len(ids))
    lancamentos = {}
    for linha in get_db().execute(
        f"SELECT meta_id, ano, progresso FROM acompanhamentos WHERE meta_id IN ({marcadores})", ids
    ):
        lancamentos.setdefault(linha["meta_id"], {})[linha["ano"]] = linha["progresso"]

    for meta in metas:
        anos_100 = [a for a, p in lancamentos.get(meta["id"], {}) .items() if p == 100]
        meta["ano_conclusao"] = min(anos_100) if anos_100 and meta["tipo"] == "continua" else None

    resumo_anos = []
    for ano in anos:
        metas_do_ano = consultar_metas(ano, escopo_sql, escopo_parametros)
        indicadores = calcular_indicadores(metas_do_ano)
        resumo_anos.append({
            "ano": ano,
            "programadas": sum(1 for m in metas_do_ano if m["programada_no_ano"]),
            "media": indicadores["media"] if ano <= ano_referencia and metas_do_ano else None,
            "valor_executado": indicadores["valor_executado"]
        })

    secretarias = get_db().execute(
        "SELECT * FROM secretarias WHERE municipio_id = ? ORDER BY nome", (municipio["id"],)
    ).fetchall()
    return render_template(
        "plano.html", municipio=municipio, anos=anos, ano_atual_plano=ano_referencia,
        metas=metas, lancamentos=lancamentos, resumo_anos=resumo_anos,
        secretarias=secretarias, secretaria_filtro=secretaria_filtro,
    )

# CONFIGURAÇÕES
@app.route("/configuracoes", methods=["GET", "POST"])
@papel_obrigatorio("superadmin", "admin_municipio")
@municipio_obrigatorio
def configuracoes():
    municipio = get_municipio(municipio_em_foco_id(get_usuario_atual()))

    if request.method == "POST":
        lei = request.form.get("lei_plano_diretor", "").strip()
        link_lei = request.form.get("link_lei", "").strip()
        apresentacao = request.form.get("apresentacao","").strip()
        cor_primaria = request.form.get("cor_primaria", "").strip()
        cor_secundaria = request.form.get("cor_secundaria", "").strip()
        plano_inicio = ler_inteiro(request.form.get("plano_ano_inicio"))
        plano_fim = ler_inteiro(request.form.get("plano_ano_fim"))

        if plano_inicio is None or plano_fim is None or not 2000 <= plano_inicio <= plano_fim <= 2100:
            flash("Informe a vigência do plano com o ano final igual ou maior que o inicial", "erro")
            return redirect(url_for("configuracoes"))
        if plano_fim - plano_inicio + 1 > MAX_ANOS_PLANO:
            flash(f" A vigência pode ter no maximo {MAX_ANOS_PLANO} anos", "erro")
            return redirect(url_for("configuracoes"))
        fora = get_db().execute(
            "SELECT COUNT(*) FROM metas WHERE municipio_id = ? AND (ano_inicio < ? OR ano_fim > ?)",
            (municipio["id"], plano_inicio, plano_fim),
        ).fetchone()[0]
        if fora:
            flash(f"{fora} ação(ões) ficariam fora dessa vigência. Ajuste o período delas antes", "erro")
            return redirect(url_for("configuracoes"))
        if not cor_valida(cor_primaria) or not cor_valida(cor_secundaria):
            flash("Cores inválidas. Use o formato #rrggbb", "erro")
            return redirect(url_for("configuracoes"))
        if link_lei and not link_lei.startswith(("http://", "https://")):
            flash("O link da lei deve começar com http:// ou https://", "erro")
            return redirect(url_for("configuracoes"))

        brasao = municipio["brasao"]
        arquivo = request.files.get("brasao")
        if arquivo and arquivo.filename:
            extensao = arquivo.filename.rsplit(".", 1)[-1].lower() if "." in arquivo.filename else ""
            if extensao not in EXTENSOES_IMAGEM:
                flash("Envie o brasão em formato PNG, JPG ou WEBP", "erro")
                return redirect(url_for("configuracoes"))
            pasta = os.path.join(PASTA_UPLOADS, municipio["slug"])
            os.makedirs(pasta, exist_ok=True)
            nome_arquivo = secure_filename(f"brasao.{extensao}")
            arquivo.save(os.path.join(pasta, nome_arquivo))
            brasao = f"uploads/{municipio['slug']}/{nome_arquivo}"
        if request.form.get("remover_brasao"):
            brasao = None

        db = get_db()
        db.execute(
            """
            UPDATE municipios
            SET lei_plano_diretor = ?, link_lei = ?, apresentacao = ?,
                cor_primaria = ?, cor_secundaria = ?, brasao = ?, plano_ano_inicio = ?, plano_ano_fim = ?
            WHERE id = ? 
            """,
            (lei, link_lei, apresentacao, cor_primaria, cor_secundaria,
             brasao, plano_inicio, plano_fim, municipio["id"]),
        )
        db.commit()
        flash("Personalização salva", "sucesso")
        return redirect(url_for("configuracoes"))

    return render_template("configuracoes.html", municipio=municipio)

#PLATAFORMA
@app.route("/plataforma")
@papel_obrigatorio("superadmin")
def plataforma():
    ano = request.args.get("ano", date.today().year, type=int)
    db = get_db()
    municipios = db.execute("SELECT * FROM municipios ORDER BY nome").fetchall()

    resumo = []
    todas_as_metas = []
    for municipio in municipios:
        ano_municipio = min(max(ano, municipio["plano_ano_inicio"]), municipio["plano_ano_fim"])
        metas = consultar_metas(ano_municipio, " AND m.municipio_id = ?", [municipio["id"]])
        todas_as_metas.extend(metas)
        ultima = max((m["atualizado_em"] for m in metas if m["atualizado_em"]), default=None)
        total_usuarios = db.execute(
            "SELECT COUNT(*) FROM usuarios WHERE municipio_id = ?", (municipio["id"],)
        ).fetchone()[0]
        resumo.append({
            "municipio": municipio,
            "indicadores": calcular_indicadores(metas),
            "ultima_atualizacao": ultima,
            "total_usuarios": total_usuarios,
        })
    resumo.sort(key=lambda item: item["indicadores"]["media"], reverse=True)

    return render_template("plataforma.html", ano=ano, resumo=resumo, 
                           indicadores=calcular_indicadores(todas_as_metas))

@app.route("/plataforma/municipio", methods=["POST"])
@papel_obrigatorio("superadmin")
def criar_municipio():
    nome = request.form.get("nome", "").strip()
    uf = request.form.get("uf", "").strip().upper()
    admin_nome = request.form.get("admin_nome", "").strip()
    admin_email = request.form.get("admin_email", "").strip().lower()
    admin_senha = request.form.get("admin_senha", "")
    plano_inicio = ler_inteiro(request.form.get("plano_ano_inicio")) or date.today().year
    plano_fim = plano_inicio + ANOS_PADRAO_PLANO - 1

    if not nome or len(uf) != 2:
        flash("Informe o nome do município e a UF com 2 letras", "erro")
        return redirect(url_for("plataforma"))
    if not admin_nome or not admin_email or len(admin_senha) < 8:
        flash("Informe nome, e-mail e uma senha com pelo menos 8 caracteres para o administrador", "erro")
        return redirect(url_for("plataforma"))

    db = get_db()
    try:
        cursor = db.execute(
            """
            INSERT INTO municipios (nome, uf, slug, plano_ano_inicio, plano_ano_fim)
            VALUES (?, ?, ?, ?, ?)
            """,
            (nome, uf, gerar_slug(f"{nome}-{uf}"), plano_inicio, plano_fim),
        )
        db.execute(
            """
            INSERT INTO usuarios (nome, email, senha_hash, papel, municipio_id)
            VALUES (?, ?, ?, 'admin_municipio', ?)
            """,
            (admin_nome, admin_email, generate_password_hash(admin_senha), cursor.lastrowid),
        )
        db.commit()
        flash(f"Município {nome}-{uf} criado com o administrador {admin_email}", "sucesso")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Municipio já cadastrado ou e-mail do administrador em uso", "erro")
    return redirect(url_for("plataforma"))

@app.route("/plataforma/municipio/<int:municipio_id>/alterar", methods=["POST"])
@papel_obrigatorio("superadmin")
def alternar_municipio(municipio_id):
    db = get_db()
    db.execute("UPDATE municipios SET ativo = 1 - ativo WHERE id = ?", (municipio_id,))
    db.commit()
    flash("Situação do município alterada", "sucesso")
    return redirect(url_for("plataforma"))

@app.route("/plataforma/selecionar", methods=["POST"])
@papel_obrigatorio("superadmin")
def selecionar_municipio():
    municipio_id = request.form.get("municipio_id", type=int)
    if municipio_id and get_municipio(municipio_id):
        session["municipio_selecionado"] = municipio_id
        return redirect(url_for("painel"))
    session.pop("municipio_selecionado", None)
    return redirect(url_for("plataforma"))

#RELATORIO
@app.route("/relatorio")
@login_obrigatorio
@municipio_obrigatorio
def relatorio():
    usuario = get_usuario_atual()
    municipio = get_municipio(municipio_em_foco_id(usuario))
    ano = ano_escolhido(municipio)
    metas = buscar_metas(usuario, ano)
    secretarias = agrupar_por_secretaria(metas)
    secretarias.sort(key=lambda grupo: grupo["nome"])
    escopo_sql, escopo_parametros = filtro_escopo(usuario)
    return render_template("relatorio.html", ano=ano, anos=anos_do_plano(municipio),
                           secretarias=secretarias, indicadores=calcular_indicadores(metas),
                           retiradas=consultar_retiradas(ano, escopo_sql, escopo_parametros))

@app.route("/relatorio/imprimir")
@login_obrigatorio
@municipio_obrigatorio
def relatorio_imprimir():
    usuario = get_usuario_atual()
    municipio = get_municipio(municipio_em_foco_id(usuario))
    ano = ano_escolhido(municipio)
    secretaria_id = request.args.get("secretaria_id", type=int)

    if usuario["papel"] == "secretaria":
        secretaria_id = usuario["secretaria_id"]

    metas = buscar_metas(usuario, ano)
    escopo_sql, escopo_parametros = filtro_escopo(usuario)
    retiradas = consultar_retiradas(ano, escopo_sql, escopo_parametros)
    if secretaria_id:
        metas = [m for m in metas if m["secretaria_id"] == secretaria_id]
        retiradas = [r for r in retiradas if r["secretaria_id"] == secretaria_id]

    db = get_db()

    ids_secretarias = {m["secretaria_id"] for m in metas} | {r["secretaria_id"] for r in retiradas}
    blocos = []
    for secretaria in db.execute(
        "SELECT * FROM secretarias WHERE municipio_id = ? ORDER BY nome", (municipio["id"],)
    ):
        if secretaria["id"] not in ids_secretarias:
            continue
        metas_sec = [m for m in metas if m["secretaria_id"] == secretaria["id"]]
        blocos.append({
            "secretaria": secretaria,
            "indicadores": calcular_indicadores(metas_sec),
            "executadas": [m for m in metas_sec if m["progresso"] == 100],
            "parciais": [m for m in metas_sec if 0 < m["progresso"] < 100],
            "nao_executadas": [m for m in metas_sec if m["progresso"] == 0],
            "retiradas": [r for r in retiradas if r["secretaria_id"] == secretaria["id"]]
        })

    return render_template(
        "relatorio_impressao.html",
        ano=ano,
        municipio=municipio,
        blocos=blocos,
        indicadores_gerais=calcular_indicadores(metas),
        total_retiradas=len(retiradas),
        varias_secretarias=len(blocos) > 1,
        emitido_em=datetime.now().strftime("%d/%m/%Y às %H:%M")
    )

#PAGINA DO MUNICIPIO
@app.route("/m/<slug>")
def pagina_publica(slug):
    municipio = get_db() .execute(
        "SELECT * FROM municipios WHERE slug = ? AND ativo = 1", (slug,)
    ).fetchone()
    if municipio is None:
        return render_template("nao_encontrado.html"), 404

    ano = ano_escolhido(municipio)
    metas = consultar_metas(ano, " AND m.municipio_id = ?", [municipio["id"]])
    secretarias = agrupar_por_secretaria(metas)
    secretarias.sort(key=lambda grupo: grupo["nome"])
    return render_template("publico.html", municipio=municipio, ano=ano, anos=anos_do_plano(municipio),
                            indicadores=calcular_indicadores(metas), secretarias=secretarias)

init_db()
if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "1") == "1", port=5000)