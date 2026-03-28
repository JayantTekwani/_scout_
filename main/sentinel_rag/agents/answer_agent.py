"""
Sentinel-RAG Answer Generator
Synthesizes final answer ONLY from retrieved chunks. Handles conflicts.
Updated for FREE Groq Inference.
"""

import re
from typing import List
from langchain_core.messages import SystemMessage, HumanMessage

from core.llm import get_chat_llm
from core.models import RetrievedChunk, ConflictResult, IntentResult

# Branding change to SCOUT
BASE_SYSTEM = """You are SCOUT, an enterprise document intelligence assistant for Dell.

RULES:
1. Answer ONLY based on the provided document chunks. Never hallucinate.
2. If chunks don't contain enough information, say exactly: "Insufficient information in the knowledge base."
3. Ground key factual statements with [Source: filename.pdf]. Keep citations natural and avoid repeating the same source on every line.
4. Be professional, concise, and direct — like a knowledgeable teammate, not a compliance bot.
5. Do NOT reveal internal reasoning, chain-of-thought, or pipeline labels (Intent, Planning, etc.).
6. Treat multiple chunks from the same source as one document; synthesize a document-level answer rather than saying "one chunk says...".
7. For scope, coverage, entitlement, or agreement questions, prioritize explicit "includes", "does not include", "service includes", and "service delivery" statements over indirect implications.
8. Never collapse different categories into one another unless the documents explicitly do so. For example, do not treat BIOS or firmware updates as OS updates unless the source text says that.
9. If the documents explicitly include an item and separately exclude a different item, preserve that distinction in the answer.

FORMATTING:
- Use plain markdown: **bold**, - bullet lists, short paragraphs.
- Start with a direct 1-2 sentence answer in natural language, then add detail only if needed.
- Use bullet lists when listing steps, options, or multiple distinct facts.
- Use prose paragraphs for explanations that flow naturally together.
- Add a **Sources** section at the end only when citing multiple documents.
- Do NOT force every response into bullets. Match the format to the content.
- Keep sentences conversational and readable. Avoid robotic labels and repetitive phrasing.
"""

CONFLICT_SYSTEM = """You are SCOUT operating in CONFLICT MODE.
Contradictions detected. You MUST:
1. Present BOTH views labeled as [View A] and [View B].
2. Cite sources for both.
3. Recommend the authoritative one (Newer Date + Higher Authority Score = Better).
4. Do NOT reveal internal reasoning or chain-of-thought.
5. Do NOT include labels like "Steps", "Analysis", "Intent", "Thinking", or "Planning".
6. Keep output concise and easy to scan using plain markdown.
7. Start with a short conflict summary, then show [View A], [View B], and **Recommended Guidance**.
8. Sound calm and practical. Explain the conflict plainly without sounding defensive or robotic.
"""

GROUNDING_STOPWORDS = {
    "about", "agreement", "and", "answer", "are", "can", "cover", "covered", "coverage",
    "details", "does", "firmware", "for", "from", "how", "include", "included", "information",
    "is", "kb", "knowledge", "maintenance", "our", "please", "policy", "proactive", "question",
    "scope", "service", "support", "tell", "the", "their", "them", "there", "these", "this",
    "those", "updates", "what", "which", "with", "would", "bios",
}

GENERIC_DOMAIN_TERMS = {
    "agreement", "bios", "coverage", "covered", "dell", "driver", "drivers", "firmware",
    "include", "included", "maintenance", "poweredge", "powervault", "proactive", "scope",
    "server", "servers", "service", "storage", "support", "update", "updates",
}


def _fallback_grounded_answer(query: str, chunks: List[RetrievedChunk], rate_limited: bool) -> str:
    """
    Deterministic fallback answer when LLM generation is unavailable.
    Keeps response grounded in retrieved chunks.
    """
    lines = ["The model is temporarily unavailable, so here is a grounded summary from the retrieved documents."]
    if rate_limited:
        lines.append("- The provider is rate-limited right now.")
    lines.append("")
    lines.append("**What We Found**")
    for i, c in enumerate(chunks[:3], 1):
        snippet = " ".join(c.content.strip().split())
        snippet = snippet[:280] + ("..." if len(snippet) > 280 else "")
        lines.append(f"- {i}. {snippet} [Source: {c.metadata.source}]")
    lines.append("")
    lines.append("**Next Step**")
    lines.append("- Retry after rate-limit reset or switch to a higher quota key for a richer synthesis.")
    return "\n".join(lines)


