from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base, TimestampMixin, TipoPessoa, TipoProduto


class Cliente(TimestampMixin, Base):
    __tablename__ = "clientes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tipo_pessoa: Mapped[str] = mapped_column(
        String(5), default=TipoPessoa.PF.value, nullable=False
    )
    nome: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    documento: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    telefone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    endereco: Mapped[str | None] = mapped_column(Text, nullable=True)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )

    equipamentos: Mapped[list[Equipamento]] = relationship(
        back_populates="cliente", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Cliente id={self.id} nome={self.nome!r}>"


class Fornecedor(TimestampMixin, Base):
    __tablename__ = "fornecedores"
    __table_args__ = (
        CheckConstraint("prazo_entrega_dias >= 0", name="prazo_entrega_nao_negativo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    razao_social: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    nome_fantasia: Mapped[str | None] = mapped_column(String(150), nullable=True)
    cnpj: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    telefone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    endereco: Mapped[str | None] = mapped_column(Text, nullable=True)
    prazo_entrega_dias: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )

    def __repr__(self) -> str:
        return f"<Fornecedor id={self.id} razao_social={self.razao_social!r}>"


class Equipamento(TimestampMixin, Base):
    __tablename__ = "equipamentos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(
        ForeignKey("clientes.id"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(60), nullable=False)
    marca: Mapped[str] = mapped_column(String(80), nullable=False)
    modelo: Mapped[str] = mapped_column(String(120), nullable=False)
    numero_serie: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    acessorios_padrao: Mapped[str | None] = mapped_column(String(255), nullable=True)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    cliente: Mapped[Cliente] = relationship(back_populates="equipamentos")

    @property
    def descricao_curta(self) -> str:
        base = f"{self.tipo} {self.marca} {self.modelo}"
        if self.numero_serie:
            return f"{base} (S/N: {self.numero_serie})"
        return base


class CategoriaProduto(Base):
    __tablename__ = "categorias_produto"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    descricao: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    produtos: Mapped[list[Produto]] = relationship(back_populates="categoria")


class Produto(TimestampMixin, Base):
    __tablename__ = "produtos"
    __table_args__ = (
        CheckConstraint("preco_custo >= 0", name="preco_custo_nao_negativo"),
        CheckConstraint("preco_venda >= 0", name="preco_venda_nao_negativo"),
        CheckConstraint("estoque_atual >= 0", name="estoque_atual_nao_negativo"),
        CheckConstraint("estoque_minimo >= 0", name="estoque_minimo_nao_negativo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    nome: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    categoria_id: Mapped[int] = mapped_column(
        ForeignKey("categorias_produto.id"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(
        String(20), default=TipoProduto.PECA.value, nullable=False
    )
    unidade: Mapped[str] = mapped_column(String(15), default="UN", nullable=False)
    preco_custo: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    preco_venda: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    estoque_atual: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estoque_minimo: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    localizacao: Mapped[str | None] = mapped_column(String(80), nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    categoria: Mapped[CategoriaProduto] = relationship(back_populates="produtos")


class Servico(TimestampMixin, Base):
    __tablename__ = "servicos"
    __table_args__ = (
        CheckConstraint("preco_padrao >= 0", name="preco_padrao_nao_negativo"),
        CheckConstraint("tempo_estimado_min > 0", name="tempo_estimado_positivo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    nome: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    categoria: Mapped[str] = mapped_column(String(80), default="Hardware", nullable=False)
    preco_padrao: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    tempo_estimado_min: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
