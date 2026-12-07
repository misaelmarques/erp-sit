from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from src.models.cadastros import (
    CategoriaProduto,
    Cliente,
    Equipamento,
    Fornecedor,
    Produto,
    Servico,
)


class CadastroRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- Clientes ---
    def get_cliente(self, cliente_id: int) -> Cliente | None:
        return self.session.get(Cliente, cliente_id)

    def get_cliente_by_documento(self, documento: str) -> Cliente | None:
        return self.session.scalar(select(Cliente).where(Cliente.documento == documento))

    def list_clientes(self, only_active: bool = True, search: str | None = None) -> list[Cliente]:
        stmt = select(Cliente).order_by(Cliente.nome.asc())
        if only_active:
            stmt = stmt.where(Cliente.ativo.is_(True))
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                Cliente.nome.ilike(like)
                | Cliente.documento.ilike(like)
                | Cliente.telefone.ilike(like)
            )
        return list(self.session.scalars(stmt).all())

    # --- Fornecedores ---
    def get_fornecedor(self, fornecedor_id: int) -> Fornecedor | None:
        return self.session.get(Fornecedor, fornecedor_id)

    def get_fornecedor_by_cnpj(self, cnpj: str) -> Fornecedor | None:
        return self.session.scalar(select(Fornecedor).where(Fornecedor.cnpj == cnpj))

    def list_fornecedores(
        self, only_active: bool = True, search: str | None = None
    ) -> list[Fornecedor]:
        stmt = select(Fornecedor).order_by(Fornecedor.razao_social.asc())
        if only_active:
            stmt = stmt.where(Fornecedor.ativo.is_(True))
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                Fornecedor.razao_social.ilike(like)
                | Fornecedor.nome_fantasia.ilike(like)
                | Fornecedor.cnpj.ilike(like)
            )
        return list(self.session.scalars(stmt).all())

    # --- Equipamentos ---
    def get_equipamento(self, equipamento_id: int) -> Equipamento | None:
        stmt = (
            select(Equipamento)
            .options(joinedload(Equipamento.cliente))
            .where(Equipamento.id == equipamento_id)
        )
        return self.session.scalar(stmt)

    def list_equipamentos(
        self, cliente_id: int | None = None, only_active: bool = True
    ) -> list[Equipamento]:
        stmt = (
            select(Equipamento)
            .options(joinedload(Equipamento.cliente))
            .order_by(Equipamento.id.desc())
        )
        if only_active:
            stmt = stmt.where(Equipamento.ativo.is_(True))
        if cliente_id is not None:
            stmt = stmt.where(Equipamento.cliente_id == cliente_id)
        return list(self.session.scalars(stmt).all())

    # --- Categorias de Produto ---
    def get_categoria(self, categoria_id: int) -> CategoriaProduto | None:
        return self.session.get(CategoriaProduto, categoria_id)

    def get_categoria_by_nome(self, nome: str) -> CategoriaProduto | None:
        return self.session.scalar(
            select(CategoriaProduto).where(CategoriaProduto.nome.ilike(nome.strip()))
        )

    def list_categorias(self, only_active: bool = True) -> list[CategoriaProduto]:
        stmt = select(CategoriaProduto).order_by(CategoriaProduto.nome.asc())
        if only_active:
            stmt = stmt.where(CategoriaProduto.ativo.is_(True))
        return list(self.session.scalars(stmt).all())

    # --- Produtos ---
    def get_produto(self, produto_id: int) -> Produto | None:
        stmt = (
            select(Produto)
            .options(joinedload(Produto.categoria))
            .where(Produto.id == produto_id)
        )
        return self.session.scalar(stmt)

    def get_produto_by_sku(self, sku: str) -> Produto | None:
        return self.session.scalar(select(Produto).where(Produto.sku == sku.strip().upper()))

    def list_produtos(
        self,
        only_active: bool = True,
        categoria_id: int | None = None,
        search: str | None = None,
        abaixo_minimo: bool = False,
    ) -> list[Produto]:
        stmt = (
            select(Produto)
            .options(joinedload(Produto.categoria))
            .order_by(Produto.nome.asc())
        )
        if only_active:
            stmt = stmt.where(Produto.ativo.is_(True))
        if categoria_id is not None:
            stmt = stmt.where(Produto.categoria_id == categoria_id)
        if abaixo_minimo:
            stmt = stmt.where(Produto.estoque_atual <= Produto.estoque_minimo)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                Produto.nome.ilike(like)
                | Produto.sku.ilike(like)
                | Produto.localizacao.ilike(like)
            )
        return list(self.session.scalars(stmt).all())

    # --- Serviços ---
    def get_servico(self, servico_id: int) -> Servico | None:
        return self.session.get(Servico, servico_id)

    def get_servico_by_codigo(self, codigo: str) -> Servico | None:
        return self.session.scalar(
            select(Servico).where(Servico.codigo == codigo.strip().upper())
        )

    def list_servicos(
        self, only_active: bool = True, search: str | None = None
    ) -> list[Servico]:
        stmt = select(Servico).order_by(Servico.nome.asc())
        if only_active:
            stmt = stmt.where(Servico.ativo.is_(True))
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                Servico.nome.ilike(like)
                | Servico.codigo.ilike(like)
                | Servico.categoria.ilike(like)
            )
        return list(self.session.scalars(stmt).all())

    def add(self, obj):
        self.session.add(obj)
        self.session.flush()
        return obj
