import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
import re
import time
from typing import Optional
from src.core.config import LOG_LEVEL
from src.core.langfuse_tracing import observe, get_current_span

logging.basicConfig(level=LOG_LEVEL)
logger = logging.getLogger(__name__)

# Initialize the GraphRAG retrieval engine with pipeline config builder
from src.graphrag.retriever import GraphRAGRetriever
from src.graphrag.pipeline_builder import PipelineConfigBuilder
from src.graphrag.config import GraphRAGConfig

legal_engine = GraphRAGRetriever()
config_builder = PipelineConfigBuilder()


def _enrich_breadcrumb(breadcrumb: str, clean_content: str) -> str:
    """Enrich breadcrumb with precise clause/point location or resolve amending law targets."""
    text = clean_content.strip()
    
    # Check if this is an amending law pattern (e.g. "Sửa đổi, bổ sung Điều ...", "Bổ sung khoản ...")
    # We scan the first 150 characters for these patterns
    header_sample = text[:150]
    
    # 1. Match point + clause + article
    match_3 = re.search(
        r"(?:sửa đổi, bổ sung|bổ sung|bãi bỏ)\s+điểm\s+([a-zđ]+)\s+khoản\s+(\d+)\s+điều\s+(\d+[a-zđ]?)",
        header_sample,
        re.IGNORECASE
    )
    if match_3:
        point, clause, article = match_3.group(1), match_3.group(2), match_3.group(3)
        return f"{breadcrumb} > Điều {article} > Khoản {clause} > Điểm {point} (sửa đổi)"

    # 2. Match clause + article
    match_2 = re.search(
        r"(?:sửa đổi, bổ sung|bổ sung|bại bỏ)\s+khoản\s+(\d+)\s+điều\s+(\d+[a-zđ]?)",
        header_sample,
        re.IGNORECASE
    )
    if match_2:
        clause, article = match_2.group(1), match_2.group(2)
        return f"{breadcrumb} > Điều {article} > Khoản {clause} (sửa đổi)"

    # 3. Match article only
    match_1 = re.search(
        r"(?:sửa đổi, bổ sung|bổ sung|bại bỏ)\s+điều\s+(\d+[a-zđ]?)",
        header_sample,
        re.IGNORECASE
    )
    if match_1:
        article = match_1.group(1)
        return f"{breadcrumb} > Điều {article} (sửa đổi)"

    # Fallback to standard Clause and Point enrichment
    # Check if content starts with a Clause number (e.g., "1. ", "12. ")
    clause_match = re.match(r"^(\d+)\.\s", text)
    if clause_match:
        clause_num = clause_match.group(1)
        # Avoid duplicating if breadcrumb already contains the clause
        if f"Khoản {clause_num}" not in breadcrumb:
            breadcrumb = f"{breadcrumb} > Khoản {clause_num}"
            
            # Check if there is also a Point letter right after (e.g., "1. a) ...")
            point_match = re.match(r"^\d+\.\s+([a-zđ]+)\)\s", text, re.IGNORECASE)
            if point_match:
                point_letter = point_match.group(1)
                breadcrumb = f"{breadcrumb} > Điểm {point_letter}"
        return breadcrumb

    # Check if content starts directly with a Point letter (e.g., "a) ", "đ) ")
    point_match = re.match(r"^([a-zđ]+)\)\s", text, re.IGNORECASE)
    if point_match:
        point_letter = point_match.group(1)
        if f"Điểm {point_letter}" not in breadcrumb:
            breadcrumb = f"{breadcrumb} > Điểm {point_letter}"
        return breadcrumb
        
    return breadcrumb


