from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from src.models import (
    Compra,
    ContaFinanceira,
    FormaPagamento,
    MovimentacaoFinanceira,
    OrdemServico,
    OrigemModulo,
    PrioridadeOS,
    StatusCompra,
    StatusOS,
    StatusTituloFinanceiro,
    StatusVenda,
    TipoContaFinanceira,
    TipoMovimentacaoEstoque,
    TipoMovimentacaoFinanceira,
    TipoTituloFinanceiro,
    TipoVenda,
    Venda,
)
from src.repositories.cadastro_repo import CadastroRepository
from src.repositories.compra_repo import CompraRepository
from src.repositories.estoque_repo import EstoqueRepository
from src.repositories.financeiro_repo import FinanceiroRepository
from src.repositories.os_repo import OSRepository
from src.repositories.usuario_repo import UsuarioRepository
from src.repositories.venda_repo import VendaRepository
from src.services.cadastro_service import CadastroService
from src.services.compra_service import CompraService
from src.services.estoque_service import EstoqueService
from src.services.financeiro_service import FinanceiroService
from src.services.os_service import OSService
from src.services.venda_service import VendaService


def test_cadastro_repository_queries_and_filters(db_session, usuarios):
    admin = usuarios["admin"]
    cad = CadastroService(db_session)
    repo = CadastroRepository(db_session)

    # Clientes
    c1 = cad.criar_cliente(admin, nome="Ana Costa", documento="111.111.111-11", telefone="81999990001")
    c2 = cad.criar_cliente(admin, nome="Bruno Lima", documento="222.222.222-22", telefone="81988880002")
    cad.alterar_status_cliente(admin, c2.id, False)

    assert repo.get_cliente(c1.id).id == c1.id
    assert repo.get_cliente_by_documento("111.111.111-11").id == c1.id
    assert len(repo.list_clientes(only_active=True)) == 1
    assert len(repo.list_clientes(only_active=False)) == 2
    assert [c.id for c in repo.list_clientes(search="Ana")] == [c1.id]
    assert [c.id for c in repo.list_clientes(only_active=False, search="222.222")] == [c2.id]
    assert [c.id for c in repo.list_clientes(search="999990001")] == [c1.id]

    # Fornecedores
    f1 = cad.criar_fornecedor(admin, razao_social="Alpha Tech LTDA", nome_fantasia="Alpha", cnpj="11.111.111/0001-11")
    f2 = cad.criar_fornecedor(admin, razao_social="Beta Parts SA", nome_fantasia="Beta", cnpj="22.222.222/0001-22")
    f2.ativo = False
    db_session.flush()

    assert repo.get_fornecedor(f1.id).id == f1.id
    assert repo.get_fornecedor_by_cnpj("11.111.111/0001-11").id == f1.id
    assert len(repo.list_fornecedores(only_active=True)) == 1
    assert len(repo.list_fornecedores(only_active=False)) == 2
    assert [f.id for f in repo.list_fornecedores(search="Alpha")] == [f1.id]
    assert [f.id for f in repo.list_fornecedores(only_active=False, search="22.222")] == [f2.id]

    # Equipamentos
    e1 = cad.criar_equipamento(admin, cliente_id=c1.id, tipo="Notebook", marca="Dell", modelo="XPS")
    e2 = cad.criar_equipamento(admin, cliente_id=c2.id, tipo="Desktop", marca="HP", modelo="G5")
    e2.ativo = False
    db_session.flush()

    assert repo.get_equipamento(e1.id).cliente.id == c1.id
    assert len(repo.list_equipamentos(only_active=True)) == 1
    assert len(repo.list_equipamentos(only_active=False)) == 2
    assert [e.id for e in repo.list_equipamentos(cliente_id=c1.id)] == [e1.id]

    # Categorias
    cat1 = cad.criar_categoria(admin, nome="Armazenamento")
    cat2 = cad.criar_categoria(admin, nome="Fontes")
    cat2.ativo = False
    db_session.flush()

    assert repo.get_categoria(cat1.id).id == cat1.id
    assert repo.get_categoria_by_nome("armazenamento").id == cat1.id
    assert len(repo.list_categorias(only_active=True)) == 1
    assert len(repo.list_categorias(only_active=False)) == 2

    # Produtos (incluindo abaixo_minimo e search por localizacao/sku/nome)
    p1 = cad.criar_produto(
        admin,
        sku="SSD-1TB",
        nome="SSD NVMe 1TB",
        categoria_id=cat1.id,
        estoque_minimo=5,
        localizacao="Prateleira A1",
    )
    p2 = cad.criar_produto(
        admin,
        sku="FNT-500",
        nome="Fonte 500W",
        categoria_id=cat2.id,
        estoque_minimo=1,
        localizacao="Prateleira B2",
    )
    p2.estoque_atual = 10
    p2.ativo = False
    db_session.flush()

    assert repo.get_produto(p1.id).categoria.id == cat1.id
    assert repo.get_produto_by_sku("ssd-1tb").id == p1.id
    assert len(repo.list_produtos(only_active=True)) == 1
    assert len(repo.list_produtos(only_active=False)) == 2
    assert [p.id for p in repo.list_produtos(categoria_id=cat1.id)] == [p1.id]
    assert [p.id for p in repo.list_produtos(only_active=False, abaixo_minimo=True)] == [p1.id]
    assert [p.id for p in repo.list_produtos(search="Prateleira A1")] == [p1.id]

    # Serviços
    s1 = cad.criar_servico(admin, codigo="SRV-01", nome="Formatação", categoria="Software")
    s2 = cad.criar_servico(admin, codigo="SRV-02", nome="Troca Tela", categoria="Hardware")
    s2.ativo = False
    db_session.flush()

    assert repo.get_servico(s1.id).id == s1.id
    assert repo.get_servico_by_codigo("srv-01").id == s1.id
    assert len(repo.list_servicos(only_active=True)) == 1
    assert len(repo.list_servicos(only_active=False)) == 2
    assert [s.id for s in repo.list_servicos(search="Software")] == [s1.id]


