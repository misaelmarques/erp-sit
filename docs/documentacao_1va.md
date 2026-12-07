# Documentação Técnica — 1ª VA (TechFix ERP)

**Instituição:** Universidade Federal do Agreste de Pernambuco (UFAPE)  
**Curso:** Bacharelado em Ciência da Computação  
**Disciplina:** Sistemas de Informação e Tecnologias (2026.2)  
**Professor:** Dr. Assuero Fonseca Ximenes  
**Sistema:** TechFix ERP — Sistema Integrado de Gestão para Assistência Técnica de Informática e Eletrônicos

---

## 1. Descrição do Sistema

### 1.1 Contextualização do Projeto
A **TechFix** é uma empresa de **Assistência Técnica de Informática e Eletrônicos** (manutenção de notebooks, smartphones, desktops, monitores e periféricos), que também comercializa peças de reposição e acessórios de balcão.

Em empresas desse porte, o controle manual em planilhas isoladas gera falhas frequentes: divergência de estoque quando peças são aplicadas em reparos, falta de rastreabilidade de quem alterou um pedido, dificuldade em acompanhar o tempo de atendimento (SLA) de cada Ordem de Serviço e desalinhamento entre vendas/compras realizadas e o fluxo de caixa real.

### 1.2 Objetivo do Sistema
Implementar um **ERP simplificado, integrado e persistente em banco relacional (PostgreSQL/Supabase)** que represente o fluxo operacional real da assistência técnica — desde a aquisição de peças com fornecedores até a execução de Ordens de Serviço, vendas diretas e consolidação financeira — gerando histórico temporal íntegro para a camada de Business Intelligence (BI / Dashboard) da **2ª VA**.

### 1.3 Escopo das Funcionalidades Implementadas (1ª VA)
- **Autenticação Google (OIDC) e Controle de Acesso (RBAC)** com 3 perfis (`ADMIN`, `OPERADOR`, `VISUALIZADOR`) e rastreabilidade por usuário em todas as operações.
- **Cadastros Base:** CRUD completo com exclusão lógica (*soft delete*) para Clientes, Equipamentos, Fornecedores, Categorias de Produto, Produtos/Peças e Serviços Técnicos.
- **Controle de Estoque:** Posição em tempo real, alertas de estoque mínimo, localização física, histórico imutável (Kardex) e ajustes de inventário auditados.
- **Compras:** Registro e recebimento de pedidos de compra com cálculo automático de custo médio ponderado, entrada no estoque e geração parcelada de Contas a Pagar.
- **Operacional (Ordens de Serviço):** Ciclo completo de atendimento (`ABERTA → EM_DIAGNOSTICO → AGUARDANDO_APROVACAO → EM_EXECUCAO → CONCLUIDA → FATURADA`), alocação de serviços e peças (com baixa automática no estoque), histórico temporal de SLA e faturamento integrado.
- **Vendas:** Orçamentos, vendas diretas de balcão, faturamento de OS e emissão de **comprovantes em PDF (`fpdf2`)**.
- **Financeiro:** Contas a Receber, Contas a Pagar, parcelamento, baixas parciais e totais em contas financeiras (`Caixa` / `Banco`), lançamentos avulsos (despesas fixas/operacionais), Fluxo de Caixa realizado x projetado e **Conciliação**.

---

## 2. Descrição dos Módulos

| Módulo | Papel no Sistema | Principais Relações |
| :--- | :--- | :--- |
| **Autenticação e RBAC** | Identifica usuários via conta Google (`st.login()`), sincroniza perfis na tabela `usuarios` e aplica permissões por ação. | Integrado a todos os módulos (registra `usuario_id` em cada operação). |
| **Cadastros** | Mantém as entidades mestres da empresa (clientes, equipamentos, fornecedores, categorias, produtos e serviços). | Base consumida por Compras, Estoque, Operacional, Vendas e Financeiro. |
| **Estoque** | Controla saldos disponíveis, localização, estoque mínimo e o ledger imutável (`movimentacoes_estoque`). | Recebe entradas de Compras, saídas de Operacional (OS) e Vendas, além de ajustes de inventário e estornos. |
| **Compras** | Gerencia aquisições de peças e insumos junto a fornecedores. | Consome Cadastros; ao receber, atualiza Estoque (com custo médio) e cria Contas a Pagar no Financeiro. |
| **Operacional (OS)** | Representa a atividade-fim da empresa: diagnóstico e reparo de equipamentos. | Consome Cadastros; baixa peças no Estoque; grava histórico de SLA; gera Venda e Contas a Receber ao faturar. |
| **Vendas** | Controla orçamentos, vendas diretas, faturamento de OS e emissão de comprovantes PDF. | Consome Cadastros; baixa Estoque em vendas diretas; gera Contas a Receber no Financeiro. |
| **Financeiro** | Consolida todos os impactos monetários: Contas a Pagar/Receber, baixas, Fluxo de Caixa e Conciliação. | Recebe títulos automáticos de Compras, Vendas e OS, além de despesas/receitas manuais. |