def _extract_requested_doc_from_query(query: str) -> Optional[dict]:
    """Extract requested document name, type, and year from query.

    Returns dict with {name, doc_type, year} or None if no specific doc referenced.
    """
    query_lower = query.lower()

    patterns = [
        # "luật <topic> <year>" or "luật <topic> năm <year>"
        r"(luật[\s\w]+?)[\s]*(?:năm\s*)?(\d{4})",
        # "nghị định <number>/<year>" or "nghị định <number> <year>"
        r"(nghị định)[\s]*(\d+)[/\s]*(\d{4})",
        # "thông tư <number>/<year>" or "thông tư <number> <year>"
        r"(thông tư)[\s]*(\d+)[/\s]*((\d{4}))",
        # "quyết định <number>/<year>"
        r"(quyết định)[\s]*(\d+)[/\s]*(\d{4})",
    ]

    for pattern in patterns:
        match = re.search(pattern, query_lower)
        if match:
            groups = match.groups()
            name = groups[0].strip()
            year = groups[-1]
            doc_type = None
            if "luật" in name:
                doc_type = "luật"
            elif "nghị định" in name:
                doc_type = "nghị định"
            elif "thông tư" in name:
                doc_type = "thông tư"
            elif "quyết định" in name:
                doc_type = "quyết định"
            logger.info(
                "extracted_requested_doc",
                extra={"query": query, "doc_name": name, "year": year, "doc_type": doc_type},
            )
            return {"name": name, "doc_type": doc_type, "year": int(year)}

    logger.info("extracted_requested_doc_none", extra={"query": query})
    return None


def _check_doc_mismatch(query: str, results: list) -> Optional[str]:
    requested = _extract_requested_doc_from_query(query)
    if not requested:
        return None

    year_str = str(requested["year"])
    name_lower = requested["name"].lower()
    year_int = requested["year"]

    if year_int > 2026:
        return (
            f"⚠️ CẢNH BÁO: Năm {year_int} là năm trong tương lai, "
            f"không thể có văn bản '{requested['name']}' được ban hành. "
            f"KHÔNG bịa đặt nội dung."
        )

    if not results:
        return (
            f"⚠️ CẢNH BÁO: Không tìm thấy văn bản '{requested['name']}' "
            f"năm {requested['year']} trong cơ sở dữ liệu. "
            f"KHÔNG phân tích, KHÔNG gợi ý, KHÔNG liệt kê gì thêm."
        )

    for res in results:
        meta = res.get("metadata", {})

        title = meta.get("title", "").lower()
        if name_lower in title:
            if year_str in title:
                return None
            if year_str in (meta.get("doc_number") or ""):
                return None
            if year_str in (meta.get("issue_date") or ""):
                return None

        doc_number = (meta.get("doc_number") or "").lower()
        if year_str in doc_number:
            if requested["doc_type"] and requested["doc_type"] in doc_number:
                return None

        issue_date = (meta.get("issue_date") or "").lower()
        if year_str in issue_date:
            if name_lower in title:
                return None

        breadcrumb = (meta.get("breadcrumb") or "").lower()
        if name_lower in breadcrumb and year_str in breadcrumb:
            return None

    # Document name found in results but with a different year.
    # This happens when pre-search enrichment concatenates history
    # (e.g., query="2016 Vậy còn 2019 thì sao?" → extractor picks 2016
    # but results are from 2019). Allow the response to proceed
    # rather than blocking — the year re-ordering handles priority.
    for res in results:
        meta = res.get("metadata", {})
        title = meta.get("title", "").lower()
        if name_lower in title:
            logger.info(
                "doc_mismatch_allowed",
                extra={
                    "query": query,
                    "requested_name": requested["name"],
                    "requested_year": requested["year"],
                    "matched_title": title,
                    "reason": "doc_name_found_with_different_year",
                },
            )
            return None

    closest = results[0] if results else None
    closest_meta = closest.get("metadata", {}) if closest else {}
    closest_title = closest_meta.get("title", "N/A")

    logger.info(
        "doc_mismatch_blocked",
        extra={
            "query": query,
            "requested_name": requested["name"],
            "requested_year": requested["year"],
            "closest_title": closest_title,
        },
    )

    return (
        f"⚠️ LƯU Ý: Truy vấn đề cập đến '{requested['name']}' "
        f"năm {requested['year']}, nhưng các kết quả trả về KHÔNG khớp chính xác văn bản này. "
        f"KHÔNG có văn bản nào đáp ứng yêu cầu trong cơ sở dữ liệu. "
        f"KHÔNG phân tích, KHÔNG gợi ý, KHÔNG liệt kê văn bản khác. "
        f"Chỉ thông báo ngắn gọn: không tìm thấy văn bản được yêu cầu."
    )


