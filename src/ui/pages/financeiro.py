from __future__ import annotations

from datetime import date
from decimal import Decimal

import pandas as pd
import streamlit as st

from src.auth.permissions import can_write, is_admin
from src.db.session import get_session
from src.models.base import (
    FormaPagamento,
    StatusTituloFinanceiro,
    TipoContaFinanceira,
    TipoTituloFinanceiro,
)
from src.models.usuarios import Usuario
from src.repositories.financeiro_repo import FinanceiroRepository
from src.services.exceptions import DomainError
from src.services.financeiro_service import FinanceiroService
from src.ui.components import fmt_brl, fmt_date, fmt_dt, kpi_grid, page_header, show_error


def render(user: Usuario) -> None:
    page_header(
        "Módulo Financeiro",
        "Contas a Receber, Contas a Pagar, baixas parciais/totais, lançamentos avulsos, Fluxo de Caixa e Conciliação.",
    )

    with get_session() as session:
        fin_svc = FinanceiroService(session)
        fin_svc.garantir_contas_padrao()
        resumo = fin_svc.resumo_fluxo_caixa()

    saldo_atual = resumo["saldo_atual"]
    saldo_proj = resumo["saldo_projetado"]
    vencidos = int(resumo["titulos_vencidos"])
    kpi_grid(
        [
            {
                "label": "Saldo Atual (Contas)",
                "value": fmt_brl(saldo_atual),
                "help": "Caixa + Banco realizado",
                "tone": "danger" if saldo_atual < 0 else "success",
            },
            {
                "label": "A Receber (Aberto)",
                "value": fmt_brl(resumo["a_receber_previsto"]),
                "help": "Títulos pendentes/parciais",
                "tone": "primary",
            },
            {
                "label": "A Pagar (Aberto)",
                "value": fmt_brl(resumo["a_pagar_previsto"]),
                "help": "Compromissos futuros",
                "tone": "amber",
            },
            {
                "label": "Saldo Projetado",
                "value": fmt_brl(saldo_proj),
                "help": "Atual + Receber − Pagar",
                "tone": "danger" if saldo_proj < 0 else "primary",
            },
            {
                "label": "Títulos Vencidos",
                "value": str(vencidos),
                "help": "Vencimento anterior a hoje",
                "tone": "danger" if vencidos > 0 else "success",
            },
        ]
    )

    secao = st.segmented_control(
        "Seção Financeira",
        options=[
            "Contas a Receber",
            "Contas a Pagar",
            "Lançamento Avulso",
            "Fluxo de Caixa e Conciliação",
        ],
        default="Contas a Receber",
        label_visibility="collapsed",
        key="fin_secao",
    ) or "Contas a Receber"

    if secao == "Contas a Receber":
        _render_titulos(user, TipoTituloFinanceiro.RECEBER)
    elif secao == "Contas a Pagar":
        _render_titulos(user, TipoTituloFinanceiro.PAGAR)
    elif secao == "Lançamento Avulso":
        _render_lancamento_manual(user)
    elif secao == "Fluxo de Caixa e Conciliação":
        _render_fluxo_caixa(user)


