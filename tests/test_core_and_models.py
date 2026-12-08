from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from src.auth import authenticator
from src.auth.permissions import (
    can_write,
    is_admin,
    require_active,
    require_admin,
    require_write,
    sync_authenticated_user,
    update_user_access,
)
from src.config import settings as settings_mod
from src.db import session as session_mod
from src.models import (
    CategoriaProduto,
    Cliente,
    Equipamento,
    Fornecedor,
    OrigemModulo,
    PerfilUsuario,
    Produto,
    Servico,
    TipoTituloFinanceiro,
    TituloFinanceiro,
    Usuario,
)
from src.services.exceptions import (
    EntidadeNaoEncontradaError,
    PermissaoError,
    RegraNegocioError,
)


# ---------------------------------------------------------------------------
# src/config/settings.py
# ---------------------------------------------------------------------------


def test_normalize_database_url():
    assert (
        settings_mod._normalize_database_url("postgres://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        settings_mod._normalize_database_url("postgresql://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        settings_mod._normalize_database_url("postgresql+psycopg://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        settings_mod._normalize_database_url("  sqlite:///./local.db  ")
        == "sqlite:///./local.db"
    )


def test_settings_properties():
    s_pg = settings_mod.Settings(
        database_url="postgresql+psycopg://u:p@aws-0.pooler.supabase.com:6543/postgres"
    )
    assert s_pg.is_postgres is True
    assert s_pg.is_supabase_pooler is True

    s_port = settings_mod.Settings(database_url="postgresql+psycopg://u:p@db.local:6543/app")
    assert s_port.is_supabase_pooler is True

    s_sqlite = settings_mod.Settings(database_url="sqlite:///./dev.db")
    assert s_sqlite.is_postgres is False
    assert s_sqlite.is_supabase_pooler is False


def test_get_settings_from_env_and_cloud_blocks_bypass(monkeypatch):
    settings_mod.get_settings.cache_clear()
    monkeypatch.setattr(settings_mod, "_read_streamlit_secrets", lambda: {})
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@host/db")
    monkeypatch.setenv("ADMIN_EMAILS", "Admin@Test.com, second@test.com ")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "true")
    monkeypatch.delenv("STREAMLIT_SHARING_MODE", raising=False)
    monkeypatch.delenv("IS_STREAMLIT_CLOUD", raising=False)

    s = settings_mod.get_settings()
    assert s.database_url == "postgresql+psycopg://user:pass@host/db"
    assert s.admin_emails == ("admin@test.com", "second@test.com")
    assert s.dev_auth_bypass is True
    assert s.is_streamlit_cloud is False

    # No Streamlit Cloud, dev_auth_bypass deve ser forçado para False
    settings_mod.get_settings.cache_clear()
    monkeypatch.setenv("IS_STREAMLIT_CLOUD", "1")
    s_cloud = settings_mod.get_settings()
    assert s_cloud.is_streamlit_cloud is True
    assert s_cloud.dev_auth_bypass is False
    settings_mod.get_settings.cache_clear()


def test_get_settings_from_secrets(monkeypatch):
    settings_mod.get_settings.cache_clear()
    monkeypatch.setattr(
        settings_mod,
        "_read_streamlit_secrets",
        lambda: {
            "database": {"url": "postgresql://u:p@db.example:5432/erp"},
            "app": {
                "admin_emails": ["Boss@TechFix.local"],
                "dev_auth_bypass": True,
            },
        },
    )
    monkeypatch.delenv("ADMIN_EMAILS", raising=False)
    monkeypatch.delenv("STREAMLIT_SHARING_MODE", raising=False)
    monkeypatch.delenv("IS_STREAMLIT_CLOUD", raising=False)

    s = settings_mod.get_settings()
    assert s.database_url == "postgresql+psycopg://u:p@db.example:5432/erp"
    assert "boss@techfix.local" in s.admin_emails
    assert s.dev_auth_bypass is True
    settings_mod.get_settings.cache_clear()


def test_read_streamlit_secrets_fallback_on_error(monkeypatch):
    import streamlit as st

    class BrokenSecrets:
        def __iter__(self):
            raise RuntimeError("no secrets")

    monkeypatch.setattr(st, "secrets", BrokenSecrets())
    assert settings_mod._read_streamlit_secrets() == {}


# ---------------------------------------------------------------------------
# src/db/session.py
# ---------------------------------------------------------------------------


