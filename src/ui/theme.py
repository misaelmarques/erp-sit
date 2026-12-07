from __future__ import annotations

import streamlit as st


def inject_theme_css(*, nav_mode: str = "top", rail_collapsed: bool = False) -> None:
    """Injeta CSS global acessível (WCAG AA/AAA), responsivo e sem sobreposição de barras."""
    rail_width = "76px" if rail_collapsed else "234px"

    if nav_mode == "rail":
        layout_css = f"""
        /* Sidebar fixa (sem arraste) com modo retrátil só ícones */
        section[data-testid="stSidebar"] {{
            width: {rail_width} !important;
            min-width: {rail_width} !important;
            max-width: {rail_width} !important;
            background-color: #FFFFFF !important;
            border-right: 1px solid #D5DFE3 !important;
            transition: width 0.16s ease, min-width 0.16s ease, max-width 0.16s ease;
        }}
        section[data-testid="stSidebar"] > div:first-child {{
            width: {rail_width} !important;
            padding: {"0.75rem 0.45rem" if rail_collapsed else "0.85rem 0.75rem"} !important;
        }}
        /* Remove completamente o header antigo da sidebar (seta antiga + espaço vazio) e a alça de arraste */
        div[data-testid="stSidebarHeader"],
        div[data-testid="stSidebarResizeHandle"],
        div[data-testid="collapsedControl"] {{
            display: none !important;
        }}
        section[data-testid="stSidebar"] .stButton > button,
        section[data-testid="stSidebar"] div[data-testid="stPopover"] > button {{
            justify-content: {"center" if rail_collapsed else "flex-start"} !important;
            padding: {"0.5rem 0.25rem" if rail_collapsed else "0.5rem 0.75rem"} !important;
            border-radius: 9px !important;
            font-weight: 500 !important;
            min-height: 40px !important;
            white-space: nowrap !important;
            overflow: hidden !important;
        }}
        """
    else:
        layout_css = """
        /* Modo Barra Superior: remove sidebar completamente */
        section[data-testid="stSidebar"],
        div[data-testid="collapsedControl"],
        div[data-testid="stSidebarResizeHandle"] {
            display: none !important;
        }
        """

    st.html(
        f"""<style>
        :root {{
            --tf-bg: #F4F6F8;
            --tf-surface: #FFFFFF;
            --tf-subtle: #EDF2F3;
            --tf-border: #D5DFE3;
            --tf-text: #0F1D22;
            --tf-muted: #475B63;
            --tf-primary: #0F766E;
            --tf-primary-hover: #115E59;
            --tf-primary-soft: #E6F6F4;
            --tf-amber: #B45309;
            --tf-amber-soft: #FEF3C7;
            --tf-danger: #B91C1C;
            --tf-danger-soft: #FEE2E2;
            --tf-success: #15803D;
            --tf-success-soft: #DCFCE7;
        }}

        /* Remove a barra fixa invisível padrão do Streamlit que comia o topo da página */
        header[data-testid="stHeader"] {{
            display: none !important;
        }}
        #MainMenu, footer {{
            visibility: hidden;
        }}
        /* Remove o aviso "Press Enter to submit form" / "Press Enter to apply" nos campos */
        div[data-testid="InputInstructions"] {{
            display: none !important;
        }}

        /* Barra de sub-navegação estilizada (pills mais limpos e legíveis) */
        div[data-testid="stSegmentedControl"] button {{
            border-radius: 9px !important;
            padding: 0.45rem 0.95rem !important;
            font-weight: 600 !important;
            font-size: 0.88rem !important;
        }}

        /* Card de cabeçalho da Visão 360° do Cliente */
        .tf-client-banner {{
            background: linear-gradient(135deg, #0F766E 0%, #115E59 100%);
            color: #FFFFFF;
            border-radius: 12px;
            padding: 1rem 1.25rem;
            margin-bottom: 0.9rem;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 0.75rem;
        }}
        .tf-client-banner h3 {{
            margin: 0;
            color: #FFFFFF !important;
            font-size: 1.18rem;
            font-weight: 700;
        }}
        .tf-client-banner p {{
            margin: 0.2rem 0 0 0;
            color: #CCFBF1;
            font-size: 0.85rem;
        }}
        .tf-cart-row {{
            padding: 0.45rem 0.65rem;
            border-bottom: 1px solid #EDF2F3;
        }}

        /* Fundo e espaçamento principal responsivo */
        .stApp {{
            background-color: var(--tf-bg) !important;
            color: var(--tf-text) !important;
        }}
        .block-container {{
            padding-top: 1rem !important;
            padding-bottom: 2.5rem !important;
            padding-left: clamp(1rem, 2.2vw, 2.25rem) !important;
            padding-right: clamp(1rem, 2.2vw, 2.25rem) !important;
            max-width: 1460px !important;
        }}

        /* Acessibilidade: foco visível para navegação por teclado */
        button:focus-visible,
        input:focus-visible,
        select:focus-visible,
        textarea:focus-visible,
        a:focus-visible {{
            outline: 3px solid var(--tf-primary) !important;
            outline-offset: 2px !important;
        }}

        /* Cabeçalho de página limpo */
        .tf-page-header {{
            background: var(--tf-surface);
            border: 1px solid var(--tf-border);
            border-left: 5px solid var(--tf-primary);
            border-radius: 12px;
            padding: 0.95rem 1.25rem;
            margin-bottom: 1.05rem;
        }}
        .tf-page-title {{
            margin: 0;
            font-size: clamp(1.2rem, 1.9vw, 1.6rem);
            font-weight: 700;
            color: var(--tf-text);
            line-height: 1.25;
        }}
        .tf-page-sub {{
            margin: 0.25rem 0 0 0;
            font-size: 0.9rem;
            color: var(--tf-muted);
            line-height: 1.4;
        }}

        /* Marca / Logo clicável */
        .tf-brand-link {{
            text-decoration: none !important;
            color: inherit !important;
            display: inline-flex;
            align-items: center;
            border-radius: 10px;
            padding: 2px 4px;
            transition: opacity 0.15s ease;
        }}
        .tf-brand-link:hover {{
            opacity: 0.85;
        }}
        .tf-topbar-brand {{
            display: flex;
            align-items: center;
            gap: 0.55rem;
            white-space: nowrap;
        }}
        .tf-brand-mark {{
            width: 34px;
            height: 34px;
            border-radius: 9px;
            background: var(--tf-primary);
            color: #FFFFFF;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 0.92rem;
            letter-spacing: -0.02em;
            flex-shrink: 0;
        }}
        .tf-brand-name {{
            font-weight: 700;
            font-size: 0.98rem;
            color: var(--tf-text);
            line-height: 1.15;
        }}
        .tf-brand-sub {{
            font-size: 0.74rem;
            color: var(--tf-muted);
            line-height: 1.15;
        }}

        /* Grid de KPIs responsivo que NUNCA trunca valores */
        .tf-kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(205px, 1fr));
            gap: 0.85rem;
            margin-bottom: 1.1rem;
        }}
        .tf-kpi-card {{
            background: var(--tf-surface);
            border: 1px solid var(--tf-border);
            border-radius: 12px;
            padding: 0.95rem 1.1rem;
            display: flex;
            flex-direction: column;
            gap: 0.3rem;
            min-width: 0;
        }}
        .tf-kpi-card.tone-primary {{ border-top: 3px solid var(--tf-primary); }}
        .tf-kpi-card.tone-amber {{ border-top: 3px solid var(--tf-amber); }}
        .tf-kpi-card.tone-danger {{ border-top: 3px solid var(--tf-danger); }}
        .tf-kpi-card.tone-success {{ border-top: 3px solid var(--tf-success); }}
        .tf-kpi-label {{
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.03em;
            color: var(--tf-muted);
        }}
        .tf-kpi-value {{
            font-size: clamp(1.25rem, 1.8vw, 1.55rem);
            font-weight: 700;
            color: var(--tf-text);
            line-height: 1.2;
            word-break: break-word;
        }}
        .tf-kpi-help {{
            font-size: 0.79rem;
            color: var(--tf-muted);
        }}

        /* Badges de status acessíveis (cor + borda + texto) */
        .tf-badge {{
            display: inline-block;
            padding: 0.18rem 0.55rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.02em;
            border: 1px solid transparent;
        }}
        .tf-badge-teal {{ background: var(--tf-primary-soft); color: #0F524C; border-color: #99F6E4; }}
        .tf-badge-amber {{ background: var(--tf-amber-soft); color: #92400E; border-color: #FCD34D; }}
        .tf-badge-danger {{ background: var(--tf-danger-soft); color: #991B1B; border-color: #FCA5A5; }}
        .tf-badge-success {{ background: var(--tf-success-soft); color: #166534; border-color: #86EFAC; }}
        .tf-badge-neutral {{ background: var(--tf-subtle); color: #334155; border-color: var(--tf-border); }}

        /* Containers / Cards nativos do Streamlit */
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: var(--tf-surface) !important;
            border-color: var(--tf-border) !important;
            border-radius: 12px !important;
        }}

        /* Botões primários, secundários e terciários (nav limpa) */
        .stButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primary"],
        .stDownloadButton > button[kind="primary"] {{
            background-color: var(--tf-primary) !important;
            border-color: var(--tf-primary) !important;
            color: #FFFFFF !important;
            font-weight: 600 !important;
            border-radius: 9px !important;
        }}
        .stButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button[kind="primary"]:hover,
        .stDownloadButton > button[kind="primary"]:hover {{
            background-color: var(--tf-primary-hover) !important;
            border-color: var(--tf-primary-hover) !important;
        }}
        .stButton > button[kind="secondary"],
        .stDownloadButton > button[kind="secondary"],
        div[data-testid="stPopover"] > button {{
            background-color: var(--tf-surface) !important;
            border-color: var(--tf-border) !important;
            color: var(--tf-text) !important;
            border-radius: 9px !important;
        }}
        .stButton > button[kind="secondary"]:hover,
        div[data-testid="stPopover"] > button:hover {{
            background-color: var(--tf-subtle) !important;
            border-color: var(--tf-primary) !important;
        }}
        .stButton > button[kind="tertiary"] {{
            color: var(--tf-text) !important;
            border-radius: 9px !important;
            font-weight: 500 !important;
        }}
        .stButton > button[kind="tertiary"]:hover {{
            background-color: var(--tf-subtle) !important;
            color: var(--tf-primary) !important;
        }}

        /* Tabelas / Dataframes mais legíveis */
        div[data-testid="stDataFrame"] {{
            border: 1px solid var(--tf-border);
            border-radius: 10px;
            overflow: hidden;
            background: var(--tf-surface);
        }}

        /* Card de login */
        .tf-login-card {{
            background: var(--tf-surface);
            border: 1px solid var(--tf-border);
            border-top: 5px solid var(--tf-primary);
            border-radius: 14px;
            padding: 1.75rem 1.75rem 1.25rem 1.75rem;
            box-shadow: 0 6px 24px rgba(15, 29, 34, 0.06);
            margin-top: 2rem;
        }}

        /* Responsividade mobile */
        @media (max-width: 768px) {{
            .tf-kpi-grid {{
                grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            }}
            .tf-page-header {{
                padding: 0.85rem 1rem;
            }}
        }}

        {layout_css}
        </style>"""
    )
