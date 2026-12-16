import re
from typing import Optional

# Optional spaCy support: loads gracefully if installed with language model
try:
    import spacy
    try:
        _SPACY_NLP = spacy.load("en_core_web_sm")
    except Exception:
        _SPACY_NLP = None
except ImportError:
    _SPACY_NLP = None

URL_OR_PROFILE_HANDLE_RE = re.compile(
    r"(?:https?://\S+|(?:github|linkedin)\s*(?:profile)?\s*:\s*[^\n]+|(?:github|linkedin)\.com/\S+)",
    re.IGNORECASE,
)

SKILL_CATEGORIES = [
    "Programming Language",
    "Framework",
    "Database",
    "Technical Skill",
    "Soft Skill",
    "Domain-Specific Skill",
]

SOURCE_PRIORITY = {
    "Directly mentioned in resume": 4,
    "Found in project description": 3,
    "Inferred from contextual information": 2,
    "Found in certification or training": 1,
}

# Built-in baseline synonym -> (canonical_name, category) map.
# Augmented dynamically at runtime from the database `skills` and `skill_synonyms` tables.
BUILTIN_SYNONYMS = {
    # 1. Programming Languages
    "python": ("Python", "Programming Language"),
    "python programming": ("Python", "Programming Language"),
    "python3": ("Python", "Programming Language"),
    "java": ("Java", "Programming Language"),
    "core java": ("Java", "Programming Language"),
    "javascript": ("JavaScript", "Programming Language"),
    "js": ("JavaScript", "Programming Language"),
    "ecmascript": ("JavaScript", "Programming Language"),
    "typescript": ("TypeScript", "Programming Language"),
    "ts": ("TypeScript", "Programming Language"),
    "c": ("C", "Programming Language"),
    "c programming": ("C", "Programming Language"),
    "c++": ("C++", "Programming Language"),
    "cpp": ("C++", "Programming Language"),
    "c#": ("C#", "Programming Language"),
    "csharp": ("C#", "Programming Language"),
    "php": ("PHP", "Programming Language"),
    "ruby": ("Ruby", "Programming Language"),
    "kotlin": ("Kotlin", "Programming Language"),
    "swift": ("Swift", "Programming Language"),
    "golang": ("Go", "Programming Language"),
    "r programming": ("R", "Programming Language"),

    # 2. Databases
    "sql": ("SQL", "Database"),
    "structured query language": ("SQL", "Database"),
    "mysql": ("MySQL", "Database"),
    "postgresql": ("PostgreSQL", "Database"),
    "postgres": ("PostgreSQL", "Database"),
    "mongodb": ("MongoDB", "Database"),
    "mongo": ("MongoDB", "Database"),
    "sqlite": ("SQLite", "Database"),
    "oracle db": ("Oracle", "Database"),
    "oracle sql": ("Oracle", "Database"),
    "firebase": ("Firebase", "Database"),

    # 3. Frameworks & Libraries
    "bootstrap": ("Bootstrap", "Framework"),
    "bootstrap 5": ("Bootstrap", "Framework"),
    "flask": ("Flask", "Framework"),
    "django": ("Django", "Framework"),
    "fastapi": ("FastAPI", "Framework"),
    "react": ("React", "Framework"),
    "reactjs": ("React", "Framework"),
    "react.js": ("React", "Framework"),
    "node.js": ("Node.js", "Framework"),
    "nodejs": ("Node.js", "Framework"),
    "angular": ("Angular", "Framework"),
    "spring boot": ("Spring Boot", "Framework"),
    "springboot": ("Spring Boot", "Framework"),
    "tensorflow": ("TensorFlow", "Framework"),
    "pytorch": ("PyTorch", "Framework"),
    "selenium": ("Selenium", "Framework"),
    "chart.js": ("Chart.js", "Framework"),
    "pandas": ("Pandas", "Framework"),
    "numpy": ("NumPy", "Framework"),
    "scikit-learn": ("Scikit-learn", "Framework"),
    "sklearn": ("Scikit-learn", "Framework"),
    "spacy": ("spaCy", "Framework"),
    "matplotlib": ("Matplotlib", "Framework"),

    # 4. Technical Skills & Tools
    "html": ("HTML5", "Technical Skill"),
    "html5": ("HTML5", "Technical Skill"),
    "css": ("CSS3", "Technical Skill"),
    "css3": ("CSS3", "Technical Skill"),
    "machine learning": ("Machine Learning", "Technical Skill"),
    "ml": ("Machine Learning", "Technical Skill"),
    "deep learning": ("Deep Learning", "Technical Skill"),
    "dl": ("Deep Learning", "Technical Skill"),
    "natural language processing": ("NLP", "Technical Skill"),
    "nlp": ("NLP", "Technical Skill"),
    "data science": ("Data Science", "Technical Skill"),
    "data analysis": ("Data Analysis", "Technical Skill"),
    "data analytics": ("Data Analysis", "Technical Skill"),
    "power bi": ("Power BI", "Technical Skill"),
    "powerbi": ("Power BI", "Technical Skill"),
    "tableau": ("Tableau", "Technical Skill"),
    "ms office": ("MS Office", "Technical Skill"),
    "microsoft office": ("MS Office", "Technical Skill"),
    "ms word": ("Microsoft Word", "Technical Skill"),
    "microsoft word": ("Microsoft Word", "Technical Skill"),
    "ms excel": ("Microsoft Excel", "Technical Skill"),
    "microsoft excel": ("Microsoft Excel", "Technical Skill"),
    "excel": ("Microsoft Excel", "Technical Skill"),
    "ms powerpoint": ("Microsoft PowerPoint", "Technical Skill"),
    "microsoft powerpoint": ("Microsoft PowerPoint", "Technical Skill"),
    "powerpoint": ("Microsoft PowerPoint", "Technical Skill"),
    "power point": ("Microsoft PowerPoint", "Technical Skill"),
    "git": ("Git", "Technical Skill"),
    "docker": ("Docker", "Technical Skill"),
    "kubernetes": ("Kubernetes", "Technical Skill"),
    "k8s": ("Kubernetes", "Technical Skill"),
    "aws": ("AWS", "Technical Skill"),
    "amazon web services": ("AWS", "Technical Skill"),
    "azure": ("Microsoft Azure", "Technical Skill"),
    "rest api": ("REST API", "Technical Skill"),
    "restful api": ("REST API", "Technical Skill"),
    "restful apis": ("REST API", "Technical Skill"),
    "rest apis": ("REST API", "Technical Skill"),
    "linux": ("Linux", "Technical Skill"),
    "unix": ("Linux", "Technical Skill"),
    "cybersecurity": ("Cybersecurity", "Technical Skill"),
    "cyber security": ("Cybersecurity", "Technical Skill"),
    "network security": ("Network Security", "Technical Skill"),
    "computer networks": ("Computer Networks", "Technical Skill"),
    "networking": ("Computer Networks", "Technical Skill"),
    "operating systems": ("Operating Systems", "Technical Skill"),
    "software testing": ("Software Testing", "Technical Skill"),
    "statistics": ("Statistics", "Technical Skill"),
    "statistical analysis": ("Statistics", "Technical Skill"),
    "typing": ("Typing & Stenography", "Technical Skill"),

    # 5. Soft Skills
    "problem solving": ("Problem Solving", "Soft Skill"),
    "problem-solving": ("Problem Solving", "Soft Skill"),
    "time management": ("Time Management", "Soft Skill"),
    "teamwork & leadership": ("Teamwork & Leadership", "Soft Skill"),
    "teamwork and leadership": ("Teamwork & Leadership", "Soft Skill"),
    "teamwork": ("Teamwork", "Soft Skill"),
    "team work": ("Teamwork", "Soft Skill"),
    "leadership": ("Leadership", "Soft Skill"),
    "communication": ("Communication", "Soft Skill"),
    "communication skills": ("Communication", "Soft Skill"),
    "self-confidence": ("Self-Confidence", "Soft Skill"),
    "self confidence": ("Self-Confidence", "Soft Skill"),
    "adaptability": ("Adaptability", "Soft Skill"),
    "adaptable": ("Adaptability", "Soft Skill"),
    "quick learner": ("Quick Learner", "Soft Skill"),
    "critical thinking": ("Critical Thinking", "Soft Skill"),
    "analytical thinking": ("Analytical Thinking", "Soft Skill"),
    "hardworking": ("Hardworking", "Soft Skill"),
    "hard working": ("Hardworking", "Soft Skill"),
    "presentation skills": ("Presentation Skills", "Soft Skill"),
    "customer service": ("Customer Service", "Soft Skill"),
    "negotiation": ("Negotiation", "Soft Skill"),

    # 6. Domain-Specific Skills (Technical & Non-Technical Industries)
    "iot": ("IoT", "Domain-Specific Skill"),
    "internet of things": ("IoT", "Domain-Specific Skill"),
    "embedded systems": ("Embedded Systems", "Domain-Specific Skill"),
    "ui/ux": ("UI/UX Design", "Domain-Specific Skill"),
    "ui/ux design": ("UI/UX Design", "Domain-Specific Skill"),
    "figma": ("UI/UX Design", "Domain-Specific Skill"),
    "tally": ("Tally", "Domain-Specific Skill"),
    "accounting": ("Accounting", "Domain-Specific Skill"),
    "financial accounting": ("Accounting", "Domain-Specific Skill"),
    "financial analysis": ("Financial Analysis", "Domain-Specific Skill"),
    "gst": ("Taxation & GST", "Domain-Specific Skill"),
    "taxation": ("Taxation & GST", "Domain-Specific Skill"),
    "banking operations": ("Banking Operations", "Domain-Specific Skill"),
    "public administration": ("Public Administration", "Domain-Specific Skill"),
    "quantitative aptitude": ("Quantitative Aptitude", "Domain-Specific Skill"),
    "digital marketing": ("Digital Marketing", "Domain-Specific Skill"),
    "seo": ("SEO", "Domain-Specific Skill"),
    "crm": ("CRM", "Domain-Specific Skill"),
    "human resources": ("Human Resources", "Domain-Specific Skill"),
    "recruitment": ("Talent Acquisition", "Domain-Specific Skill"),
    "supply chain": ("Supply Chain Management", "Domain-Specific Skill"),
    "logistics": ("Logistics & Supply Chain", "Domain-Specific Skill"),
    "autocad": ("AutoCAD", "Domain-Specific Skill"),
    "cad": ("CAD Design", "Domain-Specific Skill"),
    "project management": ("Project Management", "Domain-Specific Skill"),
    "agile": ("Agile / Scrum", "Domain-Specific Skill"),
    "scrum": ("Agile / Scrum", "Domain-Specific Skill"),
    "healthcare informatics": ("Healthcare Informatics", "Domain-Specific Skill"),
    "clinical research": ("Clinical Research", "Domain-Specific Skill"),
    "teaching": ("Teaching & Pedagogy", "Domain-Specific Skill"),
    "e-commerce": ("E-Commerce Operations", "Domain-Specific Skill"),
}

