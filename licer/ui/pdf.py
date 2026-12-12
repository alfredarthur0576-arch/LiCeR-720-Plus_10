"""Save an HTML report as a PDF and open it (from the viewer you can print it)."""
from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QDesktopServices, QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import QFileDialog, QMessageBox


def export_pdf(parent, html, suggested_name="LiCeR-720-report.pdf"):
    path, _ = QFileDialog.getSaveFileName(parent, "Save PDF", suggested_name,
                                          "PDF files (*.pdf)")
    if not path:
        return None
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    try:
        doc = QTextDocument()
        doc.setHtml(html)
        writer = QPdfWriter(path)
        writer.setPageSize(QPageSize(QPageSize.A4))
        try:
            writer.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter)
        except Exception:
            pass
        doc.print_(writer)
    except Exception as exc:  # pragma: no cover
        QMessageBox.warning(parent, "PDF", f"Could not create the PDF:\n{exc}")
        return None
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    return path