---

## 3. Modelo de Dados (MER)

O banco de dados PostgreSQL (hospedado no Supabase e versionado com **Alembic**) é composto por **16 tabelas** com chaves estrangeiras, índices de busca temporal e `CheckConstraints` de integridade:

```mermaid
erDiagram
    usuarios ||--o{ ordens_servico : atende
    clientes ||--o{ equipamentos : possui
    categorias_produto ||--o{ produtos : classifica
    produtos ||--o{ movimentacoes_estoque : registra
    fornecedores ||--o{ compras : fornece
    compras ||--|{ compra_itens : contem
    produtos ||--o{ compra_itens : compoe
    clientes ||--o{ ordens_servico : solicita
    equipamentos ||--o{ ordens_servico : recebe
    ordens_servico ||--o{ os_servicos : executa
    servicos ||--o{ os_servicos : referencia
    ordens_servico ||--o{ os_pecas : consome
    produtos ||--o{ os_pecas : utiliza
    ordens_servico ||--o{ os_historico : evolui
    clientes ||--o{ vendas : realiza
    ordens_servico |o--o| vendas : origina
    vendas ||--|{ venda_itens : detalha
    contas_financeiras ||--o{ movimentacoes_financeiras : movimenta
    titulos_financeiros ||--o{ movimentacoes_financeiras : liquida
    clientes ||--o{ titulos_financeiros : deve
    fornecedores ||--o{ titulos_financeiros : recebe
```

### Principais Entidades e Preparação para a 2ª VA (BI)
- **Temporalidade:** Todas as operações armazenam `TIMESTAMPTZ` (`criado_em`, `aberta_em`, `iniciada_em`, `concluida_em`, `faturada_em`, `data_movimentacao`, `data_vencimento`).
- **Snapshots de Custo (`custo_unitario_snapshot`):** Gravados em `os_pecas` e `venda_itens` no momento da operação, permitindo o cálculo exato de **margem bruta histórica** na 2ª VA mesmo quando o custo do produto mudar em compras futuras.
- **Histórico de SLA (`os_historico`):** Registra cada transição de status da OS, viabilizando indicadores de tempo médio por etapa e gargalos operacionais.

---

## 4. Integração entre Módulos

Todas as operações que envolvem múltiplos módulos executam dentro de **transações ACID do PostgreSQL via SQLAlchemy** (`with get_session() as session:`). Se qualquer validação falhar (ex.: estoque insuficiente), toda a operação sofre *rollback* automático.

```mermaid
flowchart LR
    CMP["Compras (Recebimento)"] -->|"ENTRADA_COMPRA + Custo Médio"| EST["Estoque"]
    CMP -->|"Títulos PAGAR (parcelas)"| FIN["Financeiro"]
    OS["Operacional (OS)"] -->|"Aplicação de peça: SAIDA_OS"| EST
    OS -->|"Faturamento de OS"| VND["Vendas"]
    VND -->|"Venda Direta: SAIDA_VENDA"| EST
    VND -->|"Títulos RECEBER + PDF"| FIN
    FIN -->|"Baixas + Conciliação"| CAIXA["Fluxo de Caixa"]
```

### Fluxos Transacionais Multi-Módulo
1. **Recebimento de Compra (`CompraService.receber_compra`):**
   `Compra (RASCUNHO → RECEBIDA)` → grava `ENTRADA_COMPRA` em `movimentacoes_estoque` → recalcula `preco_custo` (custo médio ponderado) e incrementa `estoque_atual` → gera 1..N títulos `PAGAR` em `titulos_financeiros`.
