import re
from html import escape
from urllib.parse import urlsplit


_FENCE = re.compile(r"^\s*(```+|~~~+)\s*([\w+-]*)\s*$")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_LIST_ITEM = re.compile(r"^\s*(?:([-*+])|(\d+)[.)])\s+(.+)$")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+[^)]*)?\)")


def _safe_link(label, url):
    if urlsplit(url).scheme.lower() not in {"http", "https", "mailto"}:
        return f"{escape(label)} ({escape(url)})"
    return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'


def inline_html(text):
    links = []

    def preserve_link(match):
        links.append(_safe_link(match.group(1), match.group(2)))
        return f"CONTEXTFLOWLINK{len(links) - 1}TOKEN"

    text = _LINK.sub(preserve_link, text)
    text = escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"~~(.+?)~~", r"<del>\1</del>", text)
    text = re.sub(r"\$([^$\n]+)\$", r'<span class="math">\\(\1\\)</span>', text)
    for index, link in enumerate(links):
        text = text.replace(f"CONTEXTFLOWLINK{index}TOKEN", link)
    return text


def parse_markdown(text):
    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue

        fence = _FENCE.match(line)
        if fence:
            code_lines = []
            index += 1
            closing_fence = re.compile(r"^\s*" + re.escape(fence.group(1)) + r"\s*$")
            while index < len(lines) and not closing_fence.match(lines[index]):
                code_lines.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            blocks.append(("code", fence.group(2), "\n".join(code_lines)))
            continue

        heading = _HEADING.match(line)
        if heading:
            blocks.append(("heading", len(heading.group(1)), heading.group(2)))
            index += 1
            continue

        if line.strip() == "$$":
            math_lines = []
            index += 1
            while index < len(lines) and lines[index].strip() != "$$":
                math_lines.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            blocks.append(("math", "\n".join(math_lines)))
            continue

        if index + 1 < len(lines) and _TABLE_SEPARATOR.match(lines[index + 1]):
            headers = _table_cells(line)
            rows = []
            index += 2
            while index < len(lines) and "|" in lines[index] and lines[index].strip():
                rows.append(_table_cells(lines[index]))
                index += 1
            blocks.append(("table", headers, rows))
            continue

        list_match = _LIST_ITEM.match(line)
        if list_match:
            ordered = list_match.group(2) is not None
            items = []
            while index < len(lines):
                item_match = _LIST_ITEM.match(lines[index])
                if not item_match or (item_match.group(2) is not None) != ordered:
                    break
                items.append(item_match.group(3))
                index += 1
            blocks.append(("list", ordered, items))
            continue

        if line.lstrip().startswith(">"):
            quote_lines = []
            while index < len(lines) and lines[index].lstrip().startswith(">"):
                quote_lines.append(re.sub(r"^\s*>\s?", "", lines[index]))
                index += 1
            blocks.append(("quote", " ".join(quote_lines)))
            continue

        paragraph = [line]
        index += 1
        while index < len(lines) and lines[index].strip() and not _starts_block(lines, index):
            paragraph.append(lines[index])
            index += 1
        blocks.append(("paragraph", " ".join(paragraph)))
    return blocks


def _table_cells(line):
    cells = line.strip().strip("|").split("|")
    return [cell.strip() for cell in cells]


def _starts_block(lines, index):
    return bool(
        _FENCE.match(lines[index])
        or _HEADING.match(lines[index])
        or _LIST_ITEM.match(lines[index])
        or lines[index].lstrip().startswith(">")
        or lines[index].strip() == "$$"
        or (index + 1 < len(lines) and _TABLE_SEPARATOR.match(lines[index + 1]))
    )


def markdown_to_html(text):
    rendered = []
    for block in parse_markdown(text):
        kind = block[0]
        if kind == "heading":
            rendered.append(f"<h{block[1]}>{inline_html(block[2])}</h{block[1]}>")
        elif kind == "paragraph":
            rendered.append(f"<p>{inline_html(block[1])}</p>")
        elif kind == "code":
            language = f' class="language-{escape(block[1], quote=True)}"' if block[1] else ""
            rendered.append(f"<pre><code{language}>{escape(block[2])}</code></pre>")
        elif kind == "math":
            rendered.append(f'<div class="math">\\[{escape(block[1])}\\]</div>')
        elif kind == "quote":
            rendered.append(f"<blockquote><p>{inline_html(block[1])}</p></blockquote>")
        elif kind == "list":
            tag = "ol" if block[1] else "ul"
            items = "".join(f"<li>{inline_html(item)}</li>" for item in block[2])
            rendered.append(f"<{tag}>{items}</{tag}>")
        elif kind == "table":
            headings = "".join(f"<th>{inline_html(cell)}</th>" for cell in block[1])
            rows = "".join(
                "<tr>" + "".join(f"<td>{inline_html(cell)}</td>" for cell in row) + "</tr>"
                for row in block[2]
            )
            rendered.append(f"<table><thead><tr>{headings}</tr></thead><tbody>{rows}</tbody></table>")
    return "\n".join(rendered)


