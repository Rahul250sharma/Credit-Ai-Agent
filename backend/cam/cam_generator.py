"""
cam/cam_generator.py
Pillar 3b: CAM Generator
- Uses LLM to write narrative sections of the Credit Appraisal Memo
- Generates professional Word (.docx) and PDF outputs
- Fully structured with Five Cs assessment
"""

import logging
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from backend.models import (
    CreditAppraisalMemo,
    FiveCsAssessment,
    FinancialMetrics,
    ValidationResult,
    ResearchFindings,
    CreditScoreBreakdown,
    LoanRecommendation,
    LoanDecision,
    RiskLevel,
    PrimaryInsight,
)
from backend.config import config

logger = logging.getLogger(__name__)


class LLMClient:
    """Thin wrapper around OpenAI / Anthropic API."""

    def __init__(self):
        self.provider = config.LLM_PROVIDER

    def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 800) -> str:
        """Call LLM and return text response."""
        try:
            if self.provider == "openai":
                return self._call_openai(system_prompt, user_prompt, max_tokens)
            elif self.provider == "anthropic":
                return self._call_anthropic(system_prompt, user_prompt, max_tokens)
            else:
                return self._fallback_template(user_prompt)
        except Exception as e:
            logger.warning(f"LLM call failed: {e}. Using template fallback.")
            return self._fallback_template(user_prompt)

    def _call_openai(self, system: str, user: str, max_tokens: int) -> str:
        from openai import OpenAI
        client = OpenAI(api_key=config.OPENAI_API_KEY)
        resp   = client.chat.completions.create(
            model=config.LLM_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            max_tokens=max_tokens,
            temperature=0.3,
        )
        return resp.choices[0].message.content.strip()

    def _call_anthropic(self, system: str, user: str, max_tokens: int) -> str:
        import anthropic
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        resp   = client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return resp.content[0].text.strip()

    def _fallback_template(self, user_prompt: str) -> str:
        """Return a generic placeholder when LLM is unavailable."""
        return "[LLM unavailable – configure OPENAI_API_KEY or ANTHROPIC_API_KEY in .env to enable AI-generated narratives]"


SYSTEM_PROMPT = """You are a senior credit analyst at a leading Indian bank with 15+ years of experience.
You write professional Credit Appraisal Memos (CAMs) for corporate loan applications.
Your writing is:
- Factual, precise, and based only on data provided
- Written in formal banking language
- Balanced — acknowledging both strengths and risks
- India-specific (references GSTR, MCA, CIBIL, DSCR, RBI norms)
- Concise (each section 2-4 sentences)
Never make up data not provided to you."""


