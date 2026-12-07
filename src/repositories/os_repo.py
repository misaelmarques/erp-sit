from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from src.models.operacional import OrdemServico, OSHistorico, OSPeca, OSServico


class OSRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_os(self, os_id: int) -> OrdemServico | None:
        stmt = (
            select(OrdemServico)
            .options(
                joinedload(OrdemServico.cliente),
                joinedload(OrdemServico.equipamento),
                joinedload(OrdemServico.tecnico),
                joinedload(OrdemServico.criado_por),
                joinedload(OrdemServico.servicos).joinedload(OSServico.servico),
                joinedload(OrdemServico.pecas).joinedload(OSPeca.produto),
                joinedload(OrdemServico.historico).joinedload(OSHistorico.usuario),
            )
            .where(OrdemServico.id == os_id)
        )
        return self.session.scalar(stmt)

    def list_os(
        self,
        *,
        status: str | None = None,
        prioridade: str | None = None,
        cliente_id: int | None = None,
        limit: int = 200,
    ) -> list[OrdemServico]:
        stmt = (
            select(OrdemServico)
            .options(
                joinedload(OrdemServico.cliente),
                joinedload(OrdemServico.equipamento),
                joinedload(OrdemServico.tecnico),
            )
            .order_by(OrdemServico.aberta_em.desc(), OrdemServico.id.desc())
            .limit(limit)
        )
        if status:
            stmt = stmt.where(OrdemServico.status == status)
        if prioridade:
            stmt = stmt.where(OrdemServico.prioridade == prioridade)
        if cliente_id is not None:
            stmt = stmt.where(OrdemServico.cliente_id == cliente_id)
        return list(self.session.scalars(stmt).unique().all())

    def proximo_numero(self, ano: int | None = None) -> str:
        year = ano or date.today().year
        prefix = f"OS-{year}-"
        total = self.session.scalar(
            select(func.count(OrdemServico.id)).where(OrdemServico.numero.like(f"{prefix}%"))
        )
        seq = int(total or 0) + 1
        while self.session.scalar(
            select(OrdemServico.id).where(OrdemServico.numero == f"{prefix}{seq:04d}")
        ):
            seq += 1
        return f"{prefix}{seq:04d}"

    def add(self, obj):
        self.session.add(obj)
        self.session.flush()
        return obj