OFFICE_WORD_CONTEXT_RE = re.compile(
    r"(?:ms\s+office|microsoft\s+office)[^\n]*\b(word)\b",
    re.IGNORECASE,
)


class SkillExtractor:
    """Rule-based + NLP skill extractor with source tracking, evidence, and synonym normalization."""

    def __init__(self, synonym_map: Optional[dict[str, tuple[str, str]]] = None):
        self.synonym_map = dict(BUILTIN_SYNONYMS)
        if synonym_map:
            self.synonym_map.update(synonym_map)

    @classmethod
    def from_database(cls) -> "SkillExtractor":
        """Build extractor dynamically from `skills` and `skill_synonyms` tables."""
        mapping = dict(BUILTIN_SYNONYMS)
        try:
            from app.models.skill import Skill, SkillSynonym

            for skill in Skill.query.filter_by(is_active=True).all():
                key = skill.name.strip().lower()
                existing = mapping.get(key)
                cat = existing[1] if existing and skill.category == "Technical Skill" else skill.category
                mapping[key] = (skill.name.strip(), cat)
            for syn in SkillSynonym.query.join(Skill).filter(Skill.is_active.is_(True)).all():
                syn_key = syn.synonym.strip().lower()
                if syn_key in {"github", "github profile"}:
                    continue
                existing = mapping.get(syn.skill.name.strip().lower())
                cat = existing[1] if existing and syn.skill.category == "Technical Skill" else syn.skill.category
                mapping[syn_key] = (syn.skill.name.strip(), cat)
        except Exception:
            pass
        return cls(mapping)

    def normalize_skill(self, raw_skill: str) -> Optional[tuple[str, str]]:
        if not raw_skill:
            return None
        key = raw_skill.strip().lower()
        return self.synonym_map.get(key)

    def _compile_pattern(self, term: str) -> re.Pattern:
        escaped = re.escape(term)
        return re.compile(rf"(?<![A-Za-z0-9_+#]){escaped}(?![A-Za-z0-9_+#])", re.IGNORECASE)

    def _scan_single_text(self, text: str) -> list[dict]:
        """Scan one text snippet and return raw matches with original & canonical forms."""
        sanitized = URL_OR_PROFILE_HANDLE_RE.sub(" ", text)
        working = sanitized
        search_text = sanitized
        if _SPACY_NLP is not None:
            doc = _SPACY_NLP(sanitized[:100000])
            lemmatized = " ".join(token.lemma_ for token in doc)
            search_text = f"{sanitized}\n{lemmatized}"

        hits: list[dict] = []
        seen_canon = set()

        office_word_match = OFFICE_WORD_CONTEXT_RE.search(sanitized)
        if office_word_match:
            seen_canon.add("Microsoft Word")
            hits.append({"original": office_word_match.group(1), "normalized": "Microsoft Word", "category": "Technical Skill"})

        for term in sorted(self.synonym_map.keys(), key=len, reverse=True):
            if term == "c":
                pattern = re.compile(r"(?<![A-Za-z0-9_+#.])C(?![A-Za-z0-9_+#])")
                match = pattern.search(working)
                if not match:
                    continue
            else:
                pattern = self._compile_pattern(term)
                match = pattern.search(working)
                if not match and _SPACY_NLP is not None:
                    match = pattern.search(search_text)
                if not match:
                    continue

            canonical, category = self.synonym_map[term]
            if canonical not in seen_canon:
                seen_canon.add(canonical)
                hits.append({
                    "original": match.group(0).strip(),
                    "normalized": canonical,
                    "category": category,
                })
            working = pattern.sub(lambda m: " " * len(m.group(0)), working)
        return hits

    def extract_skills_with_sources(self, section_chunks: list[tuple[str, str, str]]) -> dict:
        """
        Extract skills across classified sections with exact provenance, evidence, and confidence.
        Each item in `section_chunks` is (section_label, source_label, text_line).
        Certificate-only skills remain separated as `Pending Verification` candidates and are NOT
        promoted into confirmed practical skills until user approval.
        """
        records: dict[str, dict] = {}

        for section_label, source_label, line_text in section_chunks:
            if not line_text or not line_text.strip():
                continue
            for hit in self._scan_single_text(line_text):
                canon = hit["normalized"]
                new_prio = SOURCE_PRIORITY.get(source_label, 1)
                evidence_str = f"{section_label}: {line_text.strip()[:160]}"

                if canon not in records:
                    records[canon] = {
                        "original": hit["original"],
                        "normalized": canon,
                        "category": hit["category"],
                        "source": source_label,
                        "evidence": evidence_str,
                        "sources_all": [source_label],
                        "prio": new_prio,
                    }
                else:
                    existing = records[canon]
                    if source_label not in existing["sources_all"]:
                        existing["sources_all"].append(source_label)
                    if new_prio > existing["prio"]:
                        existing["source"] = source_label
                        existing["evidence"] = evidence_str
                        existing["prio"] = new_prio
                        existing["original"] = hit["original"]

        skill_records: list[dict] = []
        for canon, rec in records.items():
            src = rec["source"]
            multi_source = len(rec["sources_all"]) > 1
            if src == "Directly mentioned in resume":
                conf = "High Confidence"
                default_status = "Pending Verification"
                cert_only = False
            elif src == "Found in project description":
                conf = "High Confidence" if multi_source else "Medium Confidence"
                default_status = "Pending Verification"
                cert_only = False
            elif src == "Inferred from contextual information":
                conf = "Medium Confidence" if multi_source else "Low Confidence"
                default_status = "Pending Verification"
                cert_only = False
            else:
                # Found in certification or training ONLY -> Low confidence, requires user confirmation
                conf = "Low Confidence"
                default_status = "Pending Verification"
                cert_only = True

            skill_records.append({
                "original": rec["original"],
                "normalized": canon,
                "category": rec["category"],
                "source": src,
                "evidence": rec["evidence"],
                "confidence": conf,
                "status": default_status,
                "is_certificate_only": cert_only,
            })

        skill_records.sort(key=lambda r: (r["is_certificate_only"], -SOURCE_PRIORITY.get(r["source"], 0), r["normalized"]))

        # Confirmed practical candidates exclude certificate-only mentions until user approves
        practical = [r for r in skill_records if not r["is_certificate_only"]]

        prog_langs = sorted({r["normalized"] for r in practical if r["category"] == "Programming Language"})
        frameworks = sorted({r["normalized"] for r in practical if r["category"] == "Framework"})
        databases = sorted({r["normalized"] for r in practical if r["category"] == "Database"})
        tech_skills = sorted({r["normalized"] for r in practical if r["category"] == "Technical Skill"})
        soft_skills = sorted({r["normalized"] for r in practical if r["category"] == "Soft Skill"})
        domain_skills = sorted({r["normalized"] for r in practical if r["category"] == "Domain-Specific Skill"})
        core_all = sorted(set(prog_langs + frameworks + databases + tech_skills + domain_skills))

        matched_synonyms = [
            {"raw": r["original"], "canonical": r["normalized"], "category": r["category"]}
            for r in practical
        ]

        return {
            "programming_languages": prog_langs,
            "frameworks": frameworks,
            "database_skills": databases,
            "databases": databases,
            "technical_skills": tech_skills,
            "soft_skills": soft_skills,
            "domain_skills": domain_skills,
            "all_skills": core_all,
            "matched_synonyms": matched_synonyms,
            "skill_details": practical,
            "skill_records": skill_records,
        }

    def extract_skills(self, text: str) -> dict:
        """Backward-compatible single-text extraction wrapper."""
        if not text or not text.strip():
            return self.extract_skills_with_sources([])
        return self.extract_skills_with_sources([("Resume Text", "Directly mentioned in resume", text)])
