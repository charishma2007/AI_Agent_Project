"""Luxury branded PDF generation for RK Fashion World documents using ReportLab."""

from pathlib import Path
from typing import Any, Dict, List
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import get_settings

NAVY = colors.HexColor("#14213D")
GOLD = colors.HexColor("#C9A66B")
IVORY = colors.HexColor("#FAF9F6")
BEIGE = colors.HexColor("#E8DFD3")
CHARCOAL = colors.HexColor("#222222")
MUTED = colors.HexColor("#5C6470")


def _format_inr(amount: float) -> str:
    return f"Rs. {amount:,.2f}"


def _build_pdf(filename: str, doc_title: str, doc_number: str, meta_rows: List[List[str]],
               table_headers: List[str], table_rows: List[List[str]],
               summary_rows: List[List[str]], footer_note: str = "") -> str:
    settings = get_settings()
    output_path = settings.pdfs_dir / filename
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    brand_style = ParagraphStyle(
        "Brand",
        parent=styles["Heading1"],
        fontName="Times-Bold",
        fontSize=20,
        textColor=NAVY,
        spaceAfter=2,
    )
    tagline_style = ParagraphStyle(
        "Tagline",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        textColor=GOLD,
        spaceAfter=8,
    )
    heading_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        textColor=NAVY,
        spaceAfter=6,
    )
    normal_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        textColor=CHARCOAL,
        leading=13,
    )
    muted_style = ParagraphStyle(
        "Muted",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        textColor=MUTED,
        leading=12,
    )

    elements: List[Any] = [
        Paragraph("RK FASHION WORLD", brand_style),
        Paragraph("You Command. AI Executes. | Autonomous Business Operations", tagline_style),
        Paragraph(f"{escape(doc_title)} — {escape(doc_number)}", heading_style),
        Spacer(1, 4),
    ]

    if meta_rows:
        meta_table = Table(
            [[Paragraph(f"<b>{escape(k)}</b>", normal_style), Paragraph(escape(str(v)), normal_style)] for k, v in meta_rows],
            colWidths=[48 * mm, 128 * mm],
        )
        meta_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), IVORY),
                ("BOX", (0, 0), (-1, -1), 0.5, BEIGE),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, BEIGE),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ])
        )
        elements.extend([meta_table, Spacer(1, 10)])

    if table_headers and table_rows:
        data = [[Paragraph(f"<b>{escape(h)}</b>", ParagraphStyle("TH", parent=normal_style, textColor=colors.white)) for h in table_headers]]
        for row in table_rows:
            data.append([Paragraph(escape(str(cell)), normal_style) for cell in row])
        col_count = len(table_headers)
        available_width = 176 * mm
        col_widths = [available_width / col_count] * col_count
        if col_count == 5:
            col_widths = [58 * mm, 32 * mm, 22 * mm, 32 * mm, 32 * mm]
        elif col_count == 4:
            col_widths = [72 * mm, 30 * mm, 37 * mm, 37 * mm]
        items_table = Table(data, colWidths=col_widths, repeatRows=1)
        items_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, IVORY]),
                ("BOX", (0, 0), (-1, -1), 0.5, BEIGE),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, BEIGE),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        elements.extend([items_table, Spacer(1, 10)])

    if summary_rows:
        sum_table = Table(
            [[Paragraph(f"<b>{escape(k)}</b>", normal_style), Paragraph(escape(str(v)), normal_style)] for k, v in summary_rows],
            colWidths=[116 * mm, 60 * mm],
        )
        sum_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), BEIGE),
                ("BOX", (0, 0), (-1, -1), 0.6, GOLD),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, GOLD),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ])
        )
        elements.extend([sum_table, Spacer(1, 12)])

    if footer_note:
        elements.append(Paragraph(escape(footer_note), muted_style))

    doc.build(elements)
    return f"/pdfs/{filename}"


def generate_quotation_pdf(quotation: Any) -> str:
    filename = f"{quotation.quotation_number}.pdf"
    meta = [
        ["Customer", f"{quotation.customer.name}" + (f" ({quotation.customer.business_name})" if quotation.customer.business_name else "")],
        ["Order Type", quotation.order_type.title()],
        ["Status", quotation.status],
        ["Created Date", quotation.created_at.strftime("%d %b %Y, %I:%M %p")],
        ["Valid Until", quotation.valid_until.strftime("%d %b %Y") if quotation.valid_until else "14 Days from Issue"],
    ]
    if quotation.has_stock_warning and quotation.stock_warning_notes:
        meta.append(["Stock Notice", quotation.stock_warning_notes])

    headers = ["Product & Variant", "SKU", "Qty", "Unit Price", "Line Total"]
    rows = [
        [
            f"{item.product_name} ({item.size}, {item.color})",
            item.sku,
            str(item.quantity),
            _format_inr(item.unit_price),
            _format_inr(item.line_total),
        ]
        for item in quotation.items
    ]
    summary = [
        ["Subtotal", _format_inr(quotation.subtotal)],
        [f"Bulk Discount ({quotation.discount_percent:.0f}%)", f"- {_format_inr(quotation.discount_amount)}"],
        ["Final Quotation Total", _format_inr(quotation.total_amount)],
    ]
    return _build_pdf(
        filename,
        "QUOTATION",
        quotation.quotation_number,
        meta,
        headers,
        rows,
        summary,
        "Generated by RK Fashion World AI Business Agent. This quotation does not deduct inventory until converted to a confirmed order.",
    )


