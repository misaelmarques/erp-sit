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
from src.services.comprovante_service import gerar_pdf_os, gerar_pdf_venda
from src.services.exceptions import DomainError
from src.ui.components import fmt_brl, fmt_date, fmt_dt, kpi_grid, show_error, status_badge
from src.ui.pages.operacional import _render_nova_os


@st.dialog("Detalhes da Ordem de Serviço", width="large")
def abrir_modal_os(os_id: int) -> None:
    """Modal completo com motivo/defeito, diagnóstico, solução, serviços, peças, SLA e PDF."""
    with get_session() as session:
        os_obj = OSRepository(session).get_os(os_id)

    if os_obj is None:
        st.error("Ordem de Serviço não encontrada.")
        return

    tone = (
        "success"
        if os_obj.status in {StatusOS.CONCLUIDA.value, StatusOS.FATURADA.value}
        else ("danger" if os_obj.status == StatusOS.CANCELADA.value else "amber")
    )
    st.html(
        f'<div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:0.5rem; margin-bottom:0.75rem;">'
        f'<div><strong style="font-size:1.15rem; color:#0F1D22;">{html.escape(os_obj.numero)}</strong> '
        f'{status_badge(os_obj.status, tone)} {status_badge(os_obj.prioridade, "neutral")}</div>'
        f'<span style="font-size:0.84rem; color:#475B63;">Abertura: {fmt_dt(os_obj.aberta_em)}</span>'
        f"</div>"
    )

    c1, c2, c3 = st.columns(3)
    c1.markdown(f"**Cliente:** {os_obj.cliente.nome if os_obj.cliente else '-'}")
    c2.markdown(f"**Equipamento:** {os_obj.equipamento.descricao_curta if os_obj.equipamento else '-'}")
    c3.markdown(f"**Técnico:** {os_obj.tecnico.nome if os_obj.tecnico else '-'}")

    with st.container(border=True):
        st.markdown(f"**Motivo / Defeito Relatado:**\n\n{os_obj.defeito_relatado}")
        if os_obj.diagnostico_tecnico:
            st.markdown(f"**Diagnóstico Técnico:**\n\n{os_obj.diagnostico_tecnico}")
        if os_obj.solucao_aplicada:
            st.markdown(f"**Solução Aplicada:**\n\n{os_obj.solucao_aplicada}")

    col_s, col_p = st.columns(2)
    with col_s:
        st.markdown("**Serviços Executados**")
        if os_obj.servicos:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Serviço": s.servico.nome if s.servico else s.servico_id,
                            "Qtd": s.quantidade,
                            "Subtotal": fmt_brl(s.subtotal),
                        }
                        for s in os_obj.servicos
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.caption("Nenhum serviço lançado.")

    with col_p:
        st.markdown("**Peças Aplicadas**")
        if os_obj.pecas:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Peça": f"{p.produto.sku} — {p.produto.nome}" if p.produto else p.produto_id,
                            "Qtd": p.quantidade,
                            "Subtotal": fmt_brl(p.subtotal),
                        }
                        for p in os_obj.pecas
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.caption("Nenhuma peça aplicada.")

    kpi_grid(
        [
            {"label": "Serviços", "value": fmt_brl(os_obj.valor_servicos), "tone": "primary"},
            {"label": "Peças", "value": fmt_brl(os_obj.valor_pecas), "tone": "primary"},
            {"label": "Desconto", "value": fmt_brl(os_obj.desconto), "tone": "amber"},
            {"label": "Total Líquido", "value": fmt_brl(os_obj.valor_total), "tone": "success"},
        ]
    )

    if os_obj.historico:
        with st.expander(f"Histórico de SLA ({len(os_obj.historico)} evento(s))"):
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Data/Hora": fmt_dt(h.criado_em),
                            "De": h.status_anterior or "-",
                            "Para": h.status_novo,
                            "Observação": h.observacao or "-",
                            "Usuário": h.usuario.nome if h.usuario else "-",
                        }
                        for h in os_obj.historico
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

    st.download_button(
        label=f"Baixar Comprovante PDF ({os_obj.numero})",
        data=gerar_pdf_os(os_obj),
        file_name=f"{os_obj.numero}.pdf",
        mime="application/pdf",
        type="primary",
        icon=":material/picture_as_pdf:",
        key=f"modal_pdf_os_{os_obj.id}",
    )


