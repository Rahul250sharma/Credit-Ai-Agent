"""
pipeline.py - Master Pipeline Orchestrator
Ties together: Ingestion → Validation → Research → Scoring → CAM
"""

import uuid
import logging
from pathlib import Path
from typing import List, Optional
from datetime import datetime

from backend.models import (
    CreditAppraisalMemo,
    FinancialMetrics,
    ValidationResult,
    PrimaryInsight,
    AnalysisResponse,
    LoanDecision,
)
from backend.ingestion.document_parser import DocumentParser, CrossValidator
from backend.research.research_agent import ResearchAgent
from backend.scoring.credit_scorer import CreditScorer, RecommendationEngine
from backend.cam.cam_generator import CAMGenerator, CAMReportWriter
from backend.config import config

logger = logging.getLogger(__name__)


class CreditPipeline:
    """
    End-to-end credit analysis pipeline.

    Flow:
    1. Parse all uploaded documents (PDF, Excel, etc.)
    2. Cross-validate financial data across sources
    3. Run web research agent for secondary intelligence
    4. Score Five Cs of Credit with explanations
    5. Generate loan recommendation
    6. Produce CAM (Word + PDF)
    """

    def __init__(self):
        self.parser      = DocumentParser()
        self.validator   = CrossValidator()
        self.researcher  = ResearchAgent()
        self.scorer      = CreditScorer()
        self.recommender = RecommendationEngine()
        self.cam_gen     = CAMGenerator()
        self.cam_writer  = CAMReportWriter()

    def run(
        self,
        company_name:       str,
        loan_requested_cr:  float,
        file_paths:         List[str],
        primary_insights:   Optional[PrimaryInsight] = None,
        run_research:       bool = True,
    ) -> AnalysisResponse:
        """
        Run the full pipeline.

        Args:
            company_name:      Name of applicant company
            loan_requested_cr: Loan amount in Crore INR
            file_paths:        List of uploaded document paths
            primary_insights:  Credit officer's site visit notes
            run_research:      Whether to run web research (set False for demo/testing)

        Returns:
            AnalysisResponse with full CAM and download links
        """
        cam_id = f"CAM-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        warnings = []
        data_sources = []

        logger.info(f"=== Starting pipeline: {cam_id} for {company_name} ===")

        # ── STEP 1: Document Ingestion ────────────────────────
        logger.info("Step 1: Ingesting documents...")
        extractions = []
        for fp in file_paths:
            try:
                result = self.parser.parse_document(fp)
                extractions.append(result)
                data_sources.append(Path(fp).name)
                logger.info(f"  ✓ Parsed: {Path(fp).name} ({result.doc_type})")
            except Exception as e:
                msg = f"Failed to parse {Path(fp).name}: {e}"
                logger.warning(msg)
                warnings.append(msg)

        # Merge extracted metrics (prefer annual report > ITR > others)
        merged_metrics = self._merge_all_metrics(extractions)
        if not merged_metrics.company_name:
            merged_metrics.company_name = company_name

        # Apply primary insight overrides
        if primary_insights and primary_insights.capacity_utilization is not None:
            merged_metrics.capacity_utilization = primary_insights.capacity_utilization

        # ── STEP 2: Cross-validation ──────────────────────────
        logger.info("Step 2: Cross-validating data...")
        validation = self.validator.validate(extractions)
        if validation.flags:
            logger.warning(f"  ⚠️  {len(validation.flags)} validation flag(s) found")

        # ── STEP 3: Web Research ──────────────────────────────
        research = None
        if run_research:
            logger.info("Step 3: Running research agent...")
            try:
                research = self.researcher.research(
                    company_name=company_name,
                    industry_sector=merged_metrics.industry_sector,
                    primary_insights=primary_insights,
                )
                data_sources.append("web_research")
                logger.info(f"  ✓ Research complete: {research.negative_news_count} negative news found")
            except Exception as e:
                msg = f"Research agent failed: {e}"
                logger.warning(msg)
                warnings.append(msg)
        else:
            logger.info("Step 3: Research skipped (run_research=False)")

        # ── STEP 4: Credit Scoring ────────────────────────────
        logger.info("Step 4: Scoring credit risk...")
        score_breakdown = self.scorer.score(
            metrics=merged_metrics,
            validation=validation,
            research=research,
            insights=primary_insights,
            loan_requested_cr=loan_requested_cr,
        )
        logger.info(
            f"  ✓ Score: {score_breakdown.total_score}/100 "
            f"({score_breakdown.risk_level.value.upper()} risk)"
        )

        # ── STEP 5: Recommendation ────────────────────────────
        logger.info("Step 5: Generating recommendation...")
        recommendation = self.recommender.recommend(
            score_breakdown=score_breakdown,
            metrics=merged_metrics,
            loan_requested_cr=loan_requested_cr,
        )
        logger.info(f"  ✓ Decision: {recommendation.decision.value.upper()}")

        # ── STEP 6: CAM Generation ────────────────────────────
        logger.info("Step 6: Generating CAM report...")
        cam = self.cam_gen.generate_cam(
            cam_id=cam_id,
            company_name=company_name,
            loan_requested_cr=loan_requested_cr,
            metrics=merged_metrics,
            validation=validation,
            research=research,
            score_breakdown=score_breakdown,
            recommendation=recommendation,
            primary_insights=primary_insights,
            data_sources=data_sources,
        )
        cam.pipeline_warnings = warnings

        # ── STEP 7: Export to files ───────────────────────────
        logger.info("Step 7: Writing CAM to Word and PDF...")
        output_dir = config.OUTPUT_DIR
        docx_path  = output_dir / f"{cam_id}.docx"
        pdf_path   = output_dir / f"{cam_id}.pdf"

        docx_url = None
        pdf_url  = None

        try:
            self.cam_writer.write_docx(cam, docx_path)
            docx_url = f"/outputs/{cam_id}.docx"
        except Exception as e:
            warnings.append(f"Word export failed: {e}")
            logger.error(f"Word export error: {e}")

        try:
            self.cam_writer.write_pdf(cam, pdf_path)
            pdf_url = f"/outputs/{cam_id}.pdf"
        except Exception as e:
            warnings.append(f"PDF export failed: {e}")
            logger.error(f"PDF export error: {e}")

        logger.info(f"=== Pipeline complete: {cam_id} ===")

        return AnalysisResponse(
            success=True,
            cam_id=cam_id,
            message=f"Analysis complete. Decision: {recommendation.decision.value.upper()}",
            cam=cam,
            pdf_url=pdf_url,
            docx_url=docx_url,
        )

    def _merge_all_metrics(self, extractions) -> FinancialMetrics:
        """Merge financial metrics from all documents intelligently."""
        if not extractions:
            return FinancialMetrics()

        # Priority: annual_report > itr > gst_return > bank_statement
        priority = {"annual_report": 1, "itr": 2, "gst_return": 3, "bank_statement": 4, "other": 9}
        sorted_ext = sorted(
            extractions,
            key=lambda x: priority.get(x.doc_type, 9)
        )

        merged = FinancialMetrics()
        for ext in sorted_ext:
            m = ext.metrics
            for field, value in m.model_dump().items():
                if value is not None and getattr(merged, field) is None:
                    setattr(merged, field, value)

        return merged