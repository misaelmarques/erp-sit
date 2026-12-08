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
from src.services.cadastro_service import CadastroService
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
    render_os_hub(user)


def render_os_hub(user: Usuario) -> None:
    """Visão unificada de Ordens de Serviço + Abrir Nova OS (com cadastro rápido de equipamento)."""
    top_l, top_r = st.columns([3.2, 1.2], vertical_alignment="center")
    with top_l:
        st.markdown("#### Ordens de Serviço")
    with top_r:
        if can_write(user):
            aberto = st.session_state.get("show_nova_os", False)
            if st.button(
                "Fechar Nova OS" if aberto else "Abrir Nova OS",
                icon=":material/close:" if aberto else ":material/add_circle:",
                type="secondary" if aberto else "primary",
                width="stretch",
                key="toggle_nova_os_btn",
            ):
                st.session_state["show_nova_os"] = not aberto
                st.rerun()

    if st.session_state.get("show_nova_os", False) and can_write(user):
        with st.container(border=True):
            _render_nova_os(user)
        st.write("")

    _render_painel_os(user)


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

    btn_c1, btn_c2 = st.columns([1.2, 1.2])
    with btn_c1:
        st.download_button(
            label=f"Baixar Comprovante PDF ({os_obj.numero})",
            data=gerar_pdf_os(os_obj),
            file_name=f"{os_obj.numero}.pdf",
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
        )
    with btn_c2:
        if st.button(
            "Ver Resumo Completo (Modal)",
            icon=":material/open_in_new:",
            key=f"os_open_modal_btn_{os_obj.id}",
        ):
            from src.ui.pages.clientes_hub import abrir_modal_os

            abrir_modal_os(os_obj.id)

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
                            "ID": s.id,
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
            s_sel = s_map[
                st.selectbox("Serviço", list(s_map.keys()), key=f"os_sel_srv_{os_obj.id}")
            ]
            with st.form(f"form_add_srv_os_{os_obj.id}_{s_sel.id}", clear_on_submit=False):
                sc1, sc2 = st.columns(2)
                qtd_s = sc1.number_input("Qtd", min_value=1, value=1, step=1)
                vlr_s = sc2.number_input(
                    "Valor Unit. (R$)",
                    min_value=0.0,
                    value=float(s_sel.preco_padrao),
                    step=10.0,
                )
                if st.form_submit_button("Adicionar Serviço"):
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

        if editavel and os_obj.servicos:
            rem_s_map = {
                f"#{s.id} — {s.servico.nome if s.servico else s.servico_id} ({s.quantidade}x)": s.id
                for s in os_obj.servicos
            }
            alvo_rem_s = rem_s_map[
                st.selectbox(
                    "Remover serviço da OS",
                    list(rem_s_map.keys()),
                    key=f"rem_s_{os_obj.id}",
                )
            ]
            if st.button("Remover Serviço", key=f"btn_rem_s_{os_obj.id}"):
                try:
                    with get_session() as session:
                        OSService(session).remover_servico(
                            user, os_id=os_obj.id, os_servico_id=alvo_rem_s
                        )
                    st.info("Serviço removido da OS.")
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
            p_sel = p_map[
                st.selectbox("Peça/Produto", list(p_map.keys()), key=f"os_sel_peca_{os_obj.id}")
            ]
            with st.form(f"form_add_peca_os_{os_obj.id}_{p_sel.id}", clear_on_submit=False):
                pc1, pc2 = st.columns(2)
                qtd_p = pc1.number_input("Qtd", min_value=1, value=1, step=1)
                vlr_p = pc2.number_input(
                    "Valor Unit. (R$)",
                    min_value=0.0,
                    value=float(p_sel.preco_venda),
                    step=10.0,
                )
                if st.form_submit_button("Aplicar Peça (Baixa Estoque)"):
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

    # Desconto na OS
    bruto_os = Decimal(os_obj.valor_servicos) + Decimal(os_obj.valor_pecas)
    if editavel and bruto_os > 0:
        with st.expander("Aplicar Desconto na OS"):
            with st.form(f"form_desconto_os_{os_obj.id}"):
                desc_val = st.number_input(
                    "Desconto (R$)",
                    min_value=0.0,
                    max_value=float(bruto_os),
                    value=min(float(os_obj.desconto), float(bruto_os)),
                    step=5.0,
                    key=f"os_desc_val_{os_obj.id}",
                )
                if st.form_submit_button("Aplicar Desconto"):
                    try:
                        with get_session() as session:
                            OSService(session).aplicar_desconto(
                                user,
                                os_id=os_obj.id,
                                desconto=Decimal(f"{desc_val:.2f}"),
                            )
                        st.success("Desconto aplicado à OS.")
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
                    "Recebido à vista agora (somente 1x)",
                    value=True,
                    help="Lança o recebimento imediatamente no Fluxo de Caixa (válido apenas quando Parcelas = 1).",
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


