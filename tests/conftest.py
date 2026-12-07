from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from src.auth.permissions import sync_authenticated_user
from src.models import Base, PerfilUsuario


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def usuarios(db_session: Session):
    admin = sync_authenticated_user(
        db_session,
        email="admin@test.local",
        nome="Admin Teste",
        forced_perfil=PerfilUsuario.ADMIN.value,
    )
    operador = sync_authenticated_user(
        db_session,
        email="operador@test.local",
        nome="Operador Teste",
        forced_perfil=PerfilUsuario.OPERADOR.value,
    )
    visualizador = sync_authenticated_user(
        db_session,
        email="viewer@test.local",
        nome="Visualizador Teste",
        forced_perfil=PerfilUsuario.VISUALIZADOR.value,
    )
    db_session.commit()
    return {"admin": admin, "operador": operador, "viewer": visualizador}