@st.dialog("Cadastrar Novo Equipamento")
def _abrir_modal_equipamento(user: Usuario, cliente_id: int, cliente_nome: str) -> None:
    st.caption(f"Vinculado ao cliente: **{cliente_nome}**")
    with st.form(f"modal_novo_eq_{cliente_id}", clear_on_submit=True):
        c1, c2 = st.columns(2)
        e_tipo = c1.selectbox(
            "Tipo *",
            ["Notebook", "Smartphone", "Desktop", "Monitor", "Tablet", "Console", "Outro"],
        )
        e_marca = c2.text_input("Marca *", placeholder="Ex: Dell, Apple, Lenovo")
        e_modelo = st.text_input("Modelo *", placeholder="Ex: Inspiron 15 3520")
        c3, c4 = st.columns(2)
        e_ns = c3.text_input("Número de Série / IMEI")
        e_acess = c4.text_input("Acessórios padrão", placeholder="Ex: Carregador")
        e_obs = st.text_area("Observações", height=68)
        if st.form_submit_button("Salvar Equipamento", type="primary", width="stretch"):
            try:
                with get_session() as session:
                    CadastroService(session).criar_equipamento(
                        user,
                        cliente_id=cliente_id,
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


def render_clientes_hub(user: Usuario) -> None:
    """Visão unificada de Clientes + Equipamentos com Painel 360° em 1 clique no cliente."""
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

    st.caption("Clique no nome do cliente abaixo para abrir o painel 360° (OS ativas, equipamentos, vendas e financeiro).")

    selected_id = st.session_state.get("cli360_selected_id")
    if selected_id not in {c.id for c in clientes}:
        selected_id = None

    # Lista clicável limpa (1 clique no nome já abre/fecha o Painel 360°)
    with st.container(border=True):
        h1, h2, h3, h4, h5 = st.columns([2.6, 0.7, 1.6, 1.4, 0.8])
        h1.caption("CLIENTE")
        h2.caption("TIPO")
        h3.caption("CPF / CNPJ")
        h4.caption("TELEFONE")
        h5.caption("STATUS")

        for c in clientes:
            is_sel = c.id == selected_id
            r1, r2, r3, r4, r5 = st.columns([2.6, 0.7, 1.6, 1.4, 0.8], vertical_alignment="center")
            if r1.button(
                c.nome,
                icon=":material/person:" if c.tipo_pessoa == "PF" else ":material/business:",
                type="primary" if is_sel else "tertiary",
                width="stretch",
                key=f"cli_row_btn_{c.id}",
            ):
                st.session_state["cli360_selected_id"] = None if is_sel else c.id
                st.rerun()
            r2.write(c.tipo_pessoa)
            r3.write(c.documento or "-")
            r4.write(c.telefone or "-")
            r5.html(status_badge("Ativo", "success") if c.ativo else status_badge("Inativo", "neutral"))

    if selected_id is not None:
        _render_cliente_360(user, selected_id, writable, admin)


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

        # --- ABA 1: OS ATIVAS E HISTÓRICO (com modal completo ao clicar na OS) ---
        if aba.startswith("OS Ativas"):
            if os_ativas:
                st.markdown("##### Ordens de Serviço Ativas *(clique no número para abrir os detalhes completos)*")
                _render_lista_os_clicavel(os_ativas, prefix=f"ativa_{cli.id}")
            else:
                st.info("Este cliente não possui OS ativa no momento.")

            outras_os = [o for o in ordens if o not in os_ativas]
            if outras_os:
                with st.expander(f"Histórico de OS finalizadas/canceladas ({len(outras_os)})"):
                    _render_lista_os_clicavel(outras_os, prefix=f"hist_{cli.id}")

            if writable:
                with st.expander("Abrir Nova OS para este cliente"):
                    _render_nova_os(
                        user,
                        preselected_cliente_id=cli.id,
                        key_prefix=f"cli360_{cli.id}",
                    )

        # --- ABA 2: EQUIPAMENTOS (com botão compacto abrindo modal) ---
        elif aba.startswith("Equipamentos"):
            eq_h1, eq_h2, eq_h3 = st.columns([2.4, 1.2, 1.1], vertical_alignment="center")
            eq_h1.markdown("##### Equipamentos Vinculados")
            mostrar_inativos_eq = eq_h2.checkbox(
                "Mostrar inativos", key=f"cli360_inativos_eq_{cli.id}"
            )
            if writable:
                with eq_h3:
                    if st.button(
                        "Novo Equipamento",
                        icon=":material/add:",
                        type="primary",
                        width="content",
                        key=f"cli360_btn_eq_{cli.id}",
                    ):
                        _abrir_modal_equipamento(user, cli.id, cli.nome)

            if mostrar_inativos_eq:
                with get_session() as session:
                    equipamentos_lista = CadastroRepository(session).list_equipamentos(
                        cliente_id=cli.id, only_active=False
                    )
            else:
                equipamentos_lista = equipamentos

            if equipamentos_lista:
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
                                "Status": "Ativo" if e.ativo else "Inativo",
                            }
                            for e in equipamentos_lista
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.info("Nenhum equipamento cadastrado para este cliente.")

            if writable and equipamentos_lista:
                with st.expander("Editar / Desativar Equipamento"):
                    eq_map = {
                        f"#{e.id} — {e.tipo} {e.marca} {e.modelo}": e
                        for e in equipamentos_lista
                    }
                    eq_sel = eq_map[
                        st.selectbox(
                            "Selecione o equipamento",
                            list(eq_map.keys()),
                            key=f"cli360_sel_eq_{cli.id}",
                        )
                    ]
                    tipos_eq = [
                        "Notebook",
                        "Smartphone",
                        "Desktop",
                        "Monitor",
                        "Tablet",
                        "Console",
                        "Outro",
                    ]
                    if eq_sel.tipo not in tipos_eq:
                        tipos_eq = [eq_sel.tipo] + tipos_eq
                    with st.form(f"cli360_edit_eq_{eq_sel.id}"):
                        c1, c2, c3 = st.columns(3)
                        e_tipo = c1.selectbox(
                            "Tipo *", tipos_eq, index=tipos_eq.index(eq_sel.tipo)
                        )
                        e_marca = c2.text_input("Marca *", value=eq_sel.marca)
                        e_modelo = c3.text_input("Modelo *", value=eq_sel.modelo)
                        c4, c5 = st.columns(2)
                        e_ns = c4.text_input(
                            "Número de Série / IMEI", value=eq_sel.numero_serie or ""
                        )
                        e_acess = c5.text_input(
                            "Acessórios padrão", value=eq_sel.acessorios_padrao or ""
                        )
                        e_obs = st.text_area(
                            "Observações", value=eq_sel.observacoes or "", height=68
                        )
                        if st.form_submit_button("Salvar alterações", type="primary"):
                            try:
                                with get_session() as session:
                                    CadastroService(session).atualizar_equipamento(
                                        user,
                                        eq_sel.id,
                                        tipo=e_tipo,
                                        marca=e_marca,
                                        modelo=e_modelo,
                                        numero_serie=e_ns,
                                        acessorios_padrao=e_acess,
                                        observacoes=e_obs,
                                    )
                                st.success("Equipamento atualizado.")
                                st.rerun()
                            except DomainError as exc:
                                show_error(exc)

                    if admin:
                        btn_label = (
                            "Desativar equipamento" if eq_sel.ativo else "Reativar equipamento"
                        )
                        if st.button(btn_label, key=f"cli360_toggle_eq_{eq_sel.id}"):
                            try:
                                with get_session() as session:
                                    CadastroService(session).alterar_status_equipamento(
                                        user, eq_sel.id, not eq_sel.ativo
                                    )
                                st.success("Status do equipamento atualizado.")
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


