#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Markdown 主文档导出为 DOCX，再用 LibreOffice headless 转 PDF。

用法（仓库根目录）：
    python tools/build_exports.py

输入：docs/recording-script.md、docs/demo-data.md
输出：docs/exports/mentor-board.docx、docs/exports/mentor-board.pdf

只依赖 python-docx 与本机 LibreOffice（soffice），不联网、不引入第三方服务。
"""

import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUT = DOCS / "exports"
SOFFICE = Path(r"C:\Program Files\LibreOffice\program\soffice.exe")
CJK_FONT = "Microsoft YaHei"


def set_base_style(doc):
    style = doc.styles["Normal"]
    style.font.name = CJK_FONT
    style.font.size = Pt(9.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), CJK_FONT)
    for name, size in (("Heading 1", 18), ("Heading 2", 14), ("Heading 3", 12), ("Heading 4", 10.5)):
        try:
            st = doc.styles[name]
            st.font.name = CJK_FONT
            st.font.size = Pt(size)
            st.element.rPr.rFonts.set(qn("w:eastAsia"), CJK_FONT)
        except KeyError:
            pass


def add_inline(par, text, bold=False):
    """处理 **粗体** 与 `代码` 两种行内标记。"""
    tokens = re.split(r"(\*\*.+?\*\*|`.+?`)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            run = par.add_run(tok[2:-2])
            run.bold = True
        elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
            run = par.add_run(tok[1:-1])
            run.font.name = "Consolas"
        else:
            run = par.add_run(tok)
        if bold:
            run.bold = True


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_separator(cells):
    body = [c for c in cells if c]
    return bool(body) and all(re.fullmatch(r":?-{2,}:?", c) for c in body)


def add_table(doc, rows):
    if not rows:
        return
    header, body = rows[0], rows[1:]
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    for i, text in enumerate(header):
        hdr[i].text = ""
        add_inline(hdr[i].paragraphs[0], text, bold=True)
    for row in body:
        cells = table.add_row().cells
        for i, text in enumerate(row[: len(header)]):
            cells[i].text = ""
            add_inline(cells[i].paragraphs[0], text)
    # 任何一行都不跨页断开：一行镜头被切成两半最难读
    for row in table.rows:
        tr_pr = row._tr.get_or_add_trPr()
        no_split = OxmlElement("w:cantSplit")
        no_split.set(qn("w:val"), "true")
        tr_pr.append(no_split)
    if len(header) == 6 and header[0] in ("镜头序号", "序号"):
        # 镜头表按内容长度分配列宽，避免旁白列被挤成窄条；
        # 必须写 tblLayout=fixed + gridCol，否则 Word/LibreOffice 会按内容重新自动布局。
        widths = (1.2, 2.6, 3.6, 5.4, 2.8, 1.4)
        table.autofit = False
        layout = OxmlElement("w:tblLayout")
        layout.set(qn("w:type"), "fixed")
        table._tbl.tblPr.append(layout)
        for idx, w in enumerate(widths):
            table.columns[idx].width = Cm(w)
        for row in table.rows:
            for cell, w in zip(row.cells, widths):
                cell.width = Cm(w)
        # 表头跨页重复
        tr_pr = table.rows[0]._tr.get_or_add_trPr()
        header_flag = OxmlElement("w:tblHeader")
        header_flag.set(qn("w:val"), "true")
        tr_pr.append(header_flag)
    doc.add_paragraph()


def render_markdown(doc, path):
    lines = path.read_text(encoding="utf-8").splitlines()
    i = 0
    quote_buf = []
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()
        if not s:
            if quote_buf:
                par = doc.add_paragraph()
                add_inline(par, " ".join(quote_buf))
                par.runs[0].italic = True
                quote_buf = []
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = split_row(lines[i])
                if not is_separator(cells):
                    rows.append(cells)
                i += 1
            add_table(doc, rows)
            continue
        if s.startswith(">"):
            quote_buf.append(s.lstrip(">").strip())
            i += 1
            continue
        if quote_buf:
            par = doc.add_paragraph()
            add_inline(par, " ".join(quote_buf))
            par.runs[0].italic = True
            quote_buf = []
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            level = len(m.group(1))
            heading = doc.add_heading(level=min(level, 4))
            add_inline(heading, m.group(2))
            i += 1
            continue
        if s.startswith("- [ ]"):
            par = doc.add_paragraph(style="List Bullet")
            add_inline(par, "☐ " + s[5:].strip())
            i += 1
            continue
        if s.startswith(("- ", "* ")):
            par = doc.add_paragraph(style="List Bullet")
            add_inline(par, s[2:].strip())
            i += 1
            continue
        par = doc.add_paragraph()
        add_inline(par, s)
        par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        i += 1
    if quote_buf:
        par = doc.add_paragraph()
        add_inline(par, " ".join(quote_buf))
        par.runs[0].italic = True


def add_footer(doc, text):
    for section in doc.sections:
        par = section.footer.paragraphs[0]
        par.text = ""
        run = par.add_run(text)
        run.font.size = Pt(8)
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER


def set_margins(doc):
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(1.8)
        section.bottom_margin = Cm(1.8)


def build_docx():
    doc = Document()
    set_base_style(doc)
    set_margins(doc)
    render_markdown(doc, DOCS / "recording-script.md")
    doc.add_page_break()
    render_markdown(doc, DOCS / "demo-data.md")
    add_footer(doc, "演示数据，非真实业务")
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "mentor-board.docx"
    doc.save(str(target))
    return target


def to_pdf(docx_path):
    if not SOFFICE.exists():
        print("FAIL 找不到 soffice：%s" % SOFFICE)
        return None
    rel_out = str(docx_path.parent.relative_to(ROOT)).replace("\\", "/")
    rel_docx = str(docx_path.relative_to(ROOT)).replace("\\", "/")
    cmd = [str(SOFFICE), "--headless", "--norestore", "--convert-to", "pdf",
           "--outdir", rel_out, rel_docx]
    print("run: soffice --headless --norestore --convert-to pdf --outdir %s %s"
          % (rel_out, rel_docx))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=str(ROOT))
    print("soffice rc=%d" % proc.returncode)
    # soffice 会把绝对路径按本机代码页回显，直接打印会污染日志；只保留行数与 rc。
    print("soffice stdout lines=%d（回显含本机路径编码噪音，已省略）"
          % len([ln for ln in proc.stdout.splitlines() if ln.strip()]))
    if proc.stderr.strip():
        print("soffice stderr lines=%d" % len(proc.stderr.splitlines()))
    pdf = docx_path.with_suffix(".pdf")
    return pdf if pdf.exists() else None


def pdf_pages(pdf_path):
    """用 pypdf 读页数；读不到时退回 /Count 正则。"""
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        return len(reader.pages), (reader.pages[0].extract_text() or "")
    except Exception as exc:  # pragma: no cover
        print("pypdf 读取失败：%s" % exc)
        data = pdf_path.read_bytes()
        counts = [int(n) for n in re.findall(rb"/Count\s+(\d+)", data)]
        return (max(counts) if counts else 0), ""


def inspect(docx_path, pdf_path):
    doc = Document(str(docx_path))
    tables = len(doc.tables)
    paras = len(doc.paragraphs)
    shots = sum(len(t.rows) - 1 for t in doc.tables if len(t.columns) == 6)
    print("docx: %s  (%d bytes)" % (docx_path.relative_to(ROOT).as_posix(), docx_path.stat().st_size))
    print("docx: 段落=%d 表格=%d 六列镜头行合计=%d" % (paras, tables, shots))
    if pdf_path is None:
        print("ERROR PDF 未生成")
        return 1
    data = pdf_path.read_bytes()
    pages, first_text = pdf_pages(pdf_path)
    print("pdf : %s  (%d bytes, %d 页)" % (pdf_path.relative_to(ROOT).as_posix(), len(data), pages))
    if not data.startswith(b"%PDF"):
        print("ERROR PDF 头不是 %PDF")
        return 1
    if pages < 1:
        print("ERROR PDF 页数为 0")
        return 1
    head = first_text.replace("\n", " ")[:120]
    print("pdf 首页文本：%s" % head)
    if "带教看板" not in first_text:
        print("ERROR PDF 首页文本未包含「带教看板」，疑似空页")
        return 1
    return 0


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print("build_exports.py · Markdown -> DOCX -> PDF")
    docx_path = build_docx()
    print("wrote %s (%d bytes)" % (docx_path.relative_to(ROOT).as_posix(), docx_path.stat().st_size))
    pdf_path = to_pdf(docx_path)
    rc = inspect(docx_path, pdf_path)
    print("OK" if rc == 0 else "FAILED")
    return rc


if __name__ == "__main__":
    sys.exit(main())

