from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import DateTime, MetaData
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Convenção de nomes consistente para migrações Alembic no PostgreSQL
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# Enums de domínio (armazenados como strings legíveis no PostgreSQL)
# ---------------------------------------------------------------------------


class PerfilUsuario(str, Enum):
    ADMIN = "ADMIN"
    OPERADOR = "OPERADOR"
    VISUALIZADOR = "VISUALIZADOR"


class TipoPessoa(str, Enum):
    PF = "PF"
    PJ = "PJ"


class TipoProduto(str, Enum):
    PECA = "PECA"
    ACESSORIO = "ACESSORIO"
    INSUMO = "INSUMO"


class TipoMovimentacaoEstoque(str, Enum):
    ENTRADA_COMPRA = "ENTRADA_COMPRA"
    SAIDA_VENDA = "SAIDA_VENDA"
    SAIDA_OS = "SAIDA_OS"
    AJUSTE_ENTRADA = "AJUSTE_ENTRADA"
    AJUSTE_SAIDA = "AJUSTE_SAIDA"
    ESTORNO_ENTRADA = "ESTORNO_ENTRADA"
    ESTORNO_SAIDA = "ESTORNO_SAIDA"


class OrigemModulo(str, Enum):
    COMPRAS = "COMPRAS"
    VENDAS = "VENDAS"
    OPERACIONAL = "OPERACIONAL"
    ESTOQUE = "ESTOQUE"
    MANUAL = "MANUAL"


class StatusCompra(str, Enum):
    RASCUNHO = "RASCUNHO"
    RECEBIDA = "RECEBIDA"
    CANCELADA = "CANCELADA"


class StatusOS(str, Enum):
    ABERTA = "ABERTA"
    EM_DIAGNOSTICO = "EM_DIAGNOSTICO"
    AGUARDANDO_APROVACAO = "AGUARDANDO_APROVACAO"
    EM_EXECUCAO = "EM_EXECUCAO"
    CONCLUIDA = "CONCLUIDA"
    FATURADA = "FATURADA"
    CANCELADA = "CANCELADA"


class PrioridadeOS(str, Enum):
    BAIXA = "BAIXA"
    NORMAL = "NORMAL"
    ALTA = "ALTA"
    URGENTE = "URGENTE"


class TipoVenda(str, Enum):
    VENDA_DIRETA = "VENDA_DIRETA"
    FATURAMENTO_OS = "FATURAMENTO_OS"


class StatusVenda(str, Enum):
    ORCAMENTO = "ORCAMENTO"
    FATURADA = "FATURADA"
    CANCELADA = "CANCELADA"


class FormaPagamento(str, Enum):
    PIX = "PIX"
    DINHEIRO = "DINHEIRO"
    CARTAO_DEBITO = "CARTAO_DEBITO"
    CARTAO_CREDITO = "CARTAO_CREDITO"
    BOLETO = "BOLETO"
    TRANSFERENCIA = "TRANSFERENCIA"


class TipoContaFinanceira(str, Enum):
    CAIXA = "CAIXA"
    BANCO = "BANCO"


class TipoTituloFinanceiro(str, Enum):
    PAGAR = "PAGAR"
    RECEBER = "RECEBER"


class StatusTituloFinanceiro(str, Enum):
    ABERTO = "ABERTO"
    PARCIAL = "PARCIAL"
    LIQUIDADO = "LIQUIDADO"
    CANCELADO = "CANCELADO"


class TipoMovimentacaoFinanceira(str, Enum):
    ENTRADA = "ENTRADA"
    SAIDA = "SAIDA"
    ESTORNO = "ESTORNO"
