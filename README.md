# Sistema de Acompanhamento do Plano Diretor – PAI

## Identificação

- **Aluno:** Marcos Antonio da Silva
- **RU:** 5119706
- **Curso:** Análise e Desenvolvimento de Sistemas 
- **Disciplina / Atividade:** Atividade Extensionista II: Tecnologia aplicada à inclusão digital 
- **Instituição:** Uninter

## Sobre a atividade extensionista

A atividade extensionista teve como objetivo desenvolver uma solução tecnológica que contribua para a 
transparência e a eficiência da gestão pública municipal, por meio de um sistema de 
acompanhamento do Plano de Ação e Investimentos (PAI) do Plano Diretor.
O sistema foi pensado para ser intuitivo, prático e de fácil utilização, permitindo que as 
equipes das prefeituras registrem e acompanhem as ações realizadas, os valores investidos e as justificativas das atividades não concluídas. 
Além disso, disponibiliza indicadores e informações para consulta pública, promovendo maior transparência. 
O projeto foi desenvolvido com validação e testes junto ao Instituto Sustentabilidade – IS, aproximando os conhecimentos acadêmicos das necessidades reais da administração pública.

## O que é o sistema

O Plano Diretor é a lei que orienta o desenvolvimento de um município, e o seu
Plano de Ação e Investimentos (PAI) define as ações que devem ser executadas
ao longo de 10 anos. Este sistema foi desenvolvido para acompanhar a execução
dessas ações ano a ano, registrando o progresso de cada uma e as justificativas
quando ela não é concluída.

### Principais funcionalidades

- **Vários municípios em um só sistema**, com os dados de cada um separados.
- **Três perfis de acesso:**
  - *Administrador da plataforma*: cadastra, suspende e acessa todos os municípios;
  - *Administrador do município*: gerencia secretarias, usuários, ações e a personalização do seu município;
  - *Secretaria*: acompanha e atualiza apenas as ações da sua secretaria.
- **Plano de 10 anos separado por ano**, com ações contínuas (de um ano a outro)
  e recorrentes (todo ano ou a cada N anos).
- **Lançamento de progresso** (0 a 100%) por ano, com justificativa obrigatória
  quando a ação não foi totalmente executada, e histórico de alterações.
- **Cadastro, edição, retirada e reinclusão de ações**: a ação retirada continua
  registrada com o motivo da retirada.
- **Painel** com indicadores: ações executadas, parciais, não executadas e valores investidos.
- **Relatório anual para impressão ou PDF**, separado por secretaria, com as ações
  executadas, parcialmente executadas, não executadas e retiradas, cada uma com sua justificativa.
- **Personalização do município**: brasão, cores, vigência do plano, lei do Plano Diretor e texto de apresentação.
- **Página pública** em que a população acompanha a execução sem precisar de login.

## Tecnologias utilizadas

| Tecnologia | Uso no projeto |
|---|---|
| **Python 3** | Linguagem do servidor (`app.py`) |
| **Flask 3.1** | Framework web: rotas, sessões de login e mensagens |
| **Jinja2** | Templates HTML com dados dinâmicos, herança (`base.html`) e macros (`macros.html`) |
| **SQLite** | Banco de dados em arquivo (`database.db`), criado a partir do `schema.sql` |
| **SQL** | Criação das tabelas e consultas |
| **Werkzeug** | Criptografia das senhas e tratamento do envio do brasão |
| **HTML5** | Estrutura das páginas |
| **CSS3** | Visual do sistema (`style.css`) e layout de impressão em A4 (`relatorio.css`) |
| **JavaScript** | Campos de programação das ações (`programacao.js`) e formatação de valores em R$ (`dinheiro.js`) |
| **Tabler Icons / Google Fonts** | Ícones e fonte Inter, carregados pela internet |

## Estrutura do projeto

```
Acompanhamento_Plano_Diretor/
├── app.py                      # Aplicação Flask: rotas, regras e acesso ao banco
├── schema.sql                  # Criação das tabelas do banco de dados
├── requirements.txt            # Dependências do Python
├── .gitignore                 
├── static/
│   ├── style.css               # Estilo geral do sistema
│   ├── relatorio.css           # Estilo do relatório de impressão (A4)
│   ├── programacao.js          # Mostra/oculta campos de ação contínua ou recorrente
│   ├── dinheiro.js             # Formata os campos de valor em reais
│   └── uploads/                # Brasões enviados (criada pelo sistema)
└── templates/
    ├── base.html               # Layout com menu lateral (usado pelas outras páginas)
    ├── macros.html             # Componentes reutilizáveis (cartões, selos, barras)
    ├── primeiro_acesso.html    # Cadastro do primeiro administrador
    ├── login.html              # Tela de login
    ├── plataforma.html         # Gestão dos municípios (administrador da plataforma)
    ├── painel.html             # Painel com indicadores do ano
    ├── plano.html              # Linha do tempo dos 10 anos do plano
    ├── acoes.html              # Lista e cadastro de ações
    ├── editar_meta.html        # Edição de uma ação
    ├── meta.html               # Lançamento de progresso e histórico da ação
    ├── administracao.html      # Secretarias e usuários
    ├── editar_secretaria.html  # Edição de uma secretaria
    ├── configuracoes.html      # Personalização do município
    ├── relatorio.html          # Escolha do ano e da secretaria do relatório
    ├── relatorio_impressao.html# Relatório pronto para imprimir/salvar em PDF
    ├── publico.html            # Página pública do município
    └── nao_encontrado.html     # Página de erro 404
```

### Banco de dados

| Tabela | Conteúdo |
|---|---|
| `municipios` | Dados e personalização de cada município |
| `secretarias` | Secretarias de cada município e seus responsáveis |
| `usuarios` | Usuários, perfil de acesso e senha criptografada |
| `metas` | Ações do plano (período, tipo de programação, valor previsto) |
| `acompanhamentos` | Progresso e justificativa de cada ação em cada ano |
| `historico` | Registro de todas as alterações de progresso |

## Como rodar o projeto localmente

**Pré-requisito:** ter o [Python 3](https://www.python.org/downloads/) instalado.

1. **Baixe o projeto**
```bash
   git clone https://github.com/Marcos-alt309/Acompanhamento_Plano_Diretor.git
   cd Acompanhamento_Plano_Diretor
```

2. **Crie e ative o ambiente virtual**
```bash
   python -m venv .venv
```
   - Windows (PowerShell): `.venv\Scripts\Activate.ps1`
   - Windows (Prompt de Comando): `.venv\Scripts\activate`
   - Linux/macOS: `source .venv/bin/activate`

3. **Instale as dependências**
```bash
   pip install -r requirements.txt
```

4. **Execute o sistema**
```bash
   python app.py
```

5. **Acesse no navegador:** http://127.0.0.1:5000

6. **Primeiro uso:** o banco de dados é criado automaticamente. Na primeira vez,
   o sistema pede o cadastro do administrador da plataforma. Depois disso, é só
   cadastrar um município e o administrador dele.

> O projeto vem sem nenhum dado de exemplo: o banco começa vazio.