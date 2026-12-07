from __future__ import annotations

import html

import streamlit as st

from src.auth.authenticator import ensure_authenticated_user, logout_user
from src.auth.permissions import is_admin
from src.config.settings import get_settings
from src.db.session import init_db
from src.models.usuarios import Usuario
from src.ui.components import status_badge
from src.ui.pages import (
    comercial,
    financeiro,
    home,
    suprimentos,
    usuarios,
)
from src.ui.theme import inject_theme_css

st.set_page_config(
    page_title="TechFix ERP",
    page_icon=":material/build:",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _build_primary_nav_specs(user: Usuario) -> list[tuple[str, str, str, object]]:
    """4 pilares principais (padrão RepairShopr / Odoo) — máximo respiro e responsividade."""
    return [
        ("Início", ":material/dashboard:", "home", lambda: home.render(user)),
        ("Comercial", ":material/storefront:", "comercial", lambda: comercial.render(user)),
        ("Suprimentos", ":material/inventory_2:", "suprimentos", lambda: suprimentos.render(user)),
        ("Financeiro", ":material/account_balance_wallet:", "financeiro", lambda: financeiro.render(user)),
    ]


def _render_user_popover(
    user: Usuario,
    *,
    nav_mode: str,
    compact_label: bool = True,
    usuarios_page: st.Page | None = None,
) -> None:
    role_tone = (
        "teal"
        if user.perfil == "ADMIN"
        else ("amber" if user.perfil == "OPERADOR" else "neutral")
    )
    pop_label = "" if compact_label else user.nome.split()[0]
    with st.popover(
        pop_label,
        icon=":material/account_circle:",
        help=f"{user.nome} ({user.perfil}) — Conta, administração e layout",
        width=("stretch" if not compact_label else "content"),
    ):
        st.html(
            f'<div style="min-width:220px; line-height:1.4;">'
            f'<div style="font-weight:700; font-size:0.95rem; color:#0F1D22;">{html.escape(user.nome)}</div>'
            f'<div style="font-size:0.8rem; color:#475B63; margin-bottom:0.4rem;">{html.escape(user.email)}</div>'
            f'{status_badge(user.perfil, role_tone)}'
            f"</div>"
        )
        st.divider()

        if is_admin(user) and usuarios_page is not None:
            if st.button(
                "Usuários e RBAC",
                icon=":material/admin_panel_settings:",
                width="stretch",
                key="pop_go_usuarios",
            ):
                st.switch_page(usuarios_page)

        if nav_mode == "top":
            if st.button(
                "Usar Menu Lateral Retrátil",
                icon=":material/dock_to_left:",
                width="stretch",
                key="pop_switch_rail",
            ):
                st.session_state["nav_mode"] = "rail"
                st.rerun()
        else:
            if st.button(
                "Usar Barra Superior",
                icon=":material/web_asset:",
                width="stretch",
                key="pop_switch_top",
            ):
                st.session_state["nav_mode"] = "top"
                st.rerun()

        if st.button(
            "Sair da conta",
            icon=":material/logout:",
            type="secondary",
            width="stretch",
            key="pop_logout_btn",
        ):
            logout_user()


def _render_unified_top_bar(
    user: Usuario,
    app_name: str,
    specs: list[tuple[str, str, str, object]],
    pages_by_path: dict[str, st.Page],
    current_page: st.Page,
) -> None:
    """Faixa única responsiva: [Logo TF TechFix] | [4 Pilares] | [Ícone de Usuário]."""
    with st.container(border=True):
        # 4 pilares com bastante espaço horizontal + espaçador flexível antes do ícone de usuário
        cols = st.columns([1.8, 1.0, 1.15, 1.25, 1.15, 1.1, 0.55], gap="small", vertical_alignment="center")

        with cols[0]:
            st.html(
                f'<a href="/" target="_self" class="tf-brand-link" aria-label="Ir para o início — {html.escape(app_name)}">'
                f'<div class="tf-topbar-brand">'
                f'<span class="tf-brand-mark" aria-hidden="true">TF</span>'
                f'<div><div class="tf-brand-name">{html.escape(app_name)}</div></div>'
                f"</div></a>"
            )

        for idx, (title, icon, url_path, _fn) in enumerate(specs, start=1):
            page_obj = pages_by_path[url_path]
            is_active = current_page.url_path == page_obj.url_path
            with cols[idx]:
                if st.button(
                    title,
                    icon=icon,
                    type="primary" if is_active else "tertiary",
                    width="stretch",
                    key=f"top_nav_{url_path}",
                ):
                    st.switch_page(page_obj)

        with cols[-1]:
            _render_user_popover(
                user,
                nav_mode="top",
                compact_label=True,
                usuarios_page=pages_by_path.get("usuarios"),
            )


def _render_icon_rail_sidebar(
    user: Usuario,
    app_name: str,
    specs: list[tuple[str, str, str, object]],
    pages_by_path: dict[str, st.Page],
    current_page: st.Page,
    collapsed: bool,
) -> None:
    with st.sidebar:
        if collapsed:
            st.html(
                '<div style="display:flex; justify-content:center; margin-bottom:0.45rem;">'
                '<a href="/" target="_self" class="tf-brand-link" aria-label="Ir para o início — TechFix ERP" title="Ir para o Início">'
                '<span class="tf-brand-mark">TF</span></a></div>'
            )
            if st.button(
                "",
                icon=":material/chevron_right:",
                help="Expandir menu lateral",
                type="secondary",
                width="stretch",
                key="rail_expand",
            ):
                st.session_state["rail_collapsed"] = False
                st.rerun()
        else:
            h1, h2 = st.columns([3.2, 1], vertical_alignment="center")
            with h1:
                st.html(
                    f'<a href="/" target="_self" class="tf-brand-link" aria-label="Ir para o início — {html.escape(app_name)}">'
                    f'<div class="tf-topbar-brand">'
                    f'<span class="tf-brand-mark" aria-hidden="true">TF</span>'
                    f'<div><div class="tf-brand-name">{html.escape(app_name)}</div>'
                    f'<div class="tf-brand-sub">{html.escape(user.perfil)}</div></div>'
                    f"</div></a>"
                )
            with h2:
                if st.button(
                    "",
                    icon=":material/chevron_left:",
                    help="Retrair menu (mostrar apenas ícones)",
                    type="secondary",
                    width="stretch",
                    key="rail_collapse",
                ):
                    st.session_state["rail_collapsed"] = True
                    st.rerun()

        st.divider()

        for title, icon, url_path, _fn in specs:
            page_obj = pages_by_path[url_path]
            is_active = current_page.url_path == page_obj.url_path
            if st.button(
                "" if collapsed else title,
                icon=icon,
                help=title,
                type="primary" if is_active else "tertiary",
                width="stretch",
                key=f"rail_nav_{url_path}",
            ):
                st.switch_page(page_obj)

        st.divider()
        _render_user_popover(
            user,
            nav_mode="rail",
            compact_label=collapsed,
            usuarios_page=pages_by_path.get("usuarios"),
        )


def main() -> None:
    settings = get_settings()

    if not settings.is_postgres:
        init_db()

    nav_mode = st.session_state.get("nav_mode", "top")
    rail_collapsed = st.session_state.get("rail_collapsed", False)

    inject_theme_css(nav_mode=nav_mode, rail_collapsed=rail_collapsed)

    user = ensure_authenticated_user()
    if user is None:
        return

    primary_specs = _build_primary_nav_specs(user)
    all_specs = list(primary_specs)
    if is_admin(user):
        all_specs.append(
            ("Usuários", ":material/admin_panel_settings:", "usuarios", lambda: usuarios.render(user))
        )

    pages_list = [
        st.Page(fn, title=title, icon=icon, url_path=url_path)
        for title, icon, url_path, fn in all_specs
    ]
    pages_by_path = {p.url_path: p for p in pages_list}

    current_page = st.navigation(pages_list, position="hidden")

    if nav_mode == "top":
        _render_unified_top_bar(user, settings.app_name, primary_specs, pages_by_path, current_page)
    else:
        _render_icon_rail_sidebar(
            user,
            settings.app_name,
            primary_specs,
            pages_by_path,
            current_page,
            rail_collapsed,
        )

    current_page.run()


if __name__ == "__main__":
    main()
