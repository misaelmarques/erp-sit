from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base, FormaPagamento, StatusCompra, TimestampMixin


class Compra(TimestampMixin, Base):
    __tablename__ = "compras"
    __table_args__ = (
        CheckConstraint("valor_total >= 0", name="compra_valor_total_nao_negativo"),
        CheckConstraint("parcelas >= 1", name="compra_parcelas_positivas"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    fornecedor_id: Mapped[int] = mapped_column(
        ForeignKey("fornecedores.id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default=StatusCompra.RASCUNHO.value, nullable=False, index=True
    )
    data_compra: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    data_recebimento: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    valor_total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    forma_pagamento: Mapped[str] = mapped_column(
        String(30), default=FormaPagamento.BOLETO.value, nullable=False
    )
    parcelas: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)

    fornecedor = relationship("Fornecedor")
    usuario = relationship("Usuario")
    itens: Mapped[list[CompraItem]] = relationship(
        back_populates="compra", cascade="all, delete-orphan"
    )


class CompraItem(Base):
    __tablename__ = "compra_itens"
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="compra_item_qtd_positiva"),
        CheckConstraint("custo_unitario >= 0", name="compra_item_custo_nao_negativo"),
        CheckConstraint("subtotal >= 0", name="compra_item_subtotal_nao_negativo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    compra_id: Mapped[int] = mapped_column(
        ForeignKey("compras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    produto_id: Mapped[int] = mapped_column(
        ForeignKey("produtos.id"), nullable=False, index=True
    )
    quantidade: Mapped[int] = mapped_column(Integer, nullable=False)
    custo_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    compra: Mapped[Compra] = relationship(back_populates="itens")
    produto = relationship("Produto")
