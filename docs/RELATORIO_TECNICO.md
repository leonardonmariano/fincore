# RELATÓRIO TÉCNICO — FINCORE

- **Processo Seletivo:** CODE Jr. — 2027.1
- **Desafio:** DEV1 — Engenharia de Software
- **Projeto:** FinCore — Sistema de Gestão Financeira
- **Candidato:** Leonardo N. Mariano
- **Data:** Dezembro de 2026
- **Repositório:** https://github.com/leonardonmariano/fincore

---

## 1. Contextualização do problema

O FinCore foi desenvolvido a partir da necessidade de centralizar e organizar as informações financeiras de uma empresa fictícia que realizava o controle de receitas, despesas e compromissos por meio de planilhas dispersas.

Essa forma de gerenciamento dificulta a identificação de valores disponíveis, contas vencidas, compromissos futuros e resultados financeiros.

O objetivo do projeto é oferecer uma solução centralizada para o gerenciamento dessas informações, priorizando a integridade dos registros, a precisão dos cálculos financeiros e a facilidade de utilização.

## 2. Interpretação do desafio

A proposta foi interpretada a partir de quatro módulos obrigatórios:

- Cadastro e gerenciamento de transações financeiras.
- Controle de contas a pagar e a receber.
- Gerenciamento de transações recorrentes.
- Fluxo de caixa e relatórios financeiros.

Além dos requisitos obrigatórios, o projeto contempla diferenciais técnicos, como interface gráfica, testes automatizados, documentação interativa da API, exportação de relatórios e configurações de containerização e integração contínua.

A solução busca manter um equilíbrio entre organização, confiabilidade e facilidade de manutenção.

## 3. Arquitetura da solução

O FinCore utiliza uma arquitetura em camadas, com separação entre interface, acesso à aplicação, regras de negócio e persistência de dados.

| Camada | Responsabilidade |
|---|---|
| Frontend | Interface e interação com o usuário |
| Routes | Recebimento das requisições HTTP |
| Schemas | Validação e estruturação dos dados |
| Services | Regras de negócio |
| Repositories | Comunicação com o banco de dados |
| Database | Conexões, transações e estrutura de armazenamento |
| Tests | Validação automatizada do comportamento do sistema |

O fluxo principal de comunicação segue a estrutura:

Interface → API → Serviços → Repositórios → Banco de dados.

Essa organização facilita a manutenção, a identificação de problemas e a realização de testes, além de evitar a concentração de responsabilidades em um único componente.

## 4. Principais decisões técnicas

### 4.1 Escolha das tecnologias

A escolha do Python ocorreu principalmente pela clareza de sua sintaxe, facilidade de desenvolvimento e amplo ecossistema de bibliotecas, permitindo concentrar os esforços na resolução do problema proposto.

O FastAPI foi escolhido por oferecer uma estrutura moderna para o desenvolvimento de APIs REST, integração com o Pydantic para validação de dados, tipagem e geração automática de documentação por meio do Swagger e do OpenAPI.

O SQLite foi adotado por sua simplicidade de configuração, facilidade de distribuição e capacidade de atender aos requisitos do desafio sem a necessidade de instalar e administrar um servidor de banco de dados separado.

A combinação dessas tecnologias oferece um equilíbrio entre simplicidade, produtividade, organização e confiabilidade, sendo adequada ao escopo inicial do FinCore. Em um cenário de expansão, seria possível avaliar a migração para um banco de dados como o PostgreSQL.

### 4.2 Precisão monetária

Os valores financeiros são armazenados em centavos inteiros, evitando problemas de arredondamento associados à representação de números em ponto flutuante.

Por exemplo, um valor de R$ 150,75 é representado internamente como 15075 centavos.

### 4.3 Integridade e concorrência

A aplicação utiliza restrições no banco de dados, chaves estrangeiras, consultas SQL parametrizadas e operações condicionais de escrita.

Esses mecanismos contribuem para evitar inconsistências, duplicidades e alterações indevidas em registros financeiros, inclusive quando existem operações simultâneas.

### 4.4 Validação e tratamento de exceções

A validação das entradas utiliza o Pydantic, complementado pelas restrições do SQLite.

As datas devem seguir o formato AAAA-MM-DD, e os campos textuais não permitem caracteres nulos.

O tratamento de exceções utiliza códigos HTTP consistentes, diferenciando entradas inválidas, registros inexistentes, conflitos de operação e indisponibilidade temporária do banco de dados.

## 5. Regras de negócio

### 5.1 Transações financeiras

O sistema permite cadastrar, consultar, atualizar e remover receitas e despesas, respeitando as restrições relacionadas ao estado de cada transação.

Os estados disponíveis são:

- Pendente.
- Liquidado.
- Cancelado.

Transações liquidadas ou canceladas não podem ser modificadas ou removidas.

### 5.2 Contas a pagar e a receber

As receitas pendentes representam valores a receber, enquanto as despesas pendentes representam compromissos a pagar.

Uma conta é considerada vencida quando permanece pendente e sua data de vencimento é anterior à data de referência.

A liquidação registra a data efetiva do pagamento ou recebimento e impede que uma mesma transação seja liquidada novamente.

### 5.3 Transações recorrentes

As recorrências permitem gerar receitas e despesas mensais dentro de um período informado.

Para evitar duplicidades, cada regra de recorrência pode gerar somente uma ocorrência por mês.

