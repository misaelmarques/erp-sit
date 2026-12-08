from __future__ import annotations

from decimal import Decimal

import pandas as pd
import streamlit as st

from src.auth.permissions import can_write, is_admin
from src.db.session import get_session
from src.models.base import TipoPessoa, TipoProduto
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.services.cadastro_service import CadastroService
from src.services.exceptions import DomainError
from src.ui.components import fmt_brl, page_header, show_error


def render(user: Usuario) -> None:
    page_header(
        "Cadastros Base",
        "Gerencie Clientes, Equipamentos, Fornecedores, Categorias, Produtos/Peças e Serviços técnicos.",
    )

    writable = can_write(user)
    admin = is_admin(user)
    if not writable:
        st.info("Perfil VISUALIZADOR: modo somente leitura.")

    secao = st.segmented_control(
        "Seção de Cadastro",
        options=["Clientes", "Equipamentos", "Fornecedores", "Produtos e Categorias", "Serviços"],
        default="Clientes",
        label_visibility="collapsed",
    ) or "Clientes"

    if secao == "Clientes":
        _render_clientes(user, writable, admin)
    elif secao == "Equipamentos":
        _render_equipamentos(user, writable, admin)
    elif secao == "Fornecedores":
        _render_fornecedores(user, writable, admin)
    elif secao == "Produtos e Categorias":
        _render_produtos(user, writable, admin)
    elif secao == "Serviços":
        _render_servicos(user, writable, admin)


