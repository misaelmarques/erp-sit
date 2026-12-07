from __future__ import annotations

import html
from decimal import Decimal

import pandas as pd
import streamlit as st

from src.auth.permissions import can_write, is_admin
from src.db.session import get_session
from src.models.base import (
    StatusOS,
    StatusTituloFinanceiro,
    StatusVenda,
    TipoPessoa,
)
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.financeiro_repo import FinanceiroRepository
from src.repositories.os_repo import OSRepository
from src.repositories.venda_repo import VendaRepository
from src.services.cadastro_service import CadastroService
from src.services.comprovante_service import gerar_pdf_venda
from src.services.exceptions import DomainError
from src.ui.components import fmt_brl, fmt_date, fmt_dt, kpi_grid, show_error
from src.ui.pages.operacional import _render_nova_os


def render_clientes_hub(user: Usuario) -> None:
    """Visão unificada de Clientes + Equipamentos com Painel 360° ao clicar no cliente."""
    writable = can_write(user)
    admin = is_admin(user)

    top_l, top_r = st.columns([3.2, 1.2], vertical_alignment="center")
    with top_l:
        st.markdown("#### Clientes e Equipamentos")
    with top_r:
        if writable:
            aberto = st.session_state.get("show_novo_cliente", False)
            if st.button(
                "Fechar Cadastro" if aberto else "Novo Cliente",
                icon=":material/close:" if aberto else ":material/person_add:",
                type="secondary" if aberto else "primary",
                width="stretch",
                key="toggle_novo_cli_btn",
            ):
                st.session_state["show_novo_cliente"] = not aberto
                st.rerun()

    if st.session_state.get("show_novo_cliente", False) and writable:
        with st.container(border=True):
            st.markdown("##### Cadastrar Novo Cliente")
            with st.form("form_novo_cliente_hub", clear_on_submit=True):
                c1, c2, c3 = st.columns([1, 2, 1.5])
                tipo = c1.selectbox("Tipo", [t.value for t in TipoPessoa])
                nome = c2.text_input("Nome completo / Razão Social *")
                doc = c3.text_input("CPF / CNPJ")
                c4, c5 = st.columns(2)
                tel = c4.text_input("Telefone / WhatsApp")
                email = c5.text_input("E-mail")
                endereco = st.text_input("Endereço")
                obs = st.text_area("Observações", height=68)
                if st.form_submit_button("Cadastrar Cliente", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).criar_cliente(
                                user,
                                nome=nome,
                                tipo_pessoa=tipo,
                                documento=doc,
                                telefone=tel,
                                email=email,
                                endereco=endereco,
                                observacoes=obs,
                            )
                        st.session_state["show_novo_cliente"] = False
                        st.success("Cliente cadastrado com sucesso!")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)
        st.write("")

    col_f1, col_f2 = st.columns([3, 1], vertical_alignment="bottom")
    busca = col_f1.text_input(
        "Buscar cliente (nome, CPF/CNPJ ou telefone)", key="hub_busca_cli"
    )
    mostrar_inativos = col_f2.checkbox("Mostrar inativos", key="hub_inativos_cli")

    with get_session() as session:
        clientes = CadastroRepository(session).list_clientes(
            only_active=not mostrar_inativos, search=busca
        )

    if not clientes:
        st.info("Nenhum cliente encontrado.")
        return

    st.caption(
        "Clique em qualquer linha da tabela abaixo para abrir o painel 360° do cliente "
        "(OS ativas, equipamentos, vendas/compras e financeiro)."
    )

    df = pd.DataFrame(
        [
            {
                "ID": c.id,
                "Tipo": c.tipo_pessoa,
                "Nome": c.nome,
                "CPF/CNPJ": c.documento or "-",
                "Telefone": c.telefone or "-",
                "E-mail": c.email or "-",
                "Status": "Ativo" if c.ativo else "Inativo",
            }
            for c in clientes
        ]
    )

    evento = st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="clientes_table_360",
    )

    selected_rows = evento.selection.rows if evento and hasattr(evento, "selection") else []
    if not selected_rows:
        return

    cliente_sel = clientes[selected_rows[0]]
    _render_cliente_360(user, cliente_sel.id, writable, admin)


