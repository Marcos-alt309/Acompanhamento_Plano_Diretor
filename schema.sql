PRAGMA foreign_keys = ON;

--Municipios
CREATE TABLE IF NOT EXISTS municipios (
    id integer PRIMARY KEY AUTOINCREMENT,
    nome text NOT NULL,
    uf text NOT NULL,
    slug text NOT NULL UNIQUE,
    lei_plano_diretor text,
    link_lei text,
    brasao text,
    cor_primaria text NOT NULL DEFAULT '#172b49',
    cor_secundaria text NOT NULL DEFAULT '#d7a94b',
    apresentacao text,
    plano_ano_inicio integer NOT NULL,
    plano_ano_fim integer NOT NULL,
    ativo integer NOT NULL DEFAULT 1,
    criado_em text NOT NULL DEFAULT CURRENT_TIMESTAMP
);

--Secretarias
CREATE TABLE IF NOT EXISTS secretarias (
    id integer PRIMARY KEY AUTOINCREMENT,
    municipio_id integer NOT NULL,
    nome text NOT NULL,
    sigla text NOT NULL,
    responsavel_nome text,
    responsavel_cargo text,
    responsavel_email text,
    UNIQUE (municipio_id, sigla),
    FOREIGN KEY (municipio_id) REFERENCES municipios(id)
);

--Usuarios
CREATE TABLE IF NOT EXISTS usuarios (
    id integer PRIMARY KEY AUTOINCREMENT,
    nome text NOT NULL,
    email text NOT NULL UNIQUE,
    senha_hash text NOT NULL,
    papel text NOT NULL CHECK (papel IN ('superadmin', 'admin_municipio', 'secretaria')),
    municipio_id integer,
    secretaria_id integer,
    ativo integer NOT NULL DEFAULT 1,
    criado_em text NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (municipio_id) REFERENCES municipios(id),
    FOREIGN KEY (secretaria_id) REFERENCES secretarias(id)
);

-- Metas 
CREATE TABLE IF NOT EXISTS metas (
    id integer PRIMARY KEY AUTOINCREMENT,
    municipio_id integer NOT NULL,
    secretaria_id integer NOT NULL,
    codigo text NOT NULL,
    titulo text NOT NULL,
    descricao text,
    eixo text,
    responsavel text,
    ano_inicio integer NOT NULL,
    ano_fim integer NOT NULL,
    tipo  text NOT NULL DEFAULT 'continua' CHECK (tipo IN ('continua', 'recorrente')),
    intervalo integer NOT NULL DEFAULT 1 CHECK (intervalo >= 1),
    prazo text,
    valor_previsto real  NOT NULL DEFAULT 0,
    origem text NOT NULL DEFAULT 'plano' CHECK (origem IN ('plano', 'complementar')),
    criado_por integer, 
    criado_em text NOT NULL DEFAULT CURRENT_TIMESTAMP,
    retirada_ano integer,
    retirada_motivo text,
    retirada_em text,
    retirada_por integer,
    UNIQUE (municipio_id, codigo),
    CHECK (ano_fim >= ano_inicio),
    FOREIGN KEY (municipio_id) REFERENCES municipios(id),
    FOREIGN KEY (secretaria_id) REFERENCES secretarias(id),
    FOREIGN KEY (criado_por) REFERENCES usuarios(id),
    FOREIGN KEY (retirada_por) REFERENCES usuarios(id)
);

-- Acompanhamentos
CREATE TABLE IF NOT EXISTS acompanhamentos (
    id integer PRIMARY KEY AUTOINCREMENT,
    meta_id integer NOT NULL,
    ano integer NOT NULL,
    progresso integer NOT NULL CHECK (progresso BETWEEN 0 AND 100),
    status text NOT NULL DEFAULT 'Não iniciada',
    Justificativa text,
    previsao_conclusao text,
    data_conclusao text,
    valor_executado real NOT NULL DEFAULT 0,
    atualizado_em text NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_por integer,
    UNIQUE (meta_id, ano),
    FOREIGN KEY (meta_id) REFERENCES metas(id) ON DELETE CASCADE,
    FOREIGN KEY (atualizado_por) REFERENCES usuarios(id)
);

-- Historico de alterações
CREATE TABLE IF NOT EXISTS historico (
    id integer PRIMARY KEY AUTOINCREMENT,
    meta_id integer NOT NULL,
    ano integer NOT NULL,
    progresso_anterior integer,
    progresso_novo integer NOT NULL,
    status text NOT NULL,
    justificativa text,
    usuario_id integer,
    registrado_em text NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (meta_id) REFERENCES metas(id) ON DELETE CASCADE,
    FOREIGN KEY (usuario_id) REFERENCES usuarios(id) 
);