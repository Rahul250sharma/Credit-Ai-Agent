"""
research/research_agent.py
Pillar 2: The Research Agent - Digital Credit Manager
- Searches web for promoter news, litigation, sector trends
- Queries MCA, eCourts (scraping)
- Integrates primary insights from credit officer
"""

import re
import time
import logging
import asyncio
from typing import List, Dict, Optional
from datetime import datetime

import requests
from bs4 import BeautifulSoup

from backend.models import ResearchFindings, NewsItem, PrimaryInsight
from backend.config import config

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


class ResearchAgent:
    """
    AI-powered research agent that acts like a digital credit manager.
    Gathers secondary intelligence from the web about the company.
    """

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def research(
        self,
        company_name: str,
        promoter_name: Optional[str] = None,
        industry_sector: Optional[str] = None,
        primary_insights: Optional[PrimaryInsight] = None,
    ) -> ResearchFindings:
        """Run complete research pipeline for a company."""

        logger.info(f"Starting research for: {company_name}")
        findings = ResearchFindings(company_name=company_name)

        # 1. News search
        queries = self._build_search_queries(company_name, promoter_name, industry_sector)
        all_news = []
        for query in queries:
            news = self._search_news(query)
            all_news.extend(news)
            time.sleep(0.5)  # polite crawling

        # Deduplicate by URL
        seen_urls = set()
        unique_news = []
        for item in all_news:
            if item.url not in seen_urls:
                seen_urls.add(item.url)
                unique_news.append(item)

        findings.promoter_news = unique_news
        findings.negative_news_count = sum(1 for n in unique_news if n.sentiment == "negative")

        # 2. MCA data
        findings.mca_data = self._fetch_mca_data(company_name)

        # 3. Litigation check
        findings.litigation_records = self._check_ecourts(company_name)

        # 4. Sector outlook
        if industry_sector:
            findings.sector_outlook = self._get_sector_outlook(industry_sector)

        # 5. RBI / Regulatory alerts
        findings.regulatory_alerts = self._check_regulatory_alerts(company_name, industry_sector)

        # 6. Synthesize summary
        findings.research_summary = self._synthesize_summary(findings, primary_insights)

        return findings

    # ── Search Query Builder ────────────────────────────────

    def _build_search_queries(
        self,
        company: str,
        promoter: Optional[str],
        sector: Optional[str],
    ) -> List[str]:
        """Build targeted search queries for Indian corporate research."""
        queries = [
            f'"{company}" fraud OR scam OR default India',
            f'"{company}" litigation court case India',
            f'"{company}" news India 2023 2024',
        ]
        if promoter:
            queries += [
                f'"{promoter}" fraud OR scandal India',
                f'"{promoter}" promoter director news',
            ]
        if sector:
            queries += [
                f'{sector} sector India outlook 2024',
                f'{sector} industry RBI regulation India',
            ]
        return queries

    # ── Web Search ──────────────────────────────────────────

    def _search_news(self, query: str) -> List[NewsItem]:
        """Search using DuckDuckGo (no API key needed) or SerpAPI."""
        if config.USE_DUCKDUCKGO:
            return self._duckduckgo_search(query)
        else:
            return self._serp_api_search(query)

    def _duckduckgo_search(self, query: str) -> List[NewsItem]:
        """Use duckduckgo-search library for free web search."""
        try:
            from duckduckgo_search import DDGS
            items = []
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=5))
                for r in results:
                    sentiment = self._classify_sentiment(r.get("title", "") + " " + r.get("body", ""))
                    items.append(NewsItem(
                        title=r.get("title", ""),
                        source=r.get("href", "").split("/")[2] if r.get("href") else "unknown",
                        url=r.get("href", ""),
                        date=None,
                        sentiment=sentiment,
                        relevance=self._classify_relevance(r.get("title", ""), query),
                        summary=r.get("body", "")[:300],
                    ))
            return items
        except Exception as e:
            logger.warning(f"DuckDuckGo search failed for '{query}': {e}")
            return []

    def _serp_api_search(self, query: str) -> List[NewsItem]:
        """Use SerpAPI for more reliable search results."""
        try:
            url    = "https://serpapi.com/search"
            params = {"q": query, "api_key": config.SERP_API_KEY, "num": 5, "gl": "in", "hl": "en"}
            resp   = self.session.get(url, params=params, timeout=10)
            data   = resp.json()

            items = []
            for r in data.get("organic_results", []):
                sentiment = self._classify_sentiment(r.get("title", "") + " " + r.get("snippet", ""))
                items.append(NewsItem(
                    title=r.get("title", ""),
                    source=r.get("displayed_link", ""),
                    url=r.get("link", ""),
                    sentiment=sentiment,
                    relevance=self._classify_relevance(r.get("title", ""), query),
                    summary=r.get("snippet", ""),
                ))
            return items
        except Exception as e:
            logger.warning(f"SerpAPI search failed: {e}")
            return []

    # ── Sentiment & Relevance Classification ────────────────

    def _classify_sentiment(self, text: str) -> str:
        """Rule-based sentiment for financial/legal news."""
        text_lower = text.lower()
        negative_keywords = [
            "fraud", "scam", "default", "bankrupt", "insolvency", "npa", "wilful defaulter",
            "arrest", "ed raid", "cbi", "fir", "cheating", "money laundering", "sebi action",
            "nclt", "ifs", "winding up", "penalty", "suspended", "cancelled license",
        ]
        positive_keywords = [
            "profit", "growth", "expansion", "award", "recognition", "export", "ipo",
            "partnership", "contract", "revenue growth", "strong performance",
        ]
        neg_count = sum(1 for k in negative_keywords if k in text_lower)
        pos_count = sum(1 for k in positive_keywords if k in text_lower)

        if neg_count > pos_count:
            return "negative"
        elif pos_count > neg_count:
            return "positive"
        return "neutral"

    def _classify_relevance(self, title: str, query: str) -> str:
        """Estimate result relevance to query."""
        query_words = set(query.lower().split())
        title_words = set(title.lower().split())
        overlap = len(query_words & title_words) / max(len(query_words), 1)
        if overlap > 0.4:
            return "high"
        elif overlap > 0.2:
            return "medium"
        return "low"

    # ── MCA Data Fetching ────────────────────────────────────

    def _fetch_mca_data(self, company_name: str) -> Dict:
        """
        Fetch company data from MCA21 portal.
        Uses public search (no auth needed for basic data).
        """
        mca_data = {
            "status": "unknown",
            "cin": None,
            "directors": [],
            "paid_up_capital": None,
            "date_of_incorporation": None,
            "source": "mca_scrape",
        }

        try:
            # MCA21 company search
            search_url = "https://www.mca.gov.in/mcafoportal/viewCompanyMasterData.do"
            params = {"companyName": company_name}
            resp = self.session.get(search_url, params=params, timeout=10)

            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                # Parse company status
                status_el = soup.find(text=re.compile(r"Active|Strike Off|Dissolved", re.I))
                if status_el:
                    mca_data["status"] = status_el.strip()
                logger.info(f"MCA data fetched for {company_name}")
        except Exception as e:
            logger.warning(f"MCA fetch failed: {e} — using fallback")
            mca_data["status"] = "fetch_failed"

        return mca_data

    # ── eCourts Litigation ───────────────────────────────────

    def _check_ecourts(self, company_name: str) -> List[Dict]:
        """
        Check eCourts portal for litigation records.
        Returns list of case records.
        """
        cases = []
        try:
            # eCourts public API / search
            url = "https://services.ecourts.gov.in/ecourtindia_v6/"
            params = {"party_name": company_name, "state_code": "", "dist_code": ""}
            resp = self.session.get(url, params=params, timeout=10)

            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                # Parse case rows from table
                rows = soup.select("table tr")
                for row in rows[1:6]:   # limit to 5 results
                    cells = [td.get_text(strip=True) for td in row.select("td")]
                    if len(cells) >= 3:
                        cases.append({
                            "case_number": cells[0] if cells else "N/A",
                            "court":       cells[1] if len(cells) > 1 else "N/A",
                            "status":      cells[2] if len(cells) > 2 else "Pending",
                            "year":        cells[3] if len(cells) > 3 else "N/A",
                        })
        except Exception as e:
            logger.warning(f"eCourts check failed: {e}")
            # Estimate from news if scraping fails
            cases = self._estimate_litigation_from_news([])

        return cases

    def _estimate_litigation_from_news(self, news_items: List[NewsItem]) -> List[Dict]:
        """Fallback: estimate litigation count from news mentions."""
        count = sum(1 for n in news_items if any(
            k in n.summary.lower() for k in ["court", "case", "litigation", "lawsuit", "arbitration"]
        ))
        if count > 0:
            return [{"case_number": "unknown", "court": "mentioned in news", "status": "Pending", "year": "unknown"}] * count
        return []

    # ── Sector Outlook ───────────────────────────────────────

    def _get_sector_outlook(self, sector: str) -> str:
        """Get sector-specific outlook from web search."""
        query = f"{sector} sector India outlook 2024 2025 growth challenges"
        news  = self._search_news(query)

        if not news:
            # Fallback: hardcoded sector outlooks for demo
            outlooks = {
                "steel":      "Steel sector facing headwinds from Chinese imports; domestic demand moderate.",
                "textile":    "Textile exports recovering post-COVID; GST compliance improving.",
                "pharma":     "Pharma sector robust with strong API exports and domestic formulations growth.",
                "real_estate": "Real estate seeing strong demand in tier-1 cities; commercial segment mixed.",
                "it":         "IT services sector facing softness in US/EU markets; AI adoption driving new demand.",
                "nbfc":       "NBFCs under RBI scrutiny; tighter liquidity norms impacting smaller players.",
                "agri":       "Agriculture sector stable; weather-dependent. Government support through MSP.",
                "auto":       "Auto sector strong with EV transition accelerating; chip shortages easing.",
            }
            return outlooks.get(sector, "Sector outlook data unavailable. Moderate risk assumed.")

        # Summarize top news
        summaries = [n.summary for n in news[:3] if n.summary]
        return " | ".join(summaries[:2]) if summaries else "Sector data retrieved but no clear outlook found."

    # ── Regulatory Alerts ────────────────────────────────────

    def _check_regulatory_alerts(self, company_name: str, sector: Optional[str]) -> List[str]:
        """Check for RBI/SEBI regulatory actions against company or sector."""
        alerts = []

        # Search for regulatory actions
        queries = [f'"{company_name}" RBI SEBI NCLT action 2023 2024']
        if sector == "nbfc":
            queries.append("RBI NBFC regulations 2024 compliance")
        if sector == "real_estate":
            queries.append("RERA violations builder 2024")

        for query in queries:
            news = self._search_news(query)
            for item in news:
                if item.sentiment == "negative" and item.relevance in ["high", "medium"]:
                    alerts.append(f"Regulatory alert: {item.title} ({item.source})")

        return alerts[:5]   # cap at 5

    # ── Summary Synthesizer ──────────────────────────────────

    def _synthesize_summary(
        self,
        findings: ResearchFindings,
        primary_insights: Optional[PrimaryInsight],
    ) -> str:
        """
        Produce a human-readable research summary.
        In production: call LLM. Here: rule-based for reliability.
        """
        lines = []

        # Negative news
        if findings.negative_news_count > 0:
            lines.append(
                f"⚠️  {findings.negative_news_count} negative news article(s) found regarding "
                f"the company or promoters."
            )
            neg_items = [n for n in findings.promoter_news if n.sentiment == "negative"]
            for item in neg_items[:2]:
                lines.append(f"   - {item.title} ({item.source})")
        else:
            lines.append("✅ No significant negative news found in public domain.")

        # Litigation
        if findings.litigation_records:
            lines.append(f"⚠️  {len(findings.litigation_records)} litigation record(s) found on eCourts.")
        else:
            lines.append("✅ No litigation records found on eCourts portal.")

        # MCA
        mca_status = findings.mca_data.get("status", "unknown")
        if mca_status.lower() == "active":
            lines.append("✅ Company is Active on MCA21 portal.")
        elif mca_status not in ["unknown", "fetch_failed"]:
            lines.append(f"⚠️  MCA Status: {mca_status}")

        # Sector
        if findings.sector_outlook:
            lines.append(f"📊 Sector Outlook: {findings.sector_outlook[:200]}")

        # Regulatory
        if findings.regulatory_alerts:
            lines.append(f"🚨 Regulatory Alert(s): {'; '.join(findings.regulatory_alerts[:2])}")

        # Primary insights
        if primary_insights:
            if primary_insights.site_visit_notes:
                lines.append(f"🏭 Site Visit: {primary_insights.site_visit_notes}")
            if primary_insights.capacity_utilization is not None:
                lines.append(f"🏭 Capacity Utilization: {primary_insights.capacity_utilization}%")

        return "\n".join(lines)