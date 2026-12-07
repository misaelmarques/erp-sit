from __future__ import annotations

from datetime import date
from decimal import Decimal

import pandas as pd
import streamlit as st

from src.auth.permissions import can_write
from src.db.session import get_session
from src.models.base import FormaPagamento, PrioridadeOS, StatusOS
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.financeiro_repo import FinanceiroRepository
from src.repositories.os_repo import OSRepository
from src.repositories.usuario_repo import UsuarioRepository
from src.services.comprovante_service import gerar_pdf_os
from src.services.exceptions import DomainError
from src.services.financeiro_service import FinanceiroService
from src.services.os_service import OSService, TRANSICOES_PERMITIDAS
from src.services.venda_service import VendaService
from src.ui.components import fmt_brl, fmt_dt, kpi_grid, page_header, show_error


def render(user: Usuario) -> None:
    page_header(
        "Operacional — Ordens de Serviço (OS)",
        "Gestão completa da assistência técnica: abertura, diagnóstico, serviços, consumo de peças (baixa automática no Estoque), histórico de SLA e faturamento integrado.",
    )

    secao = st.segmented_control(
        "Seção Operacional",
        options=["Ordens de Serviço", "Abrir Nova OS"],
        default="Ordens de Serviço",
        label_visibility="collapsed",
    ) or "Ordens de Serviço"

    if secao == "Ordens de Serviço":
        _render_painel_os(user)
    else:
        _render_nova_os(user)


