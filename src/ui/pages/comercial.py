from __future__ import annotations

import streamlit as st

from src.auth.permissions import can_write, is_admin
from src.models.usuarios import Usuario
from src.ui.components import page_header
from src.ui.pages.cadastros import _render_clientes, _render_equipamentos
from src.ui.pages.operacional import _render_nova_os, _render_painel_os
from src.ui.pages.vendas import _render_historico, _render_nova_venda


def render(user: Usuario) -> None:
    page_header(
        "Comercial e Atendimento",
        "Ordens de Serviço (bancada e faturamento), Vendas/Orçamentos de balcão e gestão de Clientes e Equipamentos.",
    )

    secao = (
        st.segmented_control(
            "Área Comercial",
            options=[
                "Ordens de Serviço",
                "Abrir Nova OS",
                "Vendas e Orçamentos",
                "Nova Venda",
                "Clientes",
                "Equipamentos",
            ],
            default="Ordens de Serviço",
            label_visibility="collapsed",
        )
        or "Ordens de Serviço"
    )

    writable = can_write(user)
    admin = is_admin(user)

    if secao == "Ordens de Serviço":
        _render_painel_os(user)
    elif secao == "Abrir Nova OS":
        _render_nova_os(user)
    elif secao == "Vendas e Orçamentos":
        _render_historico(user)
    elif secao == "Nova Venda":
        _render_nova_venda(user)
    elif secao == "Clientes":
        _render_clientes(user, writable, admin)
    elif secao == "Equipamentos":
        _render_equipamentos(user, writable, admin)