def generate_invoice_pdf(invoice: Any) -> str:
    order = invoice.order
    filename = f"{invoice.invoice_number}.pdf"
    meta = [
        ["Order Reference", order.order_number],
        ["Customer", f"{invoice.customer.name}" + (f" ({invoice.customer.business_name})" if invoice.customer.business_name else "")],
        ["Contact", invoice.customer.phone or "N/A"],
        ["Order Mode", order.order_type.title()],
        ["Order Status", order.status],
        ["Payment Status", order.payment_status],
        ["Issued Date", invoice.issued_at.strftime("%d %b %Y, %I:%M %p")],
    ]
    headers = ["Product & Variant", "SKU", "Qty", "Unit Price", "Line Total"]
    rows = [
        [
            f"{item.product_name} ({item.size}, {item.color})",
            item.sku,
            str(item.quantity),
            _format_inr(item.unit_price),
            _format_inr(item.line_total),
        ]
        for item in order.items
    ]
    summary = [
        ["Subtotal", _format_inr(order.subtotal)],
        [f"Discount ({order.discount_percent:.0f}%)", f"- {_format_inr(order.discount_amount)}"],
        ["Invoice Total", _format_inr(invoice.total_amount)],
        ["Paid Amount", _format_inr(invoice.paid_amount)],
        ["Balance Due", _format_inr(invoice.balance_due)],
    ]
    return _build_pdf(
        filename,
        "TAX INVOICE",
        invoice.invoice_number,
        meta,
        headers,
        rows,
        summary,
        "Thank you for your business with RK Fashion World.",
    )


def generate_purchase_order_pdf(po: Any) -> str:
    filename = f"{po.po_number}.pdf"
    meta = [
        ["Supplier", po.supplier.name],
        ["Contact Person", po.supplier.contact_person or "N/A"],
        ["Supplier Phone", po.supplier.phone or "N/A"],
        ["Status", po.status],
        ["Expected Delivery", po.expected_delivery_date.strftime("%d %b %Y") if po.expected_delivery_date else "TBD"],
        ["Created Date", po.created_at.strftime("%d %b %Y, %I:%M %p")],
    ]
    headers = ["Product & Variant", "SKU", "Ordered Qty", "Unit Cost", "Line Total"]
    rows = [
        [
            f"{item.product_name} ({item.size}, {item.color})",
            item.sku,
            str(item.ordered_qty),
            _format_inr(item.unit_cost),
            _format_inr(item.line_total),
        ]
        for item in po.items
    ]
    summary = [["Total Purchase Order Value", _format_inr(po.total_amount)]]
    return _build_pdf(
        filename,
        "SUPPLIER PURCHASE ORDER",
        po.po_number,
        meta,
        headers,
        rows,
        summary,
        "Authorized by RK Fashion World Owner. Inventory updates only upon verified physical stock receipt.",
    )


def generate_return_receipt_pdf(ret: Any) -> str:
    filename = f"{ret.return_number}.pdf"
    meta = [
        ["Original Order", ret.order.order_number],
        ["Customer", ret.customer.name],
        ["Item Returned", f"{ret.variant.product.name} ({ret.variant.size}, {ret.variant.color})"],
        ["Quantity", str(ret.quantity)],
        ["Condition", ret.condition],
        ["Reason", ret.reason],
        ["Date", ret.created_at.strftime("%d %b %Y, %I:%M %p")],
    ]
    summary = [
        ["Refund Amount", _format_inr(ret.refund_amount)],
        ["Refund Status", ret.refund_status],
    ]
    return _build_pdf(
        filename,
        "RETURN RECEIPT",
        ret.return_number,
        meta,
        [],
        [],
        summary,
        "Generated by RK Fashion World AI Business Agent.",
    )


def generate_exchange_receipt_pdf(exc: Any) -> str:
    filename = f"{exc.exchange_number}.pdf"
    meta = [
        ["Original Order", exc.order.order_number],
        ["Customer", exc.customer.name],
        ["Returned Item", f"{exc.original_variant.product.name} ({exc.original_variant.size}, {exc.original_variant.color})"],
        ["Replacement Item", f"{exc.replacement_variant.product.name} ({exc.replacement_variant.size}, {exc.replacement_variant.color})"],
        ["Quantity", str(exc.quantity)],
        ["Returned Condition", exc.returned_condition],
        ["Reason", exc.reason],
        ["Date", exc.created_at.strftime("%d %b %Y, %I:%M %p")],
    ]
    diff_label = "Additional Payable" if exc.price_difference > 0 else ("Refund Due" if exc.price_difference < 0 else "Price Difference")
    summary = [[diff_label, _format_inr(abs(exc.price_difference))]]
    return _build_pdf(
        filename,
        "EXCHANGE RECEIPT",
        exc.exchange_number,
        meta,
        [],
        [],
        summary,
        "Generated by RK Fashion World AI Business Agent.",
    )


def generate_business_report_pdf(report_number: str, title: str, summary_data: Dict[str, Any]) -> str:
    filename = f"{report_number}.pdf"
    meta = [
        ["Report Title", title],
        ["Generated At", summary_data.get("generated_at", "")],
        ["Generated By", summary_data.get("generated_by", "AI Business Agent")],
    ]
    headers = ["Metric", "Value"]
    rows = []
    for key, val in summary_data.get("metrics", {}).items():
        if isinstance(val, (int, float)) and any(word in key.lower() for word in ("sales", "revenue", "amount", "payment", "profit", "outstanding", "value")):
            rows.append([key.replace("_", " ").title(), _format_inr(float(val))])
        else:
            rows.append([key.replace("_", " ").title(), str(val)])

    recs = summary_data.get("recommendations", [])
    footer = "Recommendations: " + " | ".join(recs) if recs else "Generated by RK Fashion World AI Business Agent."
    return _build_pdf(
        filename,
        "BUSINESS ANALYTICS REPORT",
        report_number,
        meta,
        headers,
        rows,
        [],
        footer,
    )
