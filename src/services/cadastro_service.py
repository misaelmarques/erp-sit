from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from src.auth.permissions import require_admin, require_write
from src.models.base import TipoPessoa, TipoProduto
from src.models.cadastros import (
    CategoriaProduto,
    Cliente,
    Equipamento,
    Fornecedor,
    Produto,
    Servico,
)
from src.models.usuarios import Usuario
from src.repositories.cadastro_repo import CadastroRepository
from src.services.exceptions import (
    ConflitoError,
    EntidadeNaoEncontradaError,
    RegraNegocioError,
)


def _clean_opt(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


class CadastroService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = CadastroRepository(session)

    # ---------------- CLIENTES ----------------
    def criar_cliente(
        self,
        actor: Usuario,
        *,
        nome: str,
        tipo_pessoa: str = TipoPessoa.PF.value,
        documento: str | None = None,
        telefone: str | None = None,
        email: str | None = None,
        endereco: str | None = None,
        observacoes: str | None = None,
    ) -> Cliente:
        require_write(actor)
        nome_clean = nome.strip()
        if not nome_clean:
            raise RegraNegocioError("Nome do cliente é obrigatório.")

        doc_clean = _clean_opt(documento)
        if doc_clean and self.repo.get_cliente_by_documento(doc_clean):
            raise ConflitoError(f"Já existe um cliente cadastrado com o documento {doc_clean}.")

        cliente = Cliente(
            tipo_pessoa=tipo_pessoa,
            nome=nome_clean,
            documento=doc_clean,
            telefone=_clean_opt(telefone),
            email=_clean_opt(email),
            endereco=_clean_opt(endereco),
            observacoes=_clean_opt(observacoes),
            ativo=True,
            criado_por_id=actor.id,
        )
        return self.repo.add(cliente)

    def atualizar_cliente(
        self,
        actor: Usuario,
        cliente_id: int,
        *,
        nome: str,
        tipo_pessoa: str,
        documento: str | None = None,
        telefone: str | None = None,
        email: str | None = None,
        endereco: str | None = None,
        observacoes: str | None = None,
    ) -> Cliente:
        require_write(actor)
        cliente = self.repo.get_cliente(cliente_id)
        if cliente is None:
            raise EntidadeNaoEncontradaError("Cliente não encontrado.")
        nome_clean = nome.strip()
        if not nome_clean:
            raise RegraNegocioError("Nome do cliente é obrigatório.")

        doc_clean = _clean_opt(documento)
        if doc_clean:
            existente = self.repo.get_cliente_by_documento(doc_clean)
            if existente and existente.id != cliente.id:
                raise ConflitoError(f"Documento {doc_clean} já pertence a outro cliente.")

        cliente.tipo_pessoa = tipo_pessoa
        cliente.nome = nome_clean
        cliente.documento = doc_clean
        cliente.telefone = _clean_opt(telefone)
        cliente.email = _clean_opt(email)
        cliente.endereco = _clean_opt(endereco)
        cliente.observacoes = _clean_opt(observacoes)
        self.session.flush()
        return cliente

    def alterar_status_cliente(self, actor: Usuario, cliente_id: int, ativo: bool) -> Cliente:
        require_admin(actor)
        cliente = self.repo.get_cliente(cliente_id)
        if cliente is None:
            raise EntidadeNaoEncontradaError("Cliente não encontrado.")
        cliente.ativo = ativo
        self.session.flush()
        return cliente

    # ---------------- FORNECEDORES ----------------
    def criar_fornecedor(
        self,
        actor: Usuario,
        *,
        razao_social: str,
        nome_fantasia: str | None = None,
        cnpj: str | None = None,
        telefone: str | None = None,
        email: str | None = None,
        endereco: str | None = None,
        prazo_entrega_dias: int = 3,
    ) -> Fornecedor:
        require_write(actor)
        razao_clean = razao_social.strip()
        if not razao_clean:
            raise RegraNegocioError("Razão social do fornecedor é obrigatória.")
        if prazo_entrega_dias < 0:
            raise RegraNegocioError("Prazo de entrega não pode ser negativo.")

        cnpj_clean = _clean_opt(cnpj)
        if cnpj_clean and self.repo.get_fornecedor_by_cnpj(cnpj_clean):
            raise ConflitoError(f"Já existe fornecedor com o CNPJ {cnpj_clean}.")

        fornecedor = Fornecedor(
            razao_social=razao_clean,
            nome_fantasia=_clean_opt(nome_fantasia),
            cnpj=cnpj_clean,
            telefone=_clean_opt(telefone),
            email=_clean_opt(email),
            endereco=_clean_opt(endereco),
            prazo_entrega_dias=prazo_entrega_dias,
            ativo=True,
            criado_por_id=actor.id,
        )
        return self.repo.add(fornecedor)

    def atualizar_fornecedor(
        self,
        actor: Usuario,
        fornecedor_id: int,
        *,
        razao_social: str,
        nome_fantasia: str | None = None,
        cnpj: str | None = None,
        telefone: str | None = None,
        email: str | None = None,
        endereco: str | None = None,
        prazo_entrega_dias: int = 3,
    ) -> Fornecedor:
        require_write(actor)
        fornecedor = self.repo.get_fornecedor(fornecedor_id)
        if fornecedor is None:
            raise EntidadeNaoEncontradaError("Fornecedor não encontrado.")
        razao_clean = razao_social.strip()
        if not razao_clean:
            raise RegraNegocioError("Razão social do fornecedor é obrigatória.")
        if prazo_entrega_dias < 0:
            raise RegraNegocioError("Prazo de entrega não pode ser negativo.")

        cnpj_clean = _clean_opt(cnpj)
        if cnpj_clean:
            existente = self.repo.get_fornecedor_by_cnpj(cnpj_clean)
            if existente and existente.id != fornecedor.id:
                raise ConflitoError(f"CNPJ {cnpj_clean} já pertence a outro fornecedor.")

        fornecedor.razao_social = razao_clean
        fornecedor.nome_fantasia = _clean_opt(nome_fantasia)
        fornecedor.cnpj = cnpj_clean
        fornecedor.telefone = _clean_opt(telefone)
        fornecedor.email = _clean_opt(email)
        fornecedor.endereco = _clean_opt(endereco)
        fornecedor.prazo_entrega_dias = prazo_entrega_dias
        self.session.flush()
        return fornecedor

    def alterar_status_fornecedor(
        self, actor: Usuario, fornecedor_id: int, ativo: bool
    ) -> Fornecedor:
        require_admin(actor)
        fornecedor = self.repo.get_fornecedor(fornecedor_id)
        if fornecedor is None:
            raise EntidadeNaoEncontradaError("Fornecedor não encontrado.")
        fornecedor.ativo = ativo
        self.session.flush()
        return fornecedor

    # ---------------- EQUIPAMENTOS ----------------
    def criar_equipamento(
        self,
        actor: Usuario,
        *,
        cliente_id: int,
        tipo: str,
        marca: str,
        modelo: str,
        numero_serie: str | None = None,
        acessorios_padrao: str | None = None,
        observacoes: str | None = None,
    ) -> Equipamento:
        require_write(actor)
        if not self.repo.get_cliente(cliente_id):
            raise EntidadeNaoEncontradaError("Cliente informado não existe.")
        if not tipo.strip() or not marca.strip() or not modelo.strip():
            raise RegraNegocioError("Tipo, marca e modelo do equipamento são obrigatórios.")

        eq = Equipamento(
            cliente_id=cliente_id,
            tipo=tipo.strip(),
            marca=marca.strip(),
            modelo=modelo.strip(),
            numero_serie=_clean_opt(numero_serie),
            acessorios_padrao=_clean_opt(acessorios_padrao),
            observacoes=_clean_opt(observacoes),
            ativo=True,
        )
        return self.repo.add(eq)

    def atualizar_equipamento(
        self,
        actor: Usuario,
        equipamento_id: int,
        *,
        tipo: str,
        marca: str,
        modelo: str,
        numero_serie: str | None = None,
        acessorios_padrao: str | None = None,
        observacoes: str | None = None,
    ) -> Equipamento:
        require_write(actor)
        eq = self.repo.get_equipamento(equipamento_id)
        if eq is None:
            raise EntidadeNaoEncontradaError("Equipamento não encontrado.")
        tipo_clean = tipo.strip()
        marca_clean = marca.strip()
        modelo_clean = modelo.strip()
        if not tipo_clean or not marca_clean or not modelo_clean:
            raise RegraNegocioError("Tipo, marca e modelo do equipamento são obrigatórios.")

        eq.tipo = tipo_clean
        eq.marca = marca_clean
        eq.modelo = modelo_clean
        eq.numero_serie = _clean_opt(numero_serie)
        eq.acessorios_padrao = _clean_opt(acessorios_padrao)
        eq.observacoes = _clean_opt(observacoes)
        self.session.flush()
        return eq

    def alterar_status_equipamento(
        self, actor: Usuario, equipamento_id: int, ativo: bool
    ) -> Equipamento:
        require_admin(actor)
        eq = self.repo.get_equipamento(equipamento_id)
        if eq is None:
            raise EntidadeNaoEncontradaError("Equipamento não encontrado.")
        eq.ativo = ativo
        self.session.flush()
        return eq

    # ---------------- CATEGORIAS DE PRODUTO ----------------
    def criar_categoria(
        self, actor: Usuario, *, nome: str, descricao: str | None = None
    ) -> CategoriaProduto:
        require_write(actor)
        nome_clean = nome.strip()
        if not nome_clean:
            raise RegraNegocioError("Nome da categoria é obrigatório.")
        if self.repo.get_categoria_by_nome(nome_clean):
            raise ConflitoError(f"Categoria '{nome_clean}' já existe.")

        cat = CategoriaProduto(nome=nome_clean, descricao=_clean_opt(descricao), ativo=True)
        return self.repo.add(cat)

    def atualizar_categoria(
        self,
        actor: Usuario,
        categoria_id: int,
        *,
        nome: str,
        descricao: str | None = None,
    ) -> CategoriaProduto:
        require_write(actor)
        cat = self.repo.get_categoria(categoria_id)
        if cat is None:
            raise EntidadeNaoEncontradaError("Categoria não encontrada.")
        nome_clean = nome.strip()
        if not nome_clean:
            raise RegraNegocioError("Nome da categoria é obrigatório.")
        existente = self.repo.get_categoria_by_nome(nome_clean)
        if existente and existente.id != cat.id:
            raise ConflitoError(f"Categoria '{nome_clean}' já existe.")

        cat.nome = nome_clean
        cat.descricao = _clean_opt(descricao)
        self.session.flush()
        return cat

    def alterar_status_categoria(
        self, actor: Usuario, categoria_id: int, ativo: bool
    ) -> CategoriaProduto:
        require_admin(actor)
        cat = self.repo.get_categoria(categoria_id)
        if cat is None:
            raise EntidadeNaoEncontradaError("Categoria não encontrada.")
        cat.ativo = ativo
        self.session.flush()
        return cat

    # ---------------- PRODUTOS ----------------
    def criar_produto(
        self,
        actor: Usuario,
        *,
        sku: str,
        nome: str,
        categoria_id: int,
        tipo: str = TipoProduto.PECA.value,
        unidade: str = "UN",
        preco_custo: Decimal = Decimal("0.00"),
        preco_venda: Decimal = Decimal("0.00"),
        estoque_minimo: int = 2,
        localizacao: str | None = None,
    ) -> Produto:
        require_write(actor)
        sku_clean = sku.strip().upper()
        nome_clean = nome.strip()
        if not sku_clean or not nome_clean:
            raise RegraNegocioError("SKU e nome do produto são obrigatórios.")
        if self.repo.get_produto_by_sku(sku_clean):
            raise ConflitoError(f"Já existe produto com o SKU {sku_clean}.")
        if not self.repo.get_categoria(categoria_id):
            raise EntidadeNaoEncontradaError("Categoria selecionada não existe.")
        if preco_custo < 0 or preco_venda < 0:
            raise RegraNegocioError("Preços não podem ser negativos.")
        if estoque_minimo < 0:
            raise RegraNegocioError("Estoque mínimo não pode ser negativo.")

        produto = Produto(
            sku=sku_clean,
            nome=nome_clean,
            categoria_id=categoria_id,
            tipo=tipo,
            unidade=unidade.strip().upper() or "UN",
            preco_custo=Decimal(preco_custo),
            preco_venda=Decimal(preco_venda),
            estoque_atual=0,  # Saldo inicial sempre entra via Compra ou Ajuste de Inventário
            estoque_minimo=estoque_minimo,
            localizacao=_clean_opt(localizacao),
            ativo=True,
        )
        return self.repo.add(produto)

    def atualizar_produto(
        self,
        actor: Usuario,
        produto_id: int,
        *,
        nome: str,
        categoria_id: int,
        tipo: str,
        unidade: str,
        preco_custo: Decimal,
        preco_venda: Decimal,
        estoque_minimo: int,
        localizacao: str | None = None,
    ) -> Produto:
        require_write(actor)
        produto = self.repo.get_produto(produto_id)
        if produto is None:
            raise EntidadeNaoEncontradaError("Produto não encontrado.")
        nome_clean = nome.strip()
        if not nome_clean:
            raise RegraNegocioError("Nome do produto é obrigatório.")
        if not self.repo.get_categoria(categoria_id):
            raise EntidadeNaoEncontradaError("Categoria selecionada não existe.")
        if preco_custo < 0 or preco_venda < 0 or estoque_minimo < 0:
            raise RegraNegocioError("Preços e estoque mínimo não podem ser negativos.")

        produto.nome = nome_clean
        produto.categoria_id = categoria_id
        produto.tipo = tipo
        produto.unidade = unidade.strip().upper() or "UN"
        produto.preco_custo = Decimal(preco_custo)
        produto.preco_venda = Decimal(preco_venda)
        produto.estoque_minimo = estoque_minimo
        produto.localizacao = _clean_opt(localizacao)
        self.session.flush()
        return produto

    def alterar_status_produto(self, actor: Usuario, produto_id: int, ativo: bool) -> Produto:
        require_admin(actor)
        produto = self.repo.get_produto(produto_id)
        if produto is None:
            raise EntidadeNaoEncontradaError("Produto não encontrado.")
        produto.ativo = ativo
        self.session.flush()
        return produto

    # ---------------- SERVIÇOS ----------------
    def criar_servico(
        self,
        actor: Usuario,
        *,
        codigo: str,
        nome: str,
        categoria: str = "Hardware",
        preco_padrao: Decimal = Decimal("0.00"),
        tempo_estimado_min: int = 60,
    ) -> Servico:
        require_write(actor)
        cod_clean = codigo.strip().upper()
        if not cod_clean or not nome.strip():
            raise RegraNegocioError("Código e nome do serviço são obrigatórios.")
        if self.repo.get_servico_by_codigo(cod_clean):
            raise ConflitoError(f"Já existe serviço com o código {cod_clean}.")
        if preco_padrao < 0:
            raise RegraNegocioError("Preço padrão não pode ser negativo.")
        if tempo_estimado_min <= 0:
            raise RegraNegocioError("Tempo estimado deve ser maior que zero.")

        srv = Servico(
            codigo=cod_clean,
            nome=nome.strip(),
            categoria=categoria.strip() or "Hardware",
            preco_padrao=Decimal(preco_padrao),
            tempo_estimado_min=tempo_estimado_min,
            ativo=True,
        )
        return self.repo.add(srv)

    def atualizar_servico(
        self,
        actor: Usuario,
        servico_id: int,
        *,
        nome: str,
        categoria: str,
        preco_padrao: Decimal,
        tempo_estimado_min: int,
    ) -> Servico:
        require_write(actor)
        srv = self.repo.get_servico(servico_id)
        if srv is None:
            raise EntidadeNaoEncontradaError("Serviço não encontrado.")
        nome_clean = nome.strip()
        if not nome_clean:
            raise RegraNegocioError("Nome do serviço é obrigatório.")
        if preco_padrao < 0 or tempo_estimado_min <= 0:
            raise RegraNegocioError("Preço deve ser >= 0 e tempo estimado > 0.")

        srv.nome = nome_clean
        srv.categoria = categoria.strip() or "Hardware"
        srv.preco_padrao = Decimal(preco_padrao)
        srv.tempo_estimado_min = tempo_estimado_min
        self.session.flush()
        return srv

    def alterar_status_servico(self, actor: Usuario, servico_id: int, ativo: bool) -> Servico:
        require_admin(actor)
        srv = self.repo.get_servico(servico_id)
        if srv is None:
            raise EntidadeNaoEncontradaError("Serviço não encontrado.")
        srv.ativo = ativo
        self.session.flush()
        return srv
