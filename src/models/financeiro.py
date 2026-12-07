from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import (
    Base,
    StatusTituloFinanceiro,
    TimestampMixin,
    TipoContaFinanceira,
    utcnow,
)


class ContaFinanceira(Base):
    __tablename__ = "contas_financeiras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    tipo: Mapped[str] = mapped_column(
        String(20), default=TipoContaFinanceira.CAIXA.value, nullable=False
    )
    saldo_inicial: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class TituloFinanceiro(TimestampMixin, Base):
    """Contas a Pagar e Contas a Receber originadas por Compras, Vendas, OS ou lançamentos manuais."""

    __tablename__ = "titulos_financeiros"
    __table_args__ = (
        CheckConstraint("valor_original > 0", name="titulo_valor_original_positivo"),
        CheckConstraint("valor_pago >= 0", name="titulo_valor_pago_nao_negativo"),
        CheckConstraint("numero_parcela >= 1", name="titulo_num_parcela_positivo"),
        CheckConstraint("total_parcelas >= 1", name="titulo_total_parcelas_positivo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tipo: Mapped[str] = mapped_column(String(15), nullable=False, index=True)  # PAGAR / RECEBER
    origem_modulo: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    origem_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    categoria: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    descricao: Mapped[str] = mapped_column(String(255), nullable=False)
    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("clientes.id"), nullable=True, index=True
    )
    fornecedor_id: Mapped[int | None] = mapped_column(
        ForeignKey("fornecedores.id"), nullable=True, index=True
    )
    numero_parcela: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    total_parcelas: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    valor_original: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    valor_pago: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    data_emissao: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    data_vencimento: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    data_liquidacao: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default=StatusTituloFinanceiro.ABERTO.value, nullable=False, index=True
    )
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)

    cliente = relationship("Cliente")
    fornecedor = relationship("Fornecedor")
    usuario = relationship("Usuario")
    movimentacoes: Mapped[list[MovimentacaoFinanceira]] = relationship(
        back_populates="titulo"
    )

    @property
    def valor_em_aberto(self) -> Decimal:
        saldo = Decimal(self.valor_original) - Decimal(self.valor_pago)
        return max(saldo, Decimal("0.00"))


class MovimentacaoFinanceira(Base):
    """Ledger imutável (append-only) do Fluxo de Caixa realizado com suporte a conciliação."""

    __tablename__ = "movimentacoes_financeiras"
    __table_args__ = (
        CheckConstraint("valor > 0", name="mov_fin_valor_positivo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conta_financeira_id: Mapped[int] = mapped_column(
        ForeignKey("contas_financeiras.id"), nullable=False, index=True
    )
    titulo_id: Mapped[int | None] = mapped_column(
        ForeignKey("titulos_financeiros.id"), nullable=True, index=True
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # ENTRADA / SAIDA / ESTORNO
    categoria: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    descricao: Mapped[str] = mapped_column(String(255), nullable=False)
    valor: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    forma_pagamento: Mapped[str] = mapped_column(String(30), nullable=False)
    data_movimentacao: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    conciliado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    conciliado_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    conciliado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    conta_financeira = relationship("ContaFinanceira")
    titulo: Mapped[TituloFinanceiro | None] = relationship(back_populates="movimentacoes")
    usuario = relationship("Usuario", foreign_keys=[usuario_id])
    conciliado_por = relationship("Usuario", foreign_keys=[conciliado_por_id])