def _render_lista_os_clicavel(ordens: list, *, prefix: str) -> None:
    """Lista de OS onde clicar no número abre o modal completo com motivo, diagnóstico e peças."""
    h1, h2, h3, h4, h5 = st.columns([1.4, 2.2, 1.2, 1.0, 1.1])
    h1.caption("OS")
    h2.caption("EQUIPAMENTO")
    h3.caption("STATUS")
    h4.caption("TOTAL")
    h5.caption("ABERTURA")

    for o in ordens:
        r1, r2, r3, r4, r5 = st.columns([1.4, 2.2, 1.2, 1.0, 1.1], vertical_alignment="center")
        if r1.button(
            o.numero,
            icon=":material/visibility:",
            type="secondary",
            help="Abrir detalhes completos da OS (motivo, diagnóstico, peças e PDF)",
            width="stretch",
            key=f"open_os_modal_{prefix}_{o.id}",
        ):
            abrir_modal_os(o.id)
        r2.write(o.equipamento.descricao_curta if o.equipamento else "-")
        tone = (
            "success"
            if o.status in {StatusOS.CONCLUIDA.value, StatusOS.FATURADA.value}
            else ("danger" if o.status == StatusOS.CANCELADA.value else "amber")
        )
        r3.html(status_badge(o.status, tone))
        r4.write(fmt_brl(o.valor_total))
        r5.write(fmt_dt(o.aberta_em))
