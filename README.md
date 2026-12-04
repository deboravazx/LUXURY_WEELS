# Luxury Wheels

Aplicação web desenvolvida com Python e Flask para explorar veículos, consultar disponibilidade e gerenciar reservas.

## Sobre

Desenvolvi o Luxury Wheels como proposta de projeto para o meu curso de Python. O objetivo foi aplicar os conhecimentos do curso na criação de uma aplicação web para pesquisa e reserva de carros e motos.

## Recursos

- **Catálogo de veículos:** pesquisa por marca, categoria, tipo, preço e período de disponibilidade.
- **Contas de usuários:** cadastro e autenticação com senhas armazenadas com hash.
- **Reservas:** cálculo do valor no servidor, verificação de datas, disponibilidade e períodos de manutenção.
- **Gestão pessoal:** consulta, edição e cancelamento das próprias reservas.
- **Administração:** edição do catálogo reservada a contas autorizadas.
- **Exportação:** download das reservas em CSV, com neutralização de conteúdo interpretável como fórmula.
- **Interface responsiva:** páginas em português adaptadas a computadores e celulares.

## Segurança

O projeto inclui proteção CSRF nos formulários, limitação de tentativas de autenticação, validação dos dados no servidor, controle de acesso por função, isolamento das reservas por usuário e cabeçalhos de segurança com uma política de conteúdo.

As opções de pagamento servem apenas para registo da preferência. A aplicação não processa pagamentos.

## Tecnologias

- Python 3.10 ou superior
- Flask, Flask-SQLAlchemy e SQLAlchemy
- Flask-Login, Flask-WTF e Flask-Limiter
- SQLite para desenvolvimento; PostgreSQL pode ser configurado para produção
- Jinja, Bootstrap e JavaScript

## Executar localmente

Clone o repositório, crie um ambiente virtual e instale as dependências:

```bash
git clone https://github.com/deboravazx/LUXURY_WEELS.git
cd LUXURY_WEELS
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export APP_ENV=development
flask --app app init-db
flask --app app run
```

No Windows PowerShell, ative o ambiente com `.venv\Scripts\Activate.ps1` e defina a variável de ambiente com:

```powershell
$env:APP_ENV = "development"
```

A aplicação estará disponível em `http://127.0.0.1:5000`.

## Administrar o catálogo

Crie uma conta pela aplicação e conceda acesso administrativo somente ao usuário responsável pelo catálogo:

```bash
flask --app app promote-admin NOME_DE_USUARIO
```

Para remover esse acesso:

```bash
flask --app app demote-admin NOME_DE_USUARIO
```

Novas contas não recebem privilégios administrativos automaticamente.

## Configuração para produção

Configure as variáveis de ambiente na plataforma de execução. Não grave segredos no repositório:

```text
APP_ENV=production
SECRET_KEY=<chave aleatória, exclusiva e longa>
SESSION_COOKIE_SECURE=true
DATABASE_URL=<URL de um banco de dados persistente>
RATELIMIT_STORAGE_URI=<URL de um armazenamento compartilhado, como Redis>
```

Use HTTPS para proteger os cookies de sessão. Para várias instâncias ou processos, configure um banco de dados persistente e um armazenamento compartilhado para o limitador. A chave que esteve anteriormente no histórico público deve ser considerada comprometida: gere uma nova e não reutilize o valor antigo.

## Verificações

Execute os testes automatizados com:

```bash
python -m unittest discover -s tests -v
```

Os testes cobrem CSRF, permissões administrativas, privacidade das reservas, validação de datas, neutralização de fórmulas CSV e cabeçalhos de segurança.
