from __future__ import annotations

import pandas as pd
import streamlit as st

from src.db.session import get_session
from src.models.base import StatusOS, StatusVenda
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.os_repo import OSRepository
from src.repositories.venda_repo import VendaRepository
from src.services.financeiro_service import FinanceiroService
from src.ui.components import fmt_brl, fmt_dt, kpi_grid, page_header


def render(user: Usuario) -> None:
    page_header(
        "Visão Operacional",
        f"Resumo em tempo real da assistência técnica, estoque e caixa — sessão ativa de {user.nome}.",
    )

    with get_session() as session:
        cad_repo = CadastroRepository(session)
        os_repo = OSRepository(session)
        venda_repo = VendaRepository(session)
        fin_svc = FinanceiroService(session)

        clientes = cad_repo.list_clientes(only_active=True)
        produtos_alerta = cad_repo.list_produtos(only_active=True, abaixo_minimo=True)
        os_list = os_repo.list_os(limit=100)
        vendas_list = venda_repo.list_vendas(status=StatusVenda.FATURADA.value, limit=100)
        resumo_fin = fin_svc.resumo_fluxo_caixa()

    os_abertas = [
        o
        for o in os_list
        if o.status not in {StatusOS.FATURADA.value, StatusOS.CANCELADA.value}
    ]
    saldo = resumo_fin["saldo_atual"]

    kpi_grid(
        [
            {
                "label": "Clientes Ativos",
                "value": str(len(clientes)),
                "help": "Base cadastrada ativa",
                "tone": "primary",
            },
            {
                "label": "OS em Andamento",
                "value": str(len(os_abertas)),
                "help": "Abertas, em bancada ou concluídas",
                "tone": "amber" if os_abertas else "success",
            },
            {
                "label": "Alertas de Estoque",
                "value": str(len(produtos_alerta)),
                "help": "Itens com saldo ≤ mínimo",
                "tone": "danger" if produtos_alerta else "success",
            },
            {
                "label": "Saldo em Contas",
                "value": fmt_brl(saldo),
                "help": f"Projetado: {fmt_brl(resumo_fin['saldo_projetado'])}",
                "tone": "danger" if saldo < 0 else "success",
            },
        ]
    )

    col_l, col_r = st.columns([1.35, 1], gap="medium")
    with col_l:
        with st.container(border=True):
            st.markdown("#### Ordens de Serviço em Andamento")
            if os_abertas:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Número": o.numero,
                                "Cliente": o.cliente.nome if o.cliente else "-",
                                "Status": o.status,
                                "Prioridade": o.prioridade,
                                "Total": fmt_brl(o.valor_total),
                            }
                            for o in os_abertas[:8]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.info("Nenhuma OS em andamento no momento.", icon=":material/check_circle:")

    with col_r:
        with st.container(border=True):
            st.markdown("#### Alertas de Reposição")
            if produtos_alerta:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "SKU": p.sku,
                                "Produto": p.nome,
                                "Saldo": p.estoque_atual,
                                "Mín.": p.estoque_minimo,
                            }
                            for p in produtos_alerta[:8]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.success(
                    "Todos os produtos estão acima do estoque mínimo.",
                    icon=":material/verified:",
                )

    with st.container(border=True):
        st.markdown("#### Últimas Vendas e Faturamentos")
        if vendas_list:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Número": v.numero,
                            "Tipo": v.tipo,
                            "Cliente": v.cliente.nome if v.cliente else "-",
                            "Pagamento": f"{v.forma_pagamento} ({v.parcelas}x)",
                            "Total": fmt_brl(v.valor_total),
                            "Faturada em": fmt_dt(v.faturada_em),
                        }
                        for v in vendas_list[:8]
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("Nenhuma venda faturada registrada ainda.")