Quando o dia configurado não existe em determinado mês, utiliza-se o último dia válido daquele mês, preservando o dia originalmente configurado para os meses seguintes.

### 5.4 Fluxo de caixa e relatórios

Os relatórios financeiros distinguem valores realizados de compromissos pendentes.

Os valores realizados utilizam a data de liquidação, enquanto os valores pendentes utilizam a data de vencimento. Transações canceladas são excluídas dos cálculos.

O saldo realizado corresponde à diferença entre receitas recebidas e despesas pagas.

O saldo projetado corresponde ao saldo realizado, acrescido dos valores a receber e descontados os valores a pagar.

### 5.5 Interface e exportações

A interface gráfica possui nove telas integradas à API, permitindo consultar indicadores, cadastrar transações e acompanhar a situação financeira.

Os relatórios também podem ser exportados nos formatos CSV e PDF, utilizando os resultados financeiros calculados pelo sistema.

## 6. Dificuldades encontradas

Minha maior dificuldade durante o desenvolvimento foi garantir a consistência e a integridade das informações financeiras. Diferentemente de um sistema CRUD convencional, o FinCore exige atenção especial aos estados das transações, à precisão dos valores monetários, às datas de vencimento e liquidação e à prevenção de duplicidades.

Outro desafio foi compreender o funcionamento da concorrência no banco de dados, principalmente em situações nas quais duas operações poderiam tentar modificar o mesmo registro simultaneamente.

Também foi necessário aprofundar meus conhecimentos sobre validação de dados, tratamento de exceções e testes automatizados. Ao longo do desenvolvimento, utilizei estudos, documentação, exemplos e ferramentas de inteligência artificial para compreender conceitos de arquitetura, concorrência e boas práticas, além de avaliar soluções técnicas.

## 7. Testes e validação

O projeto utiliza testes automatizados para verificar as regras de negócio, a integridade do banco de dados, os endpoints da API, a concorrência, as exportações e o funcionamento da interface gráfica.

Os testes utilizam bancos temporários e isolados, evitando alterações nos registros do banco principal.

### Resultados obtidos

A execução realizada em 14 de dezembro de 2026 apresentou os seguintes resultados:

| Categoria | Testes |
|---|---:|
| Conexão, configuração, isolamento e schema | 47 |
| Transações financeiras e contas | 52 |
| Recorrências e geração mensal | 69 |
| Fluxo de caixa e relatórios | 33 |
| Concorrência | 92 |
| Exportações | 29 |
| Interface gráfica | 58 |
| Validação de entradas | 239 |
| **Total** | **619** |

- Testes aprovados: 619.
- Testes com falha: 0.
- Testes ignorados: 0.
- Taxa de aprovação na suíte executada: 100%.
- Tempo da última execução registrada: 51,97 segundos.

Os resultados demonstram que a aplicação apresentou o comportamento esperado nos cenários automatizados avaliados.

As dependências também foram verificadas, sem identificação de conflitos.

## 8. Limitações e melhorias futuras

Apesar das funcionalidades implementadas, existem possibilidades de evolução do sistema:

- Implementação de autenticação e controle de acesso.
- Separação das informações financeiras por usuário.
- Paginação e ampliação dos filtros de pesquisa.
- Migrações versionadas do banco de dados.
- Novas periodicidades para transações recorrentes.
- Ampliação dos indicadores financeiros.
- Migração para PostgreSQL em cenários de maior concorrência.
- Implantação em ambiente de produção.

O projeto possui configuração de Docker e integração contínua por meio do GitHub Actions. Entretanto, até a elaboração deste relatório, essas configurações ainda não foram validadas mediante execução completa nos respectivos ambientes.

## 9. Conclusão

O desenvolvimento do FinCore permitiu ampliar meus conhecimentos sobre engenharia de software e compreender melhor as diferentes etapas da construção de uma aplicação.

Aprendi sobre organização de projetos em camadas, desenvolvimento de APIs REST, persistência de dados, validação de entradas, tratamento de exceções e integração entre frontend e backend.

Também aprofundei meus conhecimentos sobre Git e GitHub, testes automatizados, integridade de dados, concorrência e configuração de ambientes de desenvolvimento.

Um dos principais aprendizados foi entender que desenvolver um sistema não significa apenas implementar funcionalidades, mas também garantir que elas sejam confiáveis, organizadas, testáveis e preparadas para futuras manutenções.

O FinCore contempla os quatro módulos funcionais obrigatórios e apresenta diferenciais voltados à qualidade técnica e à experiência do usuário.

## 10. Utilização de inteligência artificial e contribuições

Durante o desenvolvimento do FinCore, ferramentas de inteligência artificial foram utilizadas como apoio de estudo e consulta técnica, em conformidade com as diretrizes do processo seletivo:

- **Esclarecimento de conceitos:** apoio na compreensão de fundamentos de Python, FastAPI, SQLite, arquitetura em camadas, programação orientada a objetos, controle de versão com Git e tratamento de concorrência.
- **Consulta a exemplos, sintaxe e boas práticas:** análise de padrões de validação de entradas, estruturação de APIs REST e organização de código.
- **Interface frontend:** auxílio na construção das telas, formulários, dashboards e integração visual em HTML, CSS e JavaScript.

O detalhamento completo das consultas e apoios realizados está registrado no arquivo `docs/CONTRIBUICOES_IA.md`.