class CAMGenerator:
    """
    Generates Credit Appraisal Memos using LLM for narrative sections.
    Outputs: structured CAM object, Word document, PDF.
    """

    def __init__(self):
        self.llm = LLMClient()

    def generate_cam(
        self,
        cam_id:             str,
        company_name:       str,
        loan_requested_cr:  float,
        metrics:            FinancialMetrics,
        validation:         ValidationResult,
        research:           Optional[ResearchFindings],
        score_breakdown:    CreditScoreBreakdown,
        recommendation:     LoanRecommendation,
        primary_insights:   Optional[PrimaryInsight],
        data_sources:       list,
    ) -> CreditAppraisalMemo:
        """Assemble the full CAM object with LLM-written narratives."""

        logger.info(f"Generating CAM for {company_name}")

        # Build context dict for LLM prompts
        ctx = self._build_context(
            company_name, loan_requested_cr, metrics, validation, research,
            score_breakdown, recommendation, primary_insights
        )

        # Generate each narrative section via LLM
        overview  = self._gen_company_overview(ctx)
        five_cs   = self._gen_five_cs(ctx)

        cam = CreditAppraisalMemo(
            cam_id=cam_id,
            generated_at=datetime.now().isoformat(),
            company_name=company_name,
            loan_requested_cr=loan_requested_cr,
            company_overview=overview,
            financial_metrics=metrics,
            validation_result=validation,
            research_findings=research,
            primary_insights=primary_insights,
            five_cs=five_cs,
            score_breakdown=score_breakdown,
            recommendation=recommendation,
            data_sources_used=data_sources,
        )
        return cam

    # ── LLM Section Generators ────────────────────────────────

    def _gen_company_overview(self, ctx: dict) -> str:
        prompt = f"""Write a Company Overview section for a Credit Appraisal Memo.

Company: {ctx['company']}
Sector: {ctx['sector']}
Years in business: {ctx['years_in_business']}
Revenue: ₹{ctx['revenue']}Cr
Net profit: ₹{ctx['net_profit']}Cr
Employees: {ctx['employees']}
MCA status: {ctx['mca_status']}

Write 3-4 sentences summarizing the company's business, scale, and standing."""
        return self.llm.complete(SYSTEM_PROMPT, prompt, 300)

    def _gen_five_cs(self, ctx: dict) -> FiveCsAssessment:
        return FiveCsAssessment(
            character  = self._gen_character(ctx),
            capacity   = self._gen_capacity(ctx),
            capital    = self._gen_capital(ctx),
            collateral = self._gen_collateral(ctx),
            conditions = self._gen_conditions(ctx),
        )

    def _gen_character(self, ctx: dict) -> str:
        prompt = f"""Write the CHARACTER section of a Credit Appraisal Memo.

Company: {ctx['company']}
Negative news count: {ctx['negative_news']}
Litigation cases: {ctx['litigation_count']}
MCA status: {ctx['mca_status']}
Regulatory alerts: {ctx['regulatory_alerts']}
Character score: {ctx['char_score']}/20

Describe promoter reputation and character risk in 2-3 sentences."""
        return self.llm.complete(SYSTEM_PROMPT, prompt, 200)

    def _gen_capacity(self, ctx: dict) -> str:
        prompt = f"""Write the CAPACITY section of a Credit Appraisal Memo.

Company: {ctx['company']}
Revenue: ₹{ctx['revenue']}Cr (prev: ₹{ctx['revenue_prev']}Cr)
DSCR: {ctx['dscr']}
Net profit margin: {ctx['net_margin']}%
Capacity utilization: {ctx['capacity_util']}%
Capacity score: {ctx['cap_score']}/20

Assess the company's ability to repay the loan in 2-3 sentences."""
        return self.llm.complete(SYSTEM_PROMPT, prompt, 200)

    def _gen_capital(self, ctx: dict) -> str:
        prompt = f"""Write the CAPITAL section of a Credit Appraisal Memo.

Company: {ctx['company']}
Equity/Net worth: ₹{ctx['equity']}Cr
Total debt: ₹{ctx['total_debt']}Cr
Debt/Equity ratio: {ctx['der']}
Contingent liabilities: ₹{ctx['contingent']}Cr
Capital score: {ctx['capital_score']}/20

Assess the company's capital adequacy in 2-3 sentences."""
        return self.llm.complete(SYSTEM_PROMPT, prompt, 200)

    def _gen_collateral(self, ctx: dict) -> str:
        prompt = f"""Write the COLLATERAL section of a Credit Appraisal Memo.

Company: {ctx['company']}
Total assets: ₹{ctx['total_assets']}Cr
Loan requested: ₹{ctx['loan_requested']}Cr
Collateral coverage ratio: {ctx['coll_coverage']}x
Collateral score: {ctx['coll_score']}/20

Describe the collateral coverage and adequacy in 2-3 sentences."""
        return self.llm.complete(SYSTEM_PROMPT, prompt, 200)

    def _gen_conditions(self, ctx: dict) -> str:
        prompt = f"""Write the CONDITIONS section of a Credit Appraisal Memo.

Company: {ctx['company']}
Sector: {ctx['sector']}
Sector outlook: {ctx['sector_outlook']}
GST-bank mismatch: {ctx['gst_mismatch']}
Fraud flags: {ctx['fraud_flags']}
Conditions score: {ctx['cond_score']}/20

Assess the market conditions and external environment in 2-3 sentences."""
        return self.llm.complete(SYSTEM_PROMPT, prompt, 200)

    # ── Context Builder ───────────────────────────────────────

    def _build_context(
        self,
        company_name, loan_requested_cr, metrics, validation,
        research, score, recommendation, insights
    ) -> dict:
        ratios = validation.computed_ratios
        net_margin = 0.0
        if metrics.net_profit and metrics.revenue and metrics.revenue > 0:
            net_margin = round(metrics.net_profit / metrics.revenue * 100, 1)

        coll_coverage = 0.0
        if metrics.total_assets and loan_requested_cr > 0:
            coll_coverage = round((metrics.total_assets * 0.65) / loan_requested_cr, 2)

        return {
            "company":          company_name,
            "sector":           metrics.industry_sector or "unknown",
            "years_in_business": metrics.years_in_business or "N/A",
            "revenue":          metrics.revenue or "N/A",
            "revenue_prev":     metrics.revenue_prev_year or "N/A",
            "net_profit":       metrics.net_profit or "N/A",
            "net_margin":       net_margin,
            "employees":        metrics.num_employees or "N/A",
            "equity":           metrics.equity or "N/A",
            "total_debt":       metrics.total_debt or "N/A",
            "total_assets":     metrics.total_assets or "N/A",
            "contingent":       metrics.contingent_liabilities or 0,
            "der":              ratios.get("debt_equity_ratio", "N/A"),
            "dscr":             ratios.get("dscr", "N/A"),
            "current_ratio":    ratios.get("current_ratio", "N/A"),
            "capacity_util":    metrics.capacity_utilization or "N/A",
            "loan_requested":   loan_requested_cr,
            "coll_coverage":    coll_coverage,
            "negative_news":    research.negative_news_count if research else 0,
            "litigation_count": len(research.litigation_records) if research else 0,
            "mca_status":       research.mca_data.get("status", "N/A") if research else "N/A",
            "regulatory_alerts": len(research.regulatory_alerts) if research else 0,
            "sector_outlook":   research.sector_outlook[:300] if research and research.sector_outlook else "N/A",
            "gst_mismatch":     validation.gst_bank_mismatch,
            "fraud_flags":      len(validation.flags),
            "char_score":       score.character_score,
            "cap_score":        score.capacity_score,
            "capital_score":    score.capital_score,
            "coll_score":       score.collateral_score,
            "cond_score":       score.conditions_score,
        }


