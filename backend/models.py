"""
models.py - Pydantic data models for the entire pipeline
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum


class RiskLevel(str, Enum):
    LOW    = "low"
    MEDIUM = "medium"
    HIGH   = "high"


class LoanDecision(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    REVIEW   = "review"


# ─── Ingestion Layer ────────────────────────────────────────

class FinancialMetrics(BaseModel):
    """Extracted from balance sheet / P&L / GST / bank statements"""
    company_name:           Optional[str]   = None
    pan_number:             Optional[str]   = None
    gstin:                  Optional[str]   = None

    # P&L
    revenue:                Optional[float] = None   # in Crore INR
    revenue_prev_year:      Optional[float] = None
    ebitda:                 Optional[float] = None
    net_profit:             Optional[float] = None
    net_profit_prev_year:   Optional[float] = None

    # Balance sheet
    total_assets:           Optional[float] = None
    total_debt:             Optional[float] = None
    equity:                 Optional[float] = None
    current_assets:         Optional[float] = None
    current_liabilities:    Optional[float] = None
    contingent_liabilities: Optional[float] = None

    # Cash flow
    operating_cash_flow:    Optional[float] = None
    debt_repayment:         Optional[float] = None

    # GST specific
    gst_sales_declared:     Optional[float] = None   # from GSTR-3B
    gst_purchases:          Optional[float] = None   # from GSTR-2A
    bank_deposits_total:    Optional[float] = None   # from bank statement

    # Operational
    capacity_utilization:   Optional[float] = None   # 0-100%
    num_employees:          Optional[int]   = None
    years_in_business:      Optional[int]   = None
    industry_sector:        Optional[str]   = None


class DocumentExtractionResult(BaseModel):
    source_file:      str
    doc_type:         str   # "annual_report" | "bank_statement" | "gst_return" | "itr" | "legal"
    metrics:          FinancialMetrics
    raw_text_chunks:  List[str] = []
    tables_found:     int = 0
    extraction_confidence: float = 0.0   # 0-1
    warnings:         List[str] = []


# ─── Validation / Cross-check ────────────────────────────────

class FraudFlag(BaseModel):
    flag_type:   str        # "gst_bank_mismatch" | "circular_trading" | "revenue_inflation"
    severity:    RiskLevel
    description: str
    evidence:    Dict[str, Any] = {}


class ValidationResult(BaseModel):
    gst_bank_mismatch:      bool  = False
    mismatch_percentage:    float = 0.0    # how much GST > bank deposits
    circular_trading_risk:  bool  = False
    revenue_inflation_risk: bool  = False
    flags:                  List[FraudFlag] = []
    computed_ratios:        Dict[str, float] = {}


# ─── Research Agent ──────────────────────────────────────────

class NewsItem(BaseModel):
    title:       str
    source:      str
    url:         str
    date:        Optional[str] = None
    sentiment:   str = "neutral"    # positive | negative | neutral
    relevance:   str = "medium"     # high | medium | low
    summary:     str = ""


class ResearchFindings(BaseModel):
    company_name:       str
    promoter_news:      List[NewsItem] = []
    litigation_records: List[Dict]    = []
    sector_outlook:     str = ""
    regulatory_alerts:  List[str]     = []
    mca_data:           Dict[str, Any] = {}
    negative_news_count: int = 0
    research_summary:   str = ""


# ─── Primary Insights (Credit Officer Input) ─────────────────

class PrimaryInsight(BaseModel):
    site_visit_notes:      Optional[str] = None
    management_interview:  Optional[str] = None
    capacity_utilization:  Optional[float] = None   # overrides extracted value
    additional_notes:      Optional[str] = None


# ─── Credit Risk Scoring ─────────────────────────────────────

class CreditScoreBreakdown(BaseModel):
    # Five Cs scores (0-20 each, total = 100)
    character_score:   float = 0.0
    capacity_score:    float = 0.0
    capital_score:     float = 0.0
    collateral_score:  float = 0.0
    conditions_score:  float = 0.0
    total_score:       float = 0.0
    risk_level:        RiskLevel = RiskLevel.HIGH

    # SHAP-style explanations
    score_factors:     List[Dict[str, Any]] = []   # [{factor, contribution, direction}]
    red_flags:         List[str] = []
    green_flags:       List[str] = []


# ─── Recommendation ──────────────────────────────────────────

class LoanRecommendation(BaseModel):
    decision:         LoanDecision
    recommended_amount_cr: Optional[float] = None   # in Crore INR
    interest_rate:    Optional[float] = None         # %
    loan_tenure_years: Optional[int]  = None
    reasoning:        List[str] = []
    conditions:       List[str] = []   # conditions for approval


# ─── Five Cs Assessment ──────────────────────────────────────

class FiveCsAssessment(BaseModel):
    character:   str = ""   # Promoter reputation narrative
    capacity:    str = ""   # Repayment ability narrative
    capital:     str = ""   # Net worth / equity narrative
    collateral:  str = ""   # Assets pledged narrative
    conditions:  str = ""   # Market / sector conditions narrative


# ─── Master CAM Object ───────────────────────────────────────

class CreditAppraisalMemo(BaseModel):
    """The final Credit Appraisal Memo - master output object"""
    # Meta
    cam_id:           str
    generated_at:     str
    company_name:     str
    loan_requested_cr: float

    # Sections
    company_overview:     str = ""
    financial_metrics:    FinancialMetrics = FinancialMetrics()
    validation_result:    ValidationResult = ValidationResult()
    research_findings:    Optional[ResearchFindings] = None
    primary_insights:     Optional[PrimaryInsight]   = None
    five_cs:              FiveCsAssessment = FiveCsAssessment()
    score_breakdown:      CreditScoreBreakdown = CreditScoreBreakdown()
    recommendation:       LoanRecommendation = LoanRecommendation(decision=LoanDecision.REVIEW)

    # Audit trail
    data_sources_used:    List[str] = []
    pipeline_warnings:    List[str] = []


# ─── API Request/Response models ─────────────────────────────

class AnalysisRequest(BaseModel):
    company_name:      str
    loan_requested_cr: float
    primary_insights:  Optional[PrimaryInsight] = None


class AnalysisResponse(BaseModel):
    success:   bool
    cam_id:    str
    message:   str
    cam:       Optional[CreditAppraisalMemo] = None
    pdf_url:   Optional[str] = None
    docx_url:  Optional[str] = None