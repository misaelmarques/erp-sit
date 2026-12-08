from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool
from streamlit.testing.v1 import AppTest

from src.auth.permissions import sync_authenticated_user
from src.db import session as session_mod
from src.models import Base, PerfilUsuario, TipoProduto
from src.services.cadastro_service import CadastroService
from src.services.exceptions import (
    ConflitoError,
    EntidadeNaoEncontradaError,
    PermissaoError,
    RegraNegocioError,
)


# ---------------------------------------------------------------------------
# Testes da Camada de Serviço (CadastroService)
# ---------------------------------------------------------------------------


def test_atualizar_equipamento_sucesso_validacoes_e_rbac(db_session, usuarios):
    admin = usuarios["admin"]
    operador = usuarios["operador"]
    viewer = usuarios["viewer"]
    svc = CadastroService(db_session)

    cli = svc.criar_cliente(admin, nome="Carlos Silva")
    eq = svc.criar_equipamento(
        admin,
        cliente_id=cli.id,
        tipo="Notebook",
        marca="Dell",
        modelo="Latitude 5420",
        numero_serie="SN-001",
        acessorios_padrao="Carregador",
        observacoes="Tela com risco leve",
    )

    # Sucesso (OPERADOR pode editar)
    atualizado = svc.atualizar_equipamento(
        operador,
        eq.id,
        tipo="Desktop",
        marca="Lenovo",
        modelo="ThinkCentre M70",
        numero_serie="  SN-002  ",
        acessorios_padrao="   ",
        observacoes="Sem observações extras",
    )
    assert atualizado.id == eq.id
    assert atualizado.tipo == "Desktop"
    assert atualizado.marca == "Lenovo"
    assert atualizado.modelo == "ThinkCentre M70"
    assert atualizado.numero_serie == "SN-002"
    assert atualizado.acessorios_padrao is None
    assert atualizado.observacoes == "Sem observações extras"

    # Inexistente
    with pytest.raises(EntidadeNaoEncontradaError):
        svc.atualizar_equipamento(
            admin,
            99999,
            tipo="Notebook",
            marca="HP",
            modelo="ProBook",
        )

    # Campos obrigatórios vazios
    for tipo, marca, modelo in [
        ("   ", "Dell", "XPS"),
        ("Notebook", "", "XPS"),
        ("Notebook", "Dell", "   "),
    ]:
        with pytest.raises(RegraNegocioError):
            svc.atualizar_equipamento(
                admin,
                eq.id,
                tipo=tipo,
                marca=marca,
                modelo=modelo,
            )

    # Bloqueio para VISUALIZADOR
    with pytest.raises(PermissaoError):
        svc.atualizar_equipamento(
            viewer,
            eq.id,
            tipo="Notebook",
            marca="Dell",
            modelo="XPS",
        )


def test_categoria_atualizar_e_alterar_status_crud_e_rbac(db_session, usuarios):
    admin = usuarios["admin"]
    operador = usuarios["operador"]
    viewer = usuarios["viewer"]
    svc = CadastroService(db_session)

    cat1 = svc.criar_categoria(admin, nome="Armazenamento", descricao="SSDs e HDs")
    cat2 = svc.criar_categoria(admin, nome="Memória RAM", descricao="DDR4 e DDR5")

    # Atualização com sucesso por OPERADOR (mantendo ou alterando nome)
    cat1_upd = svc.atualizar_categoria(
        operador,
        cat1.id,
        nome="Armazenamento NVMe",
        descricao="   ",
    )
    assert cat1_upd.nome == "Armazenamento NVMe"
    assert cat1_upd.descricao is None

    # Atualizar mantendo o próprio nome não deve gerar conflito
    cat1_same = svc.atualizar_categoria(
        operador,
        cat1.id,
        nome="Armazenamento NVMe",
        descricao="Unidades M.2",
    )
    assert cat1_same.descricao == "Unidades M.2"

    # Conflito de nome duplicado (case-insensitive)
    with pytest.raises(ConflitoError):
        svc.atualizar_categoria(admin, cat1.id, nome="memória ram")

    # Nome vazio
    with pytest.raises(RegraNegocioError):
        svc.atualizar_categoria(admin, cat1.id, nome="   ")

    # Categoria inexistente (atualizar e alterar status)
    with pytest.raises(EntidadeNaoEncontradaError):
        svc.atualizar_categoria(admin, 99999, nome="Inexistente")
    with pytest.raises(EntidadeNaoEncontradaError):
        svc.alterar_status_categoria(admin, 99999, False)

    # Bloqueio RBAC: VISUALIZADOR não edita; OPERADOR não altera status
    with pytest.raises(PermissaoError):
        svc.atualizar_categoria(viewer, cat2.id, nome="RAM")
    with pytest.raises(PermissaoError):
        svc.alterar_status_categoria(operador, cat2.id, False)

    # Soft delete / reativação por ADMIN
    desativada = svc.alterar_status_categoria(admin, cat2.id, False)
    assert desativada.ativo is False
    reativada = svc.alterar_status_categoria(admin, cat2.id, True)
    assert reativada.ativo is True