def test_db_build_engine_sqlite_and_init_db_and_get_session(monkeypatch):
    eng = session_mod.build_engine("sqlite:///:memory:")
    with eng.connect() as conn:
        fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
        assert fk == 1

    session_mod.init_db(eng)

    # Patch get_engine / get_session_factory para usar o engine em memória
    session_mod.get_engine.cache_clear()
    session_mod.get_session_factory.cache_clear()
    monkeypatch.setattr(session_mod, "get_engine", lambda: eng)
    try:
        with session_mod.get_session() as s:
            s.add(CategoriaProduto(nome="TestCat"))
        with session_mod.get_session() as s:
            assert s.query(CategoriaProduto).filter_by(nome="TestCat").one().nome == "TestCat"

        # Rollback em caso de exceção
        with pytest.raises(ValueError):
            with session_mod.get_session() as s:
                s.add(CategoriaProduto(nome="WillRollback"))
                raise ValueError("boom")
        with session_mod.get_session() as s:
            assert s.query(CategoriaProduto).filter_by(nome="WillRollback").first() is None
    finally:
        session_mod.get_session_factory.cache_clear()
        eng.dispose()


def test_db_build_engine_postgres_pool_variants(monkeypatch):
    captured = []

    def fake_create_engine(url, **kwargs):
        captured.append((url, kwargs))
        return MagicMock()

    monkeypatch.setattr(session_mod, "create_engine", fake_create_engine)

    session_mod.build_engine("postgresql+psycopg://u:p@pooler.supabase.com:6543/postgres")
    assert captured[-1][1]["poolclass"] is NullPool

    session_mod.build_engine("postgresql+psycopg://u:p@db.example:5432/postgres")
    assert captured[-1][1]["pool_size"] == 3
    assert captured[-1][1]["max_overflow"] == 2


# ---------------------------------------------------------------------------
# src/auth/permissions.py
# ---------------------------------------------------------------------------


def test_permissions_guards_and_sync_and_update(db_session, monkeypatch):
    monkeypatch.setattr(
        "src.auth.permissions.get_settings",
        lambda: settings_mod.Settings(admin_emails=("boss@techfix.local",)),
    )

    # Novo usuário promovido automaticamente a ADMIN via admin_emails + nome vazio usa prefixo
    boss = sync_authenticated_user(
        db_session,
        email="Boss@TechFix.local",
        nome="   ",
        google_sub="sub-boss",
        foto_url="https://img/boss.png",
    )
    assert boss.perfil == PerfilUsuario.ADMIN.value
    assert boss.nome == "boss"
    assert is_admin(boss) is True
    assert can_write(boss) is True

    # Novo usuário comum vira OPERADOR por padrão
    op = sync_authenticated_user(db_session, email="op@techfix.local", nome="Operador 1")
    assert op.perfil == PerfilUsuario.OPERADOR.value
    assert is_admin(op) is False
    assert can_write(op) is True
    require_write(op)

    # Segundo login atualiza google_sub, foto_url e nome
    op2 = sync_authenticated_user(
        db_session,
        email="op@techfix.local",
        nome="Operador Atualizado",
        google_sub="sub-op",
        foto_url="https://img/op.png",
    )
    assert op2.id == op.id
    assert op2.google_sub == "sub-op"
    assert op2.foto_url == "https://img/op.png"
    assert op2.nome == "Operador Atualizado"

    # Promoção automática no re-login quando entra em admin_emails
    monkeypatch.setattr(
        "src.auth.permissions.get_settings",
        lambda: settings_mod.Settings(admin_emails=("boss@techfix.local", "op@techfix.local")),
    )
    op3 = sync_authenticated_user(db_session, email="op@techfix.local", nome="Op Promovido")
    assert op3.perfil == PerfilUsuario.ADMIN.value

    # update_user_access validações
    with pytest.raises(RegraNegocioError):
        update_user_access(
            db_session, actor=boss, target_user_id=op.id, perfil="INEXISTENTE", ativo=True
        )
    with pytest.raises(EntidadeNaoEncontradaError):
        update_user_access(
            db_session,
            actor=boss,
            target_user_id=999999,
            perfil=PerfilUsuario.OPERADOR.value,
            ativo=True,
        )
    with pytest.raises(RegraNegocioError):
        update_user_access(
            db_session,
            actor=boss,
            target_user_id=boss.id,
            perfil=PerfilUsuario.OPERADOR.value,
            ativo=True,
        )
    with pytest.raises(RegraNegocioError):
        update_user_access(
            db_session,
            actor=boss,
            target_user_id=boss.id,
            perfil=PerfilUsuario.ADMIN.value,
            ativo=False,
        )

    # Desativar usuário bloqueia login e guards
    update_user_access(
        db_session,
        actor=boss,
        target_user_id=op.id,
        perfil=PerfilUsuario.OPERADOR.value,
        ativo=False,
    )
    with pytest.raises(PermissaoError):
        require_active(op)
    with pytest.raises(PermissaoError):
        require_write(op)
    with pytest.raises(PermissaoError):
        require_admin(op)
    with pytest.raises(PermissaoError):
        sync_authenticated_user(db_session, email="op@techfix.local", nome="Op")


