from __future__ import annotations

import pandas as pd
import streamlit as st

from src.auth.permissions import is_admin, update_user_access
from src.db.session import get_session
from src.models.base import PerfilUsuario
from src.models.usuarios import Usuario
from src.repositories.usuario_repo import UsuarioRepository
from src.services.exceptions import DomainError
from src.ui.components import fmt_dt, kpi_grid, page_header, show_error


def render(user: Usuario) -> None:
    page_header(
        "Usuários e Controle de Acesso (RBAC)",
        "Gestão de perfis (ADMIN, OPERADOR, VISUALIZADOR) e status das contas autenticadas via Google.",
    )

    if not is_admin(user):
        st.warning("Acesso restrito a usuários com perfil ADMIN.")
        return

    with get_session() as session:
        usuarios = UsuarioRepository(session).list_all()

    ativos = sum(1 for u in usuarios if u.ativo)
    admins = sum(1 for u in usuarios if u.perfil == PerfilUsuario.ADMIN.value and u.ativo)
    kpi_grid(
        [
            {"label": "Total de Usuários", "value": str(len(usuarios)), "tone": "primary"},
            {"label": "Contas Ativas", "value": str(ativos), "tone": "success"},
            {"label": "Administradores", "value": str(admins), "tone": "amber"},
        ]
    )

    df = pd.DataFrame(
        [
            {
                "ID": u.id,
                "Nome": u.nome,
                "E-mail": u.email,
                "Perfil": u.perfil,
                "Status": "Ativo" if u.ativo else "Inativo",
                "Último Login": fmt_dt(u.ultimo_login_em),
                "Criado em": fmt_dt(u.criado_em),
            }
            for u in usuarios
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)

    st.subheader("Alterar perfil ou status de acesso")
    opcoes = {f"{u.nome} ({u.email}) — [{u.perfil}]": u for u in usuarios}
    if not opcoes:
        st.info("Nenhum usuário cadastrado.")
        return

    selecionado_label = st.selectbox("Selecione o usuário", list(opcoes.keys()))
    alvo = opcoes[selecionado_label]

    with st.form("form_editar_usuario"):
        col1, col2 = st.columns(2)
        perfis = [p.value for p in PerfilUsuario]
        novo_perfil = col1.selectbox(
            "Perfil", options=perfis, index=perfis.index(alvo.perfil)
        )
        novo_ativo = col2.checkbox("Conta ativa", value=alvo.ativo)
        salvar = st.form_submit_button("Salvar alterações", type="primary")

        if salvar:
            try:
                with get_session() as session:
                    update_user_access(
                        session,
                        actor=user,
                        target_user_id=alvo.id,
                        perfil=novo_perfil,
                        ativo=novo_ativo,
                    )
                st.success(f"Permissões de {alvo.email} atualizadas com sucesso.")
                st.rerun()
            except DomainError as exc:
                show_error(exc)