def test_validacoes_campos_vazios_e_categoria_inexistente_nos_updates(db_session, usuarios):
    admin = usuarios["admin"]
    svc = CadastroService(db_session)

    forn = svc.criar_fornecedor(admin, razao_social="Fornecedor Alfa LTDA")
    cat = svc.criar_categoria(admin, nome="Fontes")
    prod = svc.criar_produto(
        admin,
        sku="FNT-500W",
        nome="Fonte 500W 80 Plus",
        categoria_id=cat.id,
        tipo=TipoProduto.PECA.value,
        preco_custo=Decimal("150.00"),
        preco_venda=Decimal("260.00"),
    )
    srv = svc.criar_servico(
        admin,
        codigo="SRV-DIAG",
        nome="Diagnóstico Completo",
        preco_padrao=Decimal("80.00"),
    )

    # atualizar_fornecedor: razão social vazia
    with pytest.raises(RegraNegocioError):
        svc.atualizar_fornecedor(admin, forn.id, razao_social="   ")

    # atualizar_produto: nome vazio
    with pytest.raises(RegraNegocioError):
        svc.atualizar_produto(
            admin,
            prod.id,
            nome="   ",
            categoria_id=cat.id,
            tipo=TipoProduto.PECA.value,
            unidade="UN",
            preco_custo=Decimal("150.00"),
            preco_venda=Decimal("260.00"),
            estoque_minimo=2,
        )

    # atualizar_produto: categoria inexistente
    with pytest.raises(EntidadeNaoEncontradaError):
        svc.atualizar_produto(
            admin,
            prod.id,
            nome="Fonte 500W Revisada",
            categoria_id=99999,
            tipo=TipoProduto.PECA.value,
            unidade="UN",
            preco_custo=Decimal("150.00"),
            preco_venda=Decimal("260.00"),
            estoque_minimo=2,
        )

    # atualizar_servico: nome vazio
    with pytest.raises(RegraNegocioError):
        svc.atualizar_servico(
            admin,
            srv.id,
            nome="   ",
            categoria="Diagnóstico",
            preco_padrao=Decimal("80.00"),
            tempo_estimado_min=60,
        )


# ---------------------------------------------------------------------------
# Testes de UI (AppTest em SQLite :memory:)
# ---------------------------------------------------------------------------


