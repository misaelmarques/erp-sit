from __future__ import annotations

from datetime import date
from decimal import Decimal

import pandas as pd
import streamlit as st

from src.auth.permissions import can_write, is_admin
from src.db.session import get_session
from src.models.base import FormaPagamento, StatusVenda, TipoVenda
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.financeiro_repo import FinanceiroRepository
from src.repositories.venda_repo import VendaRepository
from src.services.comprovante_service import gerar_pdf_venda
from src.services.exceptions import DomainError
from src.services.financeiro_service import FinanceiroService
from src.services.venda_service import VendaService
from src.ui.components import fmt_brl, fmt_dt, kpi_grid, page_header, show_error


def render(user: Usuario) -> None:
    page_header(
        "Vendas e Faturamento",
        "Orçamentos, vendas diretas de peças/acessórios, histórico de faturamentos de OS e emissão de comprovantes PDF.",
    )

    secao = st.segmented_control(
        "Seção de Vendas",
        options=["Histórico de Vendas e Orçamentos", "Nova Venda / Orçamento"],
        default="Histórico de Vendas e Orçamentos",
        label_visibility="collapsed",
    ) or "Histórico de Vendas e Orçamentos"

    if secao == "Histórico de Vendas e Orçamentos":
        _render_historico(user)
    else:
        _render_nova_venda(user)