def _render_nova_os(user: Usuario, preselected_cliente_id: int | None = None, key_prefix: str = "os") -> None:
    if not can_write(user):
        st.info("Perfil VISUALIZADOR não pode abrir Ordens de Serviço.")
        return

    with get_session() as session:
        cad_repo = CadastroRepository(session)
        clientes = cad_repo.list_clientes(only_active=True)
        usuarios = UsuarioRepository(session).list_all(only_active=True)

    if not clientes:
        st.warning("Cadastre ao menos um cliente primeiro.")
        return

    if preselected_cliente_id is not None:
        cli_id = preselected_cliente_id
    else:
        cli_map = {f"#{c.id} — {c.nome}": c.id for c in clientes}
        cli_lbl = st.selectbox("Cliente *", list(cli_map.keys()), key=f"{key_prefix}_nova_os_cli")
        cli_id = cli_map[cli_lbl]

    with get_session() as session:
        equipamentos = CadastroRepository(session).list_equipamentos(
            cliente_id=cli_id, only_active=True
        )

    # Cadastro rápido de equipamento inline para o cliente selecionado
    with st.expander("Cadastrar novo equipamento para este cliente", expanded=not bool(equipamentos)):
        with st.form(f"{key_prefix}_form_eq_inline_{cli_id}", clear_on_submit=True):
            ec1, ec2, ec3 = st.columns(3)
            e_tipo = ec1.selectbox(
                "Tipo *",
                ["Notebook", "Smartphone", "Desktop", "Monitor", "Tablet", "Console", "Outro"],
            )
            e_marca = ec2.text_input("Marca *", placeholder="Ex: Dell, Apple, Lenovo")
            e_modelo = ec3.text_input("Modelo *", placeholder="Ex: Inspiron 15 3520")
            ec4, ec5 = st.columns(2)
            e_ns = ec4.text_input("Número de Série / IMEI")
            e_acess = ec5.text_input("Acessórios", placeholder="Ex: Carregador original")
            if st.form_submit_button("Salvar Equipamento"):
                try:
                    with get_session() as session:
                        CadastroService(session).criar_equipamento(
                            user,
                            cliente_id=cli_id,
                            tipo=e_tipo,
                            marca=e_marca,
                            modelo=e_modelo,
                            numero_serie=e_ns,
                            acessorios_padrao=e_acess,
                        )
                    st.success("Equipamento cadastrado e pronto para seleção!")
                    st.rerun()
                except DomainError as exc:
                    show_error(exc)

    if not equipamentos:
        st.info("Cadastre um equipamento acima para continuar a abertura da OS.")
        return

    with st.form(f"{key_prefix}_form_abrir_os_{cli_id}", clear_on_submit=True):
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
                st.session_state["show_nova_os"] = False
                st.success(f"Ordem de Serviço {os_obj.numero} aberta com sucesso!")
                st.rerun()
            except DomainError as exc:
                show_error(exc)
