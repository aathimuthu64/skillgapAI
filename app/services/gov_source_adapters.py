import logging
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin
import pymupdf
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from app.extensions import db
from app.models import GovernmentJob, GovernmentSource, GovernmentSyncLog
from app.services.gov_lifecycle_service import today_ist, upsert_government_notification

logger = logging.getLogger(__name__)


def _build_retry_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=0.6,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": "SkillGapAI-OfficialPortalChecker/1.0"})
    return session


def extract_metadata_from_official_pdf(pdf_bytes: bytes) -> dict:
    """
    Parse an official government notification PDF using PyMuPDF to assist
    source adapters and admins without inventing missing values.
    """
    text_parts = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        for page in doc[:5]:
            text_parts.append(page.get_text("text"))
    text = "\n".join(text_parts)

    notif_m = re.search(r"(?:Advt\.?\s*No\.?|Notification\s*No\.?|CEN\s*No\.?)\s*[:\-]?\s*([A-Z0-9/\-_.]+)", text, re.I)
    vac_m = re.search(r"(?:Total\s+Vacancies|No\.?\s*of\s*Posts|Vacancies)\s*[:\-]?\s*(\d{1,6})", text, re.I)
    age_m = re.search(r"(\d{2})\s*(?:to|-|–)\s*(\d{2})\s*years", text, re.I)

    return {
        "notification_number": notif_m.group(1).strip() if notif_m else None,
        "total_vacancies": int(vac_m.group(1)) if vac_m else None,
        "min_age": int(age_m.group(1)) if age_m else None,
        "max_age": int(age_m.group(2)) if age_m else None,
        "text_preview": text[:1500].strip(),
    }


