from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool
from streamlit.testing.v1 import AppTest

from src.auth.permissions import sync_authenticated_user
from src.db import session as session_mod
from src.models import (
    FormaPagamento,
    OrigemModulo,
    PerfilUsuario,
    StatusOS,
    StatusTituloFinanceiro,
    StatusVenda,
    TipoTituloFinanceiro,
)
from src.repositories.financeiro_repo import FinanceiroRepository
from src.repositories.venda_repo import VendaRepository
from src.services.cadastro_service import CadastroService
from src.services.compra_service import CompraService
from src.services.exceptions import (
    EntidadeNaoEncontradaError,
    PermissaoError,
    RegraNegocioError,
)
from src.services.financeiro_service import FinanceiroService
from src.services.os_service import OSService
from src.services.venda_service import VendaService


def _criar_base_os(db_session, admin):
    cad = CadastroService(db_session)
    cmp_svc = CompraService(db_session)
    fin_svc = FinanceiroService(db_session)

    contas = fin_svc.garantir_contas_padrao()
    cliente = cad.criar_cliente(
        admin,
        nome="Carlos Henrique",
        documento="222.333.444-55",
        telefone="81988887777",
        email="carlos@test.local",
    )
    equip = cad.criar_equipamento(
        admin,
        cliente_id=cliente.id,
        tipo="Notebook",
        marca="Lenovo",
        modelo="ThinkPad T14",
        numero_serie="SN-TP14-01",
    )
    forn = cad.criar_fornecedor(
        admin,
        razao_social="Peças Brasil LTDA",
        cnpj="22.333.444/0001-55",
    )
    cat = cad.criar_categoria(admin, nome="Memória")
    prod = cad.criar_produto(
        admin,
        sku="RAM-16GB",
        nome="Memória DDR4 16GB",
        categoria_id=cat.id,
        preco_custo=Decimal("120.00"),
        preco_venda=Decimal("250.00"),
        estoque_minimo=2,
    )
    cmp_svc.criar_compra(
        admin,
        fornecedor_id=forn.id,
        itens=[{"produto_id": prod.id, "quantidade": 5, "custo_unitario": Decimal("120.00")}],
        receber_agora=True,
    )
    srv1 = cad.criar_servico(
        admin,
        codigo="SRV-DIAG",
        nome="Diagnóstico Avançado",
        preco_padrao=Decimal("100.00"),
    )
    srv2 = cad.criar_servico(
        admin,
        codigo="SRV-LIMP",
        nome="Limpeza Preventiva",
        preco_padrao=Decimal("200.00"),
    )
    return {
        "contas": contas,
        "cliente": cliente,
        "equip": equip,
        "prod": prod,
        "srv1": srv1,
        "srv2": srv2,
    }


# ---------------------------------------------------------------------------
# 1. OSService.remover_servico
# ---------------------------------------------------------------------------


def test_os_remover_servico_sucesso_e_ajuste_desconto(db_session, usuarios):
    admin = usuarios["admin"]
    op = usuarios["operador"]
    dados = _criar_base_os(db_session, admin)

    os_svc = OSService(db_session)
    os_obj = os_svc.abrir_os(
        op,
        cliente_id=dados["cliente"].id,
        equipamento_id=dados["equip"].id,
        defeito_relatado="Superaquecimento",
    )
    item1 = os_svc.adicionar_servico(op, os_id=os_obj.id, servico_id=dados["srv1"].id)
    item2 = os_svc.adicionar_servico(op, os_id=os_obj.id, servico_id=dados["srv2"].id)
    assert os_obj.valor_servicos == Decimal("300.00")
    assert os_obj.valor_total == Decimal("300.00")

    # Aplica desconto maior que o que restará após remover srv2 (R$ 200)
    os_svc.aplicar_desconto(op, os_id=os_obj.id, desconto=Decimal("150.00"))
    assert os_obj.desconto == Decimal("150.00")
    assert os_obj.valor_total == Decimal("150.00")

    # Remove srv2 (R$ 200): novo bruto = R$ 100, desconto deve ser ajustado para R$ 100 e total = R$ 0
    os_svc.remover_servico(op, os_id=os_obj.id, os_servico_id=item2.id)
    assert len(os_obj.servicos) == 1
    assert os_obj.servicos[0].id == item1.id
    assert os_obj.valor_servicos == Decimal("100.00")
    assert os_obj.desconto == Decimal("100.00")
    assert os_obj.valor_total == Decimal("0.00")