def _render_painel_os(user: Usuario) -> None:
    c1, c2 = st.columns(2)
    f_status = c1.selectbox(
        "Filtrar por status", ["Todos"] + [s.value for s in StatusOS], key="os_f_st"
    )
    f_prio = c2.selectbox(
        "Filtrar por prioridade", ["Todas"] + [p.value for p in PrioridadeOS], key="os_f_pr"
    )

    with get_session() as session:
        ordens = OSRepository(session).list_os(
            status=None if f_status == "Todos" else f_status,
            prioridade=None if f_prio == "Todas" else f_prio,
        )

    if not ordens:
        st.info("Nenhuma Ordem de Serviço encontrada.")
        return

    df = pd.DataFrame(
        [
            {
                "Número": o.numero,
                "Cliente": o.cliente.nome if o.cliente else "-",
                "Equipamento": o.equipamento.descricao_curta if o.equipamento else "-",
                "Status": o.status,
                "Prioridade": o.prioridade,
                "Técnico": o.tecnico.nome if o.tecnico else "-",
                "Total": fmt_brl(o.valor_total),
                "Abertura": fmt_dt(o.aberta_em),
            }
            for o in ordens
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Gerenciar Ordem de Serviço")
    o_map = {
        f"{o.numero} — {o.cliente.nome} ({o.equipamento.marca} {o.equipamento.modelo}) [{o.status}]": o.id
        for o in ordens
    }
    sel_id = o_map[st.selectbox("Selecione a OS", list(o_map.keys()), key="sel_os_ger")]

    with get_session() as session:
        os_obj = OSRepository(session).get_os(sel_id)
        cad_repo = CadastroRepository(session)
        servicos_cat = cad_repo.list_servicos(only_active=True)
        produtos_cat = cad_repo.list_produtos(only_active=True)
        FinanceiroService(session).garantir_contas_padrao()
        contas_fin = FinanceiroRepository(session).list_contas(only_active=True)

    if os_obj is None:
        return

    os_tone = (
        "success"
        if os_obj.status in {StatusOS.CONCLUIDA.value, StatusOS.FATURADA.value}
        else ("danger" if os_obj.status == StatusOS.CANCELADA.value else "amber")
    )
    kpi_grid(
        [
            {"label": "Status da OS", "value": os_obj.status, "help": f"Prioridade: {os_obj.prioridade}", "tone": os_tone},
            {"label": "Serviços", "value": fmt_brl(os_obj.valor_servicos), "help": f"{len(os_obj.servicos)} item(ns)", "tone": "primary"},
            {"label": "Peças", "value": fmt_brl(os_obj.valor_pecas), "help": f"{len(os_obj.pecas)} item(ns)", "tone": "primary"},
            {"label": "Total Líquido", "value": fmt_brl(os_obj.valor_total), "help": f"Desconto: {fmt_brl(os_obj.desconto)}", "tone": "success"},
        ]
    )

    st.download_button(
        label=f"Baixar Comprovante PDF ({os_obj.numero})",
        data=gerar_pdf_os(os_obj),
        file_name=f"{os_obj.numero}.pdf",
        mime="application/pdf",
    )

    st.write(f"**Defeito relatado:** {os_obj.defeito_relatado}")
    if os_obj.diagnostico_tecnico:
        st.write(f"**Diagnóstico técnico:** {os_obj.diagnostico_tecnico}")
    if os_obj.solucao_aplicada:
        st.write(f"**Solução aplicada:** {os_obj.solucao_aplicada}")

    editavel = can_write(user) and os_obj.status not in {
        StatusOS.FATURADA.value,
        StatusOS.CANCELADA.value,
    }

    col_s, col_p = st.columns(2)
    with col_s:
        st.markdown("##### Serviços da OS")
        if os_obj.servicos:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Serviço": s.servico.nome if s.servico else s.servico_id,
                            "Qtd": s.quantidade,
                            "Vlr Unit.": fmt_brl(s.valor_unitario),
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

        if editavel and servicos_cat:
            s_map = {
                f"{s.codigo} — {s.nome} ({fmt_brl(s.preco_padrao)})": s
                for s in servicos_cat
            }
            s_labels = list(s_map.keys())
            s_sel_key = f"os_srv_sel_{os_obj.id}"
            s_vlr_key = f"os_srv_vlr_{os_obj.id}"
            if st.session_state.get(s_sel_key) not in s_map:
                st.session_state[s_sel_key] = s_labels[0]

            def _sync_srv_vlr() -> None:
                esc = s_map.get(st.session_state.get(s_sel_key, ""))
                if esc is not None:
                    st.session_state[s_vlr_key] = float(esc.preco_padrao)

            if s_vlr_key not in st.session_state:
                _sync_srv_vlr()

            with st.container(border=True):
                s_lbl = st.selectbox(
                    "Serviço", s_labels, key=s_sel_key, on_change=_sync_srv_vlr
                )
                s_sel = s_map[s_lbl]
                sc1, sc2 = st.columns(2)
                qtd_s = sc1.number_input("Qtd", min_value=1, value=1, step=1, key=f"os_srv_qtd_{os_obj.id}")
                vlr_s = sc2.number_input(
                    "Valor Unit. (R$)", min_value=0.0, step=10.0, format="%.2f", key=s_vlr_key
                )
                if st.button("Adicionar Serviço", icon=":material/add:", type="primary", key=f"btn_add_srv_{os_obj.id}"):
                    try:
                        with get_session() as session:
                            OSService(session).adicionar_servico(
                                user,
                                os_id=os_obj.id,
                                servico_id=s_sel.id,
                                quantidade=int(qtd_s),
                                valor_unitario=Decimal(f"{vlr_s:.2f}"),
                            )
                        st.success("Serviço adicionado à OS.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    with col_p:
        st.markdown("##### Peças Consumidas (Baixa Automática no Estoque)")
        if os_obj.pecas:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "ID": p.id,
                            "Peça": f"{p.produto.sku} — {p.produto.nome}" if p.produto else p.produto_id,
                            "Qtd": p.quantidade,
                            "Vlr Unit.": fmt_brl(p.valor_unitario),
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

        if editavel and produtos_cat:
            p_map = {
                f"{p.sku} — {p.nome} (Saldo: {p.estoque_atual} | {fmt_brl(p.preco_venda)})": p
                for p in produtos_cat
            }
            p_labels = list(p_map.keys())
            p_sel_key = f"os_peca_sel_{os_obj.id}"
            p_vlr_key = f"os_peca_vlr_{os_obj.id}"
            if st.session_state.get(p_sel_key) not in p_map:
                st.session_state[p_sel_key] = p_labels[0]

            def _sync_peca_vlr() -> None:
                esc = p_map.get(st.session_state.get(p_sel_key, ""))
                if esc is not None:
                    st.session_state[p_vlr_key] = float(esc.preco_venda)

            if p_vlr_key not in st.session_state:
                _sync_peca_vlr()

            with st.container(border=True):
                p_lbl = st.selectbox(
                    "Peça/Produto", p_labels, key=p_sel_key, on_change=_sync_peca_vlr
                )
                p_sel = p_map[p_lbl]
                pc1, pc2 = st.columns(2)
                qtd_p = pc1.number_input("Qtd", min_value=1, value=1, step=1, key=f"os_peca_qtd_{os_obj.id}")
                vlr_p = pc2.number_input(
                    "Valor Unit. (R$)", min_value=0.0, step=10.0, format="%.2f", key=p_vlr_key
                )
                if st.button("Aplicar Peça (Baixa Estoque)", icon=":material/add:", type="primary", key=f"btn_add_peca_{os_obj.id}"):
                    try:
                        with get_session() as session:
                            OSService(session).adicionar_peca(
                                user,
                                os_id=os_obj.id,
                                produto_id=p_sel.id,
                                quantidade=int(qtd_p),
                                valor_unitario=Decimal(f"{vlr_p:.2f}"),
                            )
                        st.success("Peça aplicada e baixada no estoque!")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

            if os_obj.pecas:
                rem_map = {
                    f"#{p.id} — {p.produto.sku} ({p.quantidade}x)": p.id
                    for p in os_obj.pecas
                }
                alvo_rem = rem_map[
                    st.selectbox("Remover peça e estornar estoque", list(rem_map.keys()), key=f"rem_p_{os_obj.id}")
                ]
                if st.button("Remover Peça", key=f"btn_rem_p_{os_obj.id}"):
                    try:
                        with get_session() as session:
                            OSService(session).remover_peca(
                                user, os_id=os_obj.id, os_peca_id=alvo_rem
                            )
                        st.info("Peça removida e devolvida ao estoque.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    # Atualização de Etapa / Diagnóstico
    if editavel:
        with st.expander("Atualizar Etapa / Diagnóstico / Solução"):
            proximos = sorted(TRANSICOES_PERMITIDAS.get(os_obj.status, set()))
            opcoes_st = [os_obj.status] + proximos + [StatusOS.CANCELADA.value]
            with st.form(f"form_status_os_{os_obj.id}"):
                novo_st = st.selectbox("Novo Status", opcoes_st)
                diag = st.text_area("Diagnóstico Técnico", value=os_obj.diagnostico_tecnico or "", height=70)
                sol = st.text_area("Solução Aplicada", value=os_obj.solucao_aplicada or "", height=70)
                obs_hist = st.text_input("Observação para o histórico de SLA")
                if st.form_submit_button("Salvar Atualização", type="primary"):
                    try:
                        with get_session() as session:
                            OSService(session).atualizar_status(
                                user,
                                os_id=os_obj.id,
                                novo_status=novo_st,
                                diagnostico_tecnico=diag,
                                solucao_aplicada=sol,
                                observacao=obs_hist,
                            )
                        st.success(f"OS {os_obj.numero} atualizada para {novo_st}.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    # Faturamento da OS (quando CONCLUIDA)
    if can_write(user) and os_obj.status == StatusOS.CONCLUIDA.value:
        with st.expander("Faturar Ordem de Serviço (Gera Venda + Contas a Receber)", expanded=True):
            with st.form(f"form_faturar_os_{os_obj.id}"):
                fc1, fc2, fc3 = st.columns(3)
                forma = fc1.selectbox("Forma de Pagamento", [f.value for f in FormaPagamento])
                parcelas = fc2.number_input("Parcelas", min_value=1, max_value=12, value=1, step=1)
                venc = fc3.date_input("1º Vencimento", value=date.today())

                fc4, fc5 = st.columns(2)
                liquidar = fc4.checkbox(
                    "Recebido à vista agora (lança direto no Fluxo de Caixa)", value=True
                )
                c_map = {f"{c.nome} ({c.tipo})": c.id for c in contas_fin}
                conta_lbl = fc5.selectbox("Conta para Recebimento", list(c_map.keys()))

                if st.form_submit_button("Faturar OS", type="primary"):
                    try:
                        with get_session() as session:
                            venda = VendaService(session).faturar_ordem_servico(
                                user,
                                os_id=os_obj.id,
                                forma_pagamento=forma,
                                parcelas=int(parcelas),
                                liquidar_agora=liquidar,
                                conta_financeira_id=c_map[conta_lbl],
                                primeiro_vencimento=venc,
                            )
                        st.success(
                            f"OS {os_obj.numero} faturada! Venda {venda.numero} criada e lançada no Financeiro."
                        )
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    # Histórico Temporal da OS (SLA)
    with st.expander("Histórico de Transições (SLA)"):
        if os_obj.historico:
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


def _render_nova_os(user: Usuario) -> None:
    if not can_write(user):
        st.info("Perfil VISUALIZADOR não pode abrir Ordens de Serviço.")
        return

    with get_session() as session:
        cad_repo = CadastroRepository(session)
        clientes = cad_repo.list_clientes(only_active=True)
        usuarios = UsuarioRepository(session).list_all(only_active=True)

    if not clientes:
        st.warning("Cadastre ao menos um cliente e equipamento primeiro.")
        return

    cli_map = {f"#{c.id} — {c.nome}": c.id for c in clientes}
    cli_lbl = st.selectbox("Cliente *", list(cli_map.keys()), key="nova_os_cli")
    cli_id = cli_map[cli_lbl]

    with get_session() as session:
        equipamentos = CadastroRepository(session).list_equipamentos(
            cliente_id=cli_id, only_active=True
        )

    if not equipamentos:
        st.warning("Este cliente não possui equipamento cadastrado. Cadastre em Cadastros → Equipamentos.")
        return

    with st.form("form_abrir_os", clear_on_submit=True):
        eq_map = {f"#{e.id} — {e.descricao_curta}": e.id for e in equipamentos}
        tec_map = {f"{u.nome} ({u.perfil})": u.id for u in usuarios}
        c1, c2, c3 = st.columns([2, 1, 1.5])
        eq_lbl = c1.selectbox("Equipamento *", list(eq_map.keys()))
        prio = c2.selectbox("Prioridade", [p.value for p in PrioridadeOS], index=1)
        tec_lbl = c3.selectbox("Técnico Responsável", list(tec_map.keys()))
        defeito = st.text_area(
            "Defeito Relatado pelo Cliente *",
            placeholder="Ex: Notebook não liga após queda de energia; LED do carregador pisca.",
            height=90,
        )
        if st.form_submit_button("Abrir Ordem de Serviço", type="primary"):
            try:
                with get_session() as session:
                    os_obj = OSService(session).abrir_os(
                        user,
                        cliente_id=cli_id,
                        equipamento_id=eq_map[eq_lbl],
                        defeito_relatado=defeito,
                        prioridade=prio,
                        tecnico_id=tec_map[tec_lbl],
                    )
                st.success(f"Ordem de Serviço {os_obj.numero} aberta com sucesso!")
                st.rerun()
            except DomainError as exc:
                show_error(exc)
