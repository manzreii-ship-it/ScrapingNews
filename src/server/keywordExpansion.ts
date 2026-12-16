const CONCEPT_CLUSTERS: Array<{ triggers: string[]; terms: string[] }> = [
  {
    triggers: ["cosplay", "cosplayer", "costume play"],
    terms: [
      "cosplay", "cosplay Indonesia", "cosplay event", "cosplay competition",
      "cosplayer", "costume play", "anime cosplay", "cosplay festival",
    ],
  },
  {
    triggers: ["conflict", "konflik", "war", "perang", "armed conflict", "geopolitical", "geopolitik", "military", "militer"],
    terms: [
      "conflict", "konflik", "war", "perang", "armed conflict",
      "international conflict", "military conflict", "geopolitical conflict",
      "social conflict", "conflict resolution", "peacekeeping", "ceasefire",
    ],
  },
  {
    triggers: ["artificial intelligence", "ai", "kecerdasan buatan", "machine learning", "deep learning", "generative ai", "llm", "neural network"],
    terms: [
      "AI", "artificial intelligence", "kecerdasan buatan",
      "machine learning", "deep learning", "generative AI",
      "neural networks", "large language models", "pembelajaran mesin",
      "natural language processing", "computer vision",
    ],
  },
  {
    triggers: ["climate change", "perubahan iklim", "global warming", "pemanasan global", "climate crisis", "krisis iklim", "emisi", "carbon"],
    terms: [
      "climate change", "perubahan iklim", "global warming",
      "pemanasan global", "climate crisis", "greenhouse gases",
      "environmental change", "carbon emission", "emisi karbon",
      "decarbonization", "sustainability",
    ],
  },
  {
    triggers: ["pendidikan", "education", "edtech", "kurikulum", "curriculum", "universitas", "university", "pembelajaran", "learning", "sekolah"],
    terms: [
      "pendidikan", "education", "pendidikan Indonesia", "higher education",
      "pendidikan tinggi", "educational technology", "kurikulum",
      "pembelajaran digital", "literacy", "academic performance",
    ],
  },
  {
    triggers: ["teknologi", "technology", "tech", "digital", "inovasi", "innovation", "software", "perangkat lunak"],
    terms: [
      "teknologi", "technology", "teknologi digital", "digital transformation",
      "transformasi digital", "information technology", "teknologi informasi",
      "artificial intelligence", "cybersecurity", "emerging technology",
    ],
  },
  {
    triggers: ["ekonomi", "economy", "economic", "inflasi", "inflation", "resesi", "recession", "fintech", "keuangan", "finance"],
    terms: [
      "ekonomi", "economy", "economic growth", "pertumbuhan ekonomi",
      "inflasi", "inflation", "monetary policy", "kebijakan moneter",
      "financial stability", "digital economy", "ekonomi digital", "UMKM",
    ],
  },
  {
    triggers: ["kesehatan", "health", "healthcare", "medis", "medical", "pandemi", "pandemic", "stunting", "gizi", "vaksin", "vaccine"],
    terms: [
      "kesehatan", "health", "public health", "kesehatan masyarakat",
      "epidemiology", "clinical study", "healthcare policy",
      "medical research", "infectious disease", "nutrition", "gizi",
    ],
  },
  {
    triggers: ["energi", "energy", "renewable energy", "energi terbarukan", "solar", "surya", "transisi energi", "battery", "baterai"],
    terms: [
      "energi", "energy", "renewable energy", "energi terbarukan",
      "energy transition", "transisi energi", "solar energy",
      "clean energy", "energi bersih", "electric vehicle", "decarbonization",
    ],
  },
  {
    triggers: ["cybersecurity", "keamanan siber", "siber", "cyber", "data privacy", "privasi data", "ransomware"],
    terms: [
      "cybersecurity", "keamanan siber", "information security",
      "data protection", "perlindungan data", "cyber threat",
      "network security", "digital forensics", "privacy",
    ],
  },
  {
    triggers: ["pertanian", "agriculture", "pangan", "food security", "ketahanan pangan", "agrikultur"],
    terms: [
      "pertanian", "agriculture", "food security", "ketahanan pangan",
      "sustainable agriculture", "smart farming", "agrotechnology",
      "crop yield", "pertanian berkelanjutan",
    ],
  },
  {
    triggers: ["hukum", "law", "legal", "regulasi", "regulation", "kebijakan publik", "public policy", "korupsi", "demokrasi"],
    terms: [
      "hukum", "law", "legal framework", "public policy",
      "kebijakan publik", "governance", "tata kelola",
      "constitutional law", "regulatory reform", "demokrasi",
    ],
  },
  {
    triggers: ["bencana", "disaster", "gempa", "earthquake", "banjir", "flood", "tsunami", "mitigasi"],
    terms: [
      "bencana", "disaster", "disaster mitigation", "mitigasi bencana",
      "natural hazard", "early warning system", "climate resilience",
      "emergency response", "earthquake", "flooding",
    ],
  },
];

