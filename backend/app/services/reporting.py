"""Pure-Python standards-compliant PDF 1.4 and CSV report generator for GRIDGUARD AI."""

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List


def _escape_pdf_text(text: str) -> str:
    safe = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(text))
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def generate_csv_report(columns: List[str], rows: List[Dict[str, Any]], metadata: Dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["GRIDGUARD AI REPORT", metadata.get("report_type", "Report")])
    writer.writerow(["Generated At (UTC)", metadata.get("generated_at", datetime.now(timezone.utc).isoformat())])
    writer.writerow(["Operating Mode", metadata.get("operating_mode", "simulation")])
    writer.writerow(["Date Range", f"{metadata.get('date_from', 'N/A')} to {metadata.get('date_to', 'N/A')}"])
    writer.writerow(["Energy Summary", metadata.get("energy_summary", "")])
    writer.writerow(["Anomaly Summary", metadata.get("anomaly_summary", "")])
    writer.writerow(["Investigation Status", metadata.get("investigation_summary", "")])
    writer.writerow([])
    writer.writerow(columns)
    for row in rows:
        writer.writerow([row.get(col, "") for col in columns])
    return buf.getvalue().encode("utf-8")


def generate_pdf_report(
    *,
    title: str,
    columns: List[str],
    rows: List[Dict[str, Any]],
    metadata: Dict[str, Any],
) -> bytes:
    """
    Generate a clean multi-page PDF 1.4 document with Helvetica/Courier fonts,
    report header, summary statistics, and structured tabular rows.
    """
    lines: List[str] = [
        f"GRIDGUARD AI - {title.upper()}",
        f"Generated: {metadata.get('generated_at', datetime.now(timezone.utc).isoformat())}",
        f"Operating Mode: {str(metadata.get('operating_mode', 'simulation')).upper()} | Date Range: {metadata.get('date_from', 'All')} -> {metadata.get('date_to', 'Now')}",
        "-" * 92,
        f"Energy Summary: {metadata.get('energy_summary', 'N/A')}",
        f"Anomaly Summary: {metadata.get('anomaly_summary', 'N/A')}",
        f"Investigation Summary: {metadata.get('investigation_summary', 'N/A')}",
        "Note: AI anomaly scores are investigation indicators only and do not prove electricity theft.",
        "-" * 92,
    ]

    if columns:
        col_width = max(10, min(22, 92 // max(1, len(columns))))
        header_line = " | ".join(str(c)[:col_width].ljust(col_width) for c in columns)
        lines.append(header_line[:95])
        lines.append("-" * min(95, len(header_line)))
        for row in rows[:250]:
            row_line = " | ".join(str(row.get(c, ""))[:col_width].ljust(col_width) for c in columns)
            lines.append(row_line[:95])
    else:
        lines.append("No tabular rows available for selected filters.")

    lines_per_page = 46
    pages_lines = [lines[i : i + lines_per_page] for i in range(0, len(lines), lines_per_page)] or [lines]

    objects: List[bytes] = []

    # 1: Catalog, 2: Pages, 3: Font Helvetica-Bold, 4: Font Courier
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    page_obj_nums = []
    next_id = 5

    page_objects: List[bytes] = []
    for page_idx, chunk in enumerate(pages_lines, start=1):
        content_ops = ["BT", "/F2 8.5 Tf", "40 755 Td", "13.5 TL"]
        for line_idx, line in enumerate(chunk):
            escaped = _escape_pdf_text(line)
            if line_idx == 0 and page_idx == 1:
                content_ops.append("/F1 11 Tf")
                content_ops.append(f"({escaped}) Tj")
                content_ops.append("T*")
                content_ops.append("/F2 8.5 Tf")
            else:
                content_ops.append(f"({escaped}) Tj")
                content_ops.append("T*")
        content_ops.append(f"(Page {page_idx} of {len(pages_lines)}) Tj")
        content_ops.append("ET")
        stream_bytes = "\n".join(content_ops).encode("latin-1", errors="replace")

        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_nums.append(page_id)

        page_objects.append(
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n".encode("ascii")
        )
        page_objects.append(
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_nums)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_nums)} >>\nendobj\n".encode("ascii"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")
    objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n")
    objects.extend(page_objects)

    pdf_buf = io.BytesIO()
    pdf_buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for obj in objects:
        offsets.append(pdf_buf.tell())
        pdf_buf.write(obj)

    xref_pos = pdf_buf.tell()
    pdf_buf.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf_buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf_buf.write(f"{off:010d} 00000 n \n".encode("ascii"))

    pdf_buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return pdf_buf.getvalue()