def _inject_tool_metadata(response, start_time):
    """Inject tool-level retrieval metadata into the current Langfuse span."""
    try:
        span = get_current_span()
        if span is None:
            return
        span.update(metadata={
            "result_count": getattr(response, "total_results", 0),
            "search_type": getattr(response, "search_type", "unknown"),
            "latency_ms": (time.time() - start_time) * 1000,
        })
    except Exception as e:
        logger.debug("tracing_metadata_error", extra={"error": str(e)})


def _format_search_response(query: str, response) -> str:
    mismatch_warning = _check_doc_mismatch(query, response.results)

    if not response.results:
        logger.info("empty_search_results", extra={"query": query})
        base = f"No relevant legal regulations found matching your query: '{query}'"
        if mismatch_warning:
            return f"{mismatch_warning}\n\n{base}"
        return base

    if mismatch_warning:
        logger.info("doc_mismatch_detected", extra={"query": query, "warning": mismatch_warning[:200]})

    requested = _extract_requested_doc_from_query(query)
    # This ensures the primary legal document (e.g. "Luật Giáo dục") ranks
    # above subsidiary documents that merely cite it.
    # Match criteria: title contains doc name AND year is in title/doc_number/issue_date
    requested = _extract_requested_doc_from_query(query)
    boosted = []
    others = []
    for res in response.results:
        meta = res.get("metadata", {})
        title = meta.get("title", "").lower()
        is_primary = False
        if requested:
            name_lower = requested["name"].lower()
            year_str = str(requested["year"])
            if name_lower in title:
                # Title matches name — check year in any metadata field
                if year_str in title:
                    is_primary = True
                elif year_str in (meta.get("doc_number", "") or ""):
                    is_primary = True
                elif year_str in (meta.get("issue_date", "") or ""):
                    is_primary = True
        if is_primary:
            boosted.append(res)
        else:
            others.append(res)

    # If a specific document was requested but NOT in results at all,
    # try to fetch it directly from Neo4j by title match.
    if requested and not boosted:
        try:
            from src.neo4j.neo4j_connection import get_neo4j_driver
            name_lower = requested["name"].lower()
            year_str = str(requested["year"])

            search_pattern = requested["name"].strip()

            driver = get_neo4j_driver()
            with driver.session() as session:
                result = session.run('''
                    MATCH (doc:Document)
                    WHERE toLower(doc.title) STARTS WITH $pattern
                    RETURN doc.title AS title, doc.id AS id, doc.link AS link,
                           doc.status AS status, doc.scope AS scope,
                           doc.issue_date AS issue_date, doc.effective_date AS effective_date,
                           doc.doc_number AS doc_number
                    LIMIT 1
                ''', pattern=search_pattern.lower())
                records = result.data()
                doc_info = records[0] if records else None

            if doc_info:
                doc_title = doc_info.get("title", "")
                doc_issue_date = doc_info.get("issue_date", "") or ""
                doc_effective_date = doc_info.get("effective_date", "") or ""
                if year_str in doc_issue_date or year_str in (doc_info.get("doc_number", "") or ""):
                    primary_result = {
                        "id": doc_info.get("id", ""),
                        "content": f"[{doc_title}] > Nội dung\nBan hành: {doc_issue_date} | Hiệu lực: {doc_effective_date if doc_effective_date else doc_issue_date}.",
                        "metadata": {
                            "title": doc_title,
                            "link": doc_info.get("link", ""),
                            "status": doc_info.get("status", ""),
                            "scope": doc_info.get("scope", ""),
                            "issue_date": doc_issue_date,
                            "doc_number": doc_info.get("doc_number", ""),
                        },
                        "score": 1.0,
                        "source": "direct_lookup",
                    }
                    boosted.insert(0, primary_result)
                    mismatch_warning = None
        except Exception as e:
            logger.debug(f"Failed to fetch primary document: {e}")

    # CRITICAL: If a specific document was requested but not found anywhere,
    # DO NOT return unrelated search results — prevents LLM from using them
    # to fabricate answers about the non-existent document.
    if mismatch_warning and not boosted:
        # Return ONLY the warning — no alternatives, no suggestions.
        # The LLM prompt already instructs: "DỪNG LẠI. KHÔNG gợi ý, KHÔNG liệt kê."
        return mismatch_warning

    ordered_results = boosted + others

    # Article-level re-ranking: if query contains "Điều X", boost chunks
    # that have "Điều X" in their content (breadcrumb is stored in content
    # as "[Doc] > Chương Y > Điều X > Khoản Z").
    article_match = re.search(r'\bĐiều\s+(\d+)\b', query, re.IGNORECASE)
    if article_match:
        query_article = article_match.group(1)
        article_boosted = []
        article_unmatched = []
        for res in ordered_results:
            content = (res.get("content", "") or "").lower()
            # Check if "Điều X" appears at the start of content (breadcrumb pattern)
            article_in_content = f"điều {query_article}" in content
            if article_in_content:
                article_boosted.append(res)
            else:
                article_unmatched.append(res)

        if article_boosted:
            ordered_results = article_boosted + article_unmatched
            logger.info(
                "article_reorder_matched",
                extra={
                    "query": query,
                    "article": query_article,
                    "boosted_count": len(article_boosted),
                    "unmatched_count": len(article_unmatched),
                    "total_results": len(ordered_results),
                },
            )
        else:
            logger.info(
                "article_reorder_no_match",
                extra={
                    "query": query,
                    "article": query_article,
                    "total_results": len(ordered_results),
                },
            )

    # Year-based re-ordering: if query contains a year, prioritize results
    # whose issue_date, doc_number, or title contains that year.
    # Year-matched first, year-unmatched after — never drop results entirely.
    # Hard doc absence is handled upstream by _check_doc_mismatch.
    year_match = re.search(r'\b((?:19|20)\d{2})\b', query)
    if year_match:
        query_year = year_match.group(1)
        year_matched_results = []
        year_unmatched_results = []
        for res in ordered_results:
            meta = res.get("metadata", {})
            issue_date = meta.get("issue_date", "") or ""
            doc_number = meta.get("doc_number", "") or ""
            title = meta.get("title", "") or ""
            if query_year in issue_date or query_year in doc_number or query_year in title:
                year_matched_results.append(res)
            else:
                year_unmatched_results.append(res)

        if year_matched_results:
            # Year-matched results first, then year-unmatched
            ordered_results = year_matched_results + year_unmatched_results
            logger.info(
                "year_reorder_matched",
                extra={
                    "query": query,
                    "year": query_year,
                    "matched_count": len(year_matched_results),
                    "unmatched_count": len(year_unmatched_results),
                    "total_results": len(ordered_results),
                },
            )
        else:
            # No year-matched results — show all results in original order.
            # The hard doc mismatch check (_check_doc_mismatch) already handles
            # truly absent documents with a stronger warning upstream.
            logger.info(
                "year_reorder_no_match",
                extra={
                    "query": query,
                    "year": query_year,
                    "total_results": len(ordered_results),
                },
            )

    formatted_output = ""
    if mismatch_warning:
        formatted_output = f"{mismatch_warning}\n\n"

    related_docs = []
    seen_related = set()
    for res in ordered_results:
        meta = res.get("metadata", {})
        relations = meta.get("relations", [])
        for rel in relations:
            rel_title = rel.get("title", "")
            rel_type = rel.get("type", "")
            rel_link = rel.get("link", "")
            if rel_title and rel_title not in seen_related:
                seen_related.add(rel_title)
                related_docs.append({
                    "title": rel_title,
                    "type": rel_type,
                    "link": rel_link,
                })

    for i, res in enumerate(ordered_results):
        meta = res.get("metadata", {})
        content = res.get("content", "")
        breadcrumb = meta.get("breadcrumb", "")

        clean_content = content
        if breadcrumb and content.startswith(breadcrumb):
            clean_content = content[len(breadcrumb):].lstrip("\n")

        # Strip cross-references to other articles to prevent LLM hallucination
        # Only match patterns that clearly reference OTHER articles, not the current one
        clean_content = re.sub(
            r"(?:theo\s+(?:quy\s+định\s+)?(?:tại\s+)?|căn\s+cứ\s+|được\s+quy\s+định\s+tại\s+|sửa\s+đổi\s*,\s*bổ\s+sung\s+)"
            r"(?:điểm\s+[a-zđ]+\s+)?(?:khoản\s+\d+\s+)?điều\s+\d+(?:[^\s,.;\n]*)?",
            "[tham chiếu văn bản khác]",
            clean_content,
            flags=re.IGNORECASE
        )

        enriched_breadcrumb = _enrich_breadcrumb(breadcrumb, clean_content)

        # Runtime heuristic: detect Quy chế / Phụ lục ban hành kèm theo
        doc_type = (meta.get('doc_type') or '').lower()
        title_lower = (meta.get('title') or '').lower()
        if doc_type == 'thông tư' and 'ban hành' in title_lower and 'quy chế' in title_lower:
            article_match = re.search(r'Điều\s+(\d+)', enriched_breadcrumb)
            if article_match and int(article_match.group(1)) >= 3:
                if 'kèm theo' not in enriched_breadcrumb.lower():
                    enriched_breadcrumb = enriched_breadcrumb.replace(
                        ' > Điều', ' > Quy chế ban hành kèm theo > Điều', 1
                    )

        formatted_output += f"--- RESULT {i+1} ---\n"
        doc_number = meta.get('doc_number', '')
        raw_title = meta.get('title', 'Unknown Title')
        if doc_number and doc_number not in raw_title:
            title_str = f"[{doc_number}] {raw_title}"
        else:
            title_str = raw_title
        scope_str = meta.get('scope', 'Toàn quốc') or 'Toàn quốc'
        issue_date = meta.get('issue_date', '')
        effective_date = meta.get('effective_date', '')
        status_str = meta.get('status', 'N/A')
        link = meta.get('link', 'N/A')
        date_parts = []
        if issue_date:
            date_parts.append(f"ISSUE: {issue_date}")
        if effective_date:
            date_parts.append(f"EFFECTIVE: {effective_date}")
        date_str = " | ".join(date_parts)
        formatted_output += (
            f"TITLE: {title_str} | SCOPE: {scope_str}"
            f"{' | ' + date_str if date_str else ''}"
            f" | SOURCE: {enriched_breadcrumb}"
            f" | STATUS: {status_str}\n"
        )
        if link != 'N/A':
            formatted_output += f"URL: {link}\n"
        content_truncated = clean_content[:1000]
        suffix = "..." if len(clean_content) > 1000 else ""
        formatted_output += f"CONTENT: {content_truncated}{suffix}\n\n"

    if related_docs:
        formatted_output += "--- [Related Documents from Graph] ---\n"
        for idx, rd in enumerate(related_docs, 1):
            type_label = rd["type"] if rd["type"] else "related"
            link_str = f" ({rd['link']})" if rd["link"] and rd["link"] != "N/A" else ""
            formatted_output += f"{idx}. [{type_label.upper()}] {rd['title']}{link_str}\n"
        formatted_output += "\n"

    return formatted_output