def _render_cliente_360(
    user: Usuario, cliente_id: int, writable: bool, admin: bool
) -> None:
    with get_session() as session:
        cad_repo = CadastroRepository(session)
        os_repo = OSRepository(session)
        vnd_repo = VendaRepository(session)
        fin_repo = FinanceiroRepository(session)

        cli = cad_repo.get_cliente(cliente_id)
        if cli is None:
            return
        equipamentos = cad_repo.list_equipamentos(cliente_id=cli.id, only_active=True)
        ordens = os_repo.list_os(cliente_id=cli.id, limit=100)
        vendas = vnd_repo.list_vendas(cliente_id=cli.id, limit=100)
        titulos = fin_repo.list_titulos(cliente_id=cli.id, limit=100)

    os_ativas = [
        o
        for o in ordens
        if o.status not in {StatusOS.FATURADA.value, StatusOS.CANCELADA.value}
    ]
    total_gasto = sum(
        (Decimal(v.valor_total) for v in vendas if v.status == StatusVenda.FATURADA.value),
        Decimal("0.00"),
    )
    em_aberto = sum(
        (
            t.valor_em_aberto
            for t in titulos
            if t.status in {StatusTituloFinanceiro.ABERTO.value, StatusTituloFinanceiro.PARCIAL.value}
        ),
        Decimal("0.00"),
    )

    st.write("")
    with st.container(border=True):
        contato_parts = [
            p
            for p in [
                f"{cli.tipo_pessoa}: {cli.documento}" if cli.documento else None,
                cli.telefone,
                cli.email,
            ]
            if p
        ]
        st.html(
            f'<div class="tf-client-banner">'
            f'<div><h3>{html.escape(cli.nome)}</h3>'
            f'<p>{html.escape(" · ".join(contato_parts) if contato_parts else "Sem contato cadastrado")}</p></div>'
            f'<div style="font-size:0.82rem; font-weight:700; background:rgba(255,255,255,0.16); '
            f'padding:0.3rem 0.75rem; border-radius:999px;">Visão 360° · {"ATIVO" if cli.ativo else "INATIVO"}</div>'
            f"</div>"
        )

        kpi_grid(
            [
                {
                    "label": "OS Ativas",
                    "value": str(len(os_ativas)),
                    "help": f"{len(ordens)} OS no histórico total",
                    "tone": "amber" if os_ativas else "success",
                },
                {
                    "label": "Equipamentos",
                    "value": str(len(equipamentos)),
                    "help": "Aparelhos vinculados",
                    "tone": "primary",
                },
                {
                    "label": "Compras / Vendas",
                    "value": fmt_brl(total_gasto),
                    "help": f"{len(vendas)} registro(s) no histórico",
                    "tone": "success",
                },
                {
                    "label": "Saldo em Aberto",
                    "value": fmt_brl(em_aberto),
                    "help": "Títulos a receber pendentes",
                    "tone": "danger" if em_aberto > 0 else "success",
                },
            ]
        )

        aba = (
            st.segmented_control(
                "Detalhes do Cliente",
                options=[
                    f"OS Ativas ({len(os_ativas)})",
                    f"Equipamentos ({len(equipamentos)})",
                    f"Compras e Vendas ({len(vendas)})",
                    "Financeiro e Cadastro",
                ],
                default=f"OS Ativas ({len(os_ativas)})",
                label_visibility="collapsed",
                key=f"cli360_aba_{cli.id}",
            )
            or f"OS Ativas ({len(os_ativas)})"
        )

        # --- ABA 1: OS ATIVAS E HISTÓRICO ---
        if aba.startswith("OS Ativas"):
            if os_ativas:
                st.markdown("##### Ordens de Serviço Ativas")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Número": o.numero,
                                "Equipamento": o.equipamento.descricao_curta if o.equipamento else "-",
                                "Status": o.status,
                                "Prioridade": o.prioridade,
                                "Total": fmt_brl(o.valor_total),
                                "Abertura": fmt_dt(o.aberta_em),
                            }
                            for o in os_ativas
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.info("Este cliente não possui OS ativa no momento.")

            outras_os = [o for o in ordens if o not in os_ativas]
            if outras_os:
                with st.expander(f"Histórico de OS finalizadas/canceladas ({len(outras_os)})"):
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Número": o.numero,
                                    "Equipamento": o.equipamento.descricao_curta if o.equipamento else "-",
                                    "Status": o.status,
                                    "Total": fmt_brl(o.valor_total),
                                    "Abertura": fmt_dt(o.aberta_em),
                                }
                                for o in outras_os
                            ]
                        ),
                        width="stretch",
                        hide_index=True,
                    )

            if writable:
                with st.expander("Abrir Nova OS para este cliente"):
                    _render_nova_os(
                        user,
                        preselected_cliente_id=cli.id,
                        key_prefix=f"cli360_{cli.id}",
                    )

        # --- ABA 2: EQUIPAMENTOS ---
        elif aba.startswith("Equipamentos"):
            if equipamentos:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "ID": e.id,
                                "Tipo": e.tipo,
                                "Marca": e.marca,
                                "Modelo": e.modelo,
                                "Nº de Série": e.numero_serie or "-",
                                "Acessórios": e.acessorios_padrao or "-",
                            }
                            for e in equipamentos
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.info("Nenhum equipamento cadastrado para este cliente.")

            if writable:
                with st.expander("Cadastrar novo equipamento"):
                    with st.form(f"cli360_novo_eq_{cli.id}", clear_on_submit=True):
                        c1, c2, c3 = st.columns(3)
                        e_tipo = c1.selectbox(
                            "Tipo *",
                            ["Notebook", "Smartphone", "Desktop", "Monitor", "Tablet", "Console", "Outro"],
                        )
                        e_marca = c2.text_input("Marca *", placeholder="Ex: Dell, Apple, Lenovo")
                        e_modelo = c3.text_input("Modelo *", placeholder="Ex: Inspiron 15")
                        c4, c5 = st.columns(2)
                        e_ns = c4.text_input("Número de Série / IMEI")
                        e_acess = c5.text_input("Acessórios padrão", placeholder="Ex: Carregador")
                        e_obs = st.text_area("Observações", height=68)
                        if st.form_submit_button("Salvar Equipamento", type="primary"):
                            try:
                                with get_session() as session:
                                    CadastroService(session).criar_equipamento(
                                        user,
                                        cliente_id=cli.id,
                                        tipo=e_tipo,
                                        marca=e_marca,
                                        modelo=e_modelo,
                                        numero_serie=e_ns,
                                        acessorios_padrao=e_acess,
                                        observacoes=e_obs,
                                    )
                                st.success("Equipamento cadastrado!")
                                st.rerun()
                            except DomainError as exc:
                                show_error(exc)

        # --- ABA 3: COMPRAS / VENDAS DO CLIENTE ---
        elif aba.startswith("Compras e Vendas"):
            if vendas:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Número": v.numero,
                                "Tipo": v.tipo,
                                "OS": v.ordem_servico.numero if v.ordem_servico else "-",
                                "Status": v.status,
                                "Pagamento": f"{v.forma_pagamento} ({v.parcelas}x)",
                                "Total": fmt_brl(v.valor_total),
                                "Data": fmt_dt(v.faturada_em or v.criado_em),
                            }
                            for v in vendas
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                v_map = {f"{v.numero} ({fmt_brl(v.valor_total)}) [{v.status}]": v.id for v in vendas}
                v_sel_id = v_map[
                    st.selectbox(
                        "Baixar comprovante PDF de uma venda",
                        list(v_map.keys()),
                        key=f"cli360_pdf_sel_{cli.id}",
                    )
                ]
                with get_session() as session:
                    venda_full = VendaRepository(session).get_venda(v_sel_id)
                if venda_full is not None:
                    st.download_button(
                        label=f"Baixar PDF ({venda_full.numero})",
                        data=gerar_pdf_venda(venda_full),
                        file_name=f"{venda_full.numero}.pdf",
                        mime="application/pdf",
                        icon=":material/picture_as_pdf:",
                        key=f"cli360_dl_{venda_full.id}",
                    )
            else:
                st.info("Este cliente ainda não possui vendas ou orçamentos registrados.")

        # --- ABA 4: FINANCEIRO E CADASTRO ---
        else:
            st.markdown("##### Títulos Financeiros do Cliente")
            if titulos:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "ID": t.id,
                                "Descrição": t.descricao,
                                "Parcela": f"{t.numero_parcela}/{t.total_parcelas}",
                                "Vencimento": fmt_date(t.data_vencimento),
                                "Valor": fmt_brl(t.valor_original),
                                "Pago": fmt_brl(t.valor_pago),
                                "Em Aberto": fmt_brl(t.valor_em_aberto),
                                "Status": t.status,
                            }
                            for t in titulos
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.info("Nenhum título financeiro vinculado a este cliente.")

            if writable:
                with st.expander("Editar dados cadastrais do cliente"):
                    with st.form(f"cli360_edit_{cli.id}"):
                        c1, c2, c3 = st.columns([1, 2, 1.5])
                        tipos = [t.value for t in TipoPessoa]
                        tipo = c1.selectbox("Tipo", tipos, index=tipos.index(cli.tipo_pessoa))
                        nome = c2.text_input("Nome *", value=cli.nome)
                        doc = c3.text_input("CPF/CNPJ", value=cli.documento or "")
                        c4, c5 = st.columns(2)
                        tel = c4.text_input("Telefone", value=cli.telefone or "")
                        email = c5.text_input("E-mail", value=cli.email or "")
                        endereco = st.text_input("Endereço", value=cli.endereco or "")
                        obs = st.text_area("Observações", value=cli.observacoes or "", height=68)
                        if st.form_submit_button("Salvar alterações", type="primary"):
                            try:
                                with get_session() as session:
                                    CadastroService(session).atualizar_cliente(
                                        user,
                                        cli.id,
                                        nome=nome,
                                        tipo_pessoa=tipo,
                                        documento=doc,
                                        telefone=tel,
                                        email=email,
                                        endereco=endereco,
                                        observacoes=obs,
                                    )
                                st.success("Cadastro atualizado.")
                                st.rerun()
                            except DomainError as exc:
                                show_error(exc)

            if admin:
                btn_txt = "Desativar cliente" if cli.ativo else "Reativar cliente"
                if st.button(btn_txt, key=f"cli360_toggle_{cli.id}"):
                    try:
                        with get_session() as session:
                            CadastroService(session).alterar_status_cliente(
                                user, cli.id, not cli.ativo
                            )
                        st.success("Status do cliente atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)
