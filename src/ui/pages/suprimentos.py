from __future__ import annotations

from decimal import Decimal

import streamlit as st

from src.auth.permissions import can_write, is_admin
from src.db.session import get_session
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.ui.components import fmt_brl, kpi_grid, page_header
from src.ui.pages.cadastros import _render_fornecedores, _render_produtos, _render_servicos
from src.ui.pages.compras import _render_lista_compras, _render_nova_compra
from src.ui.pages.estoque import render as _render_estoque_full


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
        )
        or "Estoque"
    )

    writable = can_write(user)
    admin = is_admin(user)

    if secao == "Estoque":
        _render_estoque_body(user)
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


def _render_estoque_body(user: Usuario) -> None:
    """Renderiza o módulo de Estoque sem repetir o cabeçalho principal da página."""
    import pandas as pd
    from src.models.base import OrigemModulo, TipoMovimentacaoEstoque
    from src.repositories.estoque_repo import EstoqueRepository
    from src.services.estoque_service import EstoqueService
    from src.services.exceptions import DomainError
    from src.ui.components import fmt_dt, show_error

    with get_session() as session:
        produtos = CadastroRepository(session).list_produtos(only_active=True)

    total_skus = len(produtos)
    abaixo_min = [p for p in produtos if p.estoque_atual <= p.estoque_minimo]
    valor_total_custo = sum(
        (Decimal(p.estoque_atual) * Decimal(p.preco_custo) for p in produtos),
        Decimal("0.00"),
    )

    kpi_grid(
        [
            {
                "label": "Produtos Ativos (SKUs)",
                "value": str(total_skus),
                "help": "Peças, acessórios e insumos",
                "tone": "primary",
            },
            {
                "label": "Itens em Alerta",
                "value": str(len(abaixo_min)),
                "help": "Saldo atual ≤ estoque mínimo",
                "tone": "danger" if abaixo_min else "success",
            },
            {
                "label": "Valor em Estoque (Custo)",
                "value": fmt_brl(valor_total_custo),
                "help": "Calculado pelo custo médio ponderado",
                "tone": "primary",
            },
        ]
    )

    sub = (
        st.radio(
            "Visão do Estoque",
            options=["Posição Atual", "Movimentações (Kardex)", "Ajuste de Inventário"],
            horizontal=True,
            label_visibility="collapsed",
        )
        or "Posição Atual"
    )

    if sub == "Posição Atual":
        somente_alerta = st.checkbox("Exibir apenas produtos com estoque baixo/zerado")
        lista = abaixo_min if somente_alerta else produtos
        if lista:
            df = pd.DataFrame(
                [
                    {
                        "SKU": p.sku,
                        "Produto": p.nome,
                        "Categoria": p.categoria.nome if p.categoria else "-",
                        "Localização": p.localizacao or "-",
                        "Saldo Atual": p.estoque_atual,
                        "Mínimo": p.estoque_minimo,
                        "Situação": (
                            "CRÍTICO"
                            if p.estoque_atual == 0
                            else ("BAIXO" if p.estoque_atual <= p.estoque_minimo else "OK")
                        ),
                        "Custo Médio": fmt_brl(p.preco_custo),
                        "Valor Total": fmt_brl(Decimal(p.estoque_atual) * Decimal(p.preco_custo)),
                    }
                    for p in lista
                ]
            )
            st.dataframe(df, width="stretch", hide_index=True)
        else:
            st.info("Nenhum produto para exibir.")

    elif sub == "Movimentações (Kardex)":
        c1, c2, c3 = st.columns(3)
        prod_opts = {"Todos": None} | {f"{p.sku} — {p.nome}": p.id for p in produtos}
        sel_prod = c1.selectbox("Produto", list(prod_opts.keys()))
        sel_origem = c2.selectbox(
            "Módulo de Origem", ["Todos"] + [o.value for o in OrigemModulo]
        )
        sel_tipo = c3.selectbox(
            "Tipo de Movimentação", ["Todos"] + [t.value for t in TipoMovimentacaoEstoque]
        )

        with get_session() as session:
            movs = EstoqueRepository(session).list_movimentacoes(
                produto_id=prod_opts[sel_prod],
                origem_modulo=None if sel_origem == "Todos" else sel_origem,
                tipo=None if sel_tipo == "Todos" else sel_tipo,
                limit=250,
            )

        if movs:
            df_mov = pd.DataFrame(
                [
                    {
                        "Data/Hora": fmt_dt(m.criado_em),
                        "Produto": f"{m.produto.sku} — {m.produto.nome}" if m.produto else m.produto_id,
                        "Tipo": m.tipo,
                        "Qtd": m.quantidade,
                        "Saldo Ant.": m.saldo_anterior,
                        "Saldo Pós": m.saldo_posterior,
                        "Origem": f"{m.origem_modulo} #{m.origem_id}" if m.origem_id else m.origem_modulo,
                        "Motivo": m.motivo or "-",
                        "Usuário": m.usuario.nome if m.usuario else "-",
                    }
                    for m in movs
                ]
            )
            st.dataframe(df_mov, width="stretch", hide_index=True)
        else:
            st.info("Nenhuma movimentação registrada com os filtros selecionados.")

    elif sub == "Ajuste de Inventário":
        if not can_write(user):
            st.info("Perfil VISUALIZADOR não pode realizar ajustes de inventário.")
            return
        if not produtos:
            st.warning("Cadastre produtos primeiro.")
            return

        with st.form("form_ajuste_inventario", clear_on_submit=True):
            p_map = {f"{p.sku} — {p.nome} (Saldo atual: {p.estoque_atual})": p for p in produtos}
            p_sel = p_map[st.selectbox("Produto *", list(p_map.keys()))]
            nova_qtd = st.number_input(
                "Nova quantidade contada *", min_value=0, value=int(p_sel.estoque_atual), step=1
            )
            motivo = st.text_input(
                "Motivo / Justificativa *",
                placeholder="Ex: Contagem física mensal / Saldo inicial de implantação",
            )
            if st.form_submit_button("Registrar Ajuste", type="primary"):
                try:
                    with get_session() as session:
                        mov = EstoqueService(session).ajustar_inventario(
                            user,
                            produto_id=p_sel.id,
                            nova_quantidade=int(nova_qtd),
                            motivo=motivo,
                        )
                    if mov is None:
                        st.info("A quantidade informada é igual ao saldo atual; nenhum ajuste gerado.")
                    else:
                        st.success(
                            f"Ajuste registrado ({mov.tipo}): saldo atualizado de {mov.saldo_anterior} para {mov.saldo_posterior}."
                        )
                        st.rerun()
                except DomainError as exc:
                    show_error(exc)
