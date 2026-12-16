from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple

CONCEPT_CLUSTERS: List[Tuple[Set[str], List[str]]] = [
    (
        {"cosplay", "cosplayer", "costume play"},
        [
            "cosplay", "cosplay Indonesia", "cosplay event", "cosplay competition",
            "cosplayer", "costume play", "anime cosplay", "cosplay festival",
        ],
    ),
    (
        {"conflict", "konflik", "war", "perang", "armed conflict", "geopolitical", "geopolitik", "military", "militer"},
        [
            "conflict", "konflik", "war", "perang", "armed conflict",
            "international conflict", "military conflict", "geopolitical conflict",
            "social conflict", "conflict resolution", "peacekeeping", "ceasefire",
        ],
    ),
    (
        {"artificial intelligence", "ai", "kecerdasan buatan", "machine learning", "deep learning", "generative ai", "llm", "neural network"},
        [
            "AI", "artificial intelligence", "kecerdasan buatan",
            "machine learning", "deep learning", "generative AI",
            "neural networks", "large language models", "pembelajaran mesin",
            "natural language processing", "computer vision",
        ],
    ),
    (
        {"climate change", "perubahan iklim", "global warming", "pemanasan global", "climate crisis", "krisis iklim", "emisi", "carbon"},
        [
            "climate change", "perubahan iklim", "global warming",
            "pemanasan global", "climate crisis", "greenhouse gases",
            "environmental change", "carbon emission", "emisi karbon",
            "decarbonization", "sustainability",
        ],
    ),
    (
        {"pendidikan", "education", "edtech", "kurikulum", "curriculum", "universitas", "university", "pembelajaran", "learning", "sekolah"},
        [
            "pendidikan", "education", "pendidikan Indonesia", "higher education",
            "pendidikan tinggi", "educational technology", "kurikulum",
            "pembelajaran digital", "literacy", "academic performance",
        ],
    ),
    (
        {"teknologi", "technology", "tech", "digital", "inovasi", "innovation", "software", "perangkat lunak"},
        [
            "teknologi", "technology", "teknologi digital", "digital transformation",
            "transformasi digital", "information technology", "teknologi informasi",
            "artificial intelligence", "cybersecurity", "emerging technology",
        ],
    ),
    (
        {"ekonomi", "economy", "economic", "inflasi", "inflation", "resesi", "recession", "fintech", "keuangan", "finance"},
        [
            "ekonomi", "economy", "economic growth", "pertumbuhan ekonomi",
            "inflasi", "inflation", "monetary policy", "kebijakan moneter",
            "financial stability", "digital economy", "ekonomi digital", "UMKM",
        ],
    ),
    (
        {"kesehatan", "health", "healthcare", "medis", "medical", "pandemi", "pandemic", "stunting", "gizi", "vaksin", "vaccine"},
        [
            "kesehatan", "health", "public health", "kesehatan masyarakat",
            "epidemiology", "clinical study", "healthcare policy",
            "medical research", "infectious disease", "nutrition", "gizi",
        ],
    ),
    (
        {"energi", "energy", "renewable energy", "energi terbarukan", "solar", "surya", "transisi energi", "battery", "baterai"},
        [
            "energi", "energy", "renewable energy", "energi terbarukan",
            "energy transition", "transisi energi", "solar energy",
            "clean energy", "energi bersih", "electric vehicle", "decarbonization",
        ],
    ),
    (
        {"cybersecurity", "keamanan siber", "siber", "cyber", "data privacy", "privasi data", "ransomware", "hacking"},
        [
            "cybersecurity", "keamanan siber", "information security",
            "data protection", "perlindungan data", "cyber threat",
            "network security", "digital forensics", "privacy",
        ],
    ),
    (
        {"pertanian", "agriculture", "pangan", "food security", "ketahanan pangan", "agrikultur", "agrarian"},
        [
            "pertanian", "agriculture", "food security", "ketahanan pangan",
            "sustainable agriculture", "smart farming", "agrotechnology",
            "crop yield", "pertanian berkelanjutan",
        ],
    ),
    (
        {"hukum", "law", "legal", "regulasi", "regulation", "kebijakan publik", "public policy", "korupsi", "corruption", "demokrasi", "democracy"},
        [
            "hukum", "law", "legal framework", "public policy",
            "kebijakan publik", "governance", "tata kelola",
            "constitutional law", "regulatory reform", "demokrasi",
        ],
    ),
    (
        {"bencana", "disaster", "gempa", "earthquake", "banjir", "flood", "tsunami", "mitigasi", "mitigation"},
        [
            "bencana", "disaster", "disaster mitigation", "mitigasi bencana",
            "natural hazard", "early warning system", "climate resilience",
            "emergency response", "earthquake", "flooding",
        ],
    ),
]

