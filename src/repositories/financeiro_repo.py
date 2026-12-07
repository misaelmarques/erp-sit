from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from src.models.base import TipoMovimentacaoFinanceira
from src.models.financeiro import (
    ContaFinanceira,
    MovimentacaoFinanceira,
    TituloFinanceiro,
)


class FinanceiroRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- Contas Financeiras ---
    def get_conta(self, conta_id: int) -> ContaFinanceira | None:
        return self.session.get(ContaFinanceira, conta_id)

    def get_conta_by_nome(self, nome: str) -> ContaFinanceira | None:
        return self.session.scalar(
            select(ContaFinanceira).where(ContaFinanceira.nome.ilike(nome.strip()))
        )

    def list_contas(self, only_active: bool = True) -> list[ContaFinanceira]:
        stmt = select(ContaFinanceira).order_by(ContaFinanceira.id.asc())
        if only_active:
            stmt = stmt.where(ContaFinanceira.ativo.is_(True))
        return list(self.session.scalars(stmt).all())

    # --- Títulos Financeiros ---
    def get_titulo(self, titulo_id: int) -> TituloFinanceiro | None:
        stmt = (
            select(TituloFinanceiro)
            .options(
                joinedload(TituloFinanceiro.cliente),
                joinedload(TituloFinanceiro.fornecedor),
                joinedload(TituloFinanceiro.movimentacoes),
            )
            .where(TituloFinanceiro.id == titulo_id)
        )
        return self.session.scalar(stmt)

    def list_titulos(
        self,
        *,
        tipo: str | None = None,
        status: str | None = None,
        origem_modulo: str | None = None,
        origem_id: int | None = None,
        cliente_id: int | None = None,
        vencimento_inicio: date | None = None,
        vencimento_fim: date | None = None,
        limit: int = 300,
    ) -> list[TituloFinanceiro]:
        stmt = (
            select(TituloFinanceiro)
            .options(
                joinedload(TituloFinanceiro.cliente),
                joinedload(TituloFinanceiro.fornecedor),
                joinedload(TituloFinanceiro.usuario),
            )
            .order_by(TituloFinanceiro.data_vencimento.asc(), TituloFinanceiro.id.desc())
            .limit(limit)
        )
        if tipo:
            stmt = stmt.where(TituloFinanceiro.tipo == tipo)
        if status:
            stmt = stmt.where(TituloFinanceiro.status == status)
        if origem_modulo:
            stmt = stmt.where(TituloFinanceiro.origem_modulo == origem_modulo)
        if origem_id is not None:
            stmt = stmt.where(TituloFinanceiro.origem_id == origem_id)
        if cliente_id is not None:
            stmt = stmt.where(TituloFinanceiro.cliente_id == cliente_id)
        if vencimento_inicio is not None:
            stmt = stmt.where(TituloFinanceiro.data_vencimento >= vencimento_inicio)
        if vencimento_fim is not None:
            stmt = stmt.where(TituloFinanceiro.data_vencimento <= vencimento_fim)
        return list(self.session.scalars(stmt).all())

    # --- Movimentações Financeiras ---
    def get_movimentacao(self, mov_id: int) -> MovimentacaoFinanceira | None:
        return self.session.get(MovimentacaoFinanceira, mov_id)

    def list_movimentacoes(
        self,
        *,
        conta_id: int | None = None,
        tipo: str | None = None,
        conciliado: bool | None = None,
        data_inicio: datetime | None = None,
        data_fim: datetime | None = None,
        limit: int = 300,
    ) -> list[MovimentacaoFinanceira]:
        stmt = (
            select(MovimentacaoFinanceira)
            .options(
                joinedload(MovimentacaoFinanceira.conta_financeira),
                joinedload(MovimentacaoFinanceira.titulo),
                joinedload(MovimentacaoFinanceira.usuario),
                joinedload(MovimentacaoFinanceira.conciliado_por),
            )
            .order_by(
                MovimentacaoFinanceira.data_movimentacao.desc(),
                MovimentacaoFinanceira.id.desc(),
            )
            .limit(limit)
        )
        if conta_id is not None:
            stmt = stmt.where(MovimentacaoFinanceira.conta_financeira_id == conta_id)
        if tipo:
            stmt = stmt.where(MovimentacaoFinanceira.tipo == tipo)
        if conciliado is not None:
            stmt = stmt.where(MovimentacaoFinanceira.conciliado.is_(conciliado))
        if data_inicio is not None:
            stmt = stmt.where(MovimentacaoFinanceira.data_movimentacao >= data_inicio)
        if data_fim is not None:
            stmt = stmt.where(MovimentacaoFinanceira.data_movimentacao <= data_fim)
        return list(self.session.scalars(stmt).all())

    def calcular_saldo_conta(self, conta: ContaFinanceira) -> Decimal:
        entradas = self.session.scalar(
            select(func.coalesce(func.sum(MovimentacaoFinanceira.valor), 0)).where(
                MovimentacaoFinanceira.conta_financeira_id == conta.id,
                MovimentacaoFinanceira.tipo == TipoMovimentacaoFinanceira.ENTRADA.value,
            )
        )
        saidas = self.session.scalar(
            select(func.coalesce(func.sum(MovimentacaoFinanceira.valor), 0)).where(
                MovimentacaoFinanceira.conta_financeira_id == conta.id,
                MovimentacaoFinanceira.tipo == TipoMovimentacaoFinanceira.SAIDA.value,
            )
        )
        return Decimal(conta.saldo_inicial) + Decimal(entradas or 0) - Decimal(saidas or 0)

    def calcular_saldos_por_conta(self, contas: list[ContaFinanceira]) -> dict[int, Decimal]:
        """Calcula o saldo atual de todas as contas em uma única query agregada."""
        saldos = {c.id: Decimal(c.saldo_inicial) for c in contas}
        rows = self.session.execute(
            select(
                MovimentacaoFinanceira.conta_financeira_id,
                MovimentacaoFinanceira.tipo,
                func.coalesce(func.sum(MovimentacaoFinanceira.valor), 0),
            ).group_by(
                MovimentacaoFinanceira.conta_financeira_id,
                MovimentacaoFinanceira.tipo,
            )
        ).all()
        for conta_id, tipo, total in rows:
            if conta_id not in saldos:
                continue
            val = Decimal(total or 0)
            if tipo == TipoMovimentacaoFinanceira.ENTRADA.value:
                saldos[conta_id] += val
            elif tipo == TipoMovimentacaoFinanceira.SAIDA.value:
                saldos[conta_id] -= val
        return saldos

    def add(self, obj):
        self.session.add(obj)
        self.session.flush()
        return obj
