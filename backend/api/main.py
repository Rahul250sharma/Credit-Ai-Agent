"""
api/main.py - FastAPI Application
"""

import os
import uuid
import logging
import shutil
import traceback
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# App is ALWAYS created first so uvicorn can always find it
app = FastAPI(
    title="Credit Decisioning Engine API",
    description="AI-powered CAM Generator for Indian Corporate Lending",
    version="1.0.0",
    docs_url="/docs",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

PIPELINE_READY = False
pipeline = None
config = None

try:
    from backend.config import config as _config
    config = _config
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/outputs", StaticFiles(directory=str(config.OUTPUT_DIR)), name="outputs")
    from backend.pipeline import CreditPipeline
    pipeline = CreditPipeline()
    PIPELINE_READY = True
    logger.info("Pipeline loaded successfully")
except Exception as _e:
    logger.error(f"Pipeline failed to load: {_e}")
    traceback.print_exc()
    class _FallbackConfig:
        OUTPUT_DIR = Path("./data/outputs")
        UPLOAD_DIR = Path("./data/uploads")
        LLM_PROVIDER = "none"
        USE_DUCKDUCKGO = True
    config = _FallbackConfig()
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

jobs: dict = {}

@app.get("/health")
def health_check():
    return {
        "status": "ok" if PIPELINE_READY else "degraded",
        "pipeline_ready": PIPELINE_READY,
        "llm_provider": getattr(config, "LLM_PROVIDER", "unknown"),
    }

@app.post("/api/analyze")
async def analyze_company(
    company_name:     str             = Form(...),
    loan_amount_cr:   float           = Form(...),
    run_research:     bool            = Form(True),
    site_visit_notes: Optional[str]   = Form(None),
    capacity_util:    Optional[float] = Form(None),
    management_notes: Optional[str]   = Form(None),
    files:            List[UploadFile] = File(...),
):
    if not PIPELINE_READY:
        raise HTTPException(status_code=503, detail="Pipeline not ready. Check server logs.")
    from backend.models import PrimaryInsight
    session_dir = config.UPLOAD_DIR / uuid.uuid4().hex
    session_dir.mkdir(parents=True, exist_ok=True)
    saved_paths = []
    for f in files:
        if f.filename:
            dest = session_dir / f.filename
            with open(dest, "wb") as buf:
                shutil.copyfileobj(f.file, buf)
            saved_paths.append(str(dest))
    if not saved_paths:
        raise HTTPException(status_code=400, detail="No valid files uploaded")
    primary_insights = None
    if site_visit_notes or capacity_util is not None or management_notes:
        primary_insights = PrimaryInsight(
            site_visit_notes=site_visit_notes,
            capacity_utilization=capacity_util,
            management_interview=management_notes,
        )
    try:
        result = pipeline.run(
            company_name=company_name,
            loan_requested_cr=loan_amount_cr,
            file_paths=saved_paths,
            primary_insights=primary_insights,
            run_research=run_research,
        )
        if result.cam_id:
            jobs[result.cam_id] = result
        return result
    except Exception as e:
        logger.exception(e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/analysis/{cam_id}")
def get_analysis(cam_id: str):
    if cam_id not in jobs:
        raise HTTPException(status_code=404, detail="Not found")
    return jobs[cam_id]

@app.get("/api/download/{cam_id}/docx")
def download_docx(cam_id: str):
    path = config.OUTPUT_DIR / f"{cam_id}.docx"
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(path), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", filename=f"CAM_{cam_id}.docx")

@app.get("/api/download/{cam_id}/pdf")
def download_pdf(cam_id: str):
    path = config.OUTPUT_DIR / f"{cam_id}.pdf"
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(path), media_type="application/pdf", filename=f"CAM_{cam_id}.pdf")

@app.post("/api/demo")
def run_demo(company_name: str = "ABC Steel Pvt Ltd", loan_amount_cr: float = 25.0):
    from backend.models import (FinancialMetrics, ValidationResult, ResearchFindings,
        FraudFlag, RiskLevel, NewsItem, PrimaryInsight, AnalysisResponse)
    from backend.scoring.credit_scorer import CreditScorer, RecommendationEngine
    from backend.cam.cam_generator import CAMGenerator, CAMReportWriter
    from datetime import datetime

    metrics = FinancialMetrics(
        company_name=company_name, gstin="27AABCA1234Z1Z5", industry_sector="steel",
        revenue=120.0, revenue_prev_year=106.0, ebitda=18.0, net_profit=9.5,
        total_debt=48.0, equity=80.0, total_assets=160.0, current_assets=45.0,
        current_liabilities=32.0, contingent_liabilities=12.0, operating_cash_flow=14.0,
        debt_repayment=8.5, gst_sales_declared=118.0, bank_deposits_total=95.0,
        capacity_utilization=62.0, years_in_business=12,
    )
    validation = ValidationResult(
        gst_bank_mismatch=True, mismatch_percentage=24.2,
        computed_ratios={"debt_equity_ratio": 0.6, "current_ratio": 1.41, "dscr": 1.65, "debt_to_revenue": 0.4},
        flags=[FraudFlag(flag_type="gst_bank_mismatch", severity=RiskLevel.MEDIUM,
            description="GST declared sales (₹118Cr) are 24.2% higher than bank deposits (₹95Cr)",
            evidence={"gst_sales_cr": 118, "bank_deposits_cr": 95})]
    )
    research = ResearchFindings(
        company_name=company_name, negative_news_count=1,
        litigation_records=[{"case_number": "CS/2021/1234", "court": "Bombay HC", "status": "Pending", "year": "2021"}],
        sector_outlook="Steel sector facing moderate headwinds from Chinese imports; domestic infrastructure demand providing support.",
        regulatory_alerts=[], mca_data={"status": "Active", "cin": "U27100MH2012PTC123456"},
        promoter_news=[
            NewsItem(title="ABC Steel wins infrastructure contract", source="Economic Times",
                url="https://example.com", sentiment="positive", relevance="high",
                summary="Company secures ₹200Cr contract."),
            NewsItem(title="ABC Steel promoter under ED inquiry", source="Business Standard",
                url="https://example.com/2", sentiment="negative", relevance="high",
                summary="ED inquiry into GST discrepancies."),
        ],
        research_summary="⚠️ 1 negative news found.\n⚠️ 1 litigation record found.\n✅ Active on MCA21.\n📊 Steel sector moderate headwinds.\n🏭 Capacity: 62%",
    )
    primary_insights = PrimaryInsight(site_visit_notes="Factory at ~60% capacity. New furnace being installed.", capacity_utilization=62.0)
    scorer = CreditScorer()
    score  = scorer.score(metrics, validation, research, primary_insights, loan_amount_cr)
    rec    = RecommendationEngine().recommend(score, metrics, loan_amount_cr)
    cam_id = f"DEMO-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    cam    = CAMGenerator().generate_cam(cam_id=cam_id, company_name=company_name,
        loan_requested_cr=loan_amount_cr, metrics=metrics, validation=validation,
        research=research, score_breakdown=score, recommendation=rec,
        primary_insights=primary_insights, data_sources=["demo_synthetic_data"])
    writer = CAMReportWriter()
    try: writer.write_docx(cam, config.OUTPUT_DIR / f"{cam_id}.docx")
    except Exception as e: logger.warning(f"DOCX failed: {e}")
    try: writer.write_pdf(cam, config.OUTPUT_DIR / f"{cam_id}.pdf")
    except Exception as e: logger.warning(f"PDF failed: {e}")
    result = AnalysisResponse(success=True, cam_id=cam_id,
        message=f"Demo complete. Decision: {rec.decision.value.upper()}", cam=cam,
        pdf_url=f"/outputs/{cam_id}.pdf", docx_url=f"/outputs/{cam_id}.docx")
    jobs[cam_id] = result
    return result

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.api.main:app", host="0.0.0.0", port=8000, reload=True)