def test_os_remover_servico_validacoes_e_rbac(db_session, usuarios):
    admin = usuarios["admin"]
    op = usuarios["operador"]
    viewer = usuarios["viewer"]
    dados = _criar_base_os(db_session, admin)

    os_svc = OSService(db_session)
    vnd_svc = VendaService(db_session)

    os_obj = os_svc.abrir_os(
        op,
        cliente_id=dados["cliente"].id,
        equipamento_id=dados["equip"].id,
        defeito_relatado="Não dá boot",
    )
    item_srv = os_svc.adicionar_servico(op, os_id=os_obj.id, servico_id=dados["srv1"].id)

    # VISUALIZADOR não pode remover serviço
    with pytest.raises(PermissaoError):
        os_svc.remover_servico(viewer, os_id=os_obj.id, os_servico_id=item_srv.id)

    # OS inexistente
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.remover_servico(op, os_id=99999, os_servico_id=item_srv.id)

    # Item inexistente na OS
    with pytest.raises(EntidadeNaoEncontradaError):
        os_svc.remover_servico(op, os_id=os_obj.id, os_servico_id=99999)

    # OS FATURADA não permite remover serviço
    os_svc.atualizar_status(op, os_id=os_obj.id, novo_status=StatusOS.EM_EXECUCAO.value)
    os_svc.atualizar_status(op, os_id=os_obj.id, novo_status=StatusOS.CONCLUIDA.value)
    vnd_svc.faturar_ordem_servico(
        op,
        os_id=os_obj.id,
        forma_pagamento=FormaPagamento.PIX.value,
        liquidar_agora=True,
        conta_financeira_id=dados["contas"][0].id,
    )
    with pytest.raises(RegraNegocioError):
        os_svc.remover_servico(op, os_id=os_obj.id, os_servico_id=item_srv.id)

    # OS CANCELADA não permite remover serviço
    os_canc = os_svc.abrir_os(
        op,
        cliente_id=dados["cliente"].id,
        equipamento_id=dados["equip"].id,
        defeito_relatado="Tela piscando",
    )
    item_canc = os_svc.adicionar_servico(op, os_id=os_canc.id, servico_id=dados["srv1"].id)
    os_svc.cancelar_os(op, os_id=os_canc.id, motivo="Desistência do cliente")
    with pytest.raises(RegraNegocioError):
        os_svc.remover_servico(op, os_id=os_canc.id, os_servico_id=item_canc.id)


# ---------------------------------------------------------------------------
# 2. Estorno + Refaturamento de OS
# ---------------------------------------------------------------------------


def test_os_estorno_e_refaturamento_completo(db_session, usuarios):
    admin = usuarios["admin"]
    op = usuarios["operador"]
    dados = _criar_base_os(db_session, admin)

    os_svc = OSService(db_session)
    vnd_svc = VendaService(db_session)
    vnd_repo = VendaRepository(db_session)
    fin_repo = FinanceiroRepository(db_session)

    os_obj = os_svc.abrir_os(
        op,
        cliente_id=dados["cliente"].id,
        equipamento_id=dados["equip"].id,
        defeito_relatado="Upgrade de memória e revisão",
    )
    os_svc.adicionar_servico(op, os_id=os_obj.id, servico_id=dados["srv1"].id)
    os_svc.adicionar_peca(op, os_id=os_obj.id, produto_id=dados["prod"].id, quantidade=1)
    os_svc.atualizar_status(op, os_id=os_obj.id, novo_status=StatusOS.EM_EXECUCAO.value)
    os_svc.atualizar_status(op, os_id=os_obj.id, novo_status=StatusOS.CONCLUIDA.value)

    # 1º faturamento -> venda_1
    venda_1 = vnd_svc.faturar_ordem_servico(
        op,
        os_id=os_obj.id,
        forma_pagamento=FormaPagamento.PIX.value,
        parcelas=1,
        liquidar_agora=True,
        conta_financeira_id=dados["contas"][0].id,
    )
    assert os_obj.status == StatusOS.FATURADA.value
    assert venda_1.os_id == os_obj.id
    assert vnd_repo.get_venda_by_os(os_obj.id).id == venda_1.id

    titulos_v1 = fin_repo.list_titulos(
        origem_modulo=OrigemModulo.OPERACIONAL.value, origem_id=venda_1.id
    )
    assert len(titulos_v1) == 1
    assert titulos_v1[0].status == StatusTituloFinanceiro.LIQUIDADO.value

    # ADMIN cancela venda_1 -> OS volta para CONCLUIDA e os_id é liberado com rastreabilidade
    vnd_svc.cancelar_venda(admin, venda_id=venda_1.id, motivo="Troca de forma de pagamento")
    assert venda_1.status == StatusVenda.CANCELADA.value
    assert venda_1.os_id is None
    assert f"[Estorno da {os_obj.numero}]" in (venda_1.observacoes or "")
    assert os_obj.status == StatusOS.CONCLUIDA.value
    assert vnd_repo.get_venda_by_os(os_obj.id) is None

    titulos_v1_pos = fin_repo.list_titulos(
        origem_modulo=OrigemModulo.OPERACIONAL.value, origem_id=venda_1.id
    )
    assert all(t.status == StatusTituloFinanceiro.CANCELADO.value for t in titulos_v1_pos)

    # 2º faturamento (refaturamento da mesma OS) -> venda_2 em 2x
    venda_2 = vnd_svc.faturar_ordem_servico(
        op,
        os_id=os_obj.id,
        forma_pagamento=FormaPagamento.CARTAO_CREDITO.value,
        parcelas=2,
        liquidar_agora=False,
        conta_financeira_id=dados["contas"][0].id,
    )
    assert venda_2.id != venda_1.id
    assert venda_2.os_id == os_obj.id
    assert venda_2.status == StatusVenda.FATURADA.value
    assert os_obj.status == StatusOS.FATURADA.value
    assert vnd_repo.get_venda_by_os(os_obj.id).id == venda_2.id

    titulos_v2 = fin_repo.list_titulos(
        origem_modulo=OrigemModulo.OPERACIONAL.value, origem_id=venda_2.id
    )
    assert len(titulos_v2) == 2
    assert all(t.tipo == TipoTituloFinanceiro.RECEBER.value for t in titulos_v2)
    assert all(t.status == StatusTituloFinanceiro.ABERTO.value for t in titulos_v2)
    assert sum((Decimal(t.valor_original) for t in titulos_v2), Decimal("0.00")) == Decimal(
        venda_2.valor_total
    )