# ---------------------------------------------------------------------------
# src/auth/authenticator.py
# ---------------------------------------------------------------------------


class _StopCalled(Exception):
    pass


def _build_fake_st(*, secrets=None, user=None, session_state=None, button_returns=False, form_submit=False):
    st_mock = MagicMock()
    st_mock.secrets = secrets if secrets is not None else {}
    st_mock.user = user
    st_mock.session_state = session_state if session_state is not None else {}
    st_mock.button.return_value = button_returns
    st_mock.form_submit_button.return_value = form_submit
    st_mock.text_input.side_effect = lambda label, value="": value
    st_mock.selectbox.side_effect = lambda label, options, index=0: options[index]
    col = MagicMock()
    col.__enter__.return_value = col
    st_mock.columns.return_value = (MagicMock(), col, MagicMock())
    form_ctx = MagicMock()
    form_ctx.__enter__.return_value = form_ctx
    st_mock.form.return_value = form_ctx
    st_mock.stop.side_effect = _StopCalled
    return st_mock


def test_authenticator_helpers_and_logout(monkeypatch):
    # OIDC configurado
    st_ok = _build_fake_st(
        secrets={"auth": {"google": {"client_id": "real-client-id.apps.googleusercontent.com"}}},
        user=SimpleNamespace(is_logged_in=True),
        session_state={"_auth_cached_user": "u", "_auth_cached_email": "e", "dev_user_email": "d"},
    )
    monkeypatch.setattr(authenticator, "st", st_ok)
    assert authenticator._is_google_oidc_configured() is True
    assert authenticator._is_st_user_logged_in() is True
    authenticator.logout_user()
    st_ok.logout.assert_called_once()
    assert "_auth_cached_user" not in st_ok.session_state

    # Placeholder e erro de secrets
    st_placeholder = _build_fake_st(
        secrets={"auth": {"google": {"client_id": "SEU_GOOGLE_CLIENT_ID"}}},
        user=SimpleNamespace(is_logged_in=False),
    )
    monkeypatch.setattr(authenticator, "st", st_placeholder)
    assert authenticator._is_google_oidc_configured() is False
    assert authenticator._is_st_user_logged_in() is False
    authenticator.logout_user()
    st_placeholder.rerun.assert_called_once()

    # Exceções nos helpers retornam False
    st_broken = MagicMock()
    st_broken.secrets.get.side_effect = RuntimeError("no secrets")
    type(st_broken).user = property(lambda self: (_ for _ in ()).throw(RuntimeError("no user")))
    monkeypatch.setattr(authenticator, "st", st_broken)
    assert authenticator._is_google_oidc_configured() is False
    assert authenticator._is_st_user_logged_in() is False