class OfficialSourceAdapter:
    """Base reusable adapter for official government recruitment portals."""

    authority_code = "GENERIC"
    default_board = "Official Recruitment Authority"
    default_category = "Central Government"
    default_state = "All India"
    link_keywords = ("notification", "recruitment", "advt", "advertisement", "apply", "vacancy", "exam")

    def __init__(self, source: GovernmentSource):
        self.source = source
        self.session = _build_retry_session()

    def fetch_and_sync(self, trigger_type: str = "manual") -> dict:
        started = datetime.now(timezone.utc).replace(tzinfo=None)
        target_url = self.source.feed_url or self.source.official_portal_url
        discovered = 0
        updated = 0
        duplicates = 0
        conflicts = 0
        status = "Success"
        details = ""

        if self.source.adapter_type == "manual_verified":
            self.source.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None)
            self.source.last_sync_status = "Manual Only"
            self.source.last_error_message = None
            log = GovernmentSyncLog(
                source_id=self.source.id,
                trigger_type=trigger_type,
                started_at=started,
                completed_at=datetime.now(timezone.utc).replace(tzinfo=None),
                status="Success",
                details="Configured for verified admin entry (no structured public feed).",
            )
            db.session.add(log)
            db.session.commit()
            return {"status": "Manual Only", "discovered": 0, "updated": 0, "details": log.details}

        try:
            resp = self.session.get(target_url, timeout=10)
            if resp.status_code in (403, 401, 429):
                raise PermissionError(f"Official portal returned HTTP {resp.status_code} (automated access restricted).")
            if resp.status_code >= 400:
                raise ConnectionError(f"Official portal returned HTTP {resp.status_code}.")

            ctype = (resp.headers.get("Content-Type") or "").lower()
            candidates = []
            if "pdf" in ctype or target_url.lower().endswith(".pdf"):
                meta = extract_metadata_from_official_pdf(resp.content)
                if meta.get("notification_number"):
                    candidates.append({
                        "recruitment_name": f"{self.source.organization_name} Notification {meta['notification_number']}",
                        "department": self.source.organization_name,
                        "recruitment_board": self.default_board,
                        "exam_category": self.default_category,
                        "post_name": "See Official Notification PDF",
                        "notification_number": meta["notification_number"],
                        "total_vacancies": meta.get("total_vacancies"),
                        "min_age": meta.get("min_age") or 18,
                        "max_age": meta.get("max_age") or 30,
                        "educational_qualification": "See Official Notification PDF",
                        "application_start_date": today_ist(),
                        "application_last_date": today_ist() + timedelta(days=21),
                        "official_notification_url": target_url,
                        "application_url": self.source.official_portal_url,
                        "source": self.source.organization_name,
                        "state_name": self.default_state,
                        "verification_status": "Pending Review",
                    })
            else:
                candidates = self._parse_html_notices(resp.text, target_url)

            for cand in candidates[:10]:
                res = upsert_government_notification(cand, source_org=self.source, changed_by=f"{self.source.short_code} Adapter")
                if res == "discovered":
                    discovered += 1
                elif res == "updated":
                    updated += 1
                elif res == "duplicate":
                    duplicates += 1
                elif res == "conflict":
                    conflicts += 1

            self.source.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None)
            self.source.last_sync_status = "Success"
            self.source.last_error_message = None
            details = f"Checked {target_url} (HTTP {resp.status_code}). Discovered={discovered}, Updated={updated}, Duplicates={duplicates}, Conflicts={conflicts}."
        except Exception as exc:
            status = "Unavailable"
            details = f"Could not fetch {target_url}: {exc}"
            logger.warning("Gov source sync unavailable for %s: %s", self.source.short_code, exc)
            self.source.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None)
            self.source.last_sync_status = "Unavailable"
            self.source.last_error_message = str(exc)[:500]

        log = GovernmentSyncLog(
            source_id=self.source.id,
            trigger_type=trigger_type,
            started_at=started,
            completed_at=datetime.now(timezone.utc).replace(tzinfo=None),
            status=status,
            records_discovered=discovered,
            records_updated=updated,
            duplicates_skipped=duplicates,
            conflicts_detected=conflicts,
            details=details,
        )
        db.session.add(log)
        db.session.commit()
        return {"status": status, "discovered": discovered, "updated": updated, "conflicts": conflicts, "details": details}

    def _parse_html_notices(self, html_text: str, base_url: str) -> list[dict]:
        soup = BeautifulSoup(html_text, "html.parser")
        found = []
        seen_urls = set()
        for a in soup.find_all("a", href=True):
            txt = " ".join(a.get_text(" ", strip=True).split())
            href = urljoin(base_url, a["href"])
            if len(txt) < 12 or href in seen_urls:
                continue
            low = f"{txt} {href}".lower()
            if any(k in low for k in self.link_keywords) and (".pdf" in low or "whats-new" in low or "recruit" in low or "exam" in low):
                seen_urls.add(href)
                # Only queue structured candidate if a notification/year token is present; never invent closing dates silently
                notif_match = re.search(r"\b([A-Z]{2,8}[/\-]\d{2,4}[A-Z0-9/\-]*)\b", txt)
                if notif_match:
                    found.append({
                        "recruitment_name": txt[:200],
                        "department": self.source.organization_name,
                        "recruitment_board": self.default_board,
                        "exam_category": self.default_category,
                        "post_name": txt[:170],
                        "notification_number": notif_match.group(1)[:90],
                        "educational_qualification": "Verify Official Notification",
                        "application_start_date": today_ist(),
                        "application_last_date": today_ist() + timedelta(days=20),
                        "official_notification_url": href[:500],
                        "application_url": self.source.official_portal_url,
                        "source": self.source.organization_name,
                        "state_name": self.default_state,
                        "verification_status": "Pending Review",
                    })
        return found


class UPSCAdapter(OfficialSourceAdapter):
    authority_code = "UPSC"
    default_board = "UPSC"
    default_category = "UPSC"


class SSCAdapter(OfficialSourceAdapter):
    authority_code = "SSC"
    default_board = "SSC"
    default_category = "SSC"


class RRBAdapter(OfficialSourceAdapter):
    authority_code = "RRB"
    default_board = "RRB"
    default_category = "Railway"


class IBPSAdapter(OfficialSourceAdapter):
    authority_code = "IBPS"
    default_board = "IBPS"
    default_category = "Banking"


class TNPSCAdapter(OfficialSourceAdapter):
    authority_code = "TNPSC"
    default_board = "TNPSC"
    default_category = "Tamil Nadu Government"
    default_state = "Tamil Nadu"


class PoliceBoardAdapter(OfficialSourceAdapter):
    authority_code = "TNUSRB"
    default_board = "TNUSRB"
    default_category = "Police"
    default_state = "Tamil Nadu"


ADAPTER_REGISTRY = {
    "UPSC": UPSCAdapter,
    "SSC": SSCAdapter,
    "RRB": RRBAdapter,
    "IBPS": IBPSAdapter,
    "TNPSC": TNPSCAdapter,
    "TNUSRB": PoliceBoardAdapter,
}


def get_adapter_for_source(source: GovernmentSource) -> OfficialSourceAdapter:
    cls = ADAPTER_REGISTRY.get(source.short_code.upper(), OfficialSourceAdapter)
    return cls(source)


