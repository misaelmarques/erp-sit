from __future__ import annotations


class DomainError(Exception):
    """Erro base de regra de negócio do TechFix ERP."""


class PermissaoError(DomainError):
    """Usuário não possui permissão para executar a ação solicitada."""


class EntidadeNaoEncontradaError(DomainError):
    """Registro solicitado não foi encontrado."""


class RegraNegocioError(DomainError):
    """Violação de regra de negócio do domínio."""


class EstoqueInsuficienteError(RegraNegocioError):
    """Saldo disponível em estoque é menor que a quantidade solicitada."""


class ConflitoError(DomainError):
    """Violação de unicidade ou estado conflitante."""
