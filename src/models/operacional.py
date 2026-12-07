from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base, PrioridadeOS, StatusOS, utcnow


class OrdemServico(Base):
    __tablename__ = "ordens_servico"
    __table_args__ = (
        CheckConstraint("valor_servicos >= 0", name="os_valor_servicos_nao_negativo"),
        CheckConstraint("valor_pecas >= 0", name="os_valor_pecas_nao_negativo"),
        CheckConstraint("desconto >= 0", name="os_desconto_nao_negativo"),
        CheckConstraint("valor_total >= 0", name="os_valor_total_nao_negativo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    cliente_id: Mapped[int] = mapped_column(
        ForeignKey("clientes.id"), nullable=False, index=True
    )
    equipamento_id: Mapped[int] = mapped_column(
        ForeignKey("equipamentos.id"), nullable=False, index=True
    )
    tecnico_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        String(30), default=StatusOS.ABERTA.value, nullable=False, index=True
    )
    prioridade: Mapped[str] = mapped_column(
        String(20), default=PrioridadeOS.NORMAL.value, nullable=False
    )
    defeito_relatado: Mapped[str] = mapped_column(Text, nullable=False)
    diagnostico_tecnico: Mapped[str | None] = mapped_column(Text, nullable=True)
    solucao_aplicada: Mapped[str | None] = mapped_column(Text, nullable=True)
    valor_servicos: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    valor_pecas: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    desconto: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    valor_total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    aberta_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    iniciada_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    concluida_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    criado_por_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)

    cliente = relationship("Cliente")
    equipamento = relationship("Equipamento")
    tecnico = relationship("Usuario", foreign_keys=[tecnico_id])
    criado_por = relationship("Usuario", foreign_keys=[criado_por_id])
    servicos: Mapped[list[OSServico]] = relationship(
        back_populates="ordem_servico", cascade="all, delete-orphan"
    )
    pecas: Mapped[list[OSPeca]] = relationship(
        back_populates="ordem_servico", cascade="all, delete-orphan"
    )
    historico: Mapped[list[OSHistorico]] = relationship(
        back_populates="ordem_servico",
        cascade="all, delete-orphan",
        order_by="OSHistorico.criado_em",
    )


class OSServico(Base):
    __tablename__ = "os_servicos"
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="os_servico_qtd_positiva"),
        CheckConstraint("valor_unitario >= 0", name="os_servico_valor_nao_negativo"),
        CheckConstraint("subtotal >= 0", name="os_servico_subtotal_nao_negativo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    os_id: Mapped[int] = mapped_column(
        ForeignKey("ordens_servico.id", ondelete="CASCADE"), nullable=False, index=True
    )
    servico_id: Mapped[int] = mapped_column(
        ForeignKey("servicos.id"), nullable=False, index=True
    )
    quantidade: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    valor_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    ordem_servico: Mapped[OrdemServico] = relationship(back_populates="servicos")
    servico = relationship("Servico")


class OSPeca(Base):
    __tablename__ = "os_pecas"
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="os_peca_qtd_positiva"),
        CheckConstraint("valor_unitario >= 0", name="os_peca_valor_nao_negativo"),
        CheckConstraint("subtotal >= 0", name="os_peca_subtotal_nao_negativo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    os_id: Mapped[int] = mapped_column(
        ForeignKey("ordens_servico.id", ondelete="CASCADE"), nullable=False, index=True
    )
    produto_id: Mapped[int] = mapped_column(
        ForeignKey("produtos.id"), nullable=False, index=True
    )
    quantidade: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    valor_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    custo_unitario_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    baixado_estoque: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    ordem_servico: Mapped[OrdemServico] = relationship(back_populates="pecas")
    produto = relationship("Produto")


class OSHistorico(Base):
    """Histórico temporal (append-only) de transições de status da OS para análise de SLA na 2ª VA."""

    __tablename__ = "os_historico"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    os_id: Mapped[int] = mapped_column(
        ForeignKey("ordens_servico.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status_anterior: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status_novo: Mapped[str] = mapped_column(String(30), nullable=False)
    observacao: Mapped[str | None] = mapped_column(Text, nullable=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    ordem_servico: Mapped[OrdemServico] = relationship(back_populates="historico")
    usuario = relationship("Usuario")