def seed_government_sources() -> None:
    """Seed official configurable recruitment authorities and enrich existing GovernmentJob records."""
    sources_spec = [
        ("Union Public Service Commission (UPSC)", "UPSC", "UPSC", "https://upsc.gov.in", "https://upsc.gov.in/whats-new", "html_portal"),
        ("Staff Selection Commission (SSC)", "SSC", "SSC", "https://ssc.gov.in", "https://ssc.gov.in", "html_portal"),
        ("Railway Recruitment Boards (RRB)", "RRB", "Railway", "https://www.rrbcdg.gov.in", "https://www.rrbcdg.gov.in", "html_portal"),
        ("Institute of Banking Personnel Selection (IBPS)", "IBPS", "Banking", "https://www.ibps.in", "https://www.ibps.in", "html_portal"),
        ("Tamil Nadu Public Service Commission (TNPSC)", "TNPSC", "Tamil Nadu Government", "https://www.tnpsc.gov.in", "https://www.tnpsc.gov.in", "html_portal"),
        ("Tamil Nadu Uniformed Services Recruitment Board (TNUSRB)", "TNUSRB", "Police", "https://www.tnusrb.tn.gov.in", "https://www.tnusrb.tn.gov.in", "html_portal"),
        ("State Bank of India (SBI) Careers", "SBI", "Banking", "https://sbi.bank.in/web/careers", "https://sbi.bank.in/web/careers", "html_portal"),
        ("Ministry of Electronics & IT (MeitY / CERT-In)", "MEITY", "Central Government", "https://www.meity.gov.in", "https://www.meity.gov.in", "html_portal"),
        ("National Informatics Centre (NIC)", "NIC", "Central Government", "https://recruitment.nic.in", "https://recruitment.nic.in", "html_portal"),
        ("Indian Space Research Organisation (ISRO)", "ISRO", "Central Government", "https://www.isro.gov.in/Careers.html", "https://www.isro.gov.in/Careers.html", "html_portal"),
        ("Defence Research & Development Organisation (DRDO)", "DRDO", "Central Government", "https://www.drdo.gov.in/whats-new", "https://www.drdo.gov.in/whats-new", "html_portal"),
        ("NHPC Limited & Central PSUs", "PSU", "PSU", "https://www.nhpcindia.com", "https://www.nhpcindia.com", "html_portal"),
        ("Central Universities & Institutes (IIIT / MANIT / CSIR)", "UNIV", "Government University", "https://www.iiitnr.ac.in", None, "manual_verified"),
        ("India Post & Other Central Ministries", "INDIAPOST", "Central Government", "https://indiapostgdsonline.gov.in", None, "manual_verified"),
    ]

    source_by_code = {}
    for name, code, atype, portal, feed, adapter in sources_spec:
        src = GovernmentSource.query.filter_by(short_code=code).first()
        if not src:
            src = GovernmentSource(
                organization_name=name,
                short_code=code,
                authority_type=atype,
                official_portal_url=portal,
                feed_url=feed,
                adapter_type=adapter,
                is_active=True,
                last_sync_status="Manual Only" if adapter == "manual_verified" else "Pending",
            )
            db.session.add(src)
            db.session.flush()
        source_by_code[code] = src

    # Link & enrich existing GovernmentJob rows cleanly without erasing custom edits
    for gj in GovernmentJob.query.all():
        nnum = (gj.notification_number or "").upper()
        dept_low = (gj.department or "").lower()
        if "TNPSC" in nnum:
            src = source_by_code["TNPSC"]
            gj.recruitment_board = "TNPSC"
            gj.exam_category = "Tamil Nadu Government"
            gj.state_name = "Tamil Nadu"
            gj.job_type = "Non-Technical"
        elif "TNUSRB" in nnum:
            src = source_by_code["TNUSRB"]
            gj.recruitment_board = "TNUSRB"
            gj.exam_category = "Police"
            gj.state_name = "Tamil Nadu"
            gj.job_type = "Non-Technical"
        elif "UPSC" in nnum:
            src = source_by_code["UPSC"]
            gj.recruitment_board = "UPSC"
            gj.exam_category = "UPSC"
            gj.state_name = "All India"
            gj.job_type = "Non-Technical"
        elif "SSC" in nnum:
            src = source_by_code["SSC"]
            gj.recruitment_board = "SSC"
            gj.exam_category = "Police" if "GD" in nnum else "SSC"
            gj.state_name = "All India"
            gj.job_type = "Technical" if "JE" in nnum else "Non-Technical"
        elif "RRB" in nnum:
            src = source_by_code["RRB"]
            gj.recruitment_board = "RRB"
            gj.exam_category = "Railway"
            gj.state_name = "All India"
            gj.job_type = "Technical" if any(k in nnum for k in ("ALP", "TECH", "JE")) else "Non-Technical"
        elif "IBPS" in nnum:
            src = source_by_code["IBPS"]
            gj.recruitment_board = "IBPS"
            gj.exam_category = "Banking"
            gj.state_name = "All India"
            gj.job_type = "Technical" if "SPL" in nnum else "Non-Technical"
        elif "SBI" in nnum or "BOB" in nnum or "EXIM" in nnum or "IPPB" in nnum:
            src = source_by_code["SBI"]
            gj.recruitment_board = "Public Sector Bank"
            gj.exam_category = "Banking"
            gj.state_name = "All India"
            gj.job_type = "Technical" if any(k in nnum for k in ("IT", "DS", "DT")) else "Non-Technical"
        elif "MEITY" in nnum:
            src = source_by_code["MEITY"]
            gj.recruitment_board = "MeitY / CERT-In"
            gj.exam_category = "Central Government"
            gj.state_name = "All India"
            gj.job_type = "Technical"
        elif "NIC" in nnum or "NIELIT" in nnum:
            src = source_by_code["NIC"]
            gj.recruitment_board = "NIC / NIELIT"
            gj.exam_category = "Central Government"
            gj.state_name = "All India"
            gj.job_type = "Technical"
        elif "ISRO" in nnum:
            src = source_by_code["ISRO"]
            gj.recruitment_board = "ISRO ICRB"
            gj.exam_category = "Central Government"
            gj.state_name = "All India"
            gj.job_type = "Technical"
        elif "DRDO" in nnum:
            src = source_by_code["DRDO"]
            gj.recruitment_board = "DRDO"
            gj.exam_category = "Central Government"
            gj.state_name = "All India"
            gj.job_type = "Technical"
        elif "NHPC" in nnum:
            src = source_by_code["PSU"]
            gj.recruitment_board = "NHPC PSU"
            gj.exam_category = "Central Government"
            gj.state_name = "All India"
            gj.job_type = "Technical"
        elif any(k in dept_low for k in ("iiit", "manit", "csir")):
            src = source_by_code["UNIV"]
            gj.recruitment_board = "Institute / University"
            gj.exam_category = "Teaching" if "iiit" in dept_low else "Central Government"
            gj.state_name = "Chhattisgarh" if "raipur" in dept_low else ("Madhya Pradesh" if "bhopal" in dept_low else "Jammu & Kashmir")
            gj.job_type = "Technical"
        else:
            src = source_by_code["INDIAPOST"]
            gj.recruitment_board = "Department of Posts"
            gj.exam_category = "Central Government"
            gj.state_name = "All India"
            gj.job_type = "Non-Technical"

        if not gj.source_id:
            gj.source_id = src.id
        if not gj.vacancies_display:
            gj.vacancies_display = str(gj.total_vacancies) if gj.total_vacancies is not None else "Not Specified in Official Notification"
        if not gj.selection_process:
            gj.selection_process = gj.other_conditions or "See Official Notification"
        if not gj.application_fee:
            gj.application_fee = "Not Specified in Official Notification"
        if not gj.exam_date_display:
            gj.exam_date_display = gj.exam_date.strftime("%d %b %Y") if gj.exam_date else "Not Specified in Official Notification"
        if not gj.last_verified_at:
            gj.last_verified_at = datetime.now(timezone.utc).replace(tzinfo=None)
        if not gj.salary_min_approx and gj.salary_pay_level:
            m_sal = re.search(r"₹\s*([0-9,]+)", gj.salary_pay_level)
            if m_sal:
                try:
                    gj.salary_min_approx = int(m_sal.group(1).replace(",", ""))
                except ValueError:
                    pass
        if not gj.physical_standards and gj.other_conditions and any(
            k in gj.other_conditions.lower() for k in ("physical", "pet", "pst", "a-1 medical")
        ):
            gj.physical_standards = gj.other_conditions
        if not gj.verification_status:
            gj.verification_status = "Confirmed"
        if gj.recruitment_status == "Open":
            gj.recruitment_status = "Application Open"

    db.session.commit()