def _render_titulos(user: Usuario, tipo: TipoTituloFinanceiro) -> None:
    prefix = tipo.value.lower()
    status_opts = ["Todos"] + [s.value for s in StatusTituloFinanceiro]
    sel_status = st.selectbox("Status", status_opts, key=f"fin_st_{prefix}")

    with get_session() as session:
        repo = FinanceiroRepository(session)
        titulos = repo.list_titulos(
            tipo=tipo.value,
            status=None if sel_status == "Todos" else sel_status,
        )
        contas = repo.list_contas(only_active=True)

    if not titulos:
        st.info(f"Nenhum título a {prefix} encontrado.")
        return

    hoje = date.today()
    df = pd.DataFrame(
        [
            {
                "ID": t.id,
                "Origem": f"{t.origem_modulo} #{t.origem_id}" if t.origem_id else t.origem_modulo,
                "Categoria": t.categoria,
                "Descrição": t.descricao,
                "Parte": (
                    t.cliente.nome
                    if t.cliente
                    else (t.fornecedor.razao_social if t.fornecedor else "-")
                ),
                "Parcela": f"{t.numero_parcela}/{t.total_parcelas}",
                "Vencimento": fmt_date(t.data_vencimento),
                "Valor Original": fmt_brl(t.valor_original),
                "Pago/Recebido": fmt_brl(t.valor_pago),
                "Em Aberto": fmt_brl(t.valor_em_aberto),
                "Status": (
                    f"{t.status} (VENCIDO)"
                    if t.status in {StatusTituloFinanceiro.ABERTO.value, StatusTituloFinanceiro.PARCIAL.value}
                    and t.data_vencimento < hoje
                    else t.status
                ),
            }
            for t in titulos
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)

    abertos = [
        t
        for t in titulos
        if t.status in {StatusTituloFinanceiro.ABERTO.value, StatusTituloFinanceiro.PARCIAL.value}
    ]
    if can_write(user) and abertos and contas:
        with st.expander(f"Registrar Baixa ({'Recebimento' if tipo == TipoTituloFinanceiro.RECEBER else 'Pagamento'})"):
            t_map = {
                f"#{t.id} — {t.descricao} (Em aberto: {fmt_brl(t.valor_em_aberto)})": t
                for t in abertos
            }
            t_sel = t_map[st.selectbox("Título *", list(t_map.keys()), key=f"sel_baixa_{prefix}")]
            c_map = {f"{c.nome} ({c.tipo})": c.id for c in contas}
            max_val = max(0.01, float(t_sel.valor_em_aberto))
            with st.form(f"form_baixa_{prefix}_{t_sel.id}"):
                c1, c2, c3 = st.columns(3)
                valor = c1.number_input(
                    "Valor da Baixa (R$)",
                    min_value=0.01,
                    max_value=max_val,
                    value=max_val,
                    step=10.0,
                    key=f"baixa_val_{prefix}_{t_sel.id}",
                )
                conta_label = c2.selectbox(
                    "Conta Financeira",
                    list(c_map.keys()),
                    key=f"baixa_conta_{prefix}_{t_sel.id}",
                )
                forma = c3.selectbox(
                    "Forma de Pagamento",
                    [f.value for f in FormaPagamento],
                    key=f"baixa_forma_{prefix}_{t_sel.id}",
                )
                obs = st.text_input(
                    "Observação (opcional)",
                    key=f"baixa_obs_{prefix}_{t_sel.id}",
                )
                if st.form_submit_button("Confirmar Baixa", type="primary"):
                    try:
                        with get_session() as session:
                            FinanceiroService(session).registrar_baixa(
                                user,
                                titulo_id=t_sel.id,
                                valor=Decimal(f"{valor:.2f}"),
                                conta_financeira_id=c_map[conta_label],
                                forma_pagamento=forma,
                                descricao_extra=obs,
                            )
                        st.success("Baixa registrada e lançada no Fluxo de Caixa!")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    if is_admin(user) and titulos:
        cancelaveis = [
            t for t in titulos if t.status != StatusTituloFinanceiro.CANCELADO.value
        ]
        if cancelaveis:
            with st.expander("Cancelar / Estornar Título (ADMIN)"):
                c_map = {f"#{t.id} — {t.descricao} [{t.status}]": t.id for t in cancelaveis}
                alvo_id = c_map[
                    st.selectbox("Título", list(c_map.keys()), key=f"sel_canc_fin_{prefix}")
                ]
                motivo = st.text_input("Motivo", key=f"mot_canc_fin_{prefix}_{alvo_id}")
                if st.button("Cancelar / Estornar", key=f"btn_canc_fin_{prefix}_{alvo_id}"):
                    try:
                        with get_session() as session:
                            FinanceiroService(session).cancelar_titulo(
                                user, titulo_id=alvo_id, motivo=motivo
                            )
                        st.warning("Título cancelado (com estorno automático se já liquidado).")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)