2. **Consumo de Peça na OS (`OSService.adicionar_peca`):**
   Valida disponibilidade → grava `SAIDA_OS` em `movimentacoes_estoque` e reduz `estoque_atual` → registra `os_pecas` com `custo_unitario_snapshot` → recalcula totais da OS.
3. **Faturamento de OS (`VendaService.faturar_ordem_servico`):**
   Valida OS `CONCLUIDA` → cria `Venda` (`FATURAMENTO_OS`) copiando serviços e peças (sem duplicar baixa de estoque) → altera OS para `FATURADA` gravando `os_historico` → gera títulos `RECEBER` (com liquidação imediata opcional no Fluxo de Caixa) → libera comprovante PDF.
4. **Faturamento de Venda Direta (`VendaService.faturar_venda`):**
   Valida estoque de todos os itens → baixa estoque (`SAIDA_VENDA`) → atualiza status para `FATURADA` → gera títulos `RECEBER` e comprovante PDF.

---

## 5. Regras de Negócio

| Regra | Justificativa no Contexto do Negócio |
| :--- | :--- |
| **Saldo de estoque nunca negativo** (`CheckConstraint >= 0` + `EstoqueInsuficienteError`) | Impede faturar vendas ou aplicar peças em OS sem disponibilidade física real. |
| **Histórico imutável (*append-only*) e *soft delete*** | Cadastros usam `ativo = False`; movimentações de estoque, histórico de OS e fluxo de caixa nunca são apagados ou sobrescritos — cancelamentos geram estornos explícitos, preservando integridade para auditoria e BI (Seção 9.3). |
| **Custo médio ponderado no recebimento de compras** | Mantém o valor de inventário e a margem de lucro realistas diante de variações de preço dos fornecedores. |
| **Separação entre Orçamento e Venda Faturada** | Orçamentos permitem negociar com o cliente sem reservar/baixar estoque nem poluir o financeiro antes da aprovação. |
| **Faturamento exclusivo de OS concluída** | Garante que apenas reparos finalizados entrem no faturamento e no contas a receber, sem risco de baixa duplicada de peças. |
| **Controle de Acesso RBAC (`ADMIN`, `OPERADOR`, `VISUALIZADOR`)** | Protege operações sensíveis (gestão de perfis, estornos após efetivação, conciliação bancária e desativação de cadastros) ao perfil `ADMIN`, enquanto `OPERADOR` conduz a rotina diária e `VISUALIZADOR` consulta em modo leitura. |

---

## 6. Arquitetura do Sistema

O projeto adota uma **Arquitetura em Camadas Clássica (`UI → Services → Repositories → Models/DB`)**:

- **`src/ui/` (`app.py`, `components.py`, `pages/`):** Interface Streamlit multipage (`st.navigation`). Responsável apenas por entrada de dados, exibição de tabelas/feedback e download de PDFs — sem SQL ou regras de negócio.
- **`src/services/`:** Núcleo de regras de negócio, validações RBAC e orquestração transacional ACID entre módulos. Por ser 100% desacoplada do Streamlit, a camada é testada diretamente via `pytest` (`tests/test_erp_integration.py`).
- **`src/repositories/`:** Isola todas as consultas SQLAlchemy por domínio, facilitando manutenção e reuso.
- **`src/models/` e `alembic/`:** Mapeamento ORM declarativo (SQLAlchemy 2.0) e migrações versionadas para evolução segura do schema no PostgreSQL/Supabase.
- **`src/auth/` e `src/config/`:** Integração OIDC Google (`st.login()`), RBAC e leitura segura de `st.secrets` / `.env`.

### Evolução para a 2ª VA (BI / Dashboard)
Graças à separação em camadas e à modelagem temporal/não-destrutiva, a implementação da 2ª VA exigirá apenas a criação de `src/repositories/analytics_repo.py`, `src/services/bi_service.py` e `src/ui/pages/dashboard.py`, consumindo exclusivamente os dados reais gerados no PostgreSQL pela 1ª VA.
