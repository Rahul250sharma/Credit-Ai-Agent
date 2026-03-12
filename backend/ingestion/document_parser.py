"""
ingestion/document_parser.py
Pillar 1: Data Ingestor
- Extracts text, tables, and financial metrics from PDFs, scanned docs, Excel
- Handles messy Indian-context documents (stamps, handwriting, mixed languages)
"""

import re
import json
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple

import pdfplumber
import fitz  # PyMuPDF
import pandas as pd
import numpy as np

try:
    import pytesseract
    from PIL import Image
    import io
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False
    logging.warning("pytesseract not available - scanned PDFs will have limited support")

from backend.models import FinancialMetrics, DocumentExtractionResult

logger = logging.getLogger(__name__)


# ─── Regex patterns for Indian financial documents ───────────

AMOUNT_PATTERNS = [
    # ₹ X Crore / Cr
    r'(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)\s*(?:Crore|Cr\.?|crore)',
    # X Lakh
    r'(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)\s*(?:Lakh|lakh|L)',
    # Plain number in Crore context
    r'([\d,]+(?:\.\d+)?)\s*(?:Crore|Cr\.)',
]

FINANCIAL_KEYWORDS = {
    "revenue":                ["total revenue", "net sales", "turnover", "total income", "gross revenue"],
    "ebitda":                 ["ebitda", "operating profit", "pbdit"],
    "net_profit":             ["net profit", "profit after tax", "pat", "net income"],
    "total_debt":             ["total borrowings", "total debt", "long term debt", "short term borrowings"],
    "equity":                 ["shareholders equity", "net worth", "total equity"],
    "total_assets":           ["total assets"],
    "current_assets":         ["current assets"],
    "current_liabilities":    ["current liabilities"],
    "contingent_liabilities": ["contingent liabilities", "contingencies"],
    "operating_cash_flow":    ["cash from operations", "net cash from operating"],
    "gst_sales_declared":     ["outward supplies", "taxable turnover", "total taxable value"],
    "gst_purchases":          ["inward supplies", "input tax credit", "itc available"],
}

GSTIN_PATTERN  = r'\b\d{2}[A-Z]{5}\d{4}[A-Z]{1}[A-Z\d]{1}[Z]{1}[A-Z\d]{1}\b'
PAN_PATTERN    = r'\b[A-Z]{5}[0-9]{4}[A-Z]{1}\b'


