from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool
from streamlit.testing.v1 import AppTest

from src.auth.permissions import sync_authenticated_user
from src.db import session as session_mod
from src.models import FormaPagamento, PerfilUsuario, TipoTituloFinanceiro
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.estoque_repo import EstoqueRepository
from src.repositories.financeiro_repo import FinanceiroRepository
from src.services.cadastro_service import CadastroService
from src.services.estoque_service import EstoqueService
from src.services.financeiro_service import FinanceiroService


@pytest.fixture()
def ui_memory_db(monkeypatch):
    eng = create_engine(
        "sqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(eng, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    session_mod.init_db(eng)
    session_mod.get_engine.cache_clear()
    session_mod.get_session_factory.cache_clear()
    monkeypatch.setattr(session_mod, "get_engine", lambda: eng)

    with session_mod.get_session() as s:
        admin = sync_authenticated_user(
            s,
            email="admin@finest.test",
            nome="Admin FinEst",
            forced_perfil=PerfilUsuario.ADMIN.value,
        )

    yield {"engine": eng, "admin": admin}

    session_mod.get_session_factory.cache_clear()
    eng.dispose()


def _page_runner(module_path: str, func_name: str, user) -> None:
    import importlib

    mod = importlib.import_module(module_path)
    getattr(mod, func_name)(user)


def _start_page(
    module_path: str,
    func_name: str,
    user,
    session_state: dict | None = None,
) -> AppTest:
    at = AppTest.from_function(
        _page_runner,
        args=(module_path, func_name, user),
        default_timeout=15,
    )
    if session_state:
        for k, v in session_state.items():
            at.session_state[k] = v
    at.run()
    assert not at.exception, f"Erro ao renderizar {module_path}.{func_name}: {at.exception}"
    return at


def test_financeiro_baixa_troca_titulo_sem_crash(ui_memory_db):
    """Regressão: trocar de título maior (R$ 500) para menor (R$ 80) não pode lançar erro."""
    admin = ui_memory_db["admin"]
    with session_mod.get_session() as s:
        fin = FinanceiroService(s)
        fin.garantir_contas_padrao()
        t_maior = fin.criar_titulo_manual(
            admin,
            tipo=TipoTituloFinanceiro.RECEBER,
            categoria="Outras Receitas",
            descricao="Recebimento Grande",
            valor=Decimal("500.00"),
            data_vencimento=date.today(),
        )[0]
        t_menor = fin.criar_titulo_manual(
            admin,
            tipo=TipoTituloFinanceiro.RECEBER,
            categoria="Outras Receitas",
            descricao="Recebimento Pequeno",
            valor=Decimal("80.00"),
            data_vencimento=date.today(),
        )[0]

    at = _start_page("src.ui.pages.financeiro", "render", admin)

    sel = at.selectbox(key="sel_baixa_receber")
    opt_maior = next(opt for opt in sel.options if f"#{t_maior.id}" in opt)
    opt_menor = next(opt for opt in sel.options if f"#{t_menor.id}" in opt)

    sel.select(opt_maior).run()
    assert not at.exception
    assert at.number_input(key=f"baixa_val_receber_{t_maior.id}").value == pytest.approx(500.0)

    at.selectbox(key="sel_baixa_receber").select(opt_menor).run()
    assert not at.exception
    assert at.number_input(key=f"baixa_val_receber_{t_menor.id}").value == pytest.approx(80.0)


def test_financeiro_fluxo_caixa_filtros_e_conciliacao(ui_memory_db):
    """Alterna filtros de conta e conciliação no Fluxo de Caixa sem exceções."""
    admin = ui_memory_db["admin"]
    with session_mod.get_session() as s:
        fin = FinanceiroService(s)
        contas = fin.garantir_contas_padrao()
        t1 = fin.criar_titulo_manual(
            admin,
            tipo=TipoTituloFinanceiro.RECEBER,
            categoria="Outras Receitas",
            descricao="Entrada Conta 1",
            valor=Decimal("200.00"),
            data_vencimento=date.today(),
        )[0]
        t2 = fin.criar_titulo_manual(
            admin,
            tipo=TipoTituloFinanceiro.RECEBER,
            categoria="Outras Receitas",
            descricao="Entrada Conta 2",
            valor=Decimal("350.00"),
            data_vencimento=date.today(),
        )[0]
        mov1 = fin.registrar_baixa(
            admin,
            titulo_id=t1.id,
            valor=Decimal("200.00"),
            conta_financeira_id=contas[0].id,
            forma_pagamento=FormaPagamento.DINHEIRO.value,
        )
        mov2 = fin.registrar_baixa(
            admin,
            titulo_id=t2.id,
            valor=Decimal("350.00"),
            conta_financeira_id=contas[1].id,
            forma_pagamento=FormaPagamento.PIX.value,
        )
        fin.conciliar_movimentacao(admin, mov_id=mov2.id, conciliado=True)

    at = _start_page(
        "src.ui.pages.financeiro",
        "render",
        admin,
        {"fin_secao": "Fluxo de Caixa e Conciliação"},
    )

    # Sem filtros: 2 movimentações no extrato (2º dataframe da tela)
    assert len(at.dataframe[1].value) == 2

    # Filtro: somente Conciliados -> 1 movimentação
    at.selectbox(key="fluxo_filtro_conciliado").select("Conciliados").run()
    assert not at.exception
    assert len(at.dataframe[1].value) == 1

    # Filtro: somente Pendentes -> 1 movimentação
    at.selectbox(key="fluxo_filtro_conciliado").select("Pendentes").run()
    assert not at.exception
    assert len(at.dataframe[1].value) == 1

    # Filtro por conta específica + Todos
    at.selectbox(key="fluxo_filtro_conciliado").select("Todos").run()
    assert not at.exception
    conta_opts = at.selectbox(key="fluxo_filtro_conta").options
    at.selectbox(key="fluxo_filtro_conta").select(conta_opts[1]).run()
    assert not at.exception
    assert len(at.dataframe[1].value) == 1

    # Conciliar movimentação pendente via botão com key explícita
    at.button(key=f"btn_conc_{mov1.id}").click().run()
    assert not at.exception

    with session_mod.get_session() as s:
        m_db = FinanceiroRepository(s).get_movimentacao(mov1.id)
        assert m_db is not None
        assert m_db.conciliado is True


def test_suprimentos_ajuste_inventario_troca_produto_e_kardex(ui_memory_db):
    """Regressão: trocar produto no Ajuste de Inventário atualiza o saldo e grava no Kardex."""
    admin = ui_memory_db["admin"]
    with session_mod.get_session() as s:
        cad = CadastroService(s)
        est = EstoqueService(s)
        cat = cad.criar_categoria(admin, nome="Peças")
        p1 = cad.criar_produto(
            admin,
            sku="PRD-010",
            nome="Memória RAM 8GB",
            categoria_id=cat.id,
            preco_custo=Decimal("100.00"),
            preco_venda=Decimal("200.00"),
            estoque_minimo=2,
        )
        p2 = cad.criar_produto(
            admin,
            sku="PRD-003",
            nome="Pasta Térmica",
            categoria_id=cat.id,
            preco_custo=Decimal("25.00"),
            preco_venda=Decimal("60.00"),
            estoque_minimo=2,
        )
        est.ajustar_inventario(admin, produto_id=p1.id, nova_quantidade=10, motivo="Carga inicial P1")
        est.ajustar_inventario(admin, produto_id=p2.id, nova_quantidade=3, motivo="Carga inicial P2")

    at = _start_page(
        "src.ui.pages.suprimentos",
        "render",
        admin,
        {"estoque_visao": "Ajuste de Inventário"},
    )

    sel = at.selectbox(key="inv_prod_sel")
    opt_p1 = next(opt for opt in sel.options if "PRD-010" in opt)
    opt_p2 = next(opt for opt in sel.options if "PRD-003" in opt)

    sel.select(opt_p1).run()
    assert not at.exception
    assert at.number_input(key=f"inv_qtd_{p1.id}").value == 10

    # Troca para o 2º produto -> saldo preenchido deve atualizar imediatamente para 3
    at.selectbox(key="inv_prod_sel").select(opt_p2).run()
    assert not at.exception
    assert at.number_input(key=f"inv_qtd_{p2.id}").value == 3

    # Registra ajuste de 3 -> 7 e verifica persistência no banco e Kardex
    at.number_input(key=f"inv_qtd_{p2.id}").set_value(7)
    at.text_input(key=f"inv_motivo_{p2.id}").set_value("Contagem física mensal")
    at.button[0].click().run()
    assert not at.exception

    with session_mod.get_session() as s:
        p2_db = CadastroRepository(s).get_produto(p2.id)
        assert p2_db is not None
        assert p2_db.estoque_atual == 7

        movs = EstoqueRepository(s).list_movimentacoes(produto_id=p2.id)
        assert len(movs) == 2
        ultima = movs[0]
        assert ultima.saldo_anterior == 3
        assert ultima.saldo_posterior == 7
        assert ultima.motivo == "Contagem física mensal"
