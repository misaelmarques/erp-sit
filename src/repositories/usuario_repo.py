from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.usuarios import Usuario


class UsuarioRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, user_id: int) -> Usuario | None:
        return self.session.get(Usuario, user_id)

    def get_by_email(self, email: str) -> Usuario | None:
        stmt = select(Usuario).where(Usuario.email == email.strip().lower())
        return self.session.scalar(stmt)

    def list_all(self, only_active: bool = False) -> list[Usuario]:
        stmt = select(Usuario).order_by(Usuario.nome.asc())
        if only_active:
            stmt = stmt.where(Usuario.ativo.is_(True))
        return list(self.session.scalars(stmt).all())

    def add(self, usuario: Usuario) -> Usuario:
        self.session.add(usuario)
        self.session.flush()
        return usuario
