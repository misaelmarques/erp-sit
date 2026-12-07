from __future__ import annotations

from decimal import Decimal

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from src.models.operacional import OrdemServico
from src.models.vendas import Venda

_NEXT_LINE = {"new_x": XPos.LMARGIN, "new_y": YPos.NEXT}


def _safe(text: str | None) -> str:
    """Converte caracteres fora de Latin-1 com segurança para a fonte padrão Helvetica do fpdf2."""
    if not text:
        return "-"
    replacements = {
        "—": "-",
        "–": "-",
        "“": '"',
        "”": '"',
        "’": "'",
        "‘": "'",
        "•": "*",
    }
    out = str(text)
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out.encode("latin-1", errors="replace").decode("latin-1")


def _brl(val: Decimal | float | int | None) -> str:
    num = float(val or 0)
    return "R$ " + f"{num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _novo_pdf(titulo: str, subtitulo: str) -> FPDF:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _safe("TechFix ERP - Assistencia Tecnica de Informatica e Eletronicos"), **_NEXT_LINE)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _safe(titulo), **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 6, _safe(subtitulo), **_NEXT_LINE)
    pdf.ln(3)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(4)
    return pdf


def gerar_pdf_venda(venda: Venda) -> bytes:
    dt_str = (
        venda.faturada_em.strftime("%d/%m/%Y %H:%M")
        if venda.faturada_em
        else venda.criado_em.strftime("%d/%m/%Y %H:%M")
    )
    pdf = _novo_pdf(
        f"COMPROVANTE DE {'ORCAMENTO' if venda.status == 'ORCAMENTO' else 'VENDA'} - {venda.numero}",
        f"Data: {dt_str} | Status: {venda.status} | Tipo: {venda.tipo}",
    )

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, _safe("Dados do Cliente"), **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 10)
    cli = venda.cliente
    pdf.cell(0, 6, _safe(f"Nome: {cli.nome if cli else '-'}"), **_NEXT_LINE)
    if cli and cli.documento:
        pdf.cell(0, 6, _safe(f"CPF/CNPJ: {cli.documento}"), **_NEXT_LINE)
    if cli and cli.telefone:
        pdf.cell(0, 6, _safe(f"Telefone: {cli.telefone}"), **_NEXT_LINE)
    if venda.ordem_servico:
        pdf.cell(
            0,
            6,
            _safe(f"Ordem de Servico vinculada: {venda.ordem_servico.numero}"),
            **_NEXT_LINE,
        )

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(105, 7, _safe("Item / Descricao"), border=1)
    pdf.cell(20, 7, "Qtd", border=1, align="C")
    pdf.cell(32, 7, "Vlr Unit.", border=1, align="R")
    pdf.cell(33, 7, "Subtotal", border=1, align="R", **_NEXT_LINE)

    pdf.set_font("Helvetica", "", 9)
    for it in venda.itens:
        pdf.cell(105, 7, _safe(it.descricao[:55]), border=1)
        pdf.cell(20, 7, str(it.quantidade), border=1, align="C")
        pdf.cell(32, 7, _brl(it.valor_unitario), border=1, align="R")
        pdf.cell(33, 7, _brl(it.subtotal), border=1, align="R", **_NEXT_LINE)

    pdf.ln(4)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(157, 6, "Subtotal:", align="R")
    pdf.cell(33, 6, _brl(venda.subtotal), align="R", **_NEXT_LINE)
    pdf.cell(157, 6, "Desconto:", align="R")
    pdf.cell(33, 6, _brl(venda.desconto), align="R", **_NEXT_LINE)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(157, 8, "TOTAL:", align="R")
    pdf.cell(33, 8, _brl(venda.valor_total), align="R", **_NEXT_LINE)

    pdf.ln(3)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(
        0,
        6,
        _safe(f"Forma de Pagamento: {venda.forma_pagamento} ({venda.parcelas}x)"),
        **_NEXT_LINE,
    )
    if venda.observacoes:
        pdf.multi_cell(0, 5, _safe(f"Observacoes: {venda.observacoes}"), **_NEXT_LINE)

    pdf.ln(8)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(
        0,
        5,
        _safe("Documento gerado eletronicamente pelo TechFix ERP."),
        align="C",
        **_NEXT_LINE,
    )
    return bytes(pdf.output())


def gerar_pdf_os(os_obj: OrdemServico) -> bytes:
    dt_ab = os_obj.aberta_em.strftime("%d/%m/%Y %H:%M")
    pdf = _novo_pdf(
        f"ORDEM DE SERVICO - {os_obj.numero}",
        f"Abertura: {dt_ab} | Status: {os_obj.status} | Prioridade: {os_obj.prioridade}",
    )

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, _safe("Cliente e Equipamento"), **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _safe(f"Cliente: {os_obj.cliente.nome if os_obj.cliente else '-'}"), **_NEXT_LINE)
    pdf.cell(
        0,
        6,
        _safe(f"Equipamento: {os_obj.equipamento.descricao_curta if os_obj.equipamento else '-'}"),
        **_NEXT_LINE,
    )
    pdf.cell(
        0,
        6,
        _safe(f"Tecnico Responsavel: {os_obj.tecnico.nome if os_obj.tecnico else '-'}"),
        **_NEXT_LINE,
    )

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, _safe("Relato e Diagnostico"), **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 9)
    pdf.multi_cell(0, 5, _safe(f"Defeito relatado: {os_obj.defeito_relatado}"), **_NEXT_LINE)
    if os_obj.diagnostico_tecnico:
        pdf.multi_cell(
            0, 5, _safe(f"Diagnostico tecnico: {os_obj.diagnostico_tecnico}"), **_NEXT_LINE
        )
    if os_obj.solucao_aplicada:
        pdf.multi_cell(
            0, 5, _safe(f"Solucao aplicada: {os_obj.solucao_aplicada}"), **_NEXT_LINE
        )

    if os_obj.servicos:
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, _safe("Servicos Executados"), **_NEXT_LINE)
        pdf.set_font("Helvetica", "", 9)
        for s in os_obj.servicos:
            pdf.cell(
                0,
                6,
                _safe(
                    f"- {s.servico.nome if s.servico else s.servico_id} (Qtd {s.quantidade}) = {_brl(s.subtotal)}"
                ),
                **_NEXT_LINE,
            )

    if os_obj.pecas:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, _safe("Pecas Utilizadas"), **_NEXT_LINE)
        pdf.set_font("Helvetica", "", 9)
        for p in os_obj.pecas:
            pdf.cell(
                0,
                6,
                _safe(
                    f"- {p.produto.sku} {p.produto.nome} (Qtd {p.quantidade}) = {_brl(p.subtotal)}"
                ),
                **_NEXT_LINE,
            )

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(
        0,
        7,
        _safe(
            f"Servicos: {_brl(os_obj.valor_servicos)} | Pecas: {_brl(os_obj.valor_pecas)} | "
            f"Desconto: {_brl(os_obj.desconto)} | TOTAL: {_brl(os_obj.valor_total)}"
        ),
        **_NEXT_LINE,
    )

    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(
        0,
        5,
        _safe("Documento gerado eletronicamente pelo TechFix ERP."),
        align="C",
        **_NEXT_LINE,
    )
    return bytes(pdf.output())