class DocumentParser:
    """
    Multi-format document parser.
    Handles: PDF (text + scanned), Excel/CSV, structured JSON
    """

    def parse_document(self, file_path: str | Path, doc_type: str = "auto") -> DocumentExtractionResult:
        """Main entry point. Detects format and dispatches to correct parser."""
        path = Path(file_path)
        ext  = path.suffix.lower()

        if ext == ".pdf":
            return self._parse_pdf(path, doc_type)
        elif ext in [".xlsx", ".xls", ".csv"]:
            return self._parse_spreadsheet(path, doc_type)
        elif ext == ".json":
            return self._parse_json(path, doc_type)
        else:
            raise ValueError(f"Unsupported file format: {ext}")

    # ── PDF Parsing ──────────────────────────────────────────

    def _parse_pdf(self, path: Path, doc_type: str) -> DocumentExtractionResult:
        """Try pdfplumber first; fall back to OCR for scanned pages."""
        all_text   = []
        all_tables = []
        warnings   = []
        ocr_pages  = 0

        # Pass 1: pdfplumber for text-based PDFs
        try:
            with pdfplumber.open(str(path)) as pdf:
                for page_num, page in enumerate(pdf.pages):
                    text = page.extract_text() or ""
                    if len(text.strip()) > 50:
                        all_text.append(text)
                    else:
                        # Scanned page → OCR
                        if OCR_AVAILABLE:
                            ocr_text = self._ocr_page_from_pdf(path, page_num)
                            all_text.append(ocr_text)
                            ocr_pages += 1
                        else:
                            warnings.append(f"Page {page_num+1}: scanned but OCR unavailable")

                    # Extract tables
                    tables = page.extract_tables()
                    for tbl in tables:
                        if tbl:
                            all_tables.append(tbl)
        except Exception as e:
            warnings.append(f"pdfplumber error: {e}")
            # Fallback: PyMuPDF
            all_text = self._parse_pdf_pymupdf(path)

        if ocr_pages:
            warnings.append(f"{ocr_pages} pages processed via OCR")

        full_text = "\n".join(all_text)
        metrics   = self._extract_metrics(full_text, all_tables, doc_type)

        # Auto-detect doc_type if not provided
        if doc_type == "auto":
            doc_type = self._detect_doc_type(full_text)

        return DocumentExtractionResult(
            source_file=str(path),
            doc_type=doc_type,
            metrics=metrics,
            raw_text_chunks=self._chunk_text(full_text),
            tables_found=len(all_tables),
            extraction_confidence=self._estimate_confidence(full_text, metrics),
            warnings=warnings,
        )

    def _parse_pdf_pymupdf(self, path: Path) -> List[str]:
        """PyMuPDF fallback for text extraction."""
        texts = []
        doc = fitz.open(str(path))
        for page in doc:
            texts.append(page.get_text())
        doc.close()
        return texts

    def _ocr_page_from_pdf(self, pdf_path: Path, page_num: int) -> str:
        """Extract a single page as image and run Tesseract OCR."""
        try:
            doc  = fitz.open(str(pdf_path))
            page = doc[page_num]
            # Render at 300 DPI for good OCR quality
            mat  = fitz.Matrix(300/72, 300/72)
            pix  = page.get_pixmap(matrix=mat)
            img  = Image.open(io.BytesIO(pix.tobytes("png")))
            doc.close()

            # Tesseract with Indian English config
            text = pytesseract.image_to_string(
                img,
                config='--oem 3 --psm 6 -l eng+hin',
            )
            return text
        except Exception as e:
            logger.warning(f"OCR failed for page {page_num}: {e}")
            return ""

    # ── Spreadsheet Parsing ──────────────────────────────────

    def _parse_spreadsheet(self, path: Path, doc_type: str) -> DocumentExtractionResult:
        """Parse Excel/CSV - typically GST returns or bank statements."""
        warnings = []
        all_text = []
        metrics  = FinancialMetrics()

        try:
            if path.suffix.lower() == ".csv":
                df = pd.read_csv(path, dtype=str)
                dfs = {"Sheet1": df}
            else:
                dfs = pd.read_excel(path, sheet_name=None, dtype=str)

            for sheet_name, df in dfs.items():
                # Convert to text for NLP processing
                text = f"\n[Sheet: {sheet_name}]\n"
                text += df.to_string(index=False)
                all_text.append(text)

                # Specific parsing for known formats
                if doc_type == "gst_return" or "gst" in sheet_name.lower():
                    metrics = self._parse_gst_dataframe(df, metrics)
                elif doc_type == "bank_statement" or "bank" in sheet_name.lower():
                    metrics = self._parse_bank_dataframe(df, metrics)

        except Exception as e:
            warnings.append(f"Spreadsheet parse error: {e}")

        if doc_type == "auto":
            doc_type = "gst_return" if "gst" in path.name.lower() else "bank_statement"

        full_text = "\n".join(all_text)
        return DocumentExtractionResult(
            source_file=str(path),
            doc_type=doc_type,
            metrics=metrics,
            raw_text_chunks=self._chunk_text(full_text),
            tables_found=len(dfs) if 'dfs' in dir() else 0,
            extraction_confidence=0.85,
            warnings=warnings,
        )

    def _parse_gst_dataframe(self, df: pd.DataFrame, metrics: FinancialMetrics) -> FinancialMetrics:
        """Extract key figures from GSTR-3B / GSTR-2A structure."""
        df.columns = [str(c).lower().strip() for c in df.columns]

        # GSTR-3B: outward supplies = revenue declared to GST
        for col in df.columns:
            if any(k in col for k in ["outward", "taxable value", "turnover"]):
                vals = pd.to_numeric(df[col].str.replace(",", ""), errors="coerce")
                total = vals.sum()
                if total > 0:
                    metrics.gst_sales_declared = round(total / 1e7, 2)  # convert to Crore

            if any(k in col for k in ["inward", "itc", "input"]):
                vals = pd.to_numeric(df[col].str.replace(",", ""), errors="coerce")
                total = vals.sum()
                if total > 0:
                    metrics.gst_purchases = round(total / 1e7, 2)

        return metrics

    def _parse_bank_dataframe(self, df: pd.DataFrame, metrics: FinancialMetrics) -> FinancialMetrics:
        """Extract total deposits from bank statement CSV."""
        df.columns = [str(c).lower().strip() for c in df.columns]

        # Find credit/deposit column
        credit_cols = [c for c in df.columns if any(k in c for k in ["credit", "deposit", "cr"])]
        if credit_cols:
            vals = pd.to_numeric(df[credit_cols[0]].astype(str).str.replace(",", ""), errors="coerce")
            total = vals.sum()
            if total > 0:
                metrics.bank_deposits_total = round(total / 1e7, 2)  # Crore

        return metrics

    def _parse_json(self, path: Path, doc_type: str) -> DocumentExtractionResult:
        """Parse pre-structured JSON (e.g., MCA API response)."""
        with open(path) as f:
            data = json.load(f)

        metrics = FinancialMetrics()
        # Try to map common MCA fields
        if "companyName" in data:
            metrics.company_name = data.get("companyName")
        if "cin" in data:
            metrics.gstin = data.get("cin")

        return DocumentExtractionResult(
            source_file=str(path),
            doc_type=doc_type or "mca_filing",
            metrics=metrics,
            raw_text_chunks=[json.dumps(data, indent=2)],
            tables_found=0,
            extraction_confidence=0.95,
        )

    # ── Financial Metric Extraction ──────────────────────────

    def _extract_metrics(
        self,
        text: str,
        tables: List[List],
        doc_type: str,
    ) -> FinancialMetrics:
        """Extract financial figures from raw text using regex + keyword matching."""
        metrics = FinancialMetrics()
        text_lower = text.lower()

        # Extract GSTIN
        gstin_match = re.search(GSTIN_PATTERN, text)
        if gstin_match:
            metrics.gstin = gstin_match.group()

        # Extract PAN
        pan_match = re.search(PAN_PATTERN, text)
        if pan_match:
            metrics.pan_number = pan_match.group()

        # Extract company name (first line usually)
        lines = [l.strip() for l in text.split("\n") if len(l.strip()) > 5]
        if lines:
            metrics.company_name = lines[0][:100]

        # Extract each financial keyword
        for metric_key, keywords in FINANCIAL_KEYWORDS.items():
            value = self._find_amount_near_keyword(text_lower, text, keywords)
            if value is not None:
                setattr(metrics, metric_key, value)

        # Extract from tables (more reliable for structured data)
        if tables:
            table_metrics = self._extract_from_tables(tables)
            # Table values override text-extracted values if more specific
            for k, v in table_metrics.items():
                if v is not None and getattr(metrics, k, None) is None:
                    setattr(metrics, k, v)

        # Industry detection
        metrics.industry_sector = self._detect_industry(text_lower)

        # Years in business
        year_match = re.search(r'incorporated\s+(?:in\s+)?(\d{4})', text_lower)
        if year_match:
            metrics.years_in_business = 2024 - int(year_match.group(1))

        return metrics

    def _find_amount_near_keyword(
        self,
        text_lower: str,
        text_original: str,
        keywords: List[str],
    ) -> Optional[float]:
        """Find a ₹ amount within 200 chars of any of the keywords."""
        for keyword in keywords:
            idx = text_lower.find(keyword)
            if idx == -1:
                continue
            # Search window around keyword
            window = text_original[max(0, idx-50): idx+200]
            for pattern in AMOUNT_PATTERNS:
                match = re.search(pattern, window, re.IGNORECASE)
                if match:
                    raw = match.group(1).replace(",", "")
                    try:
                        val = float(raw)
                        # If in Lakh, convert to Crore
                        if "lakh" in window[match.start():match.end()+10].lower():
                            val = val / 100
                        return round(val, 2)
                    except ValueError:
                        continue
        return None

    def _extract_from_tables(self, tables: List[List]) -> Dict[str, Optional[float]]:
        """Extract financial figures from structured tables."""
        result = {k: None for k in FINANCIAL_KEYWORDS}

        for table in tables:
            if not table:
                continue
            for row in table:
                if not row or len(row) < 2:
                    continue
                row_text = str(row[0]).lower().strip() if row[0] else ""
                # Find matching metric
                for metric_key, keywords in FINANCIAL_KEYWORDS.items():
                    if any(kw in row_text for kw in keywords):
                        # Try to get numeric value from adjacent cells
                        for cell in row[1:]:
                            if cell:
                                clean = str(cell).replace(",", "").strip()
                                try:
                                    val = float(clean)
                                    if val > 0:
                                        result[metric_key] = round(val, 2)
                                        break
                                except ValueError:
                                    continue
        return result

    def _detect_doc_type(self, text: str) -> str:
        """Auto-detect document type from content."""
        text_lower = text.lower()
        if "annual report" in text_lower or "directors report" in text_lower:
            return "annual_report"
        if "gstr" in text_lower or "outward supplies" in text_lower:
            return "gst_return"
        if "account statement" in text_lower or "opening balance" in text_lower:
            return "bank_statement"
        if "income tax return" in text_lower or "itr-" in text_lower:
            return "itr"
        if "litigation" in text_lower or "court" in text_lower or "plaintiff" in text_lower:
            return "legal_document"
        return "other"

    def _detect_industry(self, text: str) -> Optional[str]:
        """Detect industry sector from document text."""
        sectors = {
            "steel":      ["steel", "iron ore", "hot rolled", "cold rolled"],
            "textile":    ["textile", "garment", "fabric", "yarn", "weaving"],
            "pharma":     ["pharmaceutical", "drug", "medicine", "api", "formulation"],
            "real_estate": ["real estate", "construction", "builder", "housing"],
            "it":         ["software", "information technology", "saas", "it services"],
            "agri":       ["agriculture", "farming", "crop", "seeds", "fertilizer"],
            "auto":       ["automobile", "automotive", "vehicle", "two-wheeler"],
            "nbfc":       ["nbfc", "non-banking", "microfinance", "lending"],
        }
        for sector, keywords in sectors.items():
            if any(kw in text for kw in keywords):
                return sector
        return "other"

    def _estimate_confidence(self, text: str, metrics: FinancialMetrics) -> float:
        """Estimate extraction quality 0-1 based on how many fields were found."""
        key_fields = ["revenue", "total_debt", "net_profit", "equity", "operating_cash_flow"]
        found = sum(1 for f in key_fields if getattr(metrics, f) is not None)
        base = found / len(key_fields)
        # Penalize for very short text (likely bad extraction)
        if len(text) < 500:
            base *= 0.5
        return round(base, 2)

    def _chunk_text(self, text: str, chunk_size: int = 1000) -> List[str]:
        """Split text into chunks for RAG vector storage."""
        words  = text.split()
        chunks = []
        for i in range(0, len(words), chunk_size):
            chunk = " ".join(words[i: i + chunk_size])
            if chunk.strip():
                chunks.append(chunk)
        return chunks


