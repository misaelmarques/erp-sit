from __future__ import annotations

from sqlalchemy.orm import Session

from src.config.settings import get_settings
from src.models.base import PerfilUsuario, utcnow
from src.models.usuarios import Usuario
from src.repositories.usuario_repo import UsuarioRepository
from src.services.exceptions import (
    EntidadeNaoEncontradaError,
    PermissaoError,
    RegraNegocioError,
)


def is_admin(user: Usuario) -> bool:
    return user.perfil == PerfilUsuario.ADMIN.value and user.ativo


def can_write(user: Usuario) -> bool:
    return (
        user.ativo
        and user.perfil in {PerfilUsuario.ADMIN.value, PerfilUsuario.OPERADOR.value}
    )


def require_active(user: Usuario) -> None:
    if not user.ativo:
        raise PermissaoError("Sua conta está desativada. Contate um administrador.")


def require_write(user: Usuario) -> None:
    require_active(user)
    if not can_write(user):
        raise PermissaoError(
            "Perfil VISUALIZADOR possui acesso somente leitura. Ação não permitida."
        )


def require_admin(user: Usuario) -> None:
    require_active(user)
    if not is_admin(user):
        raise PermissaoError(
            "Ação restrita a usuários com perfil ADMIN."
        )


def sync_authenticated_user(
    session: Session,
    *,
    email: str,
    nome: str,
    google_sub: str | None = None,
    foto_url: str | None = None,
    forced_perfil: str | None = None,
) -> Usuario:
    """Sincroniza o usuário autenticado via Google OIDC (ou dev local) na tabela `usuarios`."""
    normalized_email = email.strip().lower()
    repo = UsuarioRepository(session)
    settings = get_settings()

    usuario = repo.get_by_email(normalized_email)
    now = utcnow()

    if usuario is None:
        if forced_perfil:
            perfil = forced_perfil
        elif normalized_email in settings.admin_emails:
            perfil = PerfilUsuario.ADMIN.value
        else:
            perfil = PerfilUsuario.OPERADOR.value

        usuario = Usuario(
            email=normalized_email,
            nome=nome.strip() or normalized_email.split("@")[0],
            google_sub=google_sub,
            foto_url=foto_url,
            perfil=perfil,
            ativo=True,
            ultimo_login_em=now,
        )
        repo.add(usuario)
    else:
        if not usuario.ativo:
            raise PermissaoError(
                f"O acesso da conta {normalized_email} foi desativado pelo administrador."
            )
        if google_sub and not usuario.google_sub:
            usuario.google_sub = google_sub
        if foto_url:
            usuario.foto_url = foto_url
        if nome and nome.strip():
            usuario.nome = nome.strip()
        if normalized_email in settings.admin_emails and usuario.perfil != PerfilUsuario.ADMIN.value:
            usuario.perfil = PerfilUsuario.ADMIN.value
        usuario.ultimo_login_em = now
        session.flush()

    return usuario


def update_user_access(
    session: Session,
    *,
    actor: Usuario,
    target_user_id: int,
    perfil: str,
    ativo: bool,
) -> Usuario:
    require_admin(actor)
    if perfil not in {p.value for p in PerfilUsuario}:
        raise RegraNegocioError(f"Perfil inválido: {perfil}")

    repo = UsuarioRepository(session)
    target = repo.get_by_id(target_user_id)
    if target is None:
        raise EntidadeNaoEncontradaError("Usuário não encontrado.")

    if target.id == actor.id and (not ativo or perfil != PerfilUsuario.ADMIN.value):
        raise RegraNegocioError(
            "Você não pode remover o próprio perfil ADMIN ou desativar a própria conta."
        )

    target.perfil = perfil
    target.ativo = ativo
    session.flush()
    return target