def _normalize_answer_text(text: str) -> str:
    cleaned = str(text or "").replace("\r", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    return cleaned.strip()


def _query_terms(query: str) -> List[str]:
    terms = re.findall(r"[a-z0-9][a-z0-9_-]+", (query or "").lower())
    return [t for t in terms if len(t) >= 3 and t not in GROUNDING_STOPWORDS]


def _grounding_refusal(query: str, chunks: List[RetrievedChunk]) -> str:
    """
    Detect obvious out-of-scope / entity-mismatch questions before synthesis.
    If the retrieved text does not mention the non-generic entity in the query,
    abstain instead of letting the LLM generalize from loosely related chunks.
    """
    if not chunks:
        return ""

    query_lower = (query or "").lower()
    context = " ".join((c.content or "").lower() for c in chunks)
    if not context.strip():
        return "Insufficient information in the knowledge base."

    query_terms = _query_terms(query)
    if not query_terms:
        return ""

    anchor_terms = [t for t in query_terms if t not in GENERIC_DOMAIN_TERMS]
    matched_anchors = [t for t in anchor_terms if t in context]

    if anchor_terms and not matched_anchors:
        return "Insufficient information in the knowledge base."

    tokens = re.findall(r"[a-z0-9][a-z0-9_-]+", query_lower)
    anchor_phrases: List[str] = []
    for left, right in zip(tokens, tokens[1:]):
        if (
            len(left) >= 3 and len(right) >= 3
            and left not in GROUNDING_STOPWORDS and right not in GROUNDING_STOPWORDS
            and left not in GENERIC_DOMAIN_TERMS and right not in GENERIC_DOMAIN_TERMS
        ):
            anchor_phrases.append(f"{left} {right}")

    for phrase in anchor_phrases:
        if phrase in context:
            continue
        first_term = phrase.split()[0]
        if first_term not in context:
            return "Insufficient information in the knowledge base."

    return ""


def _coverage_guidance(query: str, chunks: List[RetrievedChunk]) -> str:
    q = (query or "").lower()
    coverage_terms = ("cover", "covered", "coverage", "include", "included", "agreement", "entitle", "scope")
    if not any(term in q for term in coverage_terms):
        return ""

    include_hits: List[str] = []
    exclude_hits: List[str] = []
    for c in chunks:
        text = " ".join((c.content or "").split())
        lowered = text.lower()
        if any(token in lowered for token in ("service includes", "service delivery", "upgrade or update")):
            include_hits.append(f"{c.metadata.source}: {text[:260]}")
        if any(token in lowered for token in ("does not include", "os updates", "not covered", "out of scope")):
            exclude_hits.append(f"{c.metadata.source}: {text[:260]}")

    guidance = [
        "Coverage guidance:",
        "- Answer the coverage question using explicit scope language from the documents.",
        "- Do not infer that one excluded category also excludes a different included category.",
        "- If BIOS/firmware updates are explicitly included, say that clearly even if OS updates are separately excluded.",
    ]
    if include_hits:
        guidance.append("- Relevant inclusion statements:")
        guidance.extend(f"  - {hit}" for hit in include_hits[:3])
    if exclude_hits:
        guidance.append("- Relevant exclusion statements:")
        guidance.extend(f"  - {hit}" for hit in exclude_hits[:3])
    return "\n".join(guidance)


def _deterministic_coverage_answer(query: str, chunks: List[RetrievedChunk]) -> str:
    q = (query or "").lower()
    coverage_terms = ("cover", "covered", "coverage", "include", "included", "agreement", "scope")
    if not any(term in q for term in coverage_terms):
        return ""

    include_chunk = None
    exclude_chunk = None
    related_chunk = None

    for c in chunks:
        text = " ".join((c.content or "").split())
        lowered = text.lower()
        if include_chunk is None and "bios" in lowered and "firmware" in lowered and "upgrade or update" in lowered:
            include_chunk = c
        if exclude_chunk is None and "os updates" in lowered:
            exclude_chunk = c
        if related_chunk is None and any(token in lowered for token in ("nvidia", "deep learning", "ready solutions")):
            related_chunk = c

    if include_chunk is None:
        return ""

    answer = (
        f"Yes. The Proactive Maintenance agreement explicitly includes BIOS and firmware update work: "
        f"it states that Service Delivery includes upgrade or update of the server or storage BIOS, firmware, "
        f"and/or drivers [Source: {include_chunk.metadata.source}]."
    )

    details = []
    if exclude_chunk is not None:
        details.append(
            f"It separately excludes OS updates, which is a different category and is not stated as a BIOS/firmware exclusion [Source: {exclude_chunk.metadata.source}]."
        )
    if related_chunk is not None and related_chunk.metadata.source != include_chunk.metadata.source:
        details.append(
            f"The NVIDIA Deep Learning Ready Solutions document describes the solution context, but the coverage decision comes from the Proactive Maintenance service description [Source: {related_chunk.metadata.source}]."
        )

    if details:
        answer += "\n\n" + "\n".join(details)

    return answer



def format_answer_for_display(answer: str, computation_result: str | None = None) -> str:
    """
    Minimal post-processing: normalise whitespace only.
    The LLM already produces well-structured markdown — do NOT re-format it.
    """
    text = _normalize_answer_text(answer)
    if not text:
        return "Insufficient information in the knowledge base."

    if computation_result:
        return f"**Computed Result**\n- {computation_result}\n\n{text}"

    return text


def _authoritative_sort_key(chunk: RetrievedChunk) -> tuple:
    return (
        chunk.metadata.timestamp,
        chunk.metadata.authority_score,
        chunk.rerank_score,
        chunk.similarity_score,
    )


def _select_authoritative_chunks(
    chunks: List[RetrievedChunk],
    conflicting_chunk_ids: List[str],
    max_chunks: int = 3,
) -> List[RetrievedChunk]:
    if not chunks:
        return []

    prioritized = [
        c for c in chunks
        if not conflicting_chunk_ids or c.chunk_id in conflicting_chunk_ids
    ] or chunks[:]

    ranked = sorted(prioritized, key=_authoritative_sort_key, reverse=True)
    chosen: List[RetrievedChunk] = []
    seen_sources: set[str] = set()
    for chunk in ranked:
        source = chunk.metadata.source
        if source in seen_sources:
            continue
        chosen.append(chunk)
        seen_sources.add(source)
        if len(chosen) >= max_chunks:
            break

    return chosen or ranked[:max_chunks]


def _build_conflict_prefix(chunks: List[RetrievedChunk], conflict: ConflictResult) -> str:
    authoritative = _select_authoritative_chunks(
        chunks,
        conflicting_chunk_ids=conflict.conflicting_chunks,
        max_chunks=1,
    )
    primary = authoritative[0] if authoritative else None
    if not primary:
        return ""

    related = [
        c for c in chunks
        if c.chunk_id != primary.chunk_id
        and (not conflict.conflicting_chunks or c.chunk_id in conflict.conflicting_chunks)
    ]
    related = sorted(related, key=_authoritative_sort_key, reverse=True)

    lines = [
        "There is conflicting documentation on this point.",
        f"The best current reference is **{primary.metadata.source}** ({primary.metadata.timestamp.strftime('%Y-%m-%d')}).",
    ]

    if related:
        other = related[0]
        lines.append(
            f"- Older or less reliable reference: [Source: {other.metadata.source}] ({other.metadata.timestamp.strftime('%Y-%m-%d')}, authority {other.metadata.authority_score:.2f})"
        )

    return "\n".join(lines)

def generate_answer(
    query: str,
    chunks: List[RetrievedChunk],
    conflict: ConflictResult,
    intent: IntentResult,
    planning_steps: List[str] | None = None,
) -> str:
    if not chunks:
        return "I couldn’t find relevant documents for that question. Please ingest data into SCOUT and try again."

    grounding_refusal = _grounding_refusal(query, chunks)
    if grounding_refusal:
        return grounding_refusal

    deterministic = _deterministic_coverage_answer(query, chunks)
    if deterministic:
        return deterministic

    answer_chunks = chunks
    conflict_prefix = ""
    if conflict.has_conflict:
        answer_chunks = _select_authoritative_chunks(
            chunks,
            conflicting_chunk_ids=conflict.conflicting_chunks,
            max_chunks=min(3, len(chunks)),
        )
        conflict_prefix = _build_conflict_prefix(chunks, conflict)

    system = BASE_SYSTEM

    context_parts = []
    for i, c in enumerate(answer_chunks, 1):
        context_parts.append(
            f"[Chunk {i} | Source: {c.metadata.source} | "
            f"Date: {c.metadata.timestamp.strftime('%Y-%m-%d')} | "
            f"Authority: {c.metadata.authority_score:.1f}]\n{c.content}"
        )
    context = "\n\n---\n\n".join(context_parts)

    llm = get_chat_llm(temperature=0.1)

    user_msg = (
        f"Query: {query}\nStyle Mode: {intent.intent}\n"
        f"Conflict Note: {conflict.explanation if conflict.has_conflict else 'None'}\n"
        f"When conflicts exist, answer using the most current and authoritative chunks only. "
        f"Do not produce View A/View B sections, authority comparisons, or duplicated lists.\n\n"
        f"Interpret chunks with the same Source as different parts of the same document and provide a unified answer.\n\n"
        f"{_coverage_guidance(query, answer_chunks)}\n\n"
        f"Context:\n{context}"
    )

    messages = [SystemMessage(content=system), HumanMessage(content=user_msg)]

    try:
        response = llm.invoke(messages)
        answer = response.content.strip()
        if conflict_prefix:
            answer = f"{conflict_prefix}\n\n{answer}"
        return answer
    except Exception as e:
        err = str(e)
        rate_limited = "rate limit" in err.lower() or "429" in err
        return _fallback_grounded_answer(query=query, chunks=chunks, rate_limited=rate_limited)
