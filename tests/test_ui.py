from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from streamlit.testing.v1 import AppTest

from src.auth.permissions import sync_authenticated_user
from src.db import session as session_mod
from src.models import (
    FormaPagamento,
    PerfilUsuario,
    StatusOS,
    TipoTituloFinanceiro,
)
from src.services.cadastro_service import CadastroService
from src.services.compra_service import CompraService
from src.services.estoque_service import EstoqueService
from src.services.financeiro_service import FinanceiroService
from src.services.os_service import OSService
from src.services.venda_service import VendaService
from src.ui import components, theme


# ---------------------------------------------------------------------------
# Unit tests: src/ui/components.py & src/ui/theme.py
# ---------------------------------------------------------------------------


def test_ui_components_formatters_and_helpers(monkeypatch):
    assert components.fmt_brl(None) == "R$ 0,00"
    assert components.fmt_brl(Decimal("1234.56")) == "R$ 1.234,56"
    assert components.fmt_brl(0) == "R$ 0,00"

    assert components.fmt_dt(None) == "-"
    dt = datetime(2026, 5, 10, 14, 30, tzinfo=timezone.utc)
    assert components.fmt_dt(dt) == "10/05/2026 14:30"

    assert components.fmt_date(None) == "-"
    assert components.fmt_date(date(2026, 5, 10)) == "10/05/2026"

    badge = components.status_badge("ABERTA", tone="amber")
    assert "tf-badge-amber" in badge and "ABERTA" in badge

    st_mock = MagicMock()
    monkeypatch.setattr(components, "st", st_mock)
    components.page_header("Título <1>", "Subtítulo")
    components.kpi_grid(
        [
            {"label": "KPI 1", "value": "10", "help": "ajuda", "tone": "success"},
            {"label": "KPI 2", "value": "20"},
        ]
    )
    components.show_error(ValueError("falha"))
    assert st_mock.html.call_count == 2
    st_mock.error.assert_called_once()


def test_ui_theme_inject_css_modes(monkeypatch):
    st_mock = MagicMock()
    monkeypatch.setattr(theme, "st", st_mock)

    theme.inject_theme_css(nav_mode="top")
    theme.inject_theme_css(nav_mode="rail", rail_collapsed=False)
    theme.inject_theme_css(nav_mode="rail", rail_collapsed=True)

    assert st_mock.html.call_count == 3
    assert "234px" in st_mock.html.call_args_list[1].args[0]
    assert "76px" in st_mock.html.call_args_list[2].args[0]


# ---------------------------------------------------------------------------
# AppTest fixture with isolated SQLite DB (empty + seeded)
# ---------------------------------------------------------------------------


@pytest.fixture()
def ui_db(tmp_path, monkeypatch):
    db_file = tmp_path / "ui_test.db"
    eng = session_mod.build_engine(f"sqlite:///{db_file.as_posix()}")
    session_mod.init_db(eng)

    session_mod.get_engine.cache_clear()
    session_mod.get_session_factory.cache_clear()
    monkeypatch.setattr(session_mod, "get_engine", lambda: eng)

    with session_mod.get_session() as s:
        admin = sync_authenticated_user(
            s,
            email="admin@ui.test",
            nome="Admin UI",
            forced_perfil=PerfilUsuario.ADMIN.value,
        )
        operador = sync_authenticated_user(
            s,
            email="op@ui.test",
            nome="Operador UI",
            forced_perfil=PerfilUsuario.OPERADOR.value,
        )
        viewer = sync_authenticated_user(
            s,
            email="viewer@ui.test",
            nome="Viewer UI",
            forced_perfil=PerfilUsuario.VISUALIZADOR.value,
        )

    yield {"engine": eng, "admin": admin, "operador": operador, "viewer": viewer}

    session_mod.get_session_factory.cache_clear()
    eng.dispose()


