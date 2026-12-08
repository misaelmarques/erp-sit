from __future__ import annotations

import streamlit as st

from src.auth.permissions import can_write, is_admin
from src.models.usuarios import Usuario
from src.ui.components import page_header
from src.ui.pages.cadastros import _render_fornecedores, _render_produtos, _render_servicos
from src.ui.pages.compras import _render_lista_compras, _render_nova_compra
from src.ui.pages.estoque import render_estoque_body


def render(user: Usuario) -> None:
    page_header(
        "Suprimentos e Catálogo",
        "Controle de Estoque (posição, Kardex e inventário), Compras de fornecedores e catálogo de Produtos, Serviços e Fornecedores.",
    )

    secao = (
        st.segmented_control(
            "Área de Suprimentos",
            options=[
                "Estoque",
                "Compras",
                "Nova Compra",
                "Produtos e Categorias",
                "Serviços Técnicos",
                "Fornecedores",
            ],
            default="Estoque",
            label_visibility="collapsed",
            key="suprimentos_secao",
        )
        or "Estoque"
    )

    writable = can_write(user)
    admin = is_admin(user)

    if secao == "Estoque":
        render_estoque_body(user)
    elif secao == "Compras":
        _render_lista_compras(user)
    elif secao == "Nova Compra":
        _render_nova_compra(user)
    elif secao == "Produtos e Categorias":
        _render_produtos(user, writable, admin)
    elif secao == "Serviços Técnicos":
        _render_servicos(user, writable, admin)
    elif secao == "Fornecedores":
        _render_fornecedores(user, writable, admin)
