# Atualização da interface Luxury Wheels

A renovação da interface está aplicada nos templates e nos arquivos em `static/`.

## Direção visual

- Paleta de verde profundo, marfim e dourado suave.
- Capa com a imagem de estrada já existente no projeto e título editorial.
- Cartões de veículos e reservas com hierarquia tipográfica e informações mais fáceis de comparar.
- Formulários com rótulos explícitos, estados visíveis e espaçamento uniforme.
- Menu, cartões e formulários adaptados para celular.

## Fluxos apresentados

1. Página inicial com acesso para explorar veículos ou criar conta.
2. Pesquisa de carros e motos com filtros de marca, categoria, preço e datas.
3. Detalhe do veículo com estimativa de valor antes da confirmação.
4. Gestão de reservas e exportação CSV.
5. Formulários separados de entrada, criação de conta e gestão administrativa.

## Acessibilidade e segurança da interface

- Campos têm rótulos associados e botões têm nomes claros.
- Ícones decorativos são ocultados de leitores de tela.
- O cálculo de preço é anunciado como atualização dinâmica.
- Imagens sem URL válida usam uma ilustração local.
- Scripts inline e manipuladores `onerror`/`onsubmit` foram removidos; a lógica fica em `static/js/main.js`.
- Bootstrap e Bootstrap Icons usam versões fixas e verificações SRI.

O resumo da aplicação e as instruções de execução ficam no `README.md`.
