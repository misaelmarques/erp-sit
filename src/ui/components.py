from __future__ import annotations

import html
from datetime import date, datetime
from decimal import Decimal

import streamlit as st


def fmt_brl(valor: Decimal | float | int | None) -> str:
    if valor is None:
        return "R$ 0,00"
    num = float(valor)
    formatted = f"{num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def fmt_dt(dt: datetime | None) -> str:
    if dt is None:
        return "-"
    return dt.strftime("%d/%m/%Y %H:%M")


def fmt_date(d: date | None) -> str:
    if d is None:
        return "-"
    return d.strftime("%d/%m/%Y")


def page_header(title: str, subtitle: str) -> None:
    st.html(
        f'<div class="tf-page-header" role="banner">'
        f'<h1 class="tf-page-title">{html.escape(title)}</h1>'
        f'<p class="tf-page-sub">{html.escape(subtitle)}</p>'
        f"</div>"
    )


def kpi_grid(items: list[dict[str, str]]) -> None:
    """Renderiza cards de KPI responsivos em CSS Grid que nunca truncam valores monetários."""
    cards_html = []
    for item in items:
        tone = html.escape(item.get("tone", "primary"))
        label = html.escape(str(item["label"]))
        value = html.escape(str(item["value"]))
        help_txt = item.get("help", "")
        help_html = f'<div class="tf-kpi-help">{html.escape(help_txt)}</div>' if help_txt else ""
        cards_html.append(
            f'<div class="tf-kpi-card tone-{tone}">'
            f'<div class="tf-kpi-label">{label}</div>'
            f'<div class="tf-kpi-value">{value}</div>'
            f"{help_html}"
            f"</div>"
        )
    st.html(f'<div class="tf-kpi-grid">{"".join(cards_html)}</div>')


def status_badge(text: str, tone: str = "neutral") -> str:
    return f'<span class="tf-badge tf-badge-{html.escape(tone)}">{html.escape(text)}</span>'


def show_error(exc: Exception) -> None:
    st.error(f"Atenção: {exc}", icon=":material/error:")
