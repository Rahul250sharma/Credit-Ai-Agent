"""
scoring/credit_scorer.py
Pillar 3a: Credit Risk Engine
- Scores company across Five Cs of Credit
- Explainable scoring using rule-based + ML hybrid
- SHAP-style factor attribution
"""

import logging
from typing import Dict, List, Optional, Tuple
import numpy as np

from backend.models import (
    FinancialMetrics,
    ValidationResult,
    ResearchFindings,
    PrimaryInsight,
    CreditScoreBreakdown,
    LoanRecommendation,
    RiskLevel,
    LoanDecision,
)
from backend.config import config

logger = logging.getLogger(__name__)


class CreditScorer:
    """
    Five Cs of Credit scoring engine.
    Each C is scored 0-20, total = 100.
    Fully explainable - every point deduction has a reason.
    """

    def score(
        self,
        metrics:     FinancialMetrics,
        validation:  ValidationResult,
        research:    Optional[ResearchFindings],
        insights:    Optional[PrimaryInsight],
        loan_requested_cr: float,
    ) -> CreditScoreBreakdown:

        breakdown = CreditScoreBreakdown()
        factors   = []
        red_flags = []
        green_flags = []

        # Apply primary insights overrides
        if insights:
            if insights.capacity_utilization is not None:
                metrics.capacity_utilization = insights.capacity_utilization

        # ── 1. CHARACTER (0-20) ──────────────────────────────
        char_score, char_factors = self._score_character(research, metrics)
        breakdown.character_score = char_score
        factors.extend(char_factors)

        # ── 2. CAPACITY (0-20) ───────────────────────────────
        cap_score, cap_factors = self._score_capacity(metrics, validation)
        breakdown.capacity_score = cap_score
        factors.extend(cap_factors)

        # ── 3. CAPITAL (0-20) ────────────────────────────────
        capital_score, capital_factors = self._score_capital(metrics, validation)
        breakdown.capital_score = capital_score
        factors.extend(capital_factors)

        # ── 4. COLLATERAL (0-20) ─────────────────────────────
        coll_score, coll_factors = self._score_collateral(metrics, loan_requested_cr)
        breakdown.collateral_score = coll_score
        factors.extend(coll_factors)

        # ── 5. CONDITIONS (0-20) ─────────────────────────────
        cond_score, cond_factors = self._score_conditions(research, metrics, validation)
        breakdown.conditions_score = cond_score
        factors.extend(cond_factors)

        # ── Total & Risk Level ────────────────────────────────
        total = char_score + cap_score + capital_score + coll_score + cond_score
        breakdown.total_score = round(total, 1)
        breakdown.risk_level  = self._get_risk_level(total)

        # ── Red / Green flags ─────────────────────────────────
        for f in factors:
            if f["contribution"] < -2:
                red_flags.append(f["description"])
            elif f["contribution"] > 2:
                green_flags.append(f["description"])

        # Extra explicit flags
        if validation.gst_bank_mismatch:
            red_flags.append("GST-Bank statement mismatch detected (possible revenue inflation)")
        if validation.circular_trading_risk:
            red_flags.append("Circular trading risk detected in GST data")
        if research and research.negative_news_count > 3:
            red_flags.append(f"{research.negative_news_count} negative news articles found")

        breakdown.score_factors = factors
        breakdown.red_flags     = red_flags
        breakdown.green_flags   = green_flags

        return breakdown

    # ── Five C Scorers ───────────────────────────────────────

    def _score_character(
        self,
        research: Optional[ResearchFindings],
        metrics:  FinancialMetrics,
    ) -> Tuple[float, List[Dict]]:
        """Character = promoter reputation, litigation, negative news."""
        score   = 20.0
        factors = []

        if not research:
            factors.append(self._factor("No research data", -2, "Research unavailable"))
            return max(0, score - 2), factors

        # Negative news penalty
        neg_news = research.negative_news_count
        if neg_news == 0:
            score += 0
            factors.append(self._factor("Clean public record", 3, "No negative news found"))
        elif neg_news <= 2:
            score -= 4
            factors.append(self._factor("Negative news", -4, f"{neg_news} negative article(s) found"))
        elif neg_news <= 5:
            score -= 8
            factors.append(self._factor("Multiple negative news", -8, f"{neg_news} negative articles found"))
        else:
            score -= 12
            factors.append(self._factor("Severe negative press", -12, f"{neg_news}+ negative articles — significant reputational risk"))

        # Litigation penalty
        litigations = len(research.litigation_records)
        if litigations == 0:
            factors.append(self._factor("No litigation", 2, "No court cases found on eCourts"))
        elif litigations <= 2:
            score -= 4
            factors.append(self._factor("Minor litigation", -4, f"{litigations} court case(s) found"))
        else:
            score -= 8
            factors.append(self._factor("Heavy litigation", -8, f"{litigations} court cases — legal risk elevated"))

        # MCA status
        mca_status = research.mca_data.get("status", "").lower()
        if "strike" in mca_status or "dissolved" in mca_status:
            score -= 10
            factors.append(self._factor("MCA Strike Off", -10, "Company is struck off on MCA21 portal"))
        elif mca_status == "active":
            factors.append(self._factor("Active MCA Status", 1, "Company active on MCA21"))

        return (max(0.0, min(20.0, score)), factors)

    def _score_capacity(
        self,
        metrics:    FinancialMetrics,
        validation: ValidationResult,
    ) -> Tuple[float, List[Dict]]:
        """Capacity = ability to repay; DSCR, revenue growth, margins."""
        score   = 10.0   # start at middle
        factors = []
        ratios  = validation.computed_ratios

        # DSCR — most important single metric
        dscr = ratios.get("dscr")
        if dscr is not None:
            if dscr >= 2.0:
                score += 8
                factors.append(self._factor("Excellent DSCR", 8, f"DSCR={dscr:.2f} — strong debt repayment capacity"))
            elif dscr >= 1.5:
                score += 5
                factors.append(self._factor("Good DSCR", 5, f"DSCR={dscr:.2f} — adequate repayment capacity"))
            elif dscr >= 1.0:
                score += 2
                factors.append(self._factor("Borderline DSCR", 2, f"DSCR={dscr:.2f} — marginal repayment buffer"))
            else:
                score -= 5
                factors.append(self._factor("Poor DSCR", -5, f"DSCR={dscr:.2f} — insufficient cash flow for debt service"))

        # Revenue growth
        if metrics.revenue and metrics.revenue_prev_year and metrics.revenue_prev_year > 0:
            growth = (metrics.revenue - metrics.revenue_prev_year) / metrics.revenue_prev_year
            if growth >= 0.15:
                score += 4
                factors.append(self._factor("Strong revenue growth", 4, f"Revenue grew {growth*100:.1f}% YoY"))
            elif growth >= 0.05:
                score += 2
                factors.append(self._factor("Moderate revenue growth", 2, f"Revenue grew {growth*100:.1f}% YoY"))
            elif growth < 0:
                score -= 4
                factors.append(self._factor("Revenue decline", -4, f"Revenue fell {abs(growth)*100:.1f}% YoY"))

        # Net margin
        if metrics.net_profit and metrics.revenue and metrics.revenue > 0:
            margin = metrics.net_profit / metrics.revenue
            if margin >= 0.10:
                score += 3
                factors.append(self._factor("Healthy profit margin", 3, f"Net margin={margin*100:.1f}%"))
            elif margin < 0:
                score -= 4
                factors.append(self._factor("Loss-making", -4, f"Net loss (margin={margin*100:.1f}%)"))

        # Capacity utilization (from site visit)
        util = metrics.capacity_utilization
        if util is not None:
            if util >= 75:
                score += 2
                factors.append(self._factor("High capacity utilization", 2, f"Factory running at {util}%"))
            elif util < 40:
                score -= 4
                factors.append(self._factor("Low capacity utilization", -4, f"Factory at {util}% — operational risk"))

        return (max(0.0, min(20.0, score)), factors)

    def _score_capital(
        self,
        metrics:    FinancialMetrics,
        validation: ValidationResult,
    ) -> Tuple[float, List[Dict]]:
        """Capital = net worth, leverage, equity base."""
        score   = 10.0
        factors = []
        ratios  = validation.computed_ratios

        # Debt/Equity ratio
        der = ratios.get("debt_equity_ratio")
        if der is not None:
            if der <= 1.0:
                score += 8
                factors.append(self._factor("Low leverage", 8, f"Debt/Equity={der:.2f} — conservatively financed"))
            elif der <= 2.0:
                score += 4
                factors.append(self._factor("Moderate leverage", 4, f"Debt/Equity={der:.2f} — acceptable"))
            elif der <= 3.0:
                score -= 2
                factors.append(self._factor("High leverage", -2, f"Debt/Equity={der:.2f} — elevated debt burden"))
            else:
                score -= 6
                factors.append(self._factor("Very high leverage", -6, f"Debt/Equity={der:.2f} — over-leveraged"))

        # Contingent liabilities
        if metrics.contingent_liabilities and metrics.equity:
            cont_ratio = metrics.contingent_liabilities / max(metrics.equity, 1)
            if cont_ratio > 0.5:
                score -= 4
                factors.append(self._factor("High contingent liabilities", -4,
                    f"Contingent liabilities = {cont_ratio*100:.0f}% of equity"))

        # Equity size (absolute)
        if metrics.equity:
            if metrics.equity >= 100:
                score += 2
                factors.append(self._factor("Strong equity base", 2, f"Net worth ₹{metrics.equity}Cr"))
            elif metrics.equity < 10:
                score -= 3
                factors.append(self._factor("Thin equity base", -3, f"Net worth only ₹{metrics.equity}Cr"))

        return (max(0.0, min(20.0, score)), factors)

    def _score_collateral(
        self,
        metrics:           FinancialMetrics,
        loan_requested_cr: float,
    ) -> Tuple[float, List[Dict]]:
        """Collateral = security coverage for the loan."""
        score   = 10.0
        factors = []

        # Compute collateral from available assets
        collateral_estimate = 0.0
        if metrics.total_assets:
            # Typically 60-70% of assets are encumberable
            collateral_estimate = metrics.total_assets * 0.65

        if collateral_estimate > 0 and loan_requested_cr > 0:
            coverage = collateral_estimate / loan_requested_cr
            if coverage >= 2.0:
                score += 8
                factors.append(self._factor("Excellent collateral coverage", 8,
                    f"Collateral covers {coverage:.1f}x loan amount"))
            elif coverage >= 1.5:
                score += 5
                factors.append(self._factor("Good collateral coverage", 5,
                    f"Collateral covers {coverage:.1f}x loan amount"))
            elif coverage >= 1.0:
                score += 2
                factors.append(self._factor("Adequate collateral", 2,
                    f"Collateral covers {coverage:.1f}x loan amount"))
            elif coverage >= 0.7:
                score -= 3
                factors.append(self._factor("Partial collateral", -3,
                    f"Collateral only {coverage:.1f}x — below threshold"))
            else:
                score -= 6
                factors.append(self._factor("Insufficient collateral", -6,
                    f"Collateral only {coverage:.1f}x — significant uncovered exposure"))
        else:
            score -= 5
            factors.append(self._factor("Collateral unknown", -5, "Insufficient data on assets/collateral"))

        return (max(0.0, min(20.0, score)), factors)

    def _score_conditions(
        self,
        research:   Optional[ResearchFindings],
        metrics:    FinancialMetrics,
        validation: ValidationResult,
    ) -> Tuple[float, List[Dict]]:
        """Conditions = market environment, sector health, fraud flags."""
        score   = 14.0   # start slightly positive
        factors = []

        # Sector outlook sentiment
        if research and research.sector_outlook:
            outlook = research.sector_outlook.lower()
            positive_words = ["strong", "growth", "robust", "positive", "expanding", "boom"]
            negative_words = ["declining", "headwind", "weak", "challenging", "slowdown", "crisis"]
            pos = sum(1 for w in positive_words if w in outlook)
            neg = sum(1 for w in negative_words if w in outlook)
            if pos > neg:
                score += 4
                factors.append(self._factor("Positive sector outlook", 4, "Sector shows positive growth signals"))
            elif neg > pos:
                score -= 4
                factors.append(self._factor("Negative sector outlook", -4, "Sector facing headwinds"))

        # Regulatory alerts
        if research and research.regulatory_alerts:
            score -= min(6, len(research.regulatory_alerts) * 2)
            factors.append(self._factor("Regulatory concerns", -len(research.regulatory_alerts)*2,
                f"{len(research.regulatory_alerts)} regulatory alert(s) found"))

        # Fraud flags from validation
        for flag in validation.flags:
            if flag.severity == RiskLevel.HIGH:
                score -= 5
                factors.append(self._factor(f"Fraud flag: {flag.flag_type}", -5, flag.description))
            elif flag.severity == RiskLevel.MEDIUM:
                score -= 3
                factors.append(self._factor(f"Risk flag: {flag.flag_type}", -3, flag.description))

        # Years in business (stability)
        if metrics.years_in_business:
            if metrics.years_in_business >= 10:
                score += 2
                factors.append(self._factor("Established business", 2, f"Operating for {metrics.years_in_business} years"))
            elif metrics.years_in_business < 3:
                score -= 3
                factors.append(self._factor("New business", -3, f"Only {metrics.years_in_business} year(s) old — higher risk"))

        return (max(0.0, min(20.0, score)), factors)

    # ── Helpers ──────────────────────────────────────────────

    def _factor(self, name: str, contribution: float, description: str) -> Dict:
        direction = "positive" if contribution > 0 else "negative" if contribution < 0 else "neutral"
        return {"factor": name, "contribution": contribution, "direction": direction, "description": description}

    def _get_risk_level(self, score: float) -> RiskLevel:
        if score >= 75:
            return RiskLevel.LOW
        elif score >= 50:
            return RiskLevel.MEDIUM
        return RiskLevel.HIGH