def test_authenticator_ensure_user_oidc_and_dev_and_login_screen(db_session, monkeypatch):
    from contextlib import contextmanager

    @contextmanager
    def fake_get_session():
        yield db_session

    monkeypatch.setattr(authenticator, "get_session", fake_get_session)

    # 1. OIDC login novo -> cacheado -> reutiliza cache
    st_oidc = _build_fake_st(
        user=SimpleNamespace(
            is_logged_in=True,
            email="oidc@techfix.local",
            name="OIDC User",
            sub="sub-123",
            picture="https://pic/1.png",
        ),
        session_state={},
    )
    monkeypatch.setattr(authenticator, "st", st_oidc)
    monkeypatch.setattr(authenticator, "get_settings", lambda: settings_mod.Settings(dev_auth_bypass=False))

    u1 = authenticator.ensure_authenticated_user()
    assert u1 is not None and u1.email == "oidc@techfix.local"
    u1_cached = authenticator.ensure_authenticated_user()
    assert u1_cached is u1

    # OIDC com usuário desativado -> mostra erro, botão logout e st.stop()
    u1.ativo = False
    db_session.flush()
    st_oidc.session_state.clear()
    st_oidc.button.return_value = True
    with pytest.raises(_StopCalled):
        authenticator.ensure_authenticated_user()
    st_oidc.error.assert_called_once()
    st_oidc.logout.assert_called_once()

    # 2. Dev bypass login novo -> cacheado -> erro de permissão
    st_dev = _build_fake_st(
        user=SimpleNamespace(is_logged_in=False),
        session_state={
            "dev_user_email": "dev@techfix.local",
            "dev_user_nome": "Dev Local",
            "dev_user_perfil": PerfilUsuario.ADMIN.value,
        },
    )
    monkeypatch.setattr(authenticator, "st", st_dev)
    monkeypatch.setattr(authenticator, "get_settings", lambda: settings_mod.Settings(dev_auth_bypass=True))

    u_dev = authenticator.ensure_authenticated_user()
    assert u_dev is not None and u_dev.perfil == PerfilUsuario.ADMIN.value
    assert authenticator.ensure_authenticated_user() is u_dev

    u_dev.ativo = False
    db_session.flush()
    st_dev.session_state.pop("_auth_cached_user")
    with pytest.raises(_StopCalled):
        authenticator.ensure_authenticated_user()
    assert "dev_user_email" not in st_dev.session_state

    # 3. Tela de login com OIDC pronto e botão clicado
    st_login_oidc = _build_fake_st(
        secrets={"auth": {"google": {"client_id": "real-id"}}},
        user=SimpleNamespace(is_logged_in=False),
        button_returns=True,
    )
    monkeypatch.setattr(authenticator, "st", st_login_oidc)
    monkeypatch.setattr(authenticator, "get_settings", lambda: settings_mod.Settings(dev_auth_bypass=False))
    assert authenticator.ensure_authenticated_user() is None
    st_login_oidc.login.assert_called_once_with("google")

    # 4. Tela de login sem OIDC + dev_bypass com envio do formulário
    st_login_dev = _build_fake_st(
        secrets={},
        user=SimpleNamespace(is_logged_in=False),
        form_submit=True,
    )
    monkeypatch.setattr(authenticator, "st", st_login_dev)
    monkeypatch.setattr(authenticator, "get_settings", lambda: settings_mod.Settings(dev_auth_bypass=True))
    assert authenticator.ensure_authenticated_user() is None
    assert st_login_dev.session_state["dev_user_email"] == "admin@techfix.local"
    st_login_dev.rerun.assert_called_once()


# ---------------------------------------------------------------------------
# src/models/ (reprs, properties, constraints)
# ---------------------------------------------------------------------------


def test_models_repr_properties_and_constraints(db_session, usuarios):
    u = usuarios["admin"]
    assert "Usuario" in repr(u)

    cli = Cliente(nome="Maria", documento="111.222.333-44")
    db_session.add(cli)
    db_session.flush()
    assert "Cliente" in repr(cli) and "Maria" in repr(cli)

    forn = Fornecedor(razao_social="Distribuidora XPTO")
    db_session.add(forn)
    db_session.flush()
    assert "Fornecedor" in repr(forn) and "Distribuidora XPTO" in repr(forn)

    eq_sem_sn = Equipamento(cliente_id=cli.id, tipo="Desktop", marca="HP", modelo="ProDesk")
    eq_com_sn = Equipamento(
        cliente_id=cli.id, tipo="Notebook", marca="Lenovo", modelo="T14", numero_serie="SN-999"
    )
    assert eq_sem_sn.descricao_curta == "Desktop HP ProDesk"
    assert eq_com_sn.descricao_curta == "Notebook Lenovo T14 (S/N: SN-999)"

    # valor_em_aberto clamped at 0.00
    titulo = TituloFinanceiro(
        tipo=TipoTituloFinanceiro.RECEBER.value,
        origem_modulo=OrigemModulo.MANUAL.value,
        categoria="Teste",
        descricao="Teste clamp",
        valor_original=Decimal("100.00"),
        valor_pago=Decimal("150.00"),
        data_emissao=date.today(),
        data_vencimento=date.today(),
        usuario_id=u.id,
    )
    assert titulo.valor_em_aberto == Decimal("0.00")

    # Constraint: preço negativo em Produto falha no banco
    cat = CategoriaProduto(nome="Restricao")
    db_session.add(cat)
    db_session.flush()
    db_session.add(
        Produto(
            sku="NEG-1",
            nome="Invalido",
            categoria_id=cat.id,
            preco_custo=Decimal("-1.00"),
            preco_venda=Decimal("10.00"),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Constraint: tempo_estimado_min <= 0 em Servico falha
    db_session.add(Servico(codigo="S-NEG", nome="Invalido", tempo_estimado_min=0))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
