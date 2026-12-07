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
            with st.form("form_edit_cli"):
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
    with get_session() as session:
        repo = CadastroRepository(session)
        clientes = repo.list_clientes(only_active=True)
        equipamentos = repo.list_equipamentos(only_active=True)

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


def _render_produtos(user: Usuario, writable: bool, admin: bool) -> None:
    col1, col2 = st.columns([3, 1])
    busca = col1.text_input("Buscar produto (SKU, nome ou localização)", key="busca_prod")
    mostrar_inativos = col2.checkbox("Mostrar inativos", key="inativos_prod")

    with get_session() as session:
        repo = CadastroRepository(session)
        categorias = repo.list_categorias(only_active=True)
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


def _render_servicos(user: Usuario, writable: bool, admin: bool) -> None:
    busca = st.text_input("Buscar serviço (código, nome ou categoria)", key="busca_srv")
    with get_session() as session:
        servicos = CadastroRepository(session).list_servicos(only_active=True, search=busca)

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
