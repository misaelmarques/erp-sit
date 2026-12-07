from __future__ import annotations

import streamlit as st

from src.auth.permissions import sync_authenticated_user
from src.config.settings import get_settings
from src.db.session import get_session
from src.models.base import PerfilUsuario
from src.models.usuarios import Usuario
from src.services.exceptions import PermissaoError


def _is_google_oidc_configured() -> bool:
    try:
        auth_cfg = st.secrets.get("auth", {})
        google_cfg = auth_cfg.get("google", {}) if hasattr(auth_cfg, "get") else {}
        client_id = google_cfg.get("client_id", "") if hasattr(google_cfg, "get") else ""
        return bool(client_id and "SEU_GOOGLE_CLIENT_ID" not in str(client_id))
    except Exception:
        return False


def _is_st_user_logged_in() -> bool:
    try:
        return bool(getattr(st, "user", None) and st.user.is_logged_in)
    except Exception:
        return False


def clear_cached_user() -> None:
    st.session_state.pop("_auth_cached_user", None)
    st.session_state.pop("_auth_cached_email", None)


def logout_user() -> None:
    clear_cached_user()
    st.session_state.pop("dev_user_email", None)
    st.session_state.pop("dev_user_nome", None)
    st.session_state.pop("dev_user_perfil", None)
    if _is_st_user_logged_in():
        st.logout()
    else:
        st.rerun()


def ensure_authenticated_user() -> Usuario | None:
    """Garante login via Google OIDC (st.login) ou modo dev local, cacheando o Usuario na sessão."""
    settings = get_settings()

    # 1. Sessão OIDC oficial do Streamlit (Google)
    if _is_st_user_logged_in():
        email = (getattr(st.user, "email", None) or "").strip().lower()
        cached_user: Usuario | None = st.session_state.get("_auth_cached_user")
        if cached_user is not None and st.session_state.get("_auth_cached_email") == email:
            return cached_user

        nome = getattr(st.user, "name", None) or email.split("@")[0]
        sub = getattr(st.user, "sub", None)
        picture = getattr(st.user, "picture", None)
        try:
            with get_session() as session:
                usuario = sync_authenticated_user(
                    session,
                    email=email,
                    nome=nome,
                    google_sub=sub,
                    foto_url=picture,
                )
            st.session_state["_auth_cached_user"] = usuario
            st.session_state["_auth_cached_email"] = email
            return usuario
        except PermissaoError as exc:
            st.error(str(exc))
            if st.button("Sair da conta Google"):
                st.logout()
            st.stop()

    # 2. Sessão de desenvolvimento local (desabilitada em produção / Streamlit Cloud)
    if settings.dev_auth_bypass and st.session_state.get("dev_user_email"):
        dev_email = st.session_state["dev_user_email"]
        cached_user = st.session_state.get("_auth_cached_user")
        if cached_user is not None and st.session_state.get("_auth_cached_email") == dev_email:
            return cached_user
        try:
            with get_session() as session:
                usuario = sync_authenticated_user(
                    session,
                    email=dev_email,
                    nome=st.session_state.get("dev_user_nome", "Usuário Dev"),
                    forced_perfil=st.session_state.get("dev_user_perfil"),
                )
            st.session_state["_auth_cached_user"] = usuario
            st.session_state["_auth_cached_email"] = dev_email
            return usuario
        except PermissaoError as exc:
            st.error(str(exc))
            clear_cached_user()
            st.session_state.pop("dev_user_email", None)
            st.stop()

    # 3. Tela de Login
    _render_login_screen(settings.dev_auth_bypass)
    return None


def _render_login_screen(allow_dev_bypass: bool) -> None:
    _, col, _ = st.columns([1, 1.35, 1])
    with col:
        st.html(
            '<div class="tf-login-card">'
            '<div class="tf-topbar-brand" style="margin-bottom:0.75rem;">'
            '<span class="tf-brand-mark" aria-hidden="true">TF</span>'
            '<div><div class="tf-brand-name" style="font-size:1.25rem;">TechFix ERP</div>'
            '<div class="tf-brand-sub">Assistência Técnica de Informática e Eletrônicos</div></div>'
            '</div>'
            '<p style="color:#475B63; font-size:0.92rem; margin:0 0 0.5rem 0;">'
            'Acesse o sistema integrado com sua conta Google institucional ou autorizada.'
            '</p></div>'
        )
        st.write("")

        oidc_ready = _is_google_oidc_configured()
        if oidc_ready:
            if st.button(
                "Entrar com Google",
                icon=":material/login:",
                type="primary",
                width="stretch",
            ):
                st.login("google")
        else:
            st.info(
                "Autenticação Google OIDC ainda não configurada em `.streamlit/secrets.toml`. "
                "Consulte `docs/setup.md` para inserir suas credenciais do Google Cloud Console."
            )

        if allow_dev_bypass:
            st.divider()
            st.warning(
                "Modo de desenvolvimento local ativo (`DEV_AUTH_BYPASS=true`). "
                "Este modo é automaticamente desabilitado no Streamlit Community Cloud."
            )
            with st.form("dev_login_form"):
                dev_email = st.text_input("E-mail local", value="admin@techfix.local")
                dev_nome = st.text_input("Nome", value="Administrador TechFix")
                dev_perfil = st.selectbox(
                    "Perfil para teste RBAC",
                    options=[p.value for p in PerfilUsuario],
                    index=0,
                )
                submitted = st.form_submit_button(
                    "Entrar no Modo Dev Local", width="stretch"
                )
                if submitted and dev_email.strip():
                    clear_cached_user()
                    st.session_state["dev_user_email"] = dev_email.strip().lower()
                    st.session_state["dev_user_nome"] = dev_nome.strip() or "Usuário Dev"
                    st.session_state["dev_user_perfil"] = dev_perfil
                    st.rerun()