_FILLER_PATTERNS = [
    r"\b(tôi|em|mình|anh|chị|bạn)\s+(muốn|cần|định)\s+(hỏi|biết|tra cứu|xem|tìm)\b",
    r"\b(vui lòng|làm ơn|cho tôi hỏi|cho mình hỏi|cho em hỏi)\b",
    r"\b(tư vấn giúp|giúp tôi|giúp mình|giúp em)\b",
    r"\b(có thể cho tôi biết|có thể cho mình biết)\b",
    r"\bthì sao\b",
    r"\bvậy còn\b",
    r"\bcòn\s+\w+\s+thì\s+sao\b",
    r"\bnhư thế nào\b",
]


def _sanitize_search_query(query: str) -> str:
    """Strip filler words and colloquial particles that harm BM25 / keyword search.

    Removes polite openers, filler questions, and trailing particles
    (e.g. 'tôi muốn tra cứu', 'vậy còn', 'ạ', 'nhé') so the search
    engine receives only the core legal keywords.
    """
    q = query.strip()
    for pattern in _FILLER_PATTERNS:
        q = re.sub(pattern, " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\s+", " ", q).strip()
    while True:
        new_q = re.sub(r'\s*(đi|nhé|ạ|nha|nhỉ|thôi|vậy)\s*$', '', q, flags=re.IGNORECASE)
        if new_q == q:
            break
        q = new_q
    q = re.sub(r"[?！？.。，,!\s]+$", "", q)
    return q.strip()