def _seed_ui_data(admin):
    with session_mod.get_session() as s:
        cad = CadastroService(s)
        est = EstoqueService(s)
        cmp_svc = CompraService(s)
        os_svc = OSService(s)
        vnd_svc = VendaService(s)
        fin_svc = FinanceiroService(s)

        contas = fin_svc.garantir_contas_padrao()
        cli = cad.criar_cliente(
            admin,
            nome="Maria Oliveira",
            documento="111.222.333-44",
            telefone="81999998888",
            email="maria@cliente.test",
        )
        eq = cad.criar_equipamento(
            admin,
            cliente_id=cli.id,
            tipo="Notebook",
            marca="Dell",
            modelo="Inspiron 15",
            numero_serie="SN-DELL-01",
        )
        forn = cad.criar_fornecedor(
            admin, razao_social="Distribuidora Tech LTDA", cnpj="11.222.333/0001-44"
        )
        cat = cad.criar_categoria(admin, nome="Armazenamento")
        prod = cad.criar_produto(
            admin,
            sku="SSD-240",
            nome="SSD 240GB SATA",
            categoria_id=cat.id,
            preco_custo=Decimal("90.00"),
            preco_venda=Decimal("180.00"),
            estoque_minimo=5,
            localizacao="A1",
        )
        srv = cad.criar_servico(
            admin,
            codigo="SRV-INST",
            nome="Instalação SSD",
            preco_padrao=Decimal("100.00"),
        )

        # Compra recebida + compra rascunho
        cmp_svc.criar_compra(
            admin,
            fornecedor_id=forn.id,
            itens=[{"produto_id": prod.id, "quantidade": 4, "custo_unitario": Decimal("90.00")}],
            receber_agora=True,
        )
        cmp_svc.criar_compra(
            admin,
            fornecedor_id=forn.id,
            itens=[{"produto_id": prod.id, "quantidade": 2, "custo_unitario": Decimal("95.00")}],
            receber_agora=False,
        )
        est.ajustar_inventario(admin, produto_id=prod.id, nova_quantidade=4, motivo="Conferência")

        # OS aberta + OS concluída + OS faturada
        os1 = os_svc.abrir_os(
            admin, cliente_id=cli.id, equipamento_id=eq.id, defeito_relatado="Windows lento"
        )
        os_svc.adicionar_servico(admin, os_id=os1.id, servico_id=srv.id)
        os_svc.adicionar_peca(admin, os_id=os1.id, produto_id=prod.id, quantidade=1)

        os2 = os_svc.abrir_os(
            admin, cliente_id=cli.id, equipamento_id=eq.id, defeito_relatado="Sem vídeo"
        )
        os_svc.adicionar_servico(admin, os_id=os2.id, servico_id=srv.id)
        os_svc.atualizar_status(admin, os_id=os2.id, novo_status=StatusOS.EM_EXECUCAO.value)
        os_svc.atualizar_status(admin, os_id=os2.id, novo_status=StatusOS.CONCLUIDA.value)
        vnd_svc.faturar_ordem_servico(
            admin,
            os_id=os2.id,
            forma_pagamento=FormaPagamento.PIX.value,
            liquidar_agora=True,
            conta_financeira_id=contas[0].id,
        )

        # Orçamento + venda direta faturada
        vnd_svc.criar_venda_direta(
            admin,
            cliente_id=cli.id,
            itens=[{"produto_id": prod.id, "quantidade": 1}],
            faturar_agora=False,
        )
        vnd_svc.criar_venda_direta(
            admin,
            cliente_id=cli.id,
            itens=[{"produto_id": prod.id, "quantidade": 1}],
            faturar_agora=True,
            liquidar_agora=True,
            conta_financeira_id=contas[1].id,
        )

        # Título manual
        fin_svc.criar_titulo_manual(
            admin,
            tipo=TipoTituloFinanceiro.PAGAR,
            categoria="Aluguel",
            descricao="Aluguel da loja",
            valor=Decimal("1200.00"),
            data_vencimento=date.today(),
        )


def _page_runner(module_path: str, func_name: str, user) -> None:
    import importlib

    mod = importlib.import_module(module_path)
    fn = getattr(mod, func_name)
    fn(user)


def _run_page(module_path: str, func_name: str, user, session_state: dict | None = None) -> AppTest:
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


def test_ui_pages_empty_state(ui_db):
    admin = ui_db["admin"]
    operador = ui_db["operador"]

    _run_page("src.ui.pages.home", "render", admin)
    _run_page("src.ui.pages.cadastros", "render", admin)
    _run_page("src.ui.pages.estoque", "render", admin)
    _run_page("src.ui.pages.compras", "render", admin)
    _run_page("src.ui.pages.operacional", "render", admin)
    _run_page("src.ui.pages.vendas", "render", admin)
    _run_page("src.ui.pages.financeiro", "render", admin)
    _run_page("src.ui.pages.clientes_hub", "render_clientes_hub", admin)
    _run_page("src.ui.pages.usuarios", "render", operador)  # não-admin vê aviso


def test_ui_pages_populated_state_and_hubs(ui_db):
    admin = ui_db["admin"]
    viewer = ui_db["viewer"]
    _seed_ui_data(admin)

    # Home
    at_home = _run_page("src.ui.pages.home", "render", admin)
    assert len(at_home.dataframe) >= 1

    # Comercial (3 seções: os, vendas, clientes)
    _run_page("src.ui.pages.comercial", "render", admin, {"comercial_secao": "os"})
    _run_page("src.ui.pages.comercial", "render", admin, {"comercial_secao": "vendas"})
    _run_page("src.ui.pages.comercial", "render", admin, {"comercial_secao": "clientes"})

    # Suprimentos
    _run_page("src.ui.pages.suprimentos", "render", admin)

    # Páginas diretas
    _run_page("src.ui.pages.cadastros", "render", admin)
    _run_page("src.ui.pages.compras", "render", admin)
    _run_page("src.ui.pages.estoque", "render", admin)
    _run_page("src.ui.pages.financeiro", "render", admin)
    _run_page("src.ui.pages.usuarios", "render", admin)

    # Perfil VISUALIZADOR (somente leitura) nas principais páginas
    _run_page("src.ui.pages.cadastros", "render", viewer)
    _run_page("src.ui.pages.estoque", "render", viewer)
    _run_page("src.ui.pages.financeiro", "render", viewer)


def test_ui_interactive_flows(ui_db):
    admin = ui_db["admin"]
    _seed_ui_data(admin)

    # Renderiza operacional.render e vendas.render diretamente
    _run_page("src.ui.pages.operacional", "render", admin)
    _run_page("src.ui.pages.vendas", "render", admin)

    # Visão 360° do cliente selecionado + formulário de novo cliente aberto
    _run_page(
        "src.ui.pages.clientes_hub",
        "render_clientes_hub",
        admin,
        {"show_novo_cliente": True, "cli360_selected_id": 1},
    )

    # Navegação via clique em comercial
    at_com = _run_page("src.ui.pages.comercial", "render", admin, {"comercial_secao": "os"})
    at_com.button(key="comercial_nav_vendas").click().run()
    assert not at_com.exception
    assert at_com.session_state["comercial_secao"] == "vendas"

    # Submissão do formulário de edição de usuário na página usuarios
    at_usr = _run_page("src.ui.pages.usuarios", "render", admin)
    at_usr.button[0].click().run()
    assert not at_usr.exception
