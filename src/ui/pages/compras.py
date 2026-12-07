from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pandas as pd
import streamlit as st

from src.auth.permissions import can_write, is_admin
from src.db.session import get_session
from src.models.base import FormaPagamento, StatusCompra
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.compra_repo import CompraRepository
from src.services.compra_service import CompraService
from src.services.exceptions import DomainError
from src.ui.components import fmt_brl, fmt_date, fmt_dt, kpi_grid, page_header, show_error


def render(user: Usuario) -> None:
    page_header(
        "Compras e Aquisições",
        "Registro de pedidos de compra de peças/insumos, recebimento com entrada automática no Estoque (custo médio) e geração de Contas a Pagar.",
    )

    secao = st.segmented_control(
        "Seção de Compras",
        options=["Compras Registradas", "Nova Compra"],
        default="Compras Registradas",
        label_visibility="collapsed",
    ) or "Compras Registradas"

    if secao == "Compras Registradas":
        _render_lista_compras(user)
    else:
        _render_nova_compra(user)


def _render_lista_compras(user: Usuario) -> None:
    filtro_status = st.selectbox(
        "Filtrar por status", ["Todos"] + [s.value for s in StatusCompra], key="cmp_status"
    )
    with get_session() as session:
        compras = CompraRepository(session).list_compras(
            status=None if filtro_status == "Todos" else filtro_status
        )

    if not compras:
        st.info("Nenhuma compra registrada.")
        return

    total_rec = sum((Decimal(c.valor_total) for c in compras if c.status == StatusCompra.RECEBIDA.value), Decimal("0.00"))
    qtd_rasc = sum(1 for c in compras if c.status == StatusCompra.RASCUNHO.value)
    kpi_grid(
        [
            {"label": "Compras Listadas", "value": str(len(compras)), "tone": "primary"},
            {"label": "Em Rascunho", "value": str(qtd_rasc), "help": "Aguardando recebimento", "tone": "amber" if qtd_rasc else "success"},
            {"label": "Total Recebido", "value": fmt_brl(total_rec), "help": "Entradas efetivadas no estoque", "tone": "primary"},
        ]
    )

    df = pd.DataFrame(
        [
            {
                "Número": c.numero,
                "Fornecedor": c.fornecedor.razao_social if c.fornecedor else "-",
                "Data Compra": fmt_date(c.data_compra),
                "Status": c.status,
                "Itens": len(c.itens),
                "Valor Total": fmt_brl(c.valor_total),
                "Pagamento": f"{c.forma_pagamento} ({c.parcelas}x)",
                "Recebida em": fmt_dt(c.data_recebimento),
            }
            for c in compras
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)

    st.subheader("Detalhes e Ações")
    mapa = {f"{c.numero} — {c.fornecedor.razao_social} [{c.status}]": c.id for c in compras}
    sel_id = mapa[st.selectbox("Selecione uma compra", list(mapa.keys()), key="sel_cmp_det")]

    with get_session() as session:
        compra = CompraRepository(session).get_compra(sel_id)

    if compra is None:
        return

    itens_df = pd.DataFrame(
        [
            {
                "SKU": it.produto.sku if it.produto else it.produto_id,
                "Produto": it.produto.nome if it.produto else "-",
                "Qtd": it.quantidade,
                "Custo Unit.": fmt_brl(it.custo_unitario),
                "Subtotal": fmt_brl(it.subtotal),
            }
            for it in compra.itens
        ]
    )
    st.dataframe(itens_df, width="stretch", hide_index=True)

    col_a1, col_a2 = st.columns(2)
    if compra.status == StatusCompra.RASCUNHO.value and can_write(user):
        with col_a1:
            venc = st.date_input(
                "1º Vencimento (Contas a Pagar)",
                value=compra.data_compra + timedelta(days=30),
                key=f"venc_cmp_{compra.id}",
            )
            if st.button(
                "Confirmar Recebimento (Estoque + Financeiro)",
                type="primary",
                key=f"rec_cmp_{compra.id}",
            ):
                try:
                    with get_session() as session:
                        CompraService(session).receber_compra(
                            user, compra_id=compra.id, primeiro_vencimento=venc
                        )
                    st.success(
                        f"Compra {compra.numero} recebida! Estoque atualizado e Contas a Pagar geradas."
                    )
                    st.rerun()
                except DomainError as exc:
                    show_error(exc)

    if compra.status != StatusCompra.CANCELADA.value:
        pode_cancelar = (
            can_write(user)
            if compra.status == StatusCompra.RASCUNHO.value
            else is_admin(user)
        )
        if pode_cancelar:
            with col_a2:
                motivo = st.text_input(
                    "Motivo do cancelamento",
                    key=f"mot_cmp_{compra.id}",
                    placeholder="Ex: Pedido devolvido / lançado em duplicidade",
                )
                if st.button("Cancelar Compra", key=f"canc_cmp_{compra.id}"):
                    try:
                        with get_session() as session:
                            CompraService(session).cancelar_compra(
                                user, compra_id=compra.id, motivo=motivo
                            )
                        st.warning(f"Compra {compra.numero} cancelada.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)
        elif compra.status == StatusCompra.RECEBIDA.value:
            col_a2.caption("Cancelamento/estorno de compra recebida é restrito ao perfil ADMIN.")


def _render_nova_compra(user: Usuario) -> None:
    if not can_write(user):
        st.info("Perfil VISUALIZADOR não pode registrar compras.")
        return

    with get_session() as session:
        repo = CadastroRepository(session)
        fornecedores = repo.list_fornecedores(only_active=True)
        produtos = repo.list_produtos(only_active=True)

    if not fornecedores or not produtos:
        st.warning("Cadastre ao menos um fornecedor e um produto antes de lançar compras.")
        return

    if "compra_carrinho" not in st.session_state:
        st.session_state["compra_carrinho"] = []

    produtos_dto = [
        {
            "id": p.id,
            "sku": p.sku,
            "nome": p.nome,
            "preco_custo": Decimal(p.preco_custo),
        }
        for p in produtos
    ]
    fornecedores_dto = [(f.id, f"#{f.id} — {f.razao_social}") for f in fornecedores]

    _render_carrinho_e_fechamento_compra(user, produtos_dto, fornecedores_dto)


@st.fragment
def _render_carrinho_e_fechamento_compra(
    user: Usuario,
    produtos_dto: list[dict],
    fornecedores_dto: list[tuple[int, str]],
) -> None:
    st.markdown("#### 1. Adicionar Itens à Compra")
    p_map = {
        f"{p['sku']} — {p['nome']} (Custo atual: {fmt_brl(p['preco_custo'])})": p
        for p in produtos_dto
    }
    p_labels = list(p_map.keys())

    if st.session_state.get("compra_prod_sel") not in p_map:
        st.session_state["compra_prod_sel"] = p_labels[0]

    def _sync_custo_compra() -> None:
        escolhido = p_map.get(st.session_state.get("compra_prod_sel", ""))
        if escolhido is not None:
            st.session_state["compra_custo_unit"] = float(escolhido["preco_custo"])

    if "compra_custo_unit" not in st.session_state:
        _sync_custo_compra()

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([3.2, 1.0, 1.3, 1.1], vertical_alignment="bottom")
        prod_label = c1.selectbox(
            "Produto",
            p_labels,
            key="compra_prod_sel",
            on_change=_sync_custo_compra,
        )
        p_sel = p_map[prod_label]
        qtd = c2.number_input("Qtd", min_value=1, value=1, step=1, key="compra_qtd_add")
        custo = c3.number_input(
            "Custo Unitário (R$)",
            min_value=0.0,
            step=5.0,
            format="%.2f",
            key="compra_custo_unit",
        )
        if c4.button(
            "Adicionar",
            icon=":material/add_shopping_cart:",
            type="primary",
            width="stretch",
            key="btn_add_item_compra",
        ):
            custo_dec = Decimal(f"{custo:.2f}")
            existente = next(
                (
                    item
                    for item in st.session_state["compra_carrinho"]
                    if item["produto_id"] == p_sel["id"] and item["custo_unitario"] == custo_dec
                ),
                None,
            )
            if existente is not None:
                existente["quantidade"] += int(qtd)
                existente["subtotal"] = Decimal(existente["quantidade"]) * custo_dec
            else:
                st.session_state["compra_carrinho"].append(
                    {
                        "produto_id": p_sel["id"],
                        "sku": p_sel["sku"],
                        "nome": p_sel["nome"],
                        "quantidade": int(qtd),
                        "custo_unitario": custo_dec,
                        "subtotal": Decimal(int(qtd)) * custo_dec,
                    }
                )
            st.rerun(scope="fragment")

    carrinho = st.session_state["compra_carrinho"]
    if not carrinho:
        st.info("Adicione um ou mais produtos acima para finalizar a compra.")
        return

    st.markdown("#### 2. Itens da Compra")
    with st.container(border=True):
        h1, h2, h3, h4, h5 = st.columns([3.2, 1.4, 1.1, 1.1, 0.6])
        h1.caption("Produto")
        h2.caption("Quantidade")
        h3.caption("Custo Unit.")
        h4.caption("Subtotal")
        h5.caption("Ação")

        for idx, item in enumerate(carrinho):
            r1, r2, r3, r4, r5 = st.columns([3.2, 1.4, 1.1, 1.1, 0.6], vertical_alignment="center")
            r1.markdown(f"**{item['sku']}** — {item['nome']}")
            with r2:
                q_minus, q_val, q_plus = st.columns([1, 1.1, 1], vertical_alignment="center")
                if q_minus.button("−", key=f"cmp_dec_{idx}", help="Diminuir quantidade", width="stretch"):
                    if item["quantidade"] > 1:
                        item["quantidade"] -= 1
                        item["subtotal"] = Decimal(item["quantidade"]) * item["custo_unitario"]
                    else:
                        carrinho.pop(idx)
                    st.rerun(scope="fragment")
                q_val.html(
                    f'<div style="text-align:center; font-weight:700;">{item["quantidade"]}</div>'
                )
                if q_plus.button("+", key=f"cmp_inc_{idx}", help="Aumentar quantidade", width="stretch"):
                    item["quantidade"] += 1
                    item["subtotal"] = Decimal(item["quantidade"]) * item["custo_unitario"]
                    st.rerun(scope="fragment")
            r3.write(fmt_brl(item["custo_unitario"]))
            r4.markdown(f"**{fmt_brl(item['subtotal'])}**")
            if r5.button(
                "",
                icon=":material/delete:",
                key=f"cmp_del_{idx}",
                help="Remover item",
                width="stretch",
            ):
                carrinho.pop(idx)
                st.rerun(scope="fragment")

        st.divider()
        total_car = sum((i["subtotal"] for i in carrinho), Decimal("0.00"))
        fc_tot, fc_clr = st.columns([3, 1], vertical_alignment="center")
        fc_tot.markdown(f"### Total dos Itens: {fmt_brl(total_car)}")
        if fc_clr.button("Limpar itens", icon=":material/delete_sweep:", key="limpar_compra", width="stretch"):
            st.session_state["compra_carrinho"] = []
            st.rerun(scope="fragment")

    st.markdown("#### 3. Dados da Compra e Integração")
    with st.form("form_finalizar_compra"):
        f_map = {label: fid for fid, label in fornecedores_dto}
        c1, c2, c3, c4 = st.columns([2.2, 1.2, 1.2, 0.8])
        forn_label = c1.selectbox("Fornecedor *", list(f_map.keys()))
        dt_compra = c2.date_input("Data da Compra", value=date.today())
        forma = c3.selectbox("Forma Pagto", [f.value for f in FormaPagamento], index=4)
        parcelas = c4.number_input("Parcelas", min_value=1, max_value=24, value=1, step=1)

        c5, c6 = st.columns(2)
        receber_agora = c5.checkbox(
            "Confirmar recebimento imediato (dá entrada no Estoque e gera Contas a Pagar)",
            value=True,
        )
        primeiro_venc = c6.date_input(
            "1º Vencimento", value=date.today() + timedelta(days=30)
        )
        obs = st.text_input("Observações / Nota Fiscal")

        if st.form_submit_button("Registrar Compra", type="primary"):
            try:
                with get_session() as session:
                    compra = CompraService(session).criar_compra(
                        user,
                        fornecedor_id=f_map[forn_label],
                        itens=carrinho,
                        forma_pagamento=forma,
                        parcelas=int(parcelas),
                        data_compra=dt_compra,
                        observacoes=obs,
                        receber_agora=receber_agora,
                        primeiro_vencimento=primeiro_venc,
                    )
                st.session_state["compra_carrinho"] = []
                st.success(
                    f"Compra {compra.numero} registrada com status {compra.status}!"
                )
                st.rerun(scope="app")
            except DomainError as exc:
                show_error(exc)