@observe(name='search_legal_knowledge', as_type='retriever')
async def async_search_legal_knowledge(query: str, pre_routed: dict = None) -> str:
    # Sanitize query to strip colloquial particles that harm BM25/keyword search.
    # This covers ALL call paths: force_legal_search in streaming.py AND
    # model-generated tool calls from both streaming.py and agent.py.
    logger.info(
        "tool_raw_query",
        extra={
            "raw_query": query,
        },
    )
    query = _sanitize_search_query(query)
    logger.info(
        "tool_input_query",
        extra={
            "query": query,
            "pre_routed": pre_routed is not None,
        },
    )
    start_time = time.time()
    try:
        config: GraphRAGConfig = await asyncio.to_thread(config_builder.build_config, query, 5, pre_routed)

        # FAQ shortcut — skip retrieval entirely
        if config.is_faq_shortcut and config.faq_answer:
            logger.info(f"FAQ shortcut used for: {query[:50]}...")
            return f"FAQ: {config.faq_answer}"

        # Retrieve using the dynamic config
        response = await legal_engine.retrieve_with_config(query, config)
        _inject_tool_metadata(response, start_time)

        try:
            from src.agent.agent import LegalAgent
            if hasattr(LegalAgent, "_active_contexts") and LegalAgent._active_contexts is not None:
                for r in response.results:
                    LegalAgent._active_contexts.append(r["content"])
        except Exception as e:
            logger.debug("active_contexts_error", extra={"error": str(e)})

        return _format_search_response(query, response)
    except Exception as e:
        logger.error(f"Error in search_legal_knowledge tool: {e}", exc_info=True)
        try:
            span = get_current_span()
            if span is not None:
                span.update(metadata={
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                })
        except Exception as te:
            logger.debug("langfuse_annotation_error", extra={"error": str(te)})
        return f"Error during search: {str(e)}"


def _run_async_tool_sync(query: str) -> str:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(async_search_legal_knowledge(query))

    # This path is a compatibility guard for sync callers accidentally invoked
    # inside an async loop. Async paths should call async_execute_tool instead.
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(lambda: asyncio.run(async_search_legal_knowledge(query)))
        return future.result()


def search_legal_knowledge(query: str) -> str:
    return _run_async_tool_sync(query)


def get_tool_schemas():
    return [
        {
            "type": "function",
            "function": {
                "name": "search_legal_knowledge",
                "description": "Search for Vietnamese legal documents based on a semantic query.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "The legal question or keywords to search for."
                        }
                    },
                    "required": ["query"]
                }
            }
        }
    ]


@observe(name="execute_tool", as_type="tool")
def execute_tool(name: str, args: dict):
    if name == "search_legal_knowledge":
        return search_legal_knowledge(**args)
    return f"Tool {name} not found."


@observe(name="async_execute_tool", as_type="tool")
async def async_execute_tool(name: str, args: dict, pre_routed: dict = None):
    if name == "search_legal_knowledge":
        return await async_search_legal_knowledge(**args, pre_routed=pre_routed)
    return f"Tool {name} not found."
