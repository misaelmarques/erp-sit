from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import (
    Base,
    FormaPagamento,
    StatusVenda,
    TimestampMixin,
    TipoVenda,
)


class Venda(TimestampMixin, Base):
    __tablename__ = "vendas"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="venda_subtotal_nao_negativo"),
        CheckConstraint("desconto >= 0", name="venda_desconto_nao_negativo"),
        CheckConstraint("valor_total >= 0", name="venda_valor_total_nao_negativo"),
        CheckConstraint("parcelas >= 1", name="venda_parcelas_positivas"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    cliente_id: Mapped[int] = mapped_column(
        ForeignKey("clientes.id"), nullable=False, index=True
    )
    os_id: Mapped[int | None] = mapped_column(
        ForeignKey("ordens_servico.id"), unique=True, nullable=True, index=True
    )
    tipo: Mapped[str] = mapped_column(
        String(25), default=TipoVenda.VENDA_DIRETA.value, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default=StatusVenda.ORCAMENTO.value, nullable=False, index=True
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    desconto: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    valor_total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    forma_pagamento: Mapped[str] = mapped_column(
        String(30), default=FormaPagamento.PIX.value, nullable=False
    )
    parcelas: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    faturada_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)

    cliente = relationship("Cliente")
    ordem_servico = relationship("OrdemServico")
    usuario = relationship("Usuario")
    itens: Mapped[list[VendaItem]] = relationship(
        back_populates="venda", cascade="all, delete-orphan"
    )


class VendaItem(Base):
    __tablename__ = "venda_itens"
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="venda_item_qtd_positiva"),
        CheckConstraint("valor_unitario >= 0", name="venda_item_valor_nao_negativo"),
        CheckConstraint("subtotal >= 0", name="venda_item_subtotal_nao_negativo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venda_id: Mapped[int] = mapped_column(
        ForeignKey("vendas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    produto_id: Mapped[int | None] = mapped_column(
        ForeignKey("produtos.id"), nullable=True, index=True
    )
    servico_id: Mapped[int | None] = mapped_column(
        ForeignKey("servicos.id"), nullable=True, index=True
    )
    descricao: Mapped[str] = mapped_column(String(200), nullable=False)
    quantidade: Mapped[int] = mapped_column(Integer, nullable=False)
    valor_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    custo_unitario_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    venda: Mapped[Venda] = relationship(back_populates="itens")
    produto = relationship("Produto")
    servico = relationship("Servico")