def _render_lancamento_manual(user: Usuario) -> None:
    if not can_write(user):
        st.info("Perfil VISUALIZADOR não pode criar lançamentos financeiros.")
        return

    st.write("Registre despesas operacionais (aluguel, energia, internet, salários) ou receitas avulsas.")
    with st.form("form_titulo_manual", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        tipo = c1.selectbox("Tipo", [TipoTituloFinanceiro.PAGAR.value, TipoTituloFinanceiro.RECEBER.value])
        categoria = c2.selectbox(
            "Categoria",
            [
                "Aluguel",
                "Energia e Água",
                "Internet e Telefonia",
                "Salários e Encargos",
                "Impostos e Taxas",
                "Marketing",
                "Manutenção Predial",
                "Outras Receitas",
                "Outras Despesas",
            ],
        )
        valor = c3.number_input("Valor Total (R$)", min_value=0.01, value=100.0, step=10.0)

        c4, c5, c6 = st.columns([2, 1, 1])
        desc = c4.text_input("Descrição *", placeholder="Ex: Aluguel da loja — competência atual")
        venc = c5.date_input("1º Vencimento", value=date.today())
        parcelas = c6.number_input("Parcelas", min_value=1, max_value=24, value=1, step=1)

        if st.form_submit_button("Lançar Título", type="primary"):
            try:
                if not desc.strip():
                    raise DomainError("Descrição é obrigatória.")
                with get_session() as session:
                    FinanceiroService(session).criar_titulo_manual(
                        user,
                        tipo=TipoTituloFinanceiro(tipo),
                        categoria=categoria,
                        descricao=desc,
                        valor=Decimal(f"{valor:.2f}"),
                        data_vencimento=venc,
                        parcelas=int(parcelas),
                    )
                st.success("Lançamento financeiro criado com sucesso!")
                st.rerun()
            except DomainError as exc:
                show_error(exc)


def _render_fluxo_caixa(user: Usuario) -> None:
    with get_session() as session:
        repo = FinanceiroRepository(session)
        contas = repo.list_contas(only_active=True)
        saldos_map = repo.calcular_saldos_por_conta(contas)
        saldos_contas = [
            {
                "Conta": c.nome,
                "Tipo": c.tipo,
                "Saldo Inicial": fmt_brl(c.saldo_inicial),
                "Saldo Atual": fmt_brl(saldos_map.get(c.id, c.saldo_inicial)),
            }
            for c in contas
        ]

    st.subheader("Saldos por Conta Financeira")
    st.dataframe(pd.DataFrame(saldos_contas), width="stretch", hide_index=True)

    if is_admin(user):
        with st.expander("Nova Conta Financeira (ADMIN)"):
            with st.form("form_nova_conta_fin", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                nome = c1.text_input("Nome da Conta *", placeholder="Ex: Conta Banco Inter")
                tipo = c2.selectbox("Tipo", [t.value for t in TipoContaFinanceira])
                saldo_ini = c3.number_input("Saldo Inicial (R$)", value=0.0, step=100.0)
                if st.form_submit_button("Criar Conta"):
                    try:
                        with get_session() as session:
                            FinanceiroService(session).criar_conta_financeira(
                                user,
                                nome=nome,
                                tipo=tipo,
                                saldo_inicial=Decimal(f"{saldo_ini:.2f}"),
                            )
                        st.success("Conta criada!")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    st.subheader("Extrato de Movimentações Realizadas (Fluxo de Caixa)")
    f1, f2 = st.columns(2)
    conta_opts = {"Todas": None} | {f"{c.nome} ({c.tipo})": c.id for c in contas}
    sel_conta = f1.selectbox(
        "Conta Financeira",
        list(conta_opts.keys()),
        key="fluxo_filtro_conta",
    )
    conc_opts = {"Todos": None, "Conciliados": True, "Pendentes": False}
    sel_conc = f2.selectbox(
        "Conciliação",
        list(conc_opts.keys()),
        key="fluxo_filtro_conciliado",
    )

    with get_session() as session:
        movs = FinanceiroRepository(session).list_movimentacoes(
            conta_id=conta_opts[sel_conta],
            conciliado=conc_opts[sel_conc],
            limit=300,
        )

    if not movs:
        st.info("Nenhuma movimentação financeira encontrada para os filtros selecionados.")
        return

    df_mov = pd.DataFrame(
        [
            {
                "ID": m.id,
                "Data/Hora": fmt_dt(m.data_movimentacao),
                "Conta": m.conta_financeira.nome if m.conta_financeira else "-",
                "Tipo": m.tipo,
                "Categoria": m.categoria,
                "Descrição": m.descricao,
                "Forma": m.forma_pagamento,
                "Valor": fmt_brl(m.valor),
                "Conciliado": "Sim" if m.conciliado else "Pendente",
                "Usuário": m.usuario.nome if m.usuario else "-",
            }
            for m in movs
        ]
    )
    st.dataframe(df_mov, width="stretch", hide_index=True)

    if is_admin(user):
        with st.expander("Conciliação Bancária / Caixa (ADMIN)"):
            m_map = {
                f"#{m.id} — {fmt_dt(m.data_movimentacao)} | {m.tipo} {fmt_brl(m.valor)} | {'Conciliado' if m.conciliado else 'Pendente'}": m
                for m in movs
            }
            m_sel = m_map[
                st.selectbox("Selecione a movimentação", list(m_map.keys()), key="sel_conc_mov")
            ]
            novo_estado = not m_sel.conciliado
            btn_txt = "Marcar como Conciliado" if novo_estado else "Remover Conciliação"
            if st.button(btn_txt, type="primary", key=f"btn_conc_{m_sel.id}"):
                try:
                    with get_session() as session:
                        FinanceiroService(session).conciliar_movimentacao(
                            user, mov_id=m_sel.id, conciliado=novo_estado
                        )
                    st.success("Status de conciliação atualizado.")
                    st.rerun()
                except DomainError as exc:
                    show_error(exc)