def test_usuario_repository(db_session, usuarios):
    repo = UsuarioRepository(db_session)
    usuarios["viewer"].ativo = False
    db_session.flush()

    assert repo.get_by_id(usuarios["admin"].id).email == "admin@test.local"
    assert repo.get_by_email("  OPERADOR@TEST.LOCAL ").id == usuarios["operador"].id
    assert len(repo.list_all(only_active=False)) == 3
    assert len(repo.list_all(only_active=True)) == 2


def test_compra_os_venda_and_estoque_repositories(db_session, usuarios):
    admin = usuarios["admin"]
    cad = CadastroService(db_session)
    cmp_svc = CompraService(db_session)
    est_svc = EstoqueService(db_session)
    os_svc = OSService(db_session)
    vnd_svc = VendaService(db_session)

    cli = cad.criar_cliente(admin, nome="Cliente Repo")
    eq = cad.criar_equipamento(admin, cliente_id=cli.id, tipo="Notebook", marca="Acer", modelo="Aspire")
    forn = cad.criar_fornecedor(admin, razao_social="Fornecedor Repo")
    cat = cad.criar_categoria(admin, nome="Peças Repo")
    prod = cad.criar_produto(admin, sku="RP-01", nome="Peça Repo", categoria_id=cat.id, preco_venda=Decimal("50.00"))

    # CompraRepository filters + proximo_numero collision skip
    cmp_repo = CompraRepository(db_session)
    c1 = cmp_svc.criar_compra(
        admin,
        fornecedor_id=forn.id,
        itens=[{"produto_id": prod.id, "quantidade": 5, "custo_unitario": Decimal("20.00")}],
        receber_agora=True,
    )
    assert len(cmp_repo.list_compras(status=StatusCompra.RECEBIDA.value, fornecedor_id=forn.id)) == 1
    # Força colisão para exercitar o while de proximo_numero
    year = date.today().year
    manual_c = Compra(
        numero=f"CMP-{year}-0003",
        fornecedor_id=forn.id,
        data_compra=date.today(),
        usuario_id=admin.id,
    )
    cmp_repo.add(manual_c)
    assert cmp_repo.proximo_numero(year) == f"CMP-{year}-0004"

    # EstoqueRepository filters (tipo, origem_modulo, data_inicio, data_fim)
    est_repo = EstoqueRepository(db_session)
    est_svc.ajustar_inventario(admin, produto_id=prod.id, nova_quantidade=8, motivo="Contagem")
    now = datetime.now(timezone.utc)
    movs = est_repo.list_movimentacoes(
        produto_id=prod.id,
        tipo=TipoMovimentacaoEstoque.AJUSTE_ENTRADA.value,
        origem_modulo=OrigemModulo.ESTOQUE.value,
        data_inicio=now - timedelta(hours=1),
        data_fim=now + timedelta(hours=1),
    )
    assert len(movs) == 1

    # OSRepository filters + proximo_numero collision skip
    os_repo = OSRepository(db_session)
    os1 = os_svc.abrir_os(
        admin,
        cliente_id=cli.id,
        equipamento_id=eq.id,
        defeito_relatado="Não liga",
        prioridade=PrioridadeOS.ALTA.value,
    )
    assert len(os_repo.list_os(status=StatusOS.ABERTA.value, prioridade=PrioridadeOS.ALTA.value, cliente_id=cli.id)) == 1
    manual_os = OrdemServico(
        numero=f"OS-{year}-0003",
        cliente_id=cli.id,
        equipamento_id=eq.id,
        defeito_relatado="Teste",
        criado_por_id=admin.id,
    )
    os_repo.add(manual_os)
    assert os_repo.proximo_numero(year) == f"OS-{year}-0004"

    # VendaRepository filters + get_venda_by_os + proximo_numero collision skip
    vnd_repo = VendaRepository(db_session)
    v1 = vnd_svc.criar_venda_direta(
        admin,
        cliente_id=cli.id,
        itens=[{"produto_id": prod.id, "quantidade": 1}],
        faturar_agora=False,
    )
    assert vnd_repo.get_venda_by_os(os1.id) is None
    assert len(vnd_repo.list_vendas(status=StatusVenda.ORCAMENTO.value, tipo=TipoVenda.VENDA_DIRETA.value, cliente_id=cli.id)) == 1
    manual_v = Venda(
        numero=f"VND-{year}-0003",
        cliente_id=cli.id,
        usuario_id=admin.id,
    )
    vnd_repo.add(manual_v)
    assert vnd_repo.proximo_numero(year) == f"VND-{year}-0004"


