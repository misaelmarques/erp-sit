# TechFix ERP — Sistema Integrado de Gestão (UFAPE — SIT 2026.2)

ERP transacional simplificado desenvolvido em **Python + Streamlit + PostgreSQL (Supabase) + Google OAuth** para a disciplina de **Sistemas de Informação e Tecnologias (1ª VA)**, modelado para uma **Assistência Técnica de Informática e Eletrônicos** e preparado para evoluir com a camada de **Business Intelligence (2ª VA)**.

- **Aplicação publicada (Streamlit Community Cloud):** https://techfix-erp.streamlit.app/
- **Documentação Técnica da 1ª VA:** [docs/documentacao_1va.md](docs/documentacao_1va.md) *(versão imprimível para PDF: [docs/documentacao_1va.html](docs/documentacao_1va.html))*

## Módulos Implementados (1ª VA)
- **Autenticação & RBAC:** Login via Google (`st.login()`) + perfis `ADMIN`, `OPERADOR` e `VISUALIZADOR` com rastreabilidade.
- **Cadastros:** Clientes, Equipamentos, Fornecedores, Categorias, Produtos/Peças e Serviços Técnicos (com *soft delete*).
- **Estoque:** Posição atual, localização física, alertas de mínimo, Kardex imutável e ajuste de inventário.
- **Compras:** Pedidos, recebimento atômico com custo médio ponderado, entrada no estoque e geração parcelada de Contas a Pagar.
- **Operacional (Ordens de Serviço):** Ciclo completo de OS, histórico de SLA, serviços, consumo de peças (baixa automática no estoque) e faturamento integrado.
- **Vendas:** Orçamentos, vendas diretas, faturamento de OS e geração de comprovantes em **PDF (`fpdf2`)**.
- **Financeiro:** Contas a Receber/Pagar, baixas parciais/totais, despesas avulsas, Fluxo de Caixa realizado x projetado e Conciliação.

## Como Executar Localmente

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt pytest
Copy-Item .env.example .env
alembic upgrade head
python -m scripts.seed
streamlit run app.py
```

## Testes Automatizados

A suíte automatizada cobre testes unitários (`test_core_and_models.py`, `test_repositories.py`, `test_services.py`), testes de integração ponta a ponta multi-módulo e RBAC (`test_erp_integration.py`) e testes de interface Streamlit com **`AppTest`** (`test_ui.py`), todos executados de forma isolada em **SQLite `:memory:`** (com chaves estrangeiras ativas):

```powershell
pytest -v
```

## Documentação
- **Documentação Técnica da 1ª VA (Descrição do Sistema, Módulos, MER com 19 tabelas, Integrações, Regras de Negócio, Arquitetura e Verificação):** [docs/documentacao_1va.md](docs/documentacao_1va.md)
- **Guia de Configuração (Supabase, Google OAuth e Streamlit Cloud):** [docs/setup.md](docs/setup.md)