BILINGUAL_TOKEN_MAP: Dict[str, List[str]] = {
    "cosplay": ["cosplay Indonesia", "cosplay event", "cosplayer", "costume play"],
    "konflik": ["conflict", "dispute", "war", "sengketa"],
    "conflict": ["konflik", "dispute", "war", "resolution"],
    "perang": ["war", "warfare", "armed conflict"],
    "war": ["perang", "armed conflict", "warfare"],
    "iklim": ["climate", "weather", "environment"],
    "climate": ["iklim", "environmental", "global warming"],
    "ekonomi": ["economy", "economic", "finance"],
    "economy": ["ekonomi", "economic", "macroeconomics"],
    "kesehatan": ["health", "medical", "healthcare"],
    "health": ["kesehatan", "medical", "public health"],
    "teknologi": ["technology", "digital", "innovation"],
    "technology": ["teknologi", "digital", "innovation"],
    "pendidikan": ["education", "learning", "academic"],
    "education": ["pendidikan", "learning", "pedagogy"],
    "energi": ["energy", "power", "renewable"],
    "energy": ["energi", "renewable energy", "power"],
    "indonesia": ["Indonesian", "Nusantara", "Southeast Asia", "ASEAN"],
    "pemilu": ["election", "general election", "democracy"],
    "election": ["pemilu", "voting", "democracy"],
    "hukum": ["law", "legal", "regulation"],
    "law": ["hukum", "legal", "legislation"],
    "pangan": ["food", "food security", "agriculture"],
    "kemiskinan": ["poverty", "socioeconomic", "welfare"],
    "poverty": ["kemiskinan", "inequality", "welfare"],
    "air": ["water", "hydrology", "sanitation"],
    "water": ["air", "hydrology", "water resources"],
    "hutan": ["forest", "forestry", "deforestation"],
    "forest": ["hutan", "forestry", "deforestation"],
}


def normalize_query(query: str) -> str:
    return re.sub(r"\s+", " ", (query or "").strip())


def expand_keywords(query: str, max_terms: int = 12) -> List[str]:
    clean = normalize_query(query)
    if not clean:
        return []

    lowered = clean.lower()
    expanded: List[str] = [clean]
    seen_lower: Set[str] = {lowered}

    def add_term(term: str) -> None:
        t = term.strip()
        tl = t.lower()
        if t and tl not in seen_lower:
            seen_lower.add(tl)
            expanded.append(t)

    for triggers, cluster_terms in CONCEPT_CLUSTERS:
        if any(trig == lowered or trig in lowered for trig in triggers):
            for ct in cluster_terms:
                add_term(ct)

    tokens = re.findall(r"[a-zA-Z0-9\-]{2,}", lowered)
    for tok in tokens:
        if tok in BILINGUAL_TOKEN_MAP:
            for alt in BILINGUAL_TOKEN_MAP[tok]:
                add_term(alt)

    if len(expanded) < 4 and len(clean) >= 3:
        add_term(f"{clean} Indonesia")
        add_term(f"{clean} terbaru")
        add_term(f"{clean} news")

    return expanded[:max_terms]


def build_query_batches(query: str, expanded_terms: List[str]) -> List[str]:
    clean = normalize_query(query)
    if not clean:
        return []
    batches: List[str] = [clean]
    seen = {clean.lower()}
    for term in expanded_terms[1:]:
        tl = term.lower()
        if tl not in seen:
            seen.add(tl)
            batches.append(term)
        if len(batches) >= 8:
            break
    return batches


def compute_relevance(
    title: str,
    summary: str,
    metadata_text: str,
    original_query: str,
    expanded_terms: List[str],
) -> Tuple[float, List[str]]:
    title_l = (title or "").lower()
    summary_l = (summary or "").lower()
    meta_l = (metadata_text or "").lower()
    combined = f"{title_l} {summary_l} {meta_l}"

    q_clean = normalize_query(original_query).lower()
    q_tokens = [t for t in re.findall(r"[a-zA-Z0-9]{2,}", q_clean) if len(t) >= 2]

    score = 0.0
    matched: List[str] = []

    if q_clean and q_clean in title_l:
        score += 48.0
        matched.append(original_query)
    elif q_clean and q_clean in summary_l:
        score += 34.0
        matched.append(original_query)
    elif q_clean and q_clean in meta_l:
        score += 22.0
        matched.append(original_query)

    if q_tokens:
        title_hits = sum(1 for t in q_tokens if re.search(rf"\b{re.escape(t)}", title_l))
        body_hits = sum(1 for t in q_tokens if re.search(rf"\b{re.escape(t)}", combined))
        score += (title_hits / len(q_tokens)) * 22.0
        score += (body_hits / len(q_tokens)) * 14.0

    for term in expanded_terms[1:]:
        tl = term.lower()
        if len(tl) < 2:
            continue
        pattern = rf"\b{re.escape(tl)}\b" if len(tl) <= 4 else re.escape(tl)
        if re.search(pattern, title_l):
            score += 12.0
            if term not in matched:
                matched.append(term)
        elif re.search(pattern, summary_l):
            score += 7.0
            if term not in matched:
                matched.append(term)
        elif re.search(pattern, meta_l):
            score += 4.0
            if term not in matched:
                matched.append(term)

    clamped = round(min(100.0, score), 1)
    return clamped, matched[:6]