class CrossValidator:
    """
    Pillar 1b: Cross-validate data across multiple documents.
    Detects fraud signals: GST-bank mismatch, circular trading etc.
    """

    def validate(self, extractions: List[DocumentExtractionResult]):
        """
        Compare figures across documents.
        Returns ValidationResult with flags.
        """
        from backend.models import ValidationResult, FraudFlag, RiskLevel

        result = ValidationResult()
        flags  = []

        # Merge all metrics
        merged = self._merge_metrics(extractions)

        # ── Rule 1: GST vs Bank statement mismatch ───────────
        gst_sales = merged.get("gst_sales_declared")
        bank_dep  = merged.get("bank_deposits_total")
        if gst_sales and bank_dep and bank_dep > 0:
            ratio = gst_sales / bank_dep
            result.mismatch_percentage = round((ratio - 1) * 100, 1)

            if ratio > 1.3:   # GST sales >30% more than bank deposits
                result.gst_bank_mismatch = True
                flags.append(FraudFlag(
                    flag_type="gst_bank_mismatch",
                    severity=RiskLevel.HIGH if ratio > 1.5 else RiskLevel.MEDIUM,
                    description=f"GST declared sales (₹{gst_sales}Cr) are {result.mismatch_percentage}% higher than bank deposits (₹{bank_dep}Cr). Possible revenue inflation.",
                    evidence={"gst_sales_cr": gst_sales, "bank_deposits_cr": bank_dep, "ratio": ratio}
                ))

        # ── Rule 2: Circular trading detection ───────────────
        gst_purchases = merged.get("gst_purchases")
        if gst_sales and gst_purchases and gst_sales > 0:
            purchase_ratio = gst_purchases / gst_sales
            if purchase_ratio > 0.9:   # purchases almost equal to sales → suspicious
                result.circular_trading_risk = True
                flags.append(FraudFlag(
                    flag_type="circular_trading",
                    severity=RiskLevel.HIGH,
                    description=f"GST purchases ({purchase_ratio*100:.0f}% of sales) suggest possible circular trading or pass-through entity.",
                    evidence={"purchase_to_sales_ratio": purchase_ratio}
                ))

        # ── Rule 3: Revenue vs Profit sanity check ────────────
        revenue    = merged.get("revenue")
        net_profit = merged.get("net_profit")
        if revenue and net_profit and revenue > 0:
            margin = net_profit / revenue
            if margin < -0.2:   # >20% loss
                flags.append(FraudFlag(
                    flag_type="heavy_losses",
                    severity=RiskLevel.HIGH,
                    description=f"Net profit margin is {margin*100:.1f}%. Company running heavy losses.",
                    evidence={"net_margin": margin}
                ))

        # ── Compute key financial ratios ──────────────────────
        ratios = {}
        debt    = merged.get("total_debt") or 0
        equity  = merged.get("equity") or 1
        ca      = merged.get("current_assets") or 0
        cl      = merged.get("current_liabilities") or 1
        ocf     = merged.get("operating_cash_flow") or 0
        debt_re = merged.get("debt_repayment") or 1

        if equity > 0:
            ratios["debt_equity_ratio"]  = round(debt / equity, 2)
        if cl > 0:
            ratios["current_ratio"]      = round(ca / cl, 2)
        if debt_re > 0:
            ratios["dscr"]               = round(ocf / debt_re, 2)   # Debt Service Coverage Ratio
        if revenue and revenue > 0 and debt > 0:
            ratios["debt_to_revenue"]    = round(debt / revenue, 2)

        result.computed_ratios = ratios
        result.flags = flags
        return result

    def _merge_metrics(self, extractions: List[DocumentExtractionResult]) -> Dict:
        """Merge metrics from multiple documents, preferring non-None values."""
        merged = {}
        priority_order = ["annual_report", "itr", "gst_return", "bank_statement", "other"]

        sorted_ext = sorted(
            extractions,
            key=lambda x: priority_order.index(x.doc_type) if x.doc_type in priority_order else 99
        )

        for ext in sorted_ext:
            m = ext.metrics.model_dump()
            for k, v in m.items():
                if v is not None and k not in merged:
                    merged[k] = v
        return merged