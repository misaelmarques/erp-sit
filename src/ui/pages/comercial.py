from __future__ import annotations

import streamlit as st

from src.models.usuarios import Usuario
from src.ui.components import page_header
from src.ui.pages.clientes_hub import render_clientes_hub
from src.ui.pages.operacional import render_os_hub
from src.ui.pages.vendas import render_vendas_hub

_SECOES_COMERCIAL = [
    ("os", "Ordens de Serviço", ":material/build:"),
    ("vendas", "Vendas e Orçamentos", ":material/receipt_long:"),
    ("clientes", "Clientes e Equipamentos", ":material/groups:"),
]


def render(user: Usuario) -> None:
    page_header(
        "Comercial e Atendimento",
        "Ordens de Serviço, Vendas/Orçamentos de balcão e visão 360° de Clientes e Equipamentos.",
    )

    ativa = st.session_state.get("comercial_secao", "os")

    # Barra limpa com 3 botões estilizados com ícones Material
    cols = st.columns(len(_SECOES_COMERCIAL), gap="small")
    for idx, (key, label, icon) in enumerate(_SECOES_COMERCIAL):
        with cols[idx]:
            if st.button(
                label,
                icon=icon,
                type="primary" if ativa == key else "secondary",
                width="stretch",
                key=f"comercial_nav_{key}",
            ):
                st.session_state["comercial_secao"] = key
                st.rerun()

    st.write("")

    if ativa == "os":
        render_os_hub(user)
    elif ativa == "vendas":
        render_vendas_hub(user)
    else:
        render_clientes_hub(user)