class CAMReportWriter:
    """Renders the CreditAppraisalMemo to Word and PDF formats."""

    def write_docx(self, cam: CreditAppraisalMemo, output_path: Path) -> Path:
        """Generate a formatted Word document."""
        try:
            from docx import Document
            from docx.shared import Pt, RGBColor, Inches
            from docx.enum.text import WD_ALIGN_PARAGRAPH
        except ImportError:
            logger.error("python-docx not installed")
            raise

        doc = Document()

        # ── Title ─────────────────────────────────────────────
        title = doc.add_heading("CREDIT APPRAISAL MEMO", 0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Sub-heading
        sub = doc.add_paragraph()
        sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = sub.add_run(f"CONFIDENTIAL | {cam.company_name.upper()} | CAM ID: {cam.cam_id}")
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(128, 128, 128)

        doc.add_paragraph(f"Generated: {cam.generated_at[:10]}  |  Loan Requested: ₹{cam.loan_requested_cr} Crore")
        doc.add_paragraph()

        # ── Decision Box ──────────────────────────────────────
        decision_colors = {
            "approved": "✅ APPROVED",
            "rejected": "❌ REJECTED",
            "review":   "🔍 REFER TO CREDIT COMMITTEE",
        }
        decision_text = decision_colors.get(cam.recommendation.decision.value, "PENDING")
        rec = cam.recommendation

        doc.add_heading("RECOMMENDATION", 1)
        p = doc.add_paragraph()
        p.add_run(f"{decision_text}\n").bold = True
        if rec.recommended_amount_cr:
            p.add_run(f"Sanctioned Limit: ₹{rec.recommended_amount_cr} Crore\n").bold = True
        if rec.interest_rate:
            p.add_run(f"Interest Rate: {rec.interest_rate}% p.a.\n").bold = True
        if rec.loan_tenure_years:
            p.add_run(f"Tenure: {rec.loan_tenure_years} years\n")

        # Reasoning
        if rec.reasoning:
            doc.add_heading("Decision Rationale", 2)
            for r in rec.reasoning:
                doc.add_paragraph(r, style="List Bullet")

        # Conditions
        if rec.conditions:
            doc.add_heading("Conditions / Covenants", 2)
            for c in rec.conditions:
                doc.add_paragraph(c, style="List Number")

        # ── Credit Score ──────────────────────────────────────
        doc.add_heading("CREDIT SCORE SUMMARY", 1)
        score = cam.score_breakdown
        score_table = doc.add_table(rows=7, cols=3)
        score_table.style = "Table Grid"
        headers = ["Parameter", "Score", "Max"]
        for i, h in enumerate(headers):
            score_table.rows[0].cells[i].text = h
            score_table.rows[0].cells[i].paragraphs[0].runs[0].bold = True

        rows_data = [
            ("Character",   score.character_score,  20),
            ("Capacity",    score.capacity_score,   20),
            ("Capital",     score.capital_score,    20),
            ("Collateral",  score.collateral_score, 20),
            ("Conditions",  score.conditions_score, 20),
            ("TOTAL",       score.total_score,      100),
        ]
        for i, (label, val, mx) in enumerate(rows_data, start=1):
            row = score_table.rows[i]
            row.cells[0].text = label
            row.cells[1].text = str(round(val, 1))
            row.cells[2].text = str(mx)

        doc.add_paragraph(f"\nRisk Level: {score.risk_level.value.upper()}")

        # ── Company Overview ──────────────────────────────────
        doc.add_heading("1. COMPANY OVERVIEW", 1)
        doc.add_paragraph(cam.company_overview or "Data not available.")

        # ── Financial Summary ─────────────────────────────────
        doc.add_heading("2. FINANCIAL SUMMARY", 1)
        m = cam.financial_metrics
        fin_table = doc.add_table(rows=9, cols=2)
        fin_table.style = "Table Grid"
        fin_data = [
            ("Revenue (₹Cr)",             m.revenue),
            ("Net Profit (₹Cr)",           m.net_profit),
            ("Total Debt (₹Cr)",           m.total_debt),
            ("Equity / Net Worth (₹Cr)",   m.equity),
            ("Total Assets (₹Cr)",         m.total_assets),
            ("DSCR",                       cam.validation_result.computed_ratios.get("dscr")),
            ("Debt / Equity Ratio",        cam.validation_result.computed_ratios.get("debt_equity_ratio")),
            ("Current Ratio",              cam.validation_result.computed_ratios.get("current_ratio")),
            ("Capacity Utilization",       f"{m.capacity_utilization}%" if m.capacity_utilization else "N/A"),
        ]
        for i, (label, val) in enumerate(fin_data):
            row = fin_table.rows[i]
            row.cells[0].text = label
            row.cells[1].text = str(round(val, 2)) if isinstance(val, float) else str(val or "N/A")

        # ── Five Cs ───────────────────────────────────────────
        doc.add_heading("3. FIVE Cs OF CREDIT", 1)
        five_cs = cam.five_cs
        for label, text in [
            ("Character",   five_cs.character),
            ("Capacity",    five_cs.capacity),
            ("Capital",     five_cs.capital),
            ("Collateral",  five_cs.collateral),
            ("Conditions",  five_cs.conditions),
        ]:
            doc.add_heading(f"3.{['Character','Capacity','Capital','Collateral','Conditions'].index(label)+1} {label}", 2)
            doc.add_paragraph(text or "N/A")

        # ── Risk Flags ────────────────────────────────────────
        doc.add_heading("4. KEY RISK FLAGS", 1)
        if score.red_flags:
            doc.add_paragraph("Red Flags:").runs[0].bold = True
            for f in score.red_flags:
                doc.add_paragraph(f, style="List Bullet")
        if score.green_flags:
            doc.add_paragraph("Positive Factors:").runs[0].bold = True
            for f in score.green_flags:
                doc.add_paragraph(f, style="List Bullet")

        # ── Validation ────────────────────────────────────────
        if cam.validation_result.flags:
            doc.add_heading("5. DATA VALIDATION ALERTS", 1)
            for flag in cam.validation_result.flags:
                doc.add_paragraph(f"[{flag.severity.value.upper()}] {flag.description}", style="List Bullet")

        # ── Research Summary ──────────────────────────────────
        if cam.research_findings:
            doc.add_heading("6. SECONDARY RESEARCH FINDINGS", 1)
            doc.add_paragraph(cam.research_findings.research_summary or "No research data available.")

        # ── Footer ────────────────────────────────────────────
        doc.add_paragraph()
        footer_para = doc.add_paragraph(
            "This Credit Appraisal Memo has been generated by an AI-assisted credit decisioning system. "
            "All figures should be verified against original source documents before final approval. "
            f"Data Sources: {', '.join(cam.data_sources_used)}"
        )
        footer_para.runs[0].font.size = Pt(8)
        footer_para.runs[0].font.color.rgb = RGBColor(128, 128, 128)

        doc.save(str(output_path))
        logger.info(f"CAM Word document saved: {output_path}")
        return output_path

    def write_pdf(self, cam: CreditAppraisalMemo, output_path: Path) -> Path:
        """Generate PDF using ReportLab."""
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.colors import HexColor, black, white
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
            from reportlab.lib.units import cm
            from reportlab.lib.enums import TA_CENTER, TA_LEFT
        except ImportError:
            logger.error("reportlab not installed")
            raise

        doc   = SimpleDocTemplate(str(output_path), pagesize=A4, topMargin=2*cm, bottomMargin=2*cm)
        story = []
        styles = getSampleStyleSheet()

        # Custom styles
        title_style = ParagraphStyle("CustomTitle",
            parent=styles["Title"],
            fontSize=18,
            textColor=HexColor("#1a1a2e"),
            spaceAfter=12,
            alignment=TA_CENTER,
        )
        h1_style = ParagraphStyle("H1",
            parent=styles["Heading1"],
            fontSize=13,
            textColor=HexColor("#16213e"),
            spaceBefore=14,
            spaceAfter=6,
        )
        body_style = ParagraphStyle("Body",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
            spaceAfter=8,
        )

        # Title
        story.append(Paragraph("CREDIT APPRAISAL MEMO", title_style))
        story.append(Paragraph(f"<font color='grey' size='9'>CONFIDENTIAL | {cam.company_name.upper()} | {cam.cam_id}</font>", styles["Normal"]))
        story.append(Paragraph(f"Generated: {cam.generated_at[:10]}", styles["Normal"]))
        story.append(Spacer(1, 0.5*cm))

        # Decision banner
        decision_color = {"approved": "#2ecc71", "rejected": "#e74c3c", "review": "#f39c12"}.get(
            cam.recommendation.decision.value, "#95a5a6"
        )
        rec = cam.recommendation
        decision_data = [[
            Paragraph(f"<b>DECISION: {cam.recommendation.decision.value.upper()}</b>", styles["Normal"]),
            Paragraph(f"Score: {cam.score_breakdown.total_score}/100", styles["Normal"]),
            Paragraph(f"Risk: {cam.score_breakdown.risk_level.value.upper()}", styles["Normal"]),
        ]]
        if rec.recommended_amount_cr:
            decision_data[0].append(Paragraph(f"Limit: ₹{rec.recommended_amount_cr}Cr @ {rec.interest_rate}%", styles["Normal"]))

        banner = Table(decision_data, colWidths=[5*cm, 3.5*cm, 3.5*cm, 4*cm])
        banner.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), HexColor(decision_color)),
            ("TEXTCOLOR",  (0, 0), (-1, -1), white),
            ("FONTSIZE",   (0, 0), (-1, -1), 10),
            ("PADDING",    (0, 0), (-1, -1), 8),
            ("BOX",        (0, 0), (-1, -1), 1, black),
        ]))
        story.append(banner)
        story.append(Spacer(1, 0.5*cm))

        # Score table
        story.append(Paragraph("CREDIT SCORE", h1_style))
        score = cam.score_breakdown
        score_data = [
            ["Parameter", "Score", "Max"],
            ["Character",  str(round(score.character_score, 1)),  "20"],
            ["Capacity",   str(round(score.capacity_score, 1)),   "20"],
            ["Capital",    str(round(score.capital_score, 1)),    "20"],
            ["Collateral", str(round(score.collateral_score, 1)), "20"],
            ["Conditions", str(round(score.conditions_score, 1)), "20"],
            ["TOTAL",      str(round(score.total_score, 1)),      "100"],
        ]
        score_table = Table(score_data, colWidths=[8*cm, 4*cm, 4*cm])
        score_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HexColor("#16213e")),
            ("TEXTCOLOR",  (0, 0), (-1, 0), white),
            ("BACKGROUND", (0, -1), (-1, -1), HexColor("#0f3460")),
            ("TEXTCOLOR",  (0, -1), (-1, -1), white),
            ("GRID",       (0, 0), (-1, -1), 0.5, HexColor("#cccccc")),
            ("FONTSIZE",   (0, 0), (-1, -1), 10),
            ("PADDING",    (0, 0), (-1, -1), 6),
        ]))
        story.append(score_table)
        story.append(Spacer(1, 0.4*cm))

        # Five Cs
        story.append(Paragraph("FIVE Cs OF CREDIT", h1_style))
        for c_name, c_text in [
            ("Character",   cam.five_cs.character),
            ("Capacity",    cam.five_cs.capacity),
            ("Capital",     cam.five_cs.capital),
            ("Collateral",  cam.five_cs.collateral),
            ("Conditions",  cam.five_cs.conditions),
        ]:
            story.append(Paragraph(f"<b>{c_name}:</b> {c_text or 'N/A'}", body_style))

        # Risk flags
        if score.red_flags:
            story.append(Paragraph("KEY RISK FLAGS", h1_style))
            for f in score.red_flags:
                story.append(Paragraph(f"• ⚠️  {f}", body_style))

        # Research
        if cam.research_findings and cam.research_findings.research_summary:
            story.append(Paragraph("RESEARCH FINDINGS", h1_style))
            story.append(Paragraph(cam.research_findings.research_summary.replace("\n", "<br/>"), body_style))

        doc.build(story)
        logger.info(f"CAM PDF saved: {output_path}")
        return output_path