def _render_clientes(user: Usuario, writable: bool, admin: bool) -> None:
    col_f1, col_f2 = st.columns([3, 1])
    busca = col_f1.text_input("Buscar cliente (nome, CPF/CNPJ ou telefone)", key="busca_cli")
    mostrar_inativos = col_f2.checkbox("Mostrar inativos", key="inativos_cli")

    with get_session() as session:
        clientes = CadastroRepository(session).list_clientes(
            only_active=not mostrar_inativos, search=busca
        )

    if clientes:
        df = pd.DataFrame(
            [
                {
                    "ID": c.id,
                    "Tipo": c.tipo_pessoa,
                    "Nome": c.nome,
                    "CPF/CNPJ": c.documento or "-",
                    "Telefone": c.telefone or "-",
                    "E-mail": c.email or "-",
                    "Status": "Ativo" if c.ativo else "Inativo",
                }
                for c in clientes
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("Nenhum cliente encontrado.")

    if writable:
        with st.expander("Novo Cliente", expanded=False):
            with st.form("form_novo_cliente", clear_on_submit=True):
                c1, c2, c3 = st.columns([1, 2, 1.5])
                tipo = c1.selectbox("Tipo", [t.value for t in TipoPessoa])
                nome = c2.text_input("Nome completo / Razão Social *")
                doc = c3.text_input("CPF / CNPJ")
                c4, c5 = st.columns(2)
                tel = c4.text_input("Telefone / WhatsApp")
                email = c5.text_input("E-mail")
                endereco = st.text_input("Endereço")
                obs = st.text_area("Observações", height=68)
                if st.form_submit_button("Cadastrar Cliente", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).criar_cliente(
                                user,
                                nome=nome,
                                tipo_pessoa=tipo,
                                documento=doc,
                                telefone=tel,
                                email=email,
                                endereco=endereco,
                                observacoes=obs,
                            )
                        st.success("Cliente cadastrado com sucesso!")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    if writable and clientes:
        with st.expander("Editar / Desativar Cliente"):
            mapa = {f"#{c.id} — {c.nome}": c for c in clientes}
            sel = mapa[st.selectbox("Selecione o cliente", list(mapa.keys()), key="sel_edit_cli")]
            with st.form(f"form_edit_cli_{sel.id}"):
                c1, c2, c3 = st.columns([1, 2, 1.5])
                tipos = [t.value for t in TipoPessoa]
                tipo = c1.selectbox("Tipo", tipos, index=tipos.index(sel.tipo_pessoa))
                nome = c2.text_input("Nome *", value=sel.nome)
                doc = c3.text_input("CPF/CNPJ", value=sel.documento or "")
                c4, c5 = st.columns(2)
                tel = c4.text_input("Telefone", value=sel.telefone or "")
                email = c5.text_input("E-mail", value=sel.email or "")
                endereco = st.text_input("Endereço", value=sel.endereco or "")
                obs = st.text_area("Observações", value=sel.observacoes or "", height=68)
                if st.form_submit_button("Salvar alterações", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).atualizar_cliente(
                                user,
                                sel.id,
                                nome=nome,
                                tipo_pessoa=tipo,
                                documento=doc,
                                telefone=tel,
                                email=email,
                                endereco=endereco,
                                observacoes=obs,
                            )
                        st.success("Cliente atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

            if admin:
                btn_label = "Desativar cliente" if sel.ativo else "Reativar cliente"
                if st.button(btn_label, key=f"toggle_cli_{sel.id}"):
                    try:
                        with get_session() as session:
                            CadastroService(session).alterar_status_cliente(
                                user, sel.id, not sel.ativo
                            )
                        st.success("Status atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)


def _render_equipamentos(user: Usuario, writable: bool, admin: bool) -> None:
    mostrar_inativos = st.checkbox("Mostrar inativos", key="inativos_eq")

    with get_session() as session:
        repo = CadastroRepository(session)
        clientes = repo.list_clientes(only_active=True)
        equipamentos = repo.list_equipamentos(only_active=not mostrar_inativos)

    if equipamentos:
        df = pd.DataFrame(
            [
                {
                    "ID": e.id,
                    "Cliente": e.cliente.nome if e.cliente else "-",
                    "Tipo": e.tipo,
                    "Marca": e.marca,
                    "Modelo": e.modelo,
                    "Nº de Série": e.numero_serie or "-",
                    "Acessórios": e.acessorios_padrao or "-",
                    "Status": "Ativo" if e.ativo else "Inativo",
                }
                for e in equipamentos
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("Nenhum equipamento cadastrado.")

    if writable:
        with st.expander("Novo Equipamento"):
            if not clientes:
                st.warning("Cadastre ao menos um cliente antes de cadastrar equipamentos.")
            else:
                with st.form("form_novo_eq", clear_on_submit=True):
                    cli_map = {f"#{c.id} — {c.nome}": c.id for c in clientes}
                    cli_label = st.selectbox("Cliente proprietário *", list(cli_map.keys()))
                    c1, c2, c3 = st.columns(3)
                    tipo = c1.selectbox(
                        "Tipo *",
                        ["Notebook", "Smartphone", "Desktop", "Monitor", "Tablet", "Console", "Outro"],
                    )
                    marca = c2.text_input("Marca *", placeholder="Ex: Dell, Apple, Lenovo")
                    modelo = c3.text_input("Modelo *", placeholder="Ex: Inspiron 15 3520")
                    c4, c5 = st.columns(2)
                    ns = c4.text_input("Número de Série / IMEI")
                    acess = c5.text_input("Acessórios padrão", placeholder="Ex: Carregador original")
                    obs = st.text_area("Observações", height=68)
                    if st.form_submit_button("Cadastrar Equipamento", type="primary"):
                        try:
                            with get_session() as session:
                                CadastroService(session).criar_equipamento(
                                    user,
                                    cliente_id=cli_map[cli_label],
                                    tipo=tipo,
                                    marca=marca,
                                    modelo=modelo,
                                    numero_serie=ns,
                                    acessorios_padrao=acess,
                                    observacoes=obs,
                                )
                            st.success("Equipamento cadastrado!")
                            st.rerun()
                        except DomainError as exc:
                            show_error(exc)

    if writable and equipamentos:
        with st.expander("Editar / Desativar Equipamento"):
            eq_map = {
                f"#{e.id} — {e.tipo} {e.marca} {e.modelo} ({e.cliente.nome if e.cliente else '-'})": e
                for e in equipamentos
            }
            eq_sel = eq_map[
                st.selectbox("Selecione o equipamento", list(eq_map.keys()), key="sel_edit_eq")
            ]
            tipos_eq = ["Notebook", "Smartphone", "Desktop", "Monitor", "Tablet", "Console", "Outro"]
            if eq_sel.tipo not in tipos_eq:
                tipos_eq = [eq_sel.tipo] + tipos_eq
            with st.form(f"form_edit_eq_{eq_sel.id}"):
                c1, c2, c3 = st.columns(3)
                tipo = c1.selectbox("Tipo *", tipos_eq, index=tipos_eq.index(eq_sel.tipo))
                marca = c2.text_input("Marca *", value=eq_sel.marca)
                modelo = c3.text_input("Modelo *", value=eq_sel.modelo)
                c4, c5 = st.columns(2)
                ns = c4.text_input("Número de Série / IMEI", value=eq_sel.numero_serie or "")
                acess = c5.text_input("Acessórios padrão", value=eq_sel.acessorios_padrao or "")
                obs = st.text_area("Observações", value=eq_sel.observacoes or "", height=68)
                if st.form_submit_button("Salvar alterações", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).atualizar_equipamento(
                                user,
                                eq_sel.id,
                                tipo=tipo,
                                marca=marca,
                                modelo=modelo,
                                numero_serie=ns,
                                acessorios_padrao=acess,
                                observacoes=obs,
                            )
                        st.success("Equipamento atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

            if admin:
                btn_label = "Desativar equipamento" if eq_sel.ativo else "Reativar equipamento"
                if st.button(btn_label, key=f"toggle_eq_{eq_sel.id}"):
                    try:
                        with get_session() as session:
                            CadastroService(session).alterar_status_equipamento(
                                user, eq_sel.id, not eq_sel.ativo
                            )
                        st.success("Status atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)


def _render_fornecedores(user: Usuario, writable: bool, admin: bool) -> None:
    col1, col2 = st.columns([3, 1])
    busca = col1.text_input("Buscar fornecedor (razão social, fantasia ou CNPJ)", key="busca_forn")
    mostrar_inativos = col2.checkbox("Mostrar inativos", key="inativos_forn")

    with get_session() as session:
        fornecedores = CadastroRepository(session).list_fornecedores(
            only_active=not mostrar_inativos, search=busca
        )

    if fornecedores:
        df = pd.DataFrame(
            [
                {
                    "ID": f.id,
                    "Razão Social": f.razao_social,
                    "Fantasia": f.nome_fantasia or "-",
                    "CNPJ": f.cnpj or "-",
                    "Telefone": f.telefone or "-",
                    "Prazo (dias)": f.prazo_entrega_dias,
                    "Status": "Ativo" if f.ativo else "Inativo",
                }
                for f in fornecedores
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("Nenhum fornecedor cadastrado.")

    if writable:
        with st.expander("Novo Fornecedor"):
            with st.form("form_novo_forn", clear_on_submit=True):
                c1, c2 = st.columns(2)
                razao = c1.text_input("Razão Social *")
                fantasia = c2.text_input("Nome Fantasia")
                c3, c4, c5 = st.columns(3)
                cnpj = c3.text_input("CNPJ")
                tel = c4.text_input("Telefone")
                prazo = c5.number_input("Prazo entrega (dias)", min_value=0, value=3, step=1)
                email = st.text_input("E-mail")
                endereco = st.text_input("Endereço")
                if st.form_submit_button("Cadastrar Fornecedor", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).criar_fornecedor(
                                user,
                                razao_social=razao,
                                nome_fantasia=fantasia,
                                cnpj=cnpj,
                                telefone=tel,
                                email=email,
                                endereco=endereco,
                                prazo_entrega_dias=int(prazo),
                            )
                        st.success("Fornecedor cadastrado!")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    if writable and fornecedores:
        with st.expander("Editar / Desativar Fornecedor"):
            mapa = {f"#{f.id} — {f.razao_social}": f for f in fornecedores}
            sel = mapa[st.selectbox("Selecione o fornecedor", list(mapa.keys()), key="sel_edit_forn")]
            with st.form(f"form_edit_forn_{sel.id}"):
                c1, c2 = st.columns(2)
                razao = c1.text_input("Razão Social *", value=sel.razao_social)
                fantasia = c2.text_input("Nome Fantasia", value=sel.nome_fantasia or "")
                c3, c4, c5 = st.columns(3)
                cnpj = c3.text_input("CNPJ", value=sel.cnpj or "")
                tel = c4.text_input("Telefone", value=sel.telefone or "")
                prazo = c5.number_input(
                    "Prazo entrega (dias)",
                    min_value=0,
                    value=int(sel.prazo_entrega_dias),
                    step=1,
                )
                email = st.text_input("E-mail", value=sel.email or "")
                endereco = st.text_input("Endereço", value=sel.endereco or "")
                if st.form_submit_button("Salvar alterações", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).atualizar_fornecedor(
                                user,
                                sel.id,
                                razao_social=razao,
                                nome_fantasia=fantasia,
                                cnpj=cnpj,
                                telefone=tel,
                                email=email,
                                endereco=endereco,
                                prazo_entrega_dias=int(prazo),
                            )
                        st.success("Fornecedor atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

            if admin:
                btn_label = "Desativar fornecedor" if sel.ativo else "Reativar fornecedor"
                if st.button(btn_label, key=f"toggle_forn_{sel.id}"):
                    try:
                        with get_session() as session:
                            CadastroService(session).alterar_status_fornecedor(
                                user, sel.id, not sel.ativo
                            )
                        st.success("Status atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)


def _render_produtos(user: Usuario, writable: bool, admin: bool) -> None:
    col1, col2 = st.columns([3, 1])
    busca = col1.text_input("Buscar produto (SKU, nome ou localização)", key="busca_prod")
    mostrar_inativos = col2.checkbox("Mostrar inativos", key="inativos_prod")

    with get_session() as session:
        repo = CadastroRepository(session)
        categorias = repo.list_categorias(only_active=True)
        todas_categorias = repo.list_categorias(only_active=False)
        produtos = repo.list_produtos(only_active=not mostrar_inativos, search=busca)

    if produtos:
        df = pd.DataFrame(
            [
                {
                    "ID": p.id,
                    "SKU": p.sku,
                    "Nome": p.nome,
                    "Categoria": p.categoria.nome if p.categoria else "-",
                    "Tipo": p.tipo,
                    "Custo": fmt_brl(p.preco_custo),
                    "Venda": fmt_brl(p.preco_venda),
                    "Estoque": p.estoque_atual,
                    "Mínimo": p.estoque_minimo,
                    "Localização": p.localizacao or "-",
                    "Status": "Ativo" if p.ativo else "Inativo",
                }
                for p in produtos
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("Nenhum produto encontrado.")

    if writable:
        c_cat, c_prod = st.columns([1, 2])
        with c_cat:
            with st.expander("Nova Categoria"):
                with st.form("form_nova_cat", clear_on_submit=True):
                    nome_cat = st.text_input("Nome da Categoria *", placeholder="Ex: Armazenamento (SSD)")
                    desc_cat = st.text_input("Descrição")
                    if st.form_submit_button("Criar Categoria"):
                        try:
                            with get_session() as session:
                                CadastroService(session).criar_categoria(
                                    user, nome=nome_cat, descricao=desc_cat
                                )
                            st.success("Categoria criada!")
                            st.rerun()
                        except DomainError as exc:
                            show_error(exc)

        with c_prod:
            with st.expander("Novo Produto / Peça"):
                if not categorias:
                    st.warning("Crie ao menos uma categoria primeiro.")
                else:
                    with st.form("form_novo_prod", clear_on_submit=True):
                        r1c1, r1c2, r1c3 = st.columns([1, 2, 1.2])
                        sku = r1c1.text_input("SKU *", placeholder="Ex: SSD-480-KGN")
                        nome = r1c2.text_input("Nome do Produto *")
                        cat_map = {c.nome: c.id for c in categorias}
                        cat_nome = r1c3.selectbox("Categoria *", list(cat_map.keys()))

                        r2c1, r2c2, r2c3, r2c4 = st.columns(4)
                        tipo = r2c1.selectbox("Tipo", [t.value for t in TipoProduto])
                        unidade = r2c2.text_input("Unidade", value="UN")
                        custo = r2c3.number_input("Preço Custo (R$)", min_value=0.0, value=0.0, step=10.0)
                        venda = r2c4.number_input("Preço Venda (R$)", min_value=0.0, value=0.0, step=10.0)

                        r3c1, r3c2 = st.columns(2)
                        minimo = r3c1.number_input("Estoque Mínimo", min_value=0, value=2, step=1)
                        loc = r3c2.text_input("Localização no Estoque", placeholder="Ex: Prat. A2 - Gaveta 1")

                        st.caption("Obs.: o estoque inicial entra via módulo de Compras ou Inventário (Estoque).")
                        if st.form_submit_button("Cadastrar Produto", type="primary"):
                            try:
                                with get_session() as session:
                                    CadastroService(session).criar_produto(
                                        user,
                                        sku=sku,
                                        nome=nome,
                                        categoria_id=cat_map[cat_nome],
                                        tipo=tipo,
                                        unidade=unidade,
                                        preco_custo=Decimal(f"{custo:.2f}"),
                                        preco_venda=Decimal(f"{venda:.2f}"),
                                        estoque_minimo=int(minimo),
                                        localizacao=loc,
                                    )
                                st.success("Produto cadastrado!")
                                st.rerun()
                            except DomainError as exc:
                                show_error(exc)

    if writable and produtos:
        with st.expander("Editar / Desativar Produto"):
            mapa = {f"#{p.id} — {p.sku} ({p.nome})": p for p in produtos}
            sel = mapa[st.selectbox("Selecione o produto", list(mapa.keys()), key="sel_edit_prod")]

            cats_edit = list(categorias)
            if sel.categoria and all(c.id != sel.categoria_id for c in cats_edit):
                cats_edit.append(sel.categoria)
            cat_edit_map = {
                f"{c.nome}{' (Inativa)' if not c.ativo else ''}": c.id for c in cats_edit
            }
            cat_edit_labels = list(cat_edit_map.keys())
            cat_edit_idx = next(
                (i for i, cid in enumerate(cat_edit_map.values()) if cid == sel.categoria_id),
                0,
            )

            tipos_prod = [t.value for t in TipoProduto]
            if sel.tipo not in tipos_prod:
                tipos_prod = [sel.tipo] + tipos_prod

            with st.form(f"form_edit_prod_{sel.id}"):
                st.caption(
                    f"SKU: **{sel.sku}** (não editável) · Saldo físico atual: **{sel.estoque_atual}** "
                    "— ajustes de saldo devem ser feitos via módulo de Estoque ou Compras."
                )
                r1c1, r1c2 = st.columns([2, 1.2])
                nome = r1c1.text_input("Nome do Produto *", value=sel.nome)
                cat_nome = r1c2.selectbox("Categoria *", cat_edit_labels, index=cat_edit_idx)

                r2c1, r2c2, r2c3, r2c4 = st.columns(4)
                tipo = r2c1.selectbox("Tipo", tipos_prod, index=tipos_prod.index(sel.tipo))
                unidade = r2c2.text_input("Unidade", value=sel.unidade or "UN")
                custo = r2c3.number_input(
                    "Preço Custo (R$)",
                    min_value=0.0,
                    value=float(sel.preco_custo),
                    step=10.0,
                )
                venda = r2c4.number_input(
                    "Preço Venda (R$)",
                    min_value=0.0,
                    value=float(sel.preco_venda),
                    step=10.0,
                )

                r3c1, r3c2 = st.columns(2)
                minimo = r3c1.number_input(
                    "Estoque Mínimo",
                    min_value=0,
                    value=int(sel.estoque_minimo),
                    step=1,
                )
                loc = r3c2.text_input("Localização no Estoque", value=sel.localizacao or "")

                if st.form_submit_button("Salvar alterações", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).atualizar_produto(
                                user,
                                sel.id,
                                nome=nome,
                                categoria_id=cat_edit_map[cat_nome],
                                tipo=tipo,
                                unidade=unidade,
                                preco_custo=Decimal(f"{custo:.2f}"),
                                preco_venda=Decimal(f"{venda:.2f}"),
                                estoque_minimo=int(minimo),
                                localizacao=loc,
                            )
                        st.success("Produto atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

            if admin:
                btn_label = "Desativar produto" if sel.ativo else "Reativar produto"
                if st.button(btn_label, key=f"toggle_prod_{sel.id}"):
                    try:
                        with get_session() as session:
                            CadastroService(session).alterar_status_produto(
                                user, sel.id, not sel.ativo
                            )
                        st.success("Status atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    with st.expander("Gerenciar Categorias (Editar / Desativar)"):
        if todas_categorias:
            df_cat = pd.DataFrame(
                [
                    {
                        "Nome": c.nome,
                        "Descrição": c.descricao or "-",
                        "Status": "Ativo" if c.ativo else "Inativo",
                    }
                    for c in todas_categorias
                ]
            )
            st.dataframe(df_cat, width="stretch", hide_index=True)
        else:
            st.info("Nenhuma categoria cadastrada.")

        if writable and todas_categorias:
            cat_sel_map = {
                f"#{c.id} — {c.nome} ({'Ativa' if c.ativo else 'Inativa'})": c
                for c in todas_categorias
            }
            cat_sel = cat_sel_map[
                st.selectbox("Selecione a categoria", list(cat_sel_map.keys()), key="sel_edit_cat")
            ]
            with st.form(f"form_edit_cat_{cat_sel.id}"):
                nome_cat_edit = st.text_input("Nome da Categoria *", value=cat_sel.nome)
                desc_cat_edit = st.text_input("Descrição", value=cat_sel.descricao or "")
                if st.form_submit_button("Salvar alterações", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).atualizar_categoria(
                                user,
                                cat_sel.id,
                                nome=nome_cat_edit,
                                descricao=desc_cat_edit,
                            )
                        st.success("Categoria atualizada.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

            if admin:
                btn_label = "Desativar categoria" if cat_sel.ativo else "Reativar categoria"
                if st.button(btn_label, key=f"toggle_cat_{cat_sel.id}"):
                    try:
                        with get_session() as session:
                            CadastroService(session).alterar_status_categoria(
                                user, cat_sel.id, not cat_sel.ativo
                            )
                        st.success("Status atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)


def _render_servicos(user: Usuario, writable: bool, admin: bool) -> None:
    col1, col2 = st.columns([3, 1])
    busca = col1.text_input("Buscar serviço (código, nome ou categoria)", key="busca_srv")
    mostrar_inativos = col2.checkbox("Mostrar inativos", key="inativos_srv")

    with get_session() as session:
        servicos = CadastroRepository(session).list_servicos(
            only_active=not mostrar_inativos, search=busca
        )

    if servicos:
        df = pd.DataFrame(
            [
                {
                    "ID": s.id,
                    "Código": s.codigo,
                    "Serviço": s.nome,
                    "Categoria": s.categoria,
                    "Preço Padrão": fmt_brl(s.preco_padrao),
                    "Tempo Estimado (min)": s.tempo_estimado_min,
                    "Status": "Ativo" if s.ativo else "Inativo",
                }
                for s in servicos
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("Nenhum serviço cadastrado.")

    if writable:
        with st.expander("Novo Serviço Técnico"):
            with st.form("form_novo_srv", clear_on_submit=True):
                c1, c2, c3 = st.columns([1, 2, 1.2])
                codigo = c1.text_input("Código *", placeholder="Ex: SRV-FORM")
                nome = c2.text_input("Nome do Serviço *", placeholder="Ex: Formatação com Backup")
                cat = c3.selectbox(
                    "Categoria",
                    ["Hardware", "Software", "Limpeza", "Diagnóstico", "Microsoldagem", "Outros"],
                )
                c4, c5 = st.columns(2)
                preco = c4.number_input("Preço Padrão (R$)", min_value=0.0, value=120.0, step=10.0)
                tempo = c5.number_input("Tempo Estimado (min)", min_value=15, value=60, step=15)
                if st.form_submit_button("Cadastrar Serviço", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).criar_servico(
                                user,
                                codigo=codigo,
                                nome=nome,
                                categoria=cat,
                                preco_padrao=Decimal(f"{preco:.2f}"),
                                tempo_estimado_min=int(tempo),
                            )
                        st.success("Serviço cadastrado!")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

    if writable and servicos:
        with st.expander("Editar / Desativar Serviço"):
            mapa = {f"#{s.id} — {s.codigo} ({s.nome})": s for s in servicos}
            sel = mapa[st.selectbox("Selecione o serviço", list(mapa.keys()), key="sel_edit_srv")]
            cats_srv = ["Hardware", "Software", "Limpeza", "Diagnóstico", "Microsoldagem", "Outros"]
            if sel.categoria not in cats_srv:
                cats_srv = [sel.categoria] + cats_srv
            with st.form(f"form_edit_srv_{sel.id}"):
                st.caption(f"Código: **{sel.codigo}** (não editável)")
                c1, c2 = st.columns([2, 1.2])
                nome = c1.text_input("Nome do Serviço *", value=sel.nome)
                cat = c2.selectbox("Categoria", cats_srv, index=cats_srv.index(sel.categoria))
                c3, c4 = st.columns(2)
                preco = c3.number_input(
                    "Preço Padrão (R$)",
                    min_value=0.0,
                    value=float(sel.preco_padrao),
                    step=10.0,
                )
                tempo = c4.number_input(
                    "Tempo Estimado (min)",
                    min_value=1,
                    value=max(1, int(sel.tempo_estimado_min)),
                    step=15,
                )
                if st.form_submit_button("Salvar alterações", type="primary"):
                    try:
                        with get_session() as session:
                            CadastroService(session).atualizar_servico(
                                user,
                                sel.id,
                                nome=nome,
                                categoria=cat,
                                preco_padrao=Decimal(f"{preco:.2f}"),
                                tempo_estimado_min=int(tempo),
                            )
                        st.success("Serviço atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)

            if admin:
                btn_label = "Desativar serviço" if sel.ativo else "Reativar serviço"
                if st.button(btn_label, key=f"toggle_srv_{sel.id}"):
                    try:
                        with get_session() as session:
                            CadastroService(session).alterar_status_servico(
                                user, sel.id, not sel.ativo
                            )
                        st.success("Status atualizado.")
                        st.rerun()
                    except DomainError as exc:
                        show_error(exc)