@pytest.fixture()
def ui_memory_db(monkeypatch):
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(eng)

    session_mod.get_engine.cache_clear()
    session_mod.get_session_factory.cache_clear()
    monkeypatch.setattr(session_mod, "get_engine", lambda: eng)

    with session_mod.get_session() as s:
        admin = sync_authenticated_user(
            s,
            email="admin@crud.test",
            nome="Admin CRUD",
            forced_perfil=PerfilUsuario.ADMIN.value,
        )
        operador = sync_authenticated_user(
            s,
            email="operador@crud.test",
            nome="Operador CRUD",
            forced_perfil=PerfilUsuario.OPERADOR.value,
        )
        viewer = sync_authenticated_user(
            s,
            email="viewer@crud.test",
            nome="Viewer CRUD",
            forced_perfil=PerfilUsuario.VISUALIZADOR.value,
        )

        cad = CadastroService(s)
        cli = cad.criar_cliente(admin, nome="Ana Costa", documento="123.456.789-00")
        eq = cad.criar_equipamento(
            admin,
            cliente_id=cli.id,
            tipo="TipoCustomizado",
            marca="Apple",
            modelo="MacBook Air M2",
            numero_serie="SN-MAC-01",
        )
        forn = cad.criar_fornecedor(
            admin, razao_social="Distribuidora Central LTDA", cnpj="22.333.444/0001-55"
        )
        cat = cad.criar_categoria(admin, nome="Telas e Displays", descricao="LCD e OLED")
        prod = cad.criar_produto(
            admin,
            sku="TELA-15",
            nome="Tela LED 15.6 Full HD",
            categoria_id=cat.id,
            preco_custo=Decimal("220.00"),
            preco_venda=Decimal("420.00"),
        )
        srv = cad.criar_servico(
            admin,
            codigo="SRV-TELA",
            nome="Troca de Tela Notebook",
            categoria="CategoriaPersonalizada",
            preco_padrao=Decimal("150.00"),
            tempo_estimado_min=45,
        )

        ids = {
            "cli_id": cli.id,
            "eq_id": eq.id,
            "forn_id": forn.id,
            "cat_id": cat.id,
            "prod_id": prod.id,
            "srv_id": srv.id,
        }

    yield {
        "engine": eng,
        "admin": admin,
        "operador": operador,
        "viewer": viewer,
        "ids": ids,
    }

    session_mod.get_session_factory.cache_clear()
    eng.dispose()


def _call_page(module_path: str, func_name: str, args_tuple: tuple) -> None:
    import importlib

    mod = importlib.import_module(module_path)
    fn = getattr(mod, func_name)
    fn(*args_tuple)


def _run_ui(
    module_path: str,
    func_name: str,
    args_tuple: tuple,
    session_state: dict | None = None,
) -> AppTest:
    at = AppTest.from_function(
        _call_page,
        args=(module_path, func_name, args_tuple),
        default_timeout=15,
    )
    if session_state:
        for k, v in session_state.items():
            at.session_state[k] = v
    at.run()
    assert not at.exception, f"Erro em {module_path}.{func_name}: {at.exception}"
    return at


def _button_keys(at: AppTest) -> set[str]:
    return {b.key for b in at.button if b.key}


def _expander_labels(at: AppTest) -> list[str]:
    return [e.label for e in at.expander]