# ---------------------------------------------------------------------------
# 3. UI (AppTest) em SQLite :memory:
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
    def _enable_fks(dbapi_conn, _conn_record):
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
            email="admin@ui-fixes.test",
            nome="Admin Fixes",
            forced_perfil=PerfilUsuario.ADMIN.value,
        )
        dados = _criar_base_os(s, admin)
        os_svc = OSService(s)
        os_obj = os_svc.abrir_os(
            admin,
            cliente_id=dados["cliente"].id,
            equipamento_id=dados["equip"].id,
            defeito_relatado="Lento ao inicializar",
        )
        os_svc.adicionar_servico(admin, os_id=os_obj.id, servico_id=dados["srv1"].id)
        os_svc.adicionar_peca(admin, os_id=os_obj.id, produto_id=dados["prod"].id, quantidade=1)
        os_id = os_obj.id
        prod_id = dados["prod"].id
        prod_sku = dados["prod"].sku
        prod_nome = dados["prod"].nome
        prod_preco = Decimal(dados["prod"].preco_venda)

    yield {
        "admin": admin,
        "os_id": os_id,
        "prod": {
            "produto_id": prod_id,
            "sku": prod_sku,
            "nome": prod_nome,
            "quantidade": 2,
            "valor_unitario": prod_preco,
            "subtotal": prod_preco * 2,
        },
    }

    session_mod.get_session_factory.cache_clear()
    eng.dispose()


def _render_runner(module_path: str, func_name: str, user) -> None:
    import importlib

    mod = importlib.import_module(module_path)
    getattr(mod, func_name)(user)


def test_ui_operacional_desconto_remover_servico_e_sync_preco(ui_memory_db):
    admin = ui_memory_db["admin"]
    os_id = ui_memory_db["os_id"]

    at = AppTest.from_function(
        _render_runner,
        args=("src.ui.pages.operacional", "render", admin),
        default_timeout=15,
    )
    at.run()
    assert not at.exception, f"Erro em operacional.render: {at.exception}"

    # Verifica expander de desconto e campo de desconto
    expander_labels = [e.label for e in at.expander]
    assert "Aplicar Desconto na OS" in expander_labels
    assert at.number_input(key=f"os_desc_val_{os_id}") is not None

    # Verifica botão de remoção de serviço
    btn_rem_srv = at.button(key=f"btn_rem_s_{os_id}")
    assert btn_rem_srv.label == "Remover Serviço"

    # Verifica selectbox de serviço fora do form e sincronização de preço ao trocar item
    sel_srv = at.selectbox(key=f"os_sel_srv_{os_id}")
    assert len(sel_srv.options) == 2
    sel_srv.select_index(1).run()
    assert not at.exception

    # Verifica selectbox de peça fora do form
    assert at.selectbox(key=f"os_sel_peca_{os_id}") is not None


def test_ui_vendas_carrinho_renderiza_sem_erros(ui_memory_db):
    admin = ui_memory_db["admin"]
    item_carrinho = ui_memory_db["prod"]

    at = AppTest.from_function(
        _render_runner,
        args=("src.ui.pages.vendas", "render", admin),
        default_timeout=15,
    )
    at.session_state["show_nova_venda"] = True
    at.session_state["venda_carrinho"] = [item_carrinho]
    at.run()
    assert not at.exception, f"Erro em vendas.render com carrinho: {at.exception}"
