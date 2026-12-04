# Luxury Wheels

Aplicação web de estudo para pesquisar veículos, estimar reservas e acompanhar os próprios pedidos. O projeto usa Flask, SQLAlchemy, SQLite e templates Jinja.

## O que mudou

- Interface renovada com uma paleta sóbria, página inicial editorial e layouts adaptados para celular.
- Autenticação com senha armazenada em hash, sessões protegidas, limitação de tentativas e proteção CSRF em todos os formulários de alteração.
- Edição do catálogo reservada a administradores; contas novas começam sem privilégios.
- Reservas verificam datas, disponibilidade, manutenção, forma de pagamento e preço no servidor.
- Páginas de reserva e exportação mostram apenas dados da conta autenticada.
- Exportação CSV neutraliza células que poderiam ser interpretadas como fórmulas.
- Cabeçalhos de segurança, política de conteúdo e dependências com intervalos de versão definidos.

## Executar localmente

Requer Python 3.10 ou superior.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export APP_ENV=development
flask --app app init-db
flask --app app run
```

No PowerShell, ative o ambiente com `.venv\Scripts\Activate.ps1` e defina cada variável com `$env:APP_ENV="development"`.

A aplicação abre em `http://127.0.0.1:5000`. Em desenvolvimento, se `SECRET_KEY` não for definida, é gerada uma chave temporária; as sessões serão invalidadas ao reiniciar. Defina uma chave local se quiser manter as sessões entre reinícios.

## Conta administradora

Registre uma conta pela interface. Depois, no terminal do projeto, promova somente a conta que administra o catálogo:

```bash
flask --app app promote-admin NOME_DE_USUARIO
```

Para remover o acesso de administrador:

```bash
flask --app app demote-admin NOME_DE_USUARIO
```

A migração de banco adiciona o campo de administrador sem apagar as contas antigas. A primeira conta criada nunca recebe privilégios automaticamente.

## Configuração para produção

Não use a chave antiga `luxury-secret`: ela esteve no código público e deve ser considerada comprometida. Em produção, configure uma nova chave aleatória como variável de ambiente e mantenha HTTPS ativo:

```text
APP_ENV=production
SECRET_KEY=<valor aleatório longo e exclusivo>
SESSION_COOKIE_SECURE=true
DATABASE_URL=<endereço do banco persistente>
RATELIMIT_STORAGE_URI=<armazenamento partilhado, por exemplo Redis>
```

Use um banco persistente. O SQLite local é útil para desenvolvimento e demonstração com uma instância; para várias instâncias ou uso real, configure PostgreSQL através de `DATABASE_URL`. O limitador usa memória local por padrão; em produção com mais de um processo, configure armazenamento partilhado para que os limites não sejam reiniciados nem divididos entre processos.

A aplicação não processa pagamentos. As opções exibidas registram apenas a forma de pagamento escolhida.

## Verificações

Execute a revisão automatizada de controles com:

```bash
python -m unittest discover -s tests -v
```

Os testes cobrem CSRF, permissões de administrador, isolamento das reservas, validação de datas, neutralização de fórmulas CSV e cabeçalhos de segurança.