const BILINGUAL_TOKENS: Record<string, string[]> = {
  cosplay: ["cosplay Indonesia", "cosplay event", "cosplayer", "costume play"],
  konflik: ["conflict", "dispute", "war", "sengketa"],
  conflict: ["konflik", "dispute", "war", "resolution"],
  perang: ["war", "warfare", "armed conflict"],
  war: ["perang", "armed conflict", "warfare"],
  iklim: ["climate", "weather", "environment"],
  climate: ["iklim", "environmental", "global warming"],
  ekonomi: ["economy", "economic", "finance"],
  economy: ["ekonomi", "economic", "macroeconomics"],
  kesehatan: ["health", "medical", "healthcare"],
  health: ["kesehatan", "medical", "public health"],
  teknologi: ["technology", "digital", "innovation"],
  technology: ["teknologi", "digital", "innovation"],
  pendidikan: ["education", "learning", "academic"],
  education: ["pendidikan", "learning", "pedagogy"],
  energi: ["energy", "power", "renewable"],
  energy: ["energi", "renewable energy", "power"],
  indonesia: ["Indonesian", "Nusantara", "Southeast Asia", "ASEAN"],
  pemilu: ["election", "general election", "democracy"],
  election: ["pemilu", "voting", "democracy"],
  hukum: ["law", "legal", "regulation"],
  law: ["hukum", "legal", "legislation"],
  pangan: ["food", "food security", "agriculture"],
  kemiskinan: ["poverty", "socioeconomic", "welfare"],
  poverty: ["kemiskinan", "inequality", "welfare"],
  air: ["water", "hydrology", "sanitation"],
  water: ["air", "hydrology", "water resources"],
  hutan: ["forest", "forestry", "deforestation"],
  forest: ["hutan", "forestry", "deforestation"],
};

export function normalizeQuery(q: string): string {
  return (q || "").trim().replace(/\s+/g, " ");
}

export function expandKeywords(query: string, maxTerms = 12): string[] {
  const clean = normalizeQuery(query);
  if (!clean) return [];
  const lowered = clean.toLowerCase();
  const expanded: string[] = [clean];
  const seen = new Set<string>([lowered]);

  const add = (term: string) => {
    const t = term.trim();
    const tl = t.toLowerCase();
    if (t && !seen.has(tl)) {
      seen.add(tl);
      expanded.push(t);
    }
  };

  for (const cluster of CONCEPT_CLUSTERS) {
    if (cluster.triggers.some((trig) => lowered === trig || lowered.includes(trig))) {
      for (const ct of cluster.terms) {
        add(ct);
      }
    }
  }

  const tokens = lowered.match(/[a-z0-9-]{2,}/g) ?? [];
  for (const tok of tokens) {
    const alts = BILINGUAL_TOKENS[tok];
    if (alts) {
      for (const a of alts) add(a);
    }
  }

  // Fallback contextual variants for arbitrary queries so news batching always has clean variations
  if (expanded.length < 4 && clean.length >= 3) {
    add(`${clean} Indonesia`);
    add(`${clean} terbaru`);
    add(`${clean} news`);
  }

  return expanded.slice(0, maxTerms);
}

export function buildQueryBatches(query: string, expandedTerms: string[]): string[] {
  const clean = normalizeQuery(query);
  if (!clean) return [];
  const batches = [clean];
  const seen = new Set([clean.toLowerCase()]);
  for (const t of expandedTerms.slice(1)) {
    const tl = t.toLowerCase();
    if (!seen.has(tl)) {
      seen.add(tl);
      batches.push(t);
    }
    if (batches.length >= 8) break;
  }
  return batches;
}

function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function computeRelevance(
  title: string,
  summary: string,
  metadataText: string,
  originalQuery: string,
  expandedTerms: string[]
): { score: number; matchedTerms: string[] } {
  const titleL = (title || "").toLowerCase();
  const summaryL = (summary || "").toLowerCase();
  const metaL = (metadataText || "").toLowerCase();
  const combined = `${titleL} ${summaryL} ${metaL}`;

  const qClean = normalizeQuery(originalQuery).toLowerCase();
  const qTokens = (qClean.match(/[a-z0-9]{2,}/g) ?? []).filter((t) => t.length >= 2);

  let score = 0;
  const matched: string[] = [];

  if (qClean && titleL.includes(qClean)) {
    score += 48;
    matched.push(originalQuery);
  } else if (qClean && summaryL.includes(qClean)) {
    score += 34;
    matched.push(originalQuery);
  } else if (qClean && metaL.includes(qClean)) {
    score += 22;
    matched.push(originalQuery);
  }

  if (qTokens.length > 0) {
    let titleHits = 0;
    let bodyHits = 0;
    for (const tok of qTokens) {
      const rx = new RegExp(`\\b${escapeRegex(tok)}`);
      if (rx.test(titleL)) titleHits++;
      if (rx.test(combined)) bodyHits++;
    }
    score += (titleHits / qTokens.length) * 22;
    score += (bodyHits / qTokens.length) * 14;
  }

  for (const term of expandedTerms.slice(1)) {
    const tl = term.toLowerCase();
    if (tl.length < 2) continue;
    const rx = tl.length <= 4 ? new RegExp(`\\b${escapeRegex(tl)}\\b`) : new RegExp(escapeRegex(tl));
    if (rx.test(titleL)) {
      score += 12;
      if (!matched.includes(term)) matched.push(term);
    } else if (rx.test(summaryL)) {
      score += 7;
      if (!matched.includes(term)) matched.push(term);
    } else if (rx.test(metaL)) {
      score += 4;
      if (!matched.includes(term)) matched.push(term);
    }
  }

  return {
    score: Math.round(Math.min(100, score) * 10) / 10,
    matchedTerms: matched.slice(0, 6),
  };
}