def test_ui_suprimentos_abas_crud_admin_e_rbac(ui_memory_db):
    admin = ui_memory_db["admin"]
    operador = ui_memory_db["operador"]
    viewer = ui_memory_db["viewer"]
    ids = ui_memory_db["ids"]

    # 1) Aba "Produtos e Categorias" (chamada via suprimentos -> _render_produtos)
    at_prod_admin = _run_ui("src.ui.pages.cadastros", "_render_produtos", (admin, True, True))
    labels_prod = _expander_labels(at_prod_admin)
    assert "Editar / Desativar Produto" in labels_prod
    assert "Gerenciar Categorias (Editar / Desativar)" in labels_prod
    keys_prod = _button_keys(at_prod_admin)
    assert f"toggle_prod_{ids['prod_id']}" in keys_prod
    assert f"toggle_cat_{ids['cat_id']}" in keys_prod

    # OPERADOR vê edição mas não vê botões de desativação
    at_prod_op = _run_ui("src.ui.pages.cadastros", "_render_produtos", (operador, True, False))
    assert "Editar / Desativar Produto" in _expander_labels(at_prod_op)
    keys_prod_op = _button_keys(at_prod_op)
    assert f"toggle_prod_{ids['prod_id']}" not in keys_prod_op
    assert f"toggle_cat_{ids['cat_id']}" not in keys_prod_op

    # VISUALIZADOR não vê formulários de edição nem botões de desativação
    at_prod_viewer = _run_ui("src.ui.pages.cadastros", "_render_produtos", (viewer, False, False))
    assert "Editar / Desativar Produto" not in _expander_labels(at_prod_viewer)
    assert f"toggle_cat_{ids['cat_id']}" not in _button_keys(at_prod_viewer)

    # 2) Aba "Serviços Técnicos" (_render_servicos, incluindo categoria customizada)
    at_srv_admin = _run_ui("src.ui.pages.cadastros", "_render_servicos", (admin, True, True))
    assert "Editar / Desativar Serviço" in _expander_labels(at_srv_admin)
    assert f"toggle_srv_{ids['srv_id']}" in _button_keys(at_srv_admin)

    at_srv_op = _run_ui("src.ui.pages.cadastros", "_render_servicos", (operador, True, False))
    assert "Editar / Desativar Serviço" in _expander_labels(at_srv_op)
    assert f"toggle_srv_{ids['srv_id']}" not in _button_keys(at_srv_op)

    at_srv_viewer = _run_ui("src.ui.pages.cadastros", "_render_servicos", (viewer, False, False))
    assert "Editar / Desativar Serviço" not in _expander_labels(at_srv_viewer)

    # 3) Aba "Fornecedores" (_render_fornecedores)
    at_forn_admin = _run_ui("src.ui.pages.cadastros", "_render_fornecedores", (admin, True, True))
    assert "Editar / Desativar Fornecedor" in _expander_labels(at_forn_admin)
    assert f"toggle_forn_{ids['forn_id']}" in _button_keys(at_forn_admin)

    at_forn_op = _run_ui("src.ui.pages.cadastros", "_render_fornecedores", (operador, True, False))
    assert "Editar / Desativar Fornecedor" in _expander_labels(at_forn_op)
    assert f"toggle_forn_{ids['forn_id']}" not in _button_keys(at_forn_op)

    at_forn_viewer = _run_ui("src.ui.pages.cadastros", "_render_fornecedores", (viewer, False, False))
    assert "Editar / Desativar Fornecedor" not in _expander_labels(at_forn_viewer)

    # 4) Renderização da página completa de Suprimentos
    _run_ui("src.ui.pages.suprimentos", "render", (admin,))


def test_ui_equipamentos_clientes_hub_e_cadastros(ui_memory_db):
    admin = ui_memory_db["admin"]
    operador = ui_memory_db["operador"]
    viewer = ui_memory_db["viewer"]
    ids = ui_memory_db["ids"]
    cli_id = ids["cli_id"]
    eq_id = ids["eq_id"]

    # Aba Equipamentos no Painel 360° de clientes_hub (com tipo customizado)
    state_eq = {
        "cli360_selected_id": cli_id,
        f"cli360_aba_{cli_id}": "Equipamentos (1)",
    }
    at_hub_admin = _run_ui(
        "src.ui.pages.clientes_hub", "render_clientes_hub", (admin,), state_eq
    )
    assert "Editar / Desativar Equipamento" in _expander_labels(at_hub_admin)
    assert f"cli360_toggle_eq_{eq_id}" in _button_keys(at_hub_admin)

    at_hub_op = _run_ui(
        "src.ui.pages.clientes_hub", "render_clientes_hub", (operador,), state_eq
    )
    assert "Editar / Desativar Equipamento" in _expander_labels(at_hub_op)
    assert f"cli360_toggle_eq_{eq_id}" not in _button_keys(at_hub_op)

    at_hub_viewer = _run_ui(
        "src.ui.pages.clientes_hub", "render_clientes_hub", (viewer,), state_eq
    )
    assert "Editar / Desativar Equipamento" not in _expander_labels(at_hub_viewer)

    # Paridade em cadastros._render_equipamentos
    at_eq_admin = _run_ui("src.ui.pages.cadastros", "_render_equipamentos", (admin, True, True))
    assert "Editar / Desativar Equipamento" in _expander_labels(at_eq_admin)
    assert f"toggle_eq_{eq_id}" in _button_keys(at_eq_admin)

    at_eq_viewer = _run_ui("src.ui.pages.cadastros", "_render_equipamentos", (viewer, False, False))
    assert "Editar / Desativar Equipamento" not in _expander_labels(at_eq_viewer)