def add_markdown_to_docx(document, text):
    for block in parse_markdown(text):
        kind = block[0]
        if kind == "heading":
            document.add_heading(block[2], level=min(block[1], 9))
        elif kind == "paragraph":
            _add_docx_inline(document.add_paragraph(), block[1])
        elif kind == "code":
            paragraph = document.add_paragraph(style="No Spacing")
            run = paragraph.add_run(block[2])
            run.font.name = "Courier New"
        elif kind == "math":
            paragraph = document.add_paragraph(style="Quote")
            paragraph.add_run(block[1])
        elif kind == "quote":
            _add_docx_inline(document.add_paragraph(style="Quote"), block[1])
        elif kind == "list":
            style = "List Number" if block[1] else "List Bullet"
            for item in block[2]:
                _add_docx_inline(document.add_paragraph(style=style), item)
        elif kind == "table":
            rows = [block[1]] + block[2]
            table = document.add_table(rows=len(rows), cols=max(map(len, rows)), style="Table Grid")
            for row_index, row in enumerate(rows):
                for column_index, cell in enumerate(row):
                    target = table.cell(row_index, column_index)
                    target.text = cell
                    if row_index == 0:
                        for run in target.paragraphs[0].runs:
                            run.bold = True


def _add_docx_inline(paragraph, text):
    text = _LINK.sub(lambda match: f"{match.group(1)} ({match.group(2)})", text)
    pattern = re.compile(r"(\*\*.+?\*\*|~~.+?~~|`[^`]+`|\*[^*]+\*)")
    position = 0
    for match in pattern.finditer(text):
        paragraph.add_run(text[position:match.start()])
        token = match.group()
        if token.startswith("**"):
            paragraph.add_run(token[2:-2]).bold = True
        elif token.startswith("~~"):
            paragraph.add_run(token[2:-2]).font.strike = True
        elif token.startswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Courier New"
        else:
            paragraph.add_run(token[1:-1]).italic = True
        position = match.end()
    paragraph.add_run(text[position:])


def build_pdf(document_title, subject, sections, output):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle,
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ContextFlowMath", parent=styles["Normal"], fontName="Courier", leftIndent=12))
    styles.add(ParagraphStyle(name="ContextFlowCode", parent=styles["Code"], fontName="Courier", fontSize=8, leading=10))
    styles.add(ParagraphStyle(name="ContextFlowQuote", parent=styles["Normal"], leftIndent=18, textColor=colors.HexColor("#475569")))

    def pdf_inline(text):
        return (
            inline_html(text)
            .replace('<span class="math">', "")
            .replace("</span>", "")
            .replace("<strong>", "<b>")
            .replace("</strong>", "</b>")
            .replace("<em>", "<i>")
            .replace("</em>", "</i>")
            .replace("<del>", "<strike>")
            .replace("</del>", "</strike>")
        )

    story = [Paragraph(escape(document_title), styles["Title"]), Paragraph(f"Subject: {escape(subject)}", styles["Normal"]), Spacer(1, 0.2 * inch)]
    for section in sections:
        story.append(Paragraph(inline_html(section.get("title", "Section")), styles["Heading1"]))
        for block in parse_markdown(section.get("content", "")):
            kind = block[0]
            if kind == "heading":
                style = styles[f"Heading{min(block[1], 3)}"]
                story.append(Paragraph(pdf_inline(block[2]), style))
            elif kind == "paragraph":
                story.append(Paragraph(pdf_inline(block[1]), styles["BodyText"]))
            elif kind == "code":
                story.append(Preformatted(escape(block[2]), styles["ContextFlowCode"]))
            elif kind == "math":
                story.append(Paragraph(escape(block[1]), styles["ContextFlowMath"]))
            elif kind == "quote":
                story.append(Paragraph(pdf_inline(block[1]), styles["ContextFlowQuote"]))
            elif kind == "list":
                from reportlab.platypus import ListFlowable, ListItem
                items = [ListItem(Paragraph(pdf_inline(item), styles["BodyText"])) for item in block[2]]
                story.append(ListFlowable(items, bulletType="1" if block[1] else "bullet", leftIndent=18))
            elif kind == "table":
                rows = [[Paragraph(pdf_inline(cell), styles["BodyText"]) for cell in block[1]]]
                rows.extend([[Paragraph(pdf_inline(cell), styles["BodyText"]) for cell in row] for row in block[2]])
                table = Table(rows, repeatRows=1, hAlign=TA_LEFT)
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94a3b8")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]))
                story.append(table)
            story.append(Spacer(1, 0.08 * inch))

    def draw_page_number(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(letter[0] - 0.5 * inch, 0.35 * inch, f"Page {doc.page}")
        canvas.restoreState()

    pdf = SimpleDocTemplate(
        output,
        pagesize=letter,
        title=document_title,
        subject=subject,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    pdf.build(story, onFirstPage=draw_page_number, onLaterPages=draw_page_number)