def _render_historico(user: Usuario) -> None:
    c1, c2 = st.columns(2)
    f_status = c1.selectbox(
        "Status", ["Todos"] + [s.value for s in StatusVenda], key="vnd_f_st"
    )
    f_tipo = c2.selectbox(
        "Tipo", ["Todos"] + [t.value for t in TipoVenda], key="vnd_f_tp"
    )

    with get_session() as session:
        vendas = VendaRepository(session).list_vendas(
            status=None if f_status == "Todos" else f_status,
            tipo=None if f_tipo == "Todos" else f_tipo,
        )
        FinanceiroService(session).garantir_contas_padrao()
        contas_fin = FinanceiroRepository(session).list_contas(only_active=True)

    if not vendas:
        st.info("Nenhuma venda ou orçamento registrado.")
        return

    total_fat = sum((Decimal(v.valor_total) for v in vendas if v.status == StatusVenda.FATURADA.value), Decimal("0.00"))
    qtd_orc = sum(1 for v in vendas if v.status == StatusVenda.ORCAMENTO.value)
    kpi_grid(
        [
            {"label": "Registros Listados", "value": str(len(vendas)), "tone": "primary"},
            {"label": "Orçamentos Abertos", "value": str(qtd_orc), "help": "Pendentes de aprovação", "tone": "amber" if qtd_orc else "success"},
            {"label": "Total Faturado", "value": fmt_brl(total_fat), "help": "Vendas diretas + Faturamento OS", "tone": "success"},
        ]
    )

    df = pd.DataFrame(
        [
            {
                "Número": v.numero,
                "Tipo": v.tipo,
                "OS": v.ordem_servico.numero if v.ordem_servico else "-",
                "Cliente": v.cliente.nome if v.cliente else "-",
                "Status": v.status,
                "Total": fmt_brl(v.valor_total),
                "Pagamento": f"{v.forma_pagamento} ({v.parcelas}x)",
                "Data": fmt_dt(v.faturada_em or v.criado_em),
            }
            for v in vendas
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)

    st.subheader("Detalhes, Comprovante e Ações")
    v_map = {f"{v.numero} — {v.cliente.nome} [{v.status}] ({fmt_brl(v.valor_total)})": v.id for v in vendas}
    sel_id = v_map[st.selectbox("Selecione a venda", list(v_map.keys()), key="sel_vnd_det")]

    with get_session() as session:
        venda = VendaRepository(session).get_venda(sel_id)

    if venda is None:
        return

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Descrição": it.descricao,
                    "Qtd": it.quantidade,
                    "Vlr Unit.": fmt_brl(it.valor_unitario),
                    "Subtotal": fmt_brl(it.subtotal),
                }
                for it in venda.itens
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    col_pdf, col_act = st.columns([1, 2])
    with col_pdf:
        st.download_button(
            label=f"Baixar Comprovante PDF ({venda.numero})",
            data=gerar_pdf_venda(venda),
            file_name=f"{venda.numero}.pdf",
            mime="application/pdf",
            type="primary",
        )

    with col_act:
        if venda.status == StatusVenda.ORCAMENTO.value and can_write(user):
            with st.form(f"form_fat_orc_{venda.id}"):
                c_map = {f"{c.nome} ({c.tipo})": c.id for c in contas_fin}
                fc1, fc2 = st.columns(2)
                liq = fc1.checkbox("Recebido à vista agora", value=venda.parcelas == 1)
                conta_lbl = fc2.selectbox("Conta Financeira", list(c_map.keys()))
                if st.form_submit_button("Faturar Orçamento (Baixa Estoque + Financeiro)"):
                    try:
                        with get_session() as session:
                            VendaService(session).faturar_venda(
                                user,
                                venda_id=venda.id,
                                liquidar_agora=liq,
                                conta_financeira_id=c_map[conta_lbl],
                            )
                        st.success(f"Venda {venda.numero} faturada com sucesso!")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

        if venda.status != StatusVenda.CANCELADA.value:
            pode_cancelar = (
                can_write(user)
                if venda.status == StatusVenda.ORCAMENTO.value
                else is_admin(user)
            )
            if pode_cancelar:
                motivo = st.text_input("Motivo do cancelamento", key=f"mot_vnd_{venda.id}")
                if st.button("Cancelar Venda", key=f"canc_vnd_{venda.id}"):
                    try:
                        with get_session() as session:
                            VendaService(session).cancelar_venda(
                                user, venda_id=venda.id, motivo=motivo
                            )
                        st.warning(f"Venda {venda.numero} cancelada.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)
            elif venda.status == StatusVenda.FATURADA.value:
                st.caption("Estorno de venda faturada é restrito ao perfil ADMIN.")


def _render_nova_venda(user: Usuario) -> None:
    if not can_write(user):
        st.info("Perfil VISUALIZADOR não pode registrar vendas.")
        return

    with get_session() as session:
        cad_repo = CadastroRepository(session)
        clientes = cad_repo.list_clientes(only_active=True)
        produtos = cad_repo.list_produtos(only_active=True)
        FinanceiroService(session).garantir_contas_padrao()
        contas_fin = FinanceiroRepository(session).list_contas(only_active=True)

    if not clientes or not produtos:
        st.warning("Cadastre ao menos um cliente e um produto primeiro.")
        return

    if "venda_carrinho" not in st.session_state:
        st.session_state["venda_carrinho"] = []

    # Dados carregados 1 única vez; o fragmento abaixo manipula o carrinho 100% em memória (zero SQL)
    produtos_dto = [
        {
            "id": p.id,
            "sku": p.sku,
            "nome": p.nome,
            "estoque_atual": p.estoque_atual,
            "preco_venda": Decimal(p.preco_venda),
        }
        for p in produtos
    ]
    clientes_dto = [(c.id, f"#{c.id} — {c.nome}") for c in clientes]
    contas_dto = [(c.id, f"{c.nome} ({c.tipo})") for c in contas_fin]

    _render_carrinho_e_fechamento_venda(user, produtos_dto, clientes_dto, contas_dto)


@st.fragment
def _render_carrinho_e_fechamento_venda(
    user: Usuario,
    produtos_dto: list[dict],
    clientes_dto: list[tuple[int, str]],
    contas_dto: list[tuple[int, str]],
) -> None:
    st.markdown("#### 1. Selecionar Produtos")
    p_map = {
        f"{p['sku']} — {p['nome']} (Saldo: {p['estoque_atual']} | {fmt_brl(p['preco_venda'])})": p
        for p in produtos_dto
    }
    p_labels = list(p_map.keys())

    if st.session_state.get("venda_prod_sel") not in p_map:
        st.session_state["venda_prod_sel"] = p_labels[0]

    with st.container(border=True):
        c1, c2, c3 = st.columns([4.0, 1.0, 1.2], vertical_alignment="bottom")
        prod_label = c1.selectbox("Produto", p_labels, key="venda_prod_sel")
        p_sel = p_map[prod_label]
        qtd = c2.number_input("Qtd", min_value=1, value=1, step=1, key="venda_qtd_add")
        if c3.button(
            "Adicionar",
            icon=":material/add_shopping_cart:",
            type="primary",
            width="stretch",
            key="btn_add_item_venda",
        ):
            vlr_dec = p_sel["preco_venda"]
            existente = next(
                (
                    item
                    for item in st.session_state["venda_carrinho"]
                    if item["produto_id"] == p_sel["id"]
                ),
                None,
            )
            if existente is not None:
                existente["quantidade"] += int(qtd)
                existente["subtotal"] = Decimal(existente["quantidade"]) * vlr_dec
            else:
                st.session_state["venda_carrinho"].append(
                    {
                        "produto_id": p_sel["id"],
                        "sku": p_sel["sku"],
                        "nome": p_sel["nome"],
                        "quantidade": int(qtd),
                        "valor_unitario": vlr_dec,
                        "subtotal": Decimal(int(qtd)) * vlr_dec,
                    }
                )
            st.rerun(scope="fragment")

    carrinho = st.session_state["venda_carrinho"]
    if not carrinho:
        st.info("Adicione itens acima para montar o orçamento ou venda.")
        return

    st.markdown("#### 2. Itens da Venda")
    with st.container(border=True):
        h1, h2, h3, h4, h5 = st.columns([3.2, 1.4, 1.1, 1.1, 0.6])
        h1.caption("Produto")
        h2.caption("Quantidade")
        h3.caption("Valor Unit.")
        h4.caption("Subtotal")
        h5.caption("Ação")

        for idx, item in enumerate(carrinho):
            r1, r2, r3, r4, r5 = st.columns([3.2, 1.4, 1.1, 1.1, 0.6], vertical_alignment="center")
            r1.markdown(f"**{item['sku']}** — {item['nome']}")
            with r2:
                q_minus, q_val, q_plus = st.columns([1, 1.1, 1], vertical_alignment="center")
                if q_minus.button("−", key=f"vnd_dec_{idx}", help="Diminuir quantidade", width="stretch"):
                    if item["quantidade"] > 1:
                        item["quantidade"] -= 1
                        item["subtotal"] = Decimal(item["quantidade"]) * item["valor_unitario"]
                    else:
                        carrinho.pop(idx)
                    st.rerun(scope="fragment")
                q_val.html(
                    f'<div style="text-align:center; font-weight:700;">{item["quantidade"]}</div>'
                )
                if q_plus.button("+", key=f"vnd_inc_{idx}", help="Aumentar quantidade", width="stretch"):
                    item["quantidade"] += 1
                    item["subtotal"] = Decimal(item["quantidade"]) * item["valor_unitario"]
                    st.rerun(scope="fragment")
            r3.write(fmt_brl(item["valor_unitario"]))
            r4.markdown(f"**{fmt_brl(item['subtotal'])}**")
            if r5.button(
                "",
                icon=":material/delete:",
                key=f"vnd_del_{idx}",
                help="Remover item",
                width="stretch",
            ):
                carrinho.pop(idx)
                st.rerun(scope="fragment")

        st.divider()
        subtotal_car = sum((i["subtotal"] for i in carrinho), Decimal("0.00"))
        fc_tot, fc_clr = st.columns([3, 1], vertical_alignment="center")
        fc_tot.markdown(f"### Subtotal: {fmt_brl(subtotal_car)}")
        if fc_clr.button("Limpar carrinho", icon=":material/delete_sweep:", key="limpar_venda", width="stretch"):
            st.session_state["venda_carrinho"] = []
            st.rerun(scope="fragment")

    st.markdown("#### 3. Finalizar Orçamento ou Venda")
    with st.form("form_finalizar_venda"):
        cli_map = {label: cid for cid, label in clientes_dto}
        c_map = {label: cid for cid, label in contas_dto}

        r1c1, r1c2, r1c3, r1c4 = st.columns([2, 1, 1.2, 0.8])
        cli_lbl = r1c1.selectbox("Cliente *", list(cli_map.keys()))
        desconto = r1c2.number_input(
            "Desconto (R$)", min_value=0.0, max_value=float(subtotal_car), value=0.0, step=5.0
        )
        forma = r1c3.selectbox("Forma Pagto", [f.value for f in FormaPagamento])
        parcelas = r1c4.number_input("Parcelas", min_value=1, max_value=12, value=1, step=1)

        r2c1, r2c2, r2c3 = st.columns(3)
        faturar = r2c1.checkbox("Faturar agora (baixa Estoque + gera Financeiro)", value=True)
        liquidar = r2c2.checkbox("Já recebido à vista (lança no Fluxo de Caixa)", value=True)
        conta_lbl = r2c3.selectbox("Conta para Recebimento", list(c_map.keys()))

        venc = st.date_input("1º Vencimento (se a prazo)", value=date.today())
        obs = st.text_input("Observações")

        if st.form_submit_button("Salvar Venda / Orçamento", type="primary"):
            try:
                with get_session() as session:
                    venda = VendaService(session).criar_venda_direta(
                        user,
                        cliente_id=cli_map[cli_lbl],
                        itens=carrinho,
                        desconto=Decimal(f"{desconto:.2f}"),
                        forma_pagamento=forma,
                        parcelas=int(parcelas),
                        observacoes=obs,
                        faturar_agora=faturar,
                        liquidar_agora=liquidar,
                        conta_financeira_id=c_map[conta_lbl],
                        primeiro_vencimento=venc,
                    )
                st.session_state["venda_carrinho"] = []
                st.success(f"{venda.numero} registrada com status {venda.status}!")
                st.rerun(scope="app")
            except DomainError as exc:
                show_error(exc)