def test_financeiro_repository_filters_and_saldos(db_session, usuarios):
    admin = usuarios["admin"]
    cad = CadastroService(db_session)
    fin_svc = FinanceiroService(db_session)
    fin_repo = FinanceiroRepository(db_session)

    cli = cad.criar_cliente(admin, nome="Cliente Fin Repo")
    contas = fin_svc.garantir_contas_padrao()
    c_caixa, c_banco = contas[0], contas[1]
    c_caixa.saldo_inicial = Decimal("100.00")
    c_extra = fin_repo.add(
        ContaFinanceira(
            nome="Conta Inativa",
            tipo=TipoContaFinanceira.BANCO.value,
            saldo_inicial=Decimal("50.00"),
            ativo=False,
        )
    )

    assert fin_repo.get_conta(c_caixa.id).id == c_caixa.id
    assert fin_repo.get_conta_by_nome("caixa balcão").id == c_caixa.id
    assert len(fin_repo.list_contas(only_active=True)) == 2
    assert len(fin_repo.list_contas(only_active=False)) == 3

    hoje = date.today()
    t_rec = fin_svc.criar_titulo_manual(
        admin,
        tipo=TipoTituloFinanceiro.RECEBER,
        categoria="Serviço",
        descricao="Recebimento teste",
        valor=Decimal("200.00"),
        data_vencimento=hoje,
        cliente_id=cli.id,
    )[0]
    t_pag = fin_svc.criar_titulo_manual(
        admin,
        tipo=TipoTituloFinanceiro.PAGAR,
        categoria="Aluguel",
        descricao="Pagamento teste",
        valor=Decimal("80.00"),
        data_vencimento=hoje + timedelta(days=5),
    )[0]

    mov_in = fin_svc.registrar_baixa(
        admin,
        titulo_id=t_rec.id,
        valor=Decimal("200.00"),
        conta_financeira_id=c_caixa.id,
        forma_pagamento=FormaPagamento.PIX.value,
    )
    mov_out = fin_svc.registrar_baixa(
        admin,
        titulo_id=t_pag.id,
        valor=Decimal("80.00"),
        conta_financeira_id=c_caixa.id,
        forma_pagamento=FormaPagamento.DINHEIRO.value,
    )
    # Movimentação na conta inativa (para exercitar branch `conta_id not in saldos`)
    fin_repo.add(
        MovimentacaoFinanceira(
            conta_financeira_id=c_extra.id,
            tipo=TipoMovimentacaoFinanceira.ENTRADA.value,
            categoria="Outros",
            descricao="Mov conta ignorada",
            valor=Decimal("10.00"),
            forma_pagamento=FormaPagamento.PIX.value,
            usuario_id=admin.id,
        )
    )

    # list_titulos com todos os filtros
    titulos_filtrados = fin_repo.list_titulos(
        tipo=TipoTituloFinanceiro.RECEBER.value,
        status=StatusTituloFinanceiro.LIQUIDADO.value,
        origem_modulo=OrigemModulo.MANUAL.value,
        cliente_id=cli.id,
        vencimento_inicio=hoje - timedelta(days=1),
        vencimento_fim=hoje + timedelta(days=1),
    )
    assert [t.id for t in titulos_filtrados] == [t_rec.id]

    # list_movimentacoes com todos os filtros
    now = datetime.now(timezone.utc)
    movs_filtradas = fin_repo.list_movimentacoes(
        conta_id=c_caixa.id,
        tipo=TipoMovimentacaoFinanceira.ENTRADA.value,
        conciliado=False,
        data_inicio=now - timedelta(hours=1),
        data_fim=now + timedelta(hours=1),
    )
    assert [m.id for m in movs_filtradas] == [mov_in.id]

    # calcular_saldo_conta e calcular_saldos_por_conta
    # Saldo esperado c_caixa = 100 + 200 - 80 = 220.00
    assert fin_repo.calcular_saldo_conta(c_caixa) == Decimal("220.00")
    saldos = fin_repo.calcular_saldos_por_conta([c_caixa, c_banco])
    assert saldos[c_caixa.id] == Decimal("220.00")
    assert saldos[c_banco.id] == Decimal("15000.00")
    assert c_extra.id not in saldos