class RecommendationEngine:
    """Generate loan amount, rate, and decision from credit score."""

    def recommend(
        self,
        score_breakdown:    CreditScoreBreakdown,
        metrics:            FinancialMetrics,
        loan_requested_cr:  float,
    ) -> LoanRecommendation:

        score  = score_breakdown.total_score
        risk   = score_breakdown.risk_level
        reasoning = []
        conditions = []

        # ── Decision ─────────────────────────────────────────
        # Hard reject conditions
        if len(score_breakdown.red_flags) >= 3 and score < 45:
            decision = LoanDecision.REJECTED
        elif score < 40:
            decision = LoanDecision.REJECTED
        elif score >= 65:
            decision = LoanDecision.APPROVED
        else:
            decision = LoanDecision.REVIEW

        # ── Loan amount ───────────────────────────────────────
        recommended_amount = None
        if decision != LoanDecision.REJECTED:
            # Base: max 30% of annual revenue OR 4x operating cash flow
            max_by_revenue = (metrics.revenue or 0) * 0.30
            max_by_cashflow = (metrics.operating_cash_flow or 0) * 4.0
            max_by_equity   = (metrics.equity or 0) * 1.5

            # Take conservative estimate
            candidates = [v for v in [max_by_revenue, max_by_cashflow, max_by_equity] if v > 0]
            if candidates:
                base_max = min(candidates)
            else:
                base_max = loan_requested_cr * 0.5

            # Adjust by risk
            multiplier = {"low": 1.0, "medium": 0.75, "high": 0.5}.get(risk.value, 0.5)
            recommended_amount = round(min(loan_requested_cr, base_max * multiplier), 1)

            if recommended_amount < 1:
                decision = LoanDecision.REJECTED
                recommended_amount = None
            else:
                reasoning.append(
                    f"Loan amount of ₹{recommended_amount}Cr recommended based on "
                    f"revenue capacity and {risk.value} risk profile."
                )

        # ── Interest rate ─────────────────────────────────────
        interest_rate = None
        if decision != LoanDecision.REJECTED and recommended_amount:
            base_rate = config.INTEREST_RATES[risk.value]
            # Spread adjustment based on score
            spread = max(0, (65 - score) * 0.05)
            interest_rate = round(base_rate + spread, 2)
            reasoning.append(f"Interest rate of {interest_rate}% reflects {risk.value} risk pricing.")

        # ── Reasoning ─────────────────────────────────────────
        for flag in score_breakdown.green_flags[:3]:
            reasoning.append(f"✅ {flag}")
        for flag in score_breakdown.red_flags[:3]:
            reasoning.append(f"⚠️  {flag}")

        if decision == LoanDecision.REJECTED:
            reasoning.append(
                "Loan rejected due to combination of: " +
                "; ".join(score_breakdown.red_flags[:3])
            )

        # ── Conditions ────────────────────────────────────────
        if decision == LoanDecision.APPROVED:
            conditions.append("Monthly GST and bank statement submission required")
            conditions.append("Quarterly review of financial performance")
            if score_breakdown.risk_level == RiskLevel.MEDIUM:
                conditions.append("Personal guarantee from promoters required")
                conditions.append("Collateral security of 125% of loan amount")
        elif decision == LoanDecision.REVIEW:
            conditions.append("Escalate to credit committee for manual review")
            conditions.append("Request audited financials for last 3 years")
            conditions.append("Conduct factory visit before final approval")

        return LoanRecommendation(
            decision=decision,
            recommended_amount_cr=recommended_amount,
            interest_rate=interest_rate,
            loan_tenure_years=5 if decision == LoanDecision.APPROVED else None,
            reasoning=reasoning,
            conditions=conditions,
        )