# Documentação Técnica — 1ª VA (TechFix ERP)

**Instituição:** Universidade Federal do Agreste de Pernambuco (UFAPE)  
**Curso:** Bacharelado em Ciência da Computação  
**Disciplina:** Sistemas de Informação e Tecnologias (2026.2)  
**Professor:** Dr. Assuero Fonseca Ximenes  
**Aluno(a):** Misael Marques  
**Sistema:** TechFix ERP — Sistema Integrado de Gestão para Assistência Técnica de Informática e Eletrônicos  
**Repositório GitHub:** https://github.com/misaelmarques/erp-sit  
**Aplicação Publicada (Streamlit Community Cloud):** `<INSERIR_URL_STREAMLIT_CLOUD>`

> **Atenção antes da entrega final:** substitua `<INSERIR_URL_STREAMLIT_CLOUD>` pela URL definitiva da aplicação publicada no Streamlit Community Cloud (e, se aplicável, inclua matrícula ou demais integrantes no campo `Aluno(a)`).

---

## Sumário

1. [Descrição do Sistema](#1-descrição-do-sistema)
2. [Descrição dos Módulos](#2-descrição-dos-módulos)
3. [Modelo de Dados (MER)](#3-modelo-de-dados-mer)
4. [Integração entre Módulos](#4-integração-entre-módulos)
5. [Regras de Negócio](#5-regras-de-negócio)
6. [Arquitetura e Infraestrutura do Sistema](#6-arquitetura-e-infraestrutura-do-sistema)
7. [Geração de Dados (Preparação para a 2ª VA) e Verificação](#7-geração-de-dados-preparação-para-a-2ª-va-e-verificação)
8. [Roteiro de Demonstração da 1ª VA (Seção 9.5)](#8-roteiro-de-demonstração-da-1ª-va-seção-95)

---

## 1. Descrição do Sistema

### 1.1 Contextualização do Projeto (Empresa e Processos de Negócio)
A **TechFix** é uma empresa fictícia baseada em casos reais do setor de **Assistência Técnica de Informática e Eletrônicos**, atuando na manutenção corretiva e preventiva de notebooks, smartphones, desktops, monitores e periféricos, além da comercialização direta de peças de reposição, acessórios e insumos no balcão.

As principais atividades operacionais da empresa seguem um ciclo integrado de ponta a ponta:
1. **Gestão de Cadastros Mestres:** registro de clientes (PF/PJ), seus equipamentos (com número de série e acessórios), fornecedores, catálogo de peças/acessórios e tabela de serviços técnicos.
2. **Suprimentos e Compras:** reposição de peças e insumos junto a fornecedores, com recebimento físico que alimenta o estoque e gera compromissos financeiros (Contas a Pagar).
3. **Atendimento Técnico (Ordens de Serviço):** recebimento do equipamento, registro do defeito relatado, diagnóstico técnico, aprovação do cliente, execução do reparo com alocação de mão de obra e consumo real de peças do estoque, até a conclusão e entrega.
4. **Operação Comercial (Vendas e Orçamentos):** elaboração de orçamentos, vendas diretas de balcão, faturamento das Ordens de Serviço concluídas e emissão de comprovantes em PDF.
5. **Consolidação Financeira:** controle de Contas a Pagar e Contas a Receber (à vista ou parceladas), registro de baixas parciais ou totais em contas financeiras (`Caixa` / `Banco`), despesas operacionais avulsas, acompanhamento do Fluxo de Caixa realizado x projetado e conciliação bancária.

Em assistências técnicas que operam com controles manuais ou planilhas isoladas, ocorrem problemas críticos recorrentes:
- **Divergência de estoque:** peças utilizadas na bancada de reparo não são baixadas corretamente, causando rupturas inesperadas ou vendas sem saldo físico.
- **Perda de rastreabilidade:** impossibilidade de identificar quem alterou um pedido, aplicou um desconto, movimentou o estoque ou conciliou um lançamento financeiro.
- **Falta de visibilidade de SLA e margem:** dificuldade em medir o tempo médio de atendimento por etapa da Ordem de Serviço e a margem real diante de variações no custo das peças.
- **Desalinhamento financeiro:** vendas e compras registradas sem reflexo automático nos títulos a receber/pagar e no fluxo de caixa.

### 1.2 Objetivo do Sistema
Desenvolver um **Sistema Integrado de Gestão (ERP simplificado)** em Python e Streamlit, com persistência relacional em **PostgreSQL (Supabase)** e autenticação via **Google OIDC**, que simule o funcionamento integrado de uma assistência técnica real. O sistema garante integridade referencial, execução transacional atômica entre módulos, controle de acesso baseado em papéis (RBAC) e geração de histórico temporal imutável (*append-only*) — formando a base de dados real, coerente e estruturada que alimentará a camada analítica de **Business Intelligence (BI / Dashboard)** na **2ª VA**.

### 1.3 Escopo das Funcionalidades Implementadas (1ª VA)
- **Autenticação Google (OIDC) e Controle de Acesso (RBAC):** login via `st.login("google")`, sincronização automática na tabela `usuarios`, três perfis (`ADMIN`, `OPERADOR`, `VISUALIZADOR`), proteção de ações sensíveis e registro de `usuario_id` em todas as operações transacionais.
- **Cadastros Base (CRUD Completo com *Soft Delete*):** manutenção (criar, consultar, editar e ativar/desativar) de Clientes, Equipamentos, Fornecedores, Categorias de Produto, Produtos/Peças e Serviços Técnicos, além de visão 360° de Clientes e Equipamentos.
- **Controle de Estoque:** posição de saldo em tempo real, localização física, alertas automáticos de estoque baixo/crítico (`saldo <= estoque_minimo`), valorização por custo médio ponderado, histórico imutável (Kardex) filtrável por produto/módulo/tipo e ajustes de inventário com justificativa obrigatória.
- **Compras:** criação de pedidos em `RASCUNHO`, recebimento atômico com cálculo de custo médio ponderado, entrada no estoque (`ENTRADA_COMPRA`), geração automática de Contas a Pagar parceladas e cancelamento administrativo com estorno integral de estoque e financeiro.
- **Operacional (Ordens de Serviço):** abertura de OS vinculada a cliente e equipamento, máquina de estados validada (`ABERTA → EM_DIAGNOSTICO → AGUARDANDO_APROVACAO → EM_EXECUCAO → CONCLUIDA → FATURADA`), adição e remoção de serviços técnicos e peças na OS editável (com baixa imediata no estoque, snapshot de custo e devolução automática em caso de remoção), aplicação de desconto com recálculo automático de totais, histórico temporal de transições para SLA (`os_historico`), emissão de PDF da OS e cancelamento com devolução automática das peças ao estoque.
- **Vendas e Orçamentos:** criação de orçamentos de balcão (sem impacto imediato no estoque/financeiro), faturamento de vendas diretas (com baixa de estoque e geração de Contas a Receber), faturamento integrado de OS concluídas (sem duplicar baixa de estoque), cancelamento administrativo com estorno e geração de comprovantes em **PDF (`fpdf2`)**.
- **Financeiro:** gestão de Contas Financeiras (`Caixa Balcão` e `Conta Corrente Principal` criadas por padrão, além de cadastro de novas contas por `ADMIN`), Contas a Pagar e a Receber integradas aos demais módulos, lançamentos avulsos (despesas/receitas manuais), baixas parciais e totais, cancelamento de títulos com lançamento reverso no caixa, **Fluxo de Caixa realizado x projetado** e **Conciliação** auditada.
- **Visão Operacional (Início):** painel inicial resumindo clientes ativos, OS em andamento, alertas de estoque e posição de caixa em tempo real para navegação rápida.

---

## 2. Descrição dos Módulos

O TechFix ERP implementa todos os módulos mínimos exigidos para a 1ª VA (Seção 9.1 da especificação), com a camada de **Business Intelligence** estruturalmente preparada para ser acoplada na **2ª VA**.

### 2.1 Mapeamento dos Módulos Desenvolvidos

| Módulo | Papel no Sistema | Funcionalidades Implementadas | Relações e Integrações |
| :--- | :--- | :--- | :--- |
| **Autenticação e Controle de Acesso (RBAC)** | Garante identificação dos usuários via Google OIDC e restringe ações conforme o perfil atribuído. | Login com Google (`st.login`), sincronização na tabela `usuarios`, gestão de perfis (`ADMIN`, `OPERADOR`, `VISUALIZADOR`), ativação/desativação de contas e registro de `ultimo_login_em`. | Integrado a todos os módulos; fornece o ator (`Usuario`) validado pelas regras RBAC e gravado em `usuario_id` / `criado_por_id` / `conciliado_por_id`. |
| **Cadastros** | Mantém as entidades mestres centrais do domínio de assistência técnica. | CRUD completo com *soft delete* (`ativo`) para Clientes (PF/PJ), Equipamentos, Fornecedores, Categorias de Produto, Produtos/Peças e Serviços Técnicos; busca e visão 360° do cliente. | Serve como base referencial obrigatória consumida por Compras, Estoque, Operacional (OS), Vendas e Financeiro. |
| **Compras** | Controla aquisições de peças, acessórios e insumos junto a fornecedores. | Registro de pedidos (`RASCUNHO`), adição de itens com custo unitário, definição de forma de pagamento e parcelas, recebimento atômico (`RECEBIDA`) e cancelamento (`CANCELADA`). | Consome Fornecedores e Produtos (Cadastros); ao receber, gera entradas no Estoque (com custo médio) e títulos `PAGAR` no Financeiro; ao cancelar após recebimento, estorna ambos. |
| **Estoque** | Controla disponibilidade física, localização, alertas e histórico de movimentações. | Consulta de saldo atual, filtro de itens em alerta (`CRÍTICO` / `BAIXO` / `OK`), cálculo de valor total em estoque, Kardex imutável (`movimentacoes_estoque`) e ajuste de inventário auditado. | Centralizado em `EstoqueService`; recebe entradas de Compras, saídas de Operacional (OS) e Vendas, ajustes manuais de inventário e estornos explícitos de cancelamentos. |
| **Operacional (Ordens de Serviço)** | Representa a atividade-fim da empresa: diagnóstico, reparo e controle de SLA. | Abertura de OS, máquina de estados validada, registro de defeito/diagnóstico/solução, adição e remoção de serviços e peças na OS editável, aplicação de desconto, histórico temporal (`os_historico`), emissão de PDF da OS e cancelamento. | Consome Clientes, Equipamentos, Serviços, Produtos e Técnicos; baixa peças imediatamente no Estoque (`SAIDA_OS`) e estorna na remoção/cancelamento; ao faturar, origina uma `Venda` e títulos `RECEBER` no Financeiro. |
| **Vendas** | Controla operações comerciais, faturamento e emissão de comprovantes. | Orçamentos de balcão, vendas diretas com desconto e parcelamento, faturamento de OS concluídas, histórico de vendas, cancelamento com estorno e emissão de comprovantes em PDF (`fpdf2`). | Consome Clientes e Produtos; baixa Estoque (`SAIDA_VENDA`) em vendas diretas; vincula-se 1:1 à `OrdemServico` no faturamento de OS; gera títulos `RECEBER` no Financeiro. |
| **Financeiro** | Consolida todos os impactos monetários gerados pelas operações da empresa. | Contas Financeiras (`CAIXA`/`BANCO`), Contas a Pagar e a Receber, parcelamento automático, lançamentos manuais, baixas parciais/totais, Fluxo de Caixa realizado x projetado e Conciliação. | Recebe títulos automáticos de Compras (`PAGAR`), Vendas (`RECEBER`) e Operacional/OS (`RECEBER`), além de lançamentos manuais; registra movimentações imutáveis no caixa. |
| **Integração entre Módulos** | Garante coerência transacional e propagação automática de efeitos entre setores. | Orquestração ACID em `src/services/` via `get_session()`, rastreabilidade cruzada (`origem_modulo` + `origem_id`) e estornos sincronizados. | Conecta transversalmente Cadastros, Compras, Estoque, Operacional, Vendas e Financeiro sem módulos isolados. |
| **Business Intelligence *(2ª VA)*** | Transformará os dados operacionais gerados na 1ª VA em KPIs e dashboards analíticos. | *Fora do escopo funcional da 1ª VA*, porém estruturalmente suportado por timestamps, snapshots de custo, Kardex e `os_historico`. | Consumirá exclusivamente as tabelas populadas pelos módulos operacionais no PostgreSQL. |

### 2.2 Organização da Navegação na Interface (UX)
Para proporcionar navegação limpa e intuitiva (inspirada em ERPs de assistência técnica como RepairShopr e Odoo), os módulos foram organizados na interface Streamlit (`app.py`) em **4 pilares principais**, acessíveis via **Barra Superior** ou **Menu Lateral Retrátil** (alternável pelo usuário no popover de conta):
- **Início (`home`):** visão operacional consolidada em tempo real (clientes ativos, OS em andamento, alertas de estoque e saldo financeiro).
- **Comercial (`comercial`):** agrupa *Ordens de Serviço*, *Vendas e Orçamentos* e *Clientes e Equipamentos* (visão 360°).
- **Suprimentos (`suprimentos`):** agrupa *Estoque* (Posição Atual, Kardex e Ajuste de Inventário), *Compras*, *Nova Compra*, *Produtos e Categorias*, *Serviços Técnicos* e *Fornecedores*.
- **Financeiro (`financeiro`):** reúne 4 abas — *Contas a Receber*, *Contas a Pagar*, *Lançamento Avulso* e *Fluxo de Caixa e Conciliação* (que inclui a gestão de *Contas Financeiras*).
- **Usuários e RBAC (`usuarios`):** acessível pelo popover do usuário exclusivamente para perfis `ADMIN`.

---

## 3. Modelo de Dados (MER)

O banco de dados relacional **PostgreSQL** (hospedado no **Supabase** e versionado via **Alembic** em `alembic/versions/3c68f0cd2a47_initial_schema.py`) é composto por **19 tabelas**, com convenção padronizada de nomes para chaves primárias (`pk_`), chaves estrangeiras (`fk_`), unicidade (`uq_`), índices (`ix_`) e restrições de domínio (`ck_`).

### 3.1 Diagrama Entidade-Relacionamento (MER)

```mermaid
erDiagram
    usuarios {
        int id PK
        string google_sub UK
        string email UK
        string nome
        string perfil
        bool ativo
        timestamptz ultimo_login_em
    }

    clientes {
        int id PK
        string tipo_pessoa
        string nome
        string documento UK
        string telefone
        string email
        bool ativo
        int criado_por_id FK
    }

    equipamentos {
        int id PK
        int cliente_id FK
        string tipo
        string marca
        string modelo
        string numero_serie
        bool ativo
    }

    fornecedores {
        int id PK
        string razao_social
        string cnpj UK
        int prazo_entrega_dias
        bool ativo
        int criado_por_id FK
    }

    categorias_produto {
        int id PK
        string nome UK
        string descricao
        bool ativo
    }

    produtos {
        int id PK
        string sku UK
        string nome
        int categoria_id FK
        string tipo
        decimal preco_custo
        decimal preco_venda
        int estoque_atual
        int estoque_minimo
        string localizacao
        bool ativo
    }

    servicos {
        int id PK
        string codigo UK
        string nome
        string categoria
        decimal preco_padrao
        int tempo_estimado_min
        bool ativo
    }

    movimentacoes_estoque {
        int id PK
        int produto_id FK
        string tipo
        int quantidade
        int saldo_anterior
        int saldo_posterior
        decimal custo_unitario
        string origem_modulo
        int origem_id
        int usuario_id FK
        timestamptz criado_em
    }

    compras {
        int id PK
        string numero UK
        int fornecedor_id FK
        string status
        date data_compra
        timestamptz data_recebimento
        decimal valor_total
        string forma_pagamento
        int parcelas
        int usuario_id FK
    }

    compra_itens {
        int id PK
        int compra_id FK
        int produto_id FK
        int quantidade
        decimal custo_unitario
        decimal subtotal
    }

    ordens_servico {
        int id PK
        string numero UK
        int cliente_id FK
        int equipamento_id FK
        int tecnico_id FK
        string status
        string prioridade
        decimal valor_servicos
        decimal valor_pecas
        decimal desconto
        decimal valor_total
        timestamptz aberta_em
        timestamptz iniciada_em
        timestamptz concluida_em
        int criado_por_id FK
    }

    os_servicos {
        int id PK
        int os_id FK
        int servico_id FK
        int quantidade
        decimal valor_unitario
        decimal subtotal
    }

    os_pecas {
        int id PK
        int os_id FK
        int produto_id FK
        int quantidade
        decimal valor_unitario
        decimal custo_unitario_snapshot
        decimal subtotal
        bool baixado_estoque
    }

    os_historico {
        int id PK
        int os_id FK
        string status_anterior
        string status_novo
        string observacao
        int usuario_id FK
        timestamptz criado_em
    }

    vendas {
        int id PK
        string numero UK
        int cliente_id FK
        int os_id FK
        string tipo
        string status
        decimal subtotal
        decimal desconto
        decimal valor_total
        string forma_pagamento
        int parcelas
        timestamptz faturada_em
        int usuario_id FK
    }

    venda_itens {
        int id PK
        int venda_id FK
        int produto_id FK
        int servico_id FK
        string descricao
        int quantidade
        decimal valor_unitario
        decimal custo_unitario_snapshot
        decimal subtotal
    }

    contas_financeiras {
        int id PK
        string nome UK
        string tipo
        decimal saldo_inicial
        bool ativo
    }

    titulos_financeiros {
        int id PK
        string tipo
        string origem_modulo
        int origem_id
        string categoria
        int cliente_id FK
        int fornecedor_id FK
        int numero_parcela
        int total_parcelas
        decimal valor_original
        decimal valor_pago
        date data_emissao
        date data_vencimento
        string status
        int usuario_id FK
    }

    movimentacoes_financeiras {
        int id PK
        int conta_financeira_id FK
        int titulo_id FK
        string tipo
        string categoria
        decimal valor
        string forma_pagamento
        timestamptz data_movimentacao
        bool conciliado
        int conciliado_por_id FK
        int usuario_id FK
    }

    usuarios ||--o{ clientes : cadastra
    usuarios ||--o{ fornecedores : cadastra
    usuarios ||--o{ compras : registra
    usuarios ||--o{ movimentacoes_estoque : executa
    usuarios ||--o{ ordens_servico : atende_ou_cria
    usuarios ||--o{ os_historico : registra
    usuarios ||--o{ vendas : realiza
    usuarios ||--o{ titulos_financeiros : emite
    usuarios ||--o{ movimentacoes_financeiras : movimenta_ou_concilia

    clientes ||--o{ equipamentos : possui
    categorias_produto ||--o{ produtos : classifica
    produtos ||--o{ movimentacoes_estoque : movimenta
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

    clientes ||--o{ vendas : compra
    ordens_servico |o--o| vendas : origina
    vendas ||--|{ venda_itens : detalha
    produtos |o--o{ venda_itens : vende
    servicos |o--o{ venda_itens : fatura

    contas_financeiras ||--o{ movimentacoes_financeiras : recebe_ou_paga
    titulos_financeiros |o--o{ movimentacoes_financeiras : liquida
    clientes |o--o{ titulos_financeiros : deve
    fornecedores |o--o{ titulos_financeiros : recebe
```

### 3.2 Dicionário das Entidades e Principais Relacionamentos

| Grupo | Tabela | Descrição e Papel | Chaves e Restrições Principais |
| :--- | :--- | :--- | :--- |
| **Acesso** | `usuarios` | Usuários autenticados via Google OIDC e seus papéis RBAC. | `PK(id)`, `UK(google_sub)`, `UK(email)`, `perfil` (`ADMIN`/`OPERADOR`/`VISUALIZADOR`). |
| **Cadastros** | `clientes` | Clientes Pessoa Física (`PF`) ou Jurídica (`PJ`). | `PK(id)`, `UK(documento)`, `FK(criado_por_id → usuarios)`, *soft delete* (`ativo`). |
| **Cadastros** | `equipamentos` | Aparelhos dos clientes atendidos em OS. | `PK(id)`, `FK(cliente_id → clientes)`, índice em `numero_serie`. |
| **Cadastros** | `fornecedores` | Fornecedores de peças, acessórios e insumos. | `PK(id)`, `UK(cnpj)`, `FK(criado_por_id → usuarios)`, `CK(prazo_entrega_dias >= 0)`. |
| **Cadastros** | `categorias_produto` | Classificação de produtos (ex.: Armazenamento, Memória RAM, Telas). | `PK(id)`, `UK(nome)`. |
| **Cadastros** | `produtos` | Peças, acessórios e insumos controlados em estoque. | `PK(id)`, `UK(sku)`, `FK(categoria_id → categorias_produto)`, `CK(preco_custo >= 0)`, `CK(preco_venda >= 0)`, `CK(estoque_atual >= 0)`, `CK(estoque_minimo >= 0)`. |
| **Cadastros** | `servicos` | Catálogo de serviços técnicos e tempo estimado de execução. | `PK(id)`, `UK(codigo)`, `CK(preco_padrao >= 0)`, `CK(tempo_estimado_min > 0)`. |
| **Estoque** | `movimentacoes_estoque` | Ledger imutável (*append-only*) do Kardex de estoque. | `PK(id)`, `FK(produto_id → produtos)`, `FK(usuario_id → usuarios)`, `CK(quantidade > 0)`, `CK(saldo_anterior >= 0)`, `CK(saldo_posterior >= 0)`, rastreio por `(origem_modulo, origem_id)`. |
| **Compras** | `compras` | Cabeçalho de pedidos de compra de fornecedores. | `PK(id)`, `UK(numero)`, `FK(fornecedor_id → fornecedores)`, `FK(usuario_id → usuarios)`, `CK(valor_total >= 0)`, `CK(parcelas >= 1)`. |
| **Compras** | `compra_itens` | Itens adquiridos em cada compra (cascata `ON DELETE CASCADE`). | `PK(id)`, `FK(compra_id → compras)`, `FK(produto_id → produtos)`, `CK(quantidade > 0)`, `CK(custo_unitario >= 0)`, `CK(subtotal >= 0)`. |
| **Operacional** | `ordens_servico` | Núcleo operacional da assistência técnica (reparos e SLA). | `PK(id)`, `UK(numero)`, `FK(cliente_id)`, `FK(equipamento_id)`, `FK(tecnico_id)`, `FK(criado_por_id)`, `CK(valor_servicos/valor_pecas/desconto/valor_total >= 0)`. |
| **Operacional** | `os_servicos` | Serviços técnicos alocados em uma OS. | `PK(id)`, `FK(os_id → ordens_servico)`, `FK(servico_id → servicos)`, `CK(quantidade > 0)`, `CK(valor_unitario >= 0)`, `CK(subtotal >= 0)`. |
| **Operacional** | `os_pecas` | Peças consumidas em uma OS com flag de baixa e snapshot de custo. | `PK(id)`, `FK(os_id → ordens_servico)`, `FK(produto_id → produtos)`, `custo_unitario_snapshot`, `baixado_estoque`, `CK(quantidade > 0)`. |
| **Operacional** | `os_historico` | Ledger temporal (*append-only*) de mudanças de status da OS. | `PK(id)`, `FK(os_id → ordens_servico)`, `FK(usuario_id → usuarios)`, índice em `criado_em`. |
| **Vendas** | `vendas` | Orçamentos, vendas diretas de balcão e faturamento de OS. | `PK(id)`, `UK(numero)`, `FK(cliente_id)`, `FK+UK(os_id → ordens_servico)` garantindo relação `1:1` opcional, `CK(subtotal/desconto/valor_total >= 0)`, `CK(parcelas >= 1)`. |
| **Vendas** | `venda_itens` | Itens de produto ou serviço faturados em uma venda. | `PK(id)`, `FK(venda_id → vendas)`, `FK(produto_id)`, `FK(servico_id)`, `custo_unitario_snapshot`, `CK(quantidade > 0)`. |
| **Financeiro** | `contas_financeiras` | Contas de disponibilidade (`CAIXA` ou `BANCO`). | `PK(id)`, `UK(nome)`, `saldo_inicial`. |
| **Financeiro** | `titulos_financeiros` | Contas a Pagar (`PAGAR`) e a Receber (`RECEBER`), parceladas ou à vista. | `PK(id)`, `FK(cliente_id)`, `FK(fornecedor_id)`, `FK(usuario_id)`, `CK(valor_original > 0)`, `CK(valor_pago >= 0)`, `CK(numero_parcela >= 1)`, `CK(total_parcelas >= 1)`, rastreio por `(origem_modulo, origem_id)`. |
| **Financeiro** | `movimentacoes_financeiras` | Ledger imutável (*append-only*) do Fluxo de Caixa realizado e conciliação. | `PK(id)`, `FK(conta_financeira_id)`, `FK(titulo_id)`, `FK(usuario_id)`, `FK(conciliado_por_id)`, `CK(valor > 0)`. |

### 3.3 Decisões de Modelagem para Integridade e BI (2ª VA)
- **Precisão Monetária (`Numeric(12, 2)` + `Decimal`):** todos os valores financeiros e custos usam `NUMERIC(12, 2)` no PostgreSQL e `decimal.Decimal` com `ROUND_HALF_UP` em Python, eliminando erros de ponto flutuante.
- **Temporalidade Completa (`TIMESTAMPTZ`):** todas as operações gravam carimbos de data/hora com fuso horário UTC (`criado_em`, `atualizado_em`, `data_recebimento`, `aberta_em`, `iniciada_em`, `concluida_em`, `faturada_em`, `data_liquidacao`, `data_movimentacao`, `conciliado_em`), viabilizando séries temporais e comparativos mensais.
- **Snapshots de Custo (`custo_unitario_snapshot`):** gravados em `os_pecas` e `venda_itens` no momento do consumo/faturamento, permitindo calcular a **margem bruta histórica exata** na 2ª VA mesmo após novas compras alterarem o custo médio do produto.
- **Enums Legíveis como `VARCHAR`:** estados e categorias (`StatusOS`, `StatusCompra`, `StatusVenda`, `TipoMovimentacaoEstoque`, `OrigemModulo`, `FormaPagamento`, etc.) são armazenados como strings padronizadas definidas em `src/models/base.py`, facilitando consultas SQL analíticas e migrações futuras.

---

## 4. Integração entre Módulos

No TechFix ERP, **nenhum módulo opera de forma isolada**. As integrações são orquestradas na camada `src/services/` dentro de **transações ACID do PostgreSQL via SQLAlchemy** (`with get_session() as session:`). Se qualquer etapa ou validação falhar (por exemplo, saldo insuficiente no estoque ao faturar uma venda), o gerenciador de contexto executa `session.rollback()` automaticamente, garantindo consistência total entre todas as tabelas afetadas.

### 4.1 Mapa de Fluxo de Dados entre Módulos

```mermaid
flowchart LR
    AUTH["Autenticação & RBAC<br/>(Google OIDC + usuarios)"] -.->|"usuario_id + permissões"| CAD["Cadastros<br/>(Clientes, Equip., Forn., Prod., Serv.)"]
    CAD -->|"Fornecedores + Produtos"| CMP["Compras"]
    CAD -->|"Clientes + Equip. + Prod. + Serv."| OS["Operacional (OS)"]
    CAD -->|"Clientes + Produtos"| VND["Vendas"]

    CMP -->|"Recebimento: ENTRADA_COMPRA<br/>+ Recálculo Custo Médio"| EST["Estoque<br/>(Saldo + Kardex)"]
    CMP -->|"Títulos PAGAR (1..N parcelas)"| FIN["Financeiro<br/>(Títulos + Fluxo de Caixa)"]

    OS -->|"Aplicação de peça: SAIDA_OS<br/>(Estorno se removida/cancelada)"| EST
    OS -->|"Faturamento de OS CONCLUIDA<br/>(sem duplicar baixa de estoque)"| VND

    VND -->|"Venda Direta: SAIDA_VENDA<br/>(Estorno se cancelada)"| EST
    VND -->|"Títulos RECEBER (1..N parcelas)<br/>+ Comprovante PDF"| FIN

    FIN -->|"Baixas Parciais/Totais<br/>+ Lançamentos Avulsos + Conciliação"| CAIXA["Fluxo de Caixa<br/>(Realizado x Projetado)"]
```

### 4.2 Fluxo Ponta a Ponta (Diagrama de Sequência)

O diagrama abaixo ilustra o ciclo completo de uma peça que entra via Compra, é aplicada em uma Ordem de Serviço e gera receita conciliada no Financeiro:

```mermaid
sequenceDiagram
    actor U as Usuário (Autenticado)
    participant CMP as CompraService
    participant EST as EstoqueService
    participant OS as OSService
    participant VND as VendaService
    participant FIN as FinanceiroService
    participant DB as PostgreSQL (Supabase)

    U->>CMP: receber_compra(compra_id)
    CMP->>EST: registrar_entrada(ENTRADA_COMPRA, recalcular_custo_medio=True)
    EST->>DB: Atualiza produtos.estoque_atual & preco_custo + INSERT movimentacoes_estoque
    CMP->>FIN: gerar_titulos_parcelados(PAGAR, origem=COMPRAS)
    FIN->>DB: INSERT titulos_financeiros (1..N parcelas)
    CMP->>DB: UPDATE compras.status = RECEBIDA (COMMIT ACID)

    U->>OS: abrir_os() -> adicionar_servico() -> adicionar_peca()
    OS->>EST: registrar_saida(SAIDA_OS, origem=OPERACIONAL)
    EST->>DB: Valida saldo >= qtd, atualiza estoque_atual + INSERT movimentacoes_estoque
    OS->>DB: INSERT os_pecas (com custo_unitario_snapshot) + recalcula totais da OS

    U->>OS: atualizar_status(EM_EXECUCAO -> CONCLUIDA)
    OS->>DB: Atualiza iniciada_em / concluida_em + INSERT os_historico (SLA)

    U->>VND: faturar_ordem_servico(os_id, forma_pagamento, parcelas, liquidar_agora)
    VND->>DB: INSERT vendas (FATURAMENTO_OS) + venda_itens (sem baixar estoque novamente)
    VND->>DB: UPDATE ordens_servico.status = FATURADA + INSERT os_historico
    VND->>FIN: gerar_titulos_parcelados(RECEBER, origem=OPERACIONAL)
    FIN->>DB: INSERT titulos_financeiros (+ baixa imediata em movimentacoes_financeiras se à vista)
    VND-->>U: Libera comprovante PDF (fpdf2)
```

### 4.3 Detalhamento das Operações Multi-Módulo

| Operação | Serviço / Método | Módulos Impactados | Efeitos Transacionais (Atômicos) |
| :--- | :--- | :--- | :--- |
| **Recebimento de Compra** | `CompraService.receber_compra` | Compras → Estoque → Financeiro | Muda compra de `RASCUNHO` para `RECEBIDA`; registra `ENTRADA_COMPRA` no Kardex; recalcula o custo médio ponderado e soma `estoque_atual`; gera `1..N` títulos `PAGAR` (com vencimentos a cada 30 dias a partir do primeiro vencimento). |
| **Cancelamento de Compra Recebida** | `CompraService.cancelar_compra` | Compras → Estoque → Financeiro | Exclusivo `ADMIN`. Gera `ESTORNO_SAIDA` no Estoque (validando disponibilidade), cancela títulos vinculados via `origem_modulo=COMPRAS` (gerando lançamento reverso no caixa caso já tenha havido pagamento) e marca compra como `CANCELADA`. |
| **Aplicação de Peça na OS** | `OSService.adicionar_peca` | Operacional → Estoque | Valida estoque disponível; registra `SAIDA_OS` em `movimentacoes_estoque`; reduz `estoque_atual`; grava `os_pecas` com `custo_unitario_snapshot` e `baixado_estoque=True`; recalcula totais da OS. |
| **Remoção de Peça ou Cancelamento de OS** | `OSService.remover_peca` / `OSService.cancelar_os` | Operacional → Estoque | Devolve peças já baixadas via `ESTORNO_ENTRADA` no Kardex, atualiza `os_historico` e recalcula totais (ou marca OS como `CANCELADA`). |
| **Faturamento de OS** | `VendaService.faturar_ordem_servico` | Operacional → Vendas → Financeiro | Valida OS `CONCLUIDA` e sem venda prévia; cria `Venda` (`FATURAMENTO_OS`) copiando serviços e peças (preservando `custo_unitario_snapshot` e **sem baixar estoque novamente**); muda OS para `FATURADA` com registro em `os_historico`; gera títulos `RECEBER` (com baixa imediata opcional se 1x); habilita PDF. |
| **Faturamento de Venda Direta** | `VendaService.faturar_venda` | Vendas → Estoque → Financeiro | Valida todos os itens; atualiza snapshot de custo; baixa cada produto no Estoque (`SAIDA_VENDA`); marca venda como `FATURADA`; gera títulos `RECEBER` (com liquidação imediata opcional se 1x); habilita PDF. |
| **Cancelamento de Venda Faturada** | `VendaService.cancelar_venda` | Vendas → Estoque / Operacional → Financeiro | Exclusivo `ADMIN`. Se `VENDA_DIRETA`, estorna estoque (`ESTORNO_ENTRADA`); se `FATURAMENTO_OS`, além de estornar os títulos financeiros e reverter o status da OS de `FATURADA` para `CONCLUIDA` em `os_historico`, libera o vínculo ativo `vendas.os_id` (preservando o número da OS nas observações da venda cancelada) para permitir eventual refaturamento legítimo da OS; cancela títulos financeiros vinculados (com lançamento reverso no caixa se já pagos). |
| **Baixa de Título Financeiro** | `FinanceiroService.registrar_baixa` | Financeiro (Títulos → Fluxo de Caixa) | Valida saldo em aberto; soma `valor_pago`; muda status para `PARCIAL` ou `LIQUIDADO` (gravando `data_liquidacao`); insere `ENTRADA` ou `SAIDA` imutável em `movimentacoes_financeiras`. |

---

## 5. Regras de Negócio

As regras de negócio foram projetadas para refletir a realidade operacional de uma assistência técnica e são aplicadas em **dupla camada**: validações de domínio na camada de `Services` (lançando exceções tipadas de `src/services/exceptions.py`: `PermissaoError`, `EstoqueInsuficienteError`, `RegraNegocioError`, `ConflitoError`, `EntidadeNaoEncontradaError`) e restrições físicas no PostgreSQL (`CheckConstraint`, `UNIQUE`, `FOREIGN KEY`).

### 5.1 Catálogo de Regras, Justificativas e Relação com o Problema

| Categoria | Regra Implementada | Justificativa da Validação / Restrição | Relação com o Contexto (TechFix) |
| :--- | :--- | :--- | :--- |
| **Estoque** | **Saldo nunca negativo** (`CheckConstraint("estoque_atual >= 0")` + `EstoqueInsuficienteError`). | Impede a persistência de saldos impossíveis mesmo sob concorrência ou falha de UI. | Evita prometer ou faturar peças inexistentes na prateleira durante um reparo ou venda de balcão. |
| **Estoque** | **Saldo inicial sempre zerado no cadastro** (`estoque_atual = 0`). | Todo acréscimo de estoque deve passar por `EstoqueService` (Compra ou Ajuste de Inventário com motivo obrigatório). | Garante 100% de rastreabilidade de origem e evita divergência entre saldo físico e Kardex. |
| **Estoque / Compras** | **Custo Médio Ponderado** recalculado automaticamente no recebimento de compras: $\text{Custo}_{\text{novo}} = \frac{(\text{Saldo}_{\text{ant}} \times \text{Custo}_{\text{ant}}) + (\text{Qtd}_{\text{ent}} \times \text{Custo}_{\text{ent}})}{\text{Saldo}_{\text{ant}} + \text{Qtd}_{\text{ent}}}$. | Mantém a valorização de estoque e os snapshots de margem realistas diante de variações de preço dos fornecedores. | Peças eletrônicas (SSDs, telas, memórias) sofrem oscilação frequente de preço no atacado. |
| **Auditoria e BI** | **Histórico imutável (*append-only*) e *soft delete*** (`ativo = False`). | Cadastros nunca são excluídos fisicamente; Kardex, `os_historico` e `movimentacoes_financeiras` nunca são apagados ou sobrescritos — correções geram estornos explícitos. | Atende à Seção 9.3 do projeto (preservação do histórico para auditoria e análises temporais da 2ª VA) sem quebrar chaves estrangeiras. |
| **Operacional (OS)** | **Equipamento deve pertencer ao cliente da OS** (`eq.cliente_id == cliente.id`) e relato do defeito é obrigatório. | Impede associações inconsistentes entre cliente e aparelho no recebimento. | Evita erros na entrega do equipamento consertado e garante histórico fiel por cliente. |
| **Operacional (OS)** | **Máquina de estados controlada (`TRANSICOES_PERMITIDAS`)** e bloqueio de edição em OS `FATURADA` ou `CANCELADA`. | Impede saltos inválidos de fluxo, exige uso da ação de faturamento para atingir `FATURADA` e grava `iniciada_em` / `concluida_em` automaticamente. | Garante confiabilidade dos dados de SLA e impede alterar peças/valores de uma OS já cobrada do cliente. |
| **Operacional → Vendas** | **Faturamento exclusivo de OS `CONCLUIDA`**, relação `1:1` (`UNIQUE(os_id)`), mínimo de 1 item, **sem baixa duplicada de estoque** e **liberação de vínculo em caso de estorno**. | Como as peças da OS já foram baixadas na bancada (`SAIDA_OS`), faturar a OS gera apenas a Venda e os títulos financeiros. Caso a venda faturada seja cancelada por `ADMIN`, o status da OS volta a `CONCLUIDA` e `vendas.os_id` é liberado (mantendo a referência da OS nas observações da venda cancelada) para viabilizar eventual refaturamento legítimo sem violar `UNIQUE(os_id)`. | Reflete o processo real da oficina: a peça sai do estoque quando o técnico a instala, e erros de faturamento (forma de pagamento ou parcelamento) podem ser estornados e refaturados com rastreabilidade. |
| **Vendas** | **Separação entre `ORCAMENTO` e `FATURADA`**; desconto limitado a `0 <= desconto <= subtotal`. | Orçamentos não consomem estoque nem geram contas a receber até serem aprovados e faturados; impede vendas com valor negativo. | Permite enviar cotações (inclusive em PDF) para aprovação do cliente sem comprometer estoque ou financeiro. |
| **Financeiro** | **Parcelamento com ajuste exato de centavos na última parcela** e vencimentos mensais (30 dias). | Evita perdas ou sobras de arredondamento (ex.: R\$ 100,00 em 3x gera R\$ 33,33 + R\$ 33,33 + R\$ 33,34). | Mantém a soma das parcelas exatamente igual ao valor da compra, venda ou OS. |
| **Financeiro** | **Baixas parciais/totais limitadas ao saldo em aberto** (`0 < valor_baixa <= valor_em_aberto`); cancelamento de título pago gera lançamento reverso. | Impede receber/pagar mais que o devido e assegura que o saldo das contas reflita estornos sem apagar o registro original. | Controla pagamentos parciais (sinal + restante na entrega) e devoluções com integridade contábil. |
| **Cadastros** | **Unicidade de chaves naturais:** `documento` (CPF/CNPJ do cliente), `cnpj` (fornecedor), `sku` (produto), `codigo` (serviço) e `nome` (categoria e conta financeira). | Previne duplicidade de cadastros que fragmentaria históricos e indicadores gerenciais. | Evita dois cadastros para o mesmo cliente ou peça, mantendo o BI consolidado. |
| **Segurança** | **Autoproteção de administrador:** `ADMIN` não pode rebaixar o próprio perfil nem desativar a própria conta. | Impede bloqueio acidental (*lockout*) do sistema sem administradores ativos. | Garante continuidade operacional da gestão de acessos. |

### 5.2 Matriz de Controle de Acesso (RBAC)

| Funcionalidade / Ação | `VISUALIZADOR` | `OPERADOR` | `ADMIN` |
| :--- | :---: | :---: | :---: |
| Consultar cadastros, estoque, Kardex, compras, OS, vendas, financeiro e gerar PDFs | Sim | Sim | Sim |
| Criar e editar cadastros (clientes, equipamentos, fornecedores, produtos, serviços) | Não | Sim | Sim |
| Abrir/atualizar OS, aplicar/remover peças e serviços, cancelar OS não faturada | Não | Sim | Sim |
| Criar/receber compras, ajustar inventário, criar/faturar vendas e OS, baixar títulos | Não | Sim | Sim |
| Ativar/desativar cadastros (*soft delete*) | Não | Não | Sim |
| Cancelar/estornar compra recebida, venda faturada ou título financeiro | Não | Não | Sim |
| Criar novas Contas Financeiras e realizar Conciliação bancária | Não | Não | Sim |
| Gerenciar usuários e perfis RBAC (`Usuários e RBAC`) | Não | Não | Sim |

---

## 6. Arquitetura e Infraestrutura do Sistema

### 6.1 Infraestrutura Tecnológica Obrigatória (Seção 4.1)
O sistema adota integralmente a pilha tecnológica padronizada pela disciplina:
- **Linguagem e Interface Web:** Python (>= 3.11) e **Streamlit** (`streamlit[auth]>=1.42.0`), com multipage via `st.navigation`, `pandas` para tabelas estruturadas e `fpdf2` para geração de comprovantes em PDF.
- **Banco de Dados e ORM:** **PostgreSQL** hospedado no **Supabase**, acessado via **SQLAlchemy 2.0** (`psycopg[binary]>=3.2.3`) e migrações versionadas com **Alembic**. Em `src/db/session.py`, a conexão adapta-se automaticamente ao ambiente: utiliza `NullPool` para o *Transaction Pooler* (`:6543`) do Supabase, pool reutilizável (`pool_size=3`, `max_overflow=2`, `pool_recycle=180`) para o *Session Pooler* (`:5432`), e `PRAGMA foreign_keys=ON` para o fallback local/testes em SQLite.
- **Autenticação:** **Google OIDC** nativo do Streamlit (`st.login("google")` com `Authlib`), sincronizando `google_sub`, `email`, `nome` e `foto_url` no banco. O modo de bypass local (`DEV_AUTH_BYPASS`) é **automaticamente bloqueado** quando o sistema detecta execução no Streamlit Community Cloud (`STREAMLIT_SHARING_MODE` / `IS_STREAMLIT_CLOUD`).
- **Versionamento e Publicação:** código-fonte versionado em repositório **GitHub** e publicado continuamente no **Streamlit Community Cloud** com credenciais isoladas em `st.secrets`.

### 6.2 Arquitetura em Camadas e Justificativa
O projeto implementa uma **Arquitetura em Camadas Clássica (`UI → Services → Repositories → Models/DB`)**, com módulos transversais de `auth` e `config`:

```text
erp-sit/
├── app.py                        # Entrypoint Streamlit: autenticação, tema e navegação (4 pilares + Admin)
├── alembic/                      # Migrações versionadas do schema PostgreSQL (Supabase)
│   └── versions/3c68f0cd2a47_initial_schema.py
├── docs/                         # Documentação técnica (1ª VA) e guia de setup/deploy
├── scripts/
│   └── seed.py                   # Geração de histórico operacional realista (~5 meses) via Services
├── tests/
│   ├── conftest.py                     # Fixtures isoladas (SQLite em memória com FK ativa)
│   ├── test_core_and_models.py         # Configuração, banco/poolers, OIDC/RBAC e constraints de modelos
│   ├── test_repositories.py            # Consultas, filtros e agregações SQLAlchemy
│   ├── test_services.py                # Regras de negócio, validações e casos de borda
│   ├── test_erp_integration.py         # Fluxos ponta a ponta multi-módulo, PDF e RBAC
│   ├── test_ui.py                      # Testes de interface Streamlit (AppTest) em estados vazio, populado e interativo
│   ├── test_crud_cadastros.py          # CRUD completo (edição e soft delete) e RBAC de cadastros
│   ├── test_os_vendas_fixes.py         # Remoção de serviço/desconto em OS, estorno + refaturamento e forms
│   └── test_financeiro_estoque_ui.py   # Regressão de baixa financeira, filtros de caixa e inventário de estoque
└── src/
    ├── auth/                     # Google OIDC (authenticator.py) e regras RBAC (permissions.py)
    ├── config/                   # Leitura unificada de st.secrets e .env (settings.py)
    ├── db/                       # Engine SQLAlchemy, pool Supabase e context manager ACID (session.py)
    ├── models/                   # 19 entidades ORM declarativas, enums e CheckConstraints
    ├── repositories/             # Consultas SQLAlchemy isoladas por domínio
    ├── services/                 # Regras de negócio, orquestração ACID, exceções e geração de PDF
    └── ui/                       # Tema CSS, componentes reutilizáveis e páginas Streamlit
        └── pages/                # home, comercial, suprimentos, financeiro, operacional, vendas, etc.
```

**Justificativa da estrutura adotada (Seção 5):**
1. **Separação clara de responsabilidades:** a camada `src/ui/` trata exclusivamente da apresentação, formulários e feedback visual — sem conter SQL ou lógica transacional; `src/services/` concentra todas as regras de negócio, checagens RBAC e atomicidade entre módulos; `src/repositories/` encapsula consultas e filtros SQLAlchemy; `src/models/` define o schema relacional e as restrições de banco.
2. **Testabilidade independente da interface:** como `src/services/` e `src/repositories/` são 100% desacoplados do runtime do Streamlit, todo o núcleo transacional e RBAC é validado diretamente via `pytest` em menos de 1 segundo.
3. **Manutenção e evolução segura para a 2ª VA:** alterações em regras de negócio ou no banco (via Alembic) ficam localizadas sem efeitos colaterais na interface. Para a camada de **BI / Dashboard da 2ª VA**, bastará adicionar:
   - `src/repositories/analytics_repo.py` (consultas agregadas SQL/PostgreSQL);
   - `src/services/bi_service.py` (cálculo de KPIs, margens, SLA e séries temporais);
   - `src/ui/pages/dashboard.py` (visualizações interativas integradas à navegação principal).

---

## 7. Geração de Dados (Preparação para a 2ª VA) e Verificação

### 7.1 Geração Consistente de Dados Históricos (Seção 9.3)
Além da operação cotidiana pela interface web, o projeto inclui o script `scripts/seed.py` (`python -m scripts.seed`), que popula aproximadamente **5 meses de histórico operacional realista** (clientes, equipamentos, fornecedores, 9 produtos em 5 categorias, serviços, compras recebidas, Ordens de Serviço com evolução temporal de SLA, vendas diretas, despesas fixas e baixas/conciliações financeiras).

Diferente de inserções diretas via SQL, o script executa **exclusivamente os próprios `Services` do ERP** (`CadastroService`, `CompraService`, `OSService`, `VendaService`, `FinanceiroService`), garantindo que todos os dados gerados respeitem 100% das regras de negócio, do Kardex de estoque e da consolidação financeira — prontos para alimentar indicadores da 2ª VA como:
- Faturamento mensal (Serviços vs. Peças/Balcão) e ticket médio;
- Margem bruta histórica por produto/categoria (via `custo_unitario_snapshot`);
- Tempo médio de atendimento (SLA) e gargalos por etapa da OS (via `os_historico`);
- Giro de estoque, curva ABC de peças e rupturas;
- Fluxo de caixa realizado x projetado e taxa de inadimplência/títulos vencidos.

### 7.2 Verificação Automatizada das Integrações e da Interface
A suíte de testes automatizados (executada via `pytest -v` sobre banco **SQLite em memória** com chaves estrangeiras ativas, totalizando atualmente **41 casos de teste** distribuídos em **8 módulos**) valida de ponta a ponta o núcleo transacional, as regras de negócio, a segurança RBAC e a interface Streamlit:

- **`tests/test_core_and_models.py`:** valida normalização de `DATABASE_URL`, leitura de `st.secrets` e `.env`, bloqueio automático de `DEV_AUTH_BYPASS` no Streamlit Community Cloud, estratégias de pool (`NullPool` / *Session Pooler* / SQLite), autenticação Google OIDC, sincronização/RBAC de usuários e constraints das 19 entidades ORM.
- **`tests/test_repositories.py`:** valida consultas, filtros, buscas textuais, contagens e agregações SQLAlchemy em todos os repositórios de domínio (`Cadastro`, `Usuario`, `Compra`, `OS`, `Venda`, `Estoque` e `Financeiro`).
- **`tests/test_services.py`:** valida CRUDs e conflitos de unicidade, remoção de serviços/peças e desconto em OS, máquina de estados, estornos, lançamentos financeiros manuais, resumo de fluxo de caixa e casos de borda de estoque, compras, vendas e geração de comprovantes PDF.
- **`tests/test_erp_integration.py`:** valida os três fluxos críticos ponta a ponta exigidos na 1ª VA:
  1. **`test_rbac_bloqueia_visualizador_e_acoes_admin`:** comprova que `VISUALIZADOR` é bloqueado em escritas, `OPERADOR` não pode desativar cadastros e `ADMIN` gerencia status e perfis de usuários.
  2. **`test_fluxo_completo_compra_estoque_custo_medio_e_financeiro`:** comprova recebimento de compras, cálculo exato de custo médio ponderado, geração parcelada de Contas a Pagar, baixa parcial e liquidação, conciliação restrita a `ADMIN` e estorno integral no cancelamento de compra recebida.
  3. **`test_fluxo_completo_os_estoque_faturamento_venda_financeiro_e_pdf`:** comprova bloqueio por estoque insuficiente (`EstoqueInsuficienteError`), ajuste de inventário, consumo de peça na OS com `custo_unitario_snapshot`, histórico de SLA (`4` transições), faturamento de OS sem baixa duplicada de estoque, geração de PDFs válidos (`%PDF-`), separação entre orçamento e venda faturada e estorno no cancelamento com preservação total do Kardex.
- **`tests/test_ui.py`:** valida helpers de formatação, injeção de tema CSS e renderização real das páginas Streamlit via **`AppTest`** em estados vazio, populado e fluxos interativos.
- **`tests/test_crud_cadastros.py`:** valida edição, validações de campos obrigatórios, *soft delete* e RBAC em serviços e interface para Fornecedores, Produtos, Categorias, Serviços Técnicos e Equipamentos.
- **`tests/test_os_vendas_fixes.py`:** valida remoção de serviço e desconto na OS, sincronização de preço unitário nos formulários e o fluxo completo de estorno seguido de refaturamento de OS.
- **`tests/test_financeiro_estoque_ui.py`:** valida via `AppTest` a troca segura de títulos na baixa financeira (sem erro de limite máximo), filtros do Fluxo de Caixa e sincronização de saldo no Ajuste de Inventário com registro no Kardex.

---

## 8. Roteiro de Demonstração da 1ª VA (Seção 9.5)

Para apoiar a apresentação do sistema (Seção 9.5 da especificação), o roteiro abaixo percorre em **6 passos** todos os requisitos avaliados na demonstração ao vivo:

1. **Login com Google (OIDC) e RBAC:** acessar a aplicação publicada no Streamlit Community Cloud, realizar login com conta Google (`st.login("google")`), abrir o popover da conta no topo para exibir o perfil atribuído (`ADMIN` / `OPERADOR` / `VISUALIZADOR`) e demonstrar a tela `Usuários e RBAC` (exclusiva de `ADMIN`).
2. **Navegação pelos 4 Pilares e Visão Operacional (`Início`):** alternar entre **Barra Superior** e **Menu Lateral Retrátil** no popover de conta e apresentar o painel `Início` com indicadores em tempo real (clientes ativos, OS em andamento, alertas de estoque baixo/crítico e posição financeira).
3. **Cadastros Base (CRUD Completo) e Visão 360° do Cliente:** em **Comercial → Clientes e Equipamentos** (e **Suprimentos → Produtos / Serviços / Fornecedores**), demonstrar criação, edição e *soft delete* (ativar/desativar como `ADMIN`), além da visão 360° consolidando equipamentos, ordens de serviço, vendas e títulos financeiros de um cliente.
4. **Fluxo Integrado 1 — Compra → Estoque → Financeiro:** em **Suprimentos → Nova Compra / Compras**, criar um pedido em `RASCUNHO`, adicionar itens com custo unitário e parcelamento, executar **Receber Compra** e evidenciar os reflexos automáticos em **Suprimentos → Estoque** (entrada `ENTRADA_COMPRA`, recálculo do custo médio ponderado e registro imutável no Kardex) e em **Financeiro → Contas a Pagar** (parcelas geradas com vencimentos mensais).
5. **Fluxo Integrado 2 — Ordem de Serviço → Estoque → Venda/PDF → Financeiro:** em **Comercial → Ordens de Serviço**, abrir uma OS vinculada a cliente e equipamento, evoluir o status (registrando histórico de SLA em `os_historico`), adicionar serviço técnico e peça (evidenciando a baixa imediata `SAIDA_OS` no Estoque), aplicar desconto, concluir (`CONCLUIDA`) e **Faturar OS**; em seguida, em **Comercial → Vendas e Orçamentos**, baixar o comprovante **PDF (`fpdf2`)** e conferir a criação automática do título em **Financeiro → Contas a Receber** (sem duplicar a baixa de estoque).
6. **Financeiro — Baixas, Lançamento Avulso, Fluxo de Caixa e Conciliação:** em **Financeiro**, registrar uma baixa parcial e uma liquidação total de título em `Caixa Balcão` ou `Conta Corrente Principal`, inserir um **Lançamento Avulso** (despesa operacional), analisar o **Fluxo de Caixa e Conciliação** (saldo realizado × projetado e movimentações imutáveis) e executar a **Conciliação** auditada como `ADMIN`.
