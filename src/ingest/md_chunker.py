import re
import uuid
from typing import List, Dict, Any

class MarkdownLegalChunker:
    def __init__(self, chunk_size=500, chunk_overlap=120, min_chunk_size=150):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        # Regex patterns for Vietnamese legal structure
        self.patterns = {
            'article': r'(\n\*\*Điều \d+[\.:][^*]*\*\*|\nĐiều \d+[\.:][^\n]*)',
            'chapter': r'(\n#+ Chương [IVXLCDM\d]+[:\.]?.*|\n\*\*Chương [IVXLCDM\d]+[:\.]?.*\*\*)',
            'clause': r'(\n\d+\. )' # Khoản 1, 2...
        }

    def chunk_document(self, doc_metadata, content_md):
        """
        Splits a legal document into logical chunks with hierarchical context.
        """
        title = doc_metadata.get('title', 'Văn bản không tiêu đề')
        doc_type = doc_metadata.get('doc_type', '').lower()
        
        # 0. Clean legal noise
        content = self._clean_noise(content_md)
        content = "\n" + content
        
        all_chunks_raw = []

        # Phân loại xử lý theo loại văn bản
        if any(t in doc_type for t in ['luật', 'nghị định', 'thông tư', 'pháp lệnh']):
            all_chunks_raw = self._chunk_structured_law(doc_metadata, content)
        else:
            all_chunks_raw = self._chunk_by_paragraphs(doc_metadata, content)
            
        # Cuối cùng: Clean, Filter và Re-calculate metadata
        final_chunks = []
        for chunk in all_chunks_raw:
            text = chunk["content"].strip()
            if len(text) < self.min_chunk_size:
                continue
                
            # Đảm bảo metadata đồng bộ 100%
            chunk["content"] = text
            chunk["metadata"]["chunk_len"] = len(text)
            final_chunks.append(chunk)
            
        return final_chunks

    def _chunk_structured_law(self, doc_metadata, content):
        title = doc_metadata.get('title', '')
        chapters = self._split_by_hierarchy(content, 'chapter')
        results = []
        
        for chapter_text in chapters:
            chapter_name = self._extract_header(chapter_text, 'Chương') or ""
            articles = self._split_by_hierarchy(chapter_text, 'article')
            
            for article_text in articles:
                article_name = self._extract_header(article_text, 'Điều') or "Nội dung"
                breadcrumb = f"[{title}]"
                if chapter_name: breadcrumb += f" > {chapter_name}"
                breadcrumb += f" > {article_name}"
                
                # Split Articles into Clauses (Khoản)
                clauses = self._split_by_hierarchy(article_text, 'clause')
                
                current_group = []
                current_len = 0
                current_clauses = []
                
                for clause in clauses:
                    clause_clean = self._remove_markdown_links(clause).strip()
                    if not clause_clean: continue

                    # Guard: if a clause starts with a new article heading,
                    # the article split missed it — update breadcrumb accordingly
                    new_article = re.match(r'(?:^|\n)\*?Điều (\d+)[\.:]', clause_clean)
                    if new_article:
                        # Flush current group with old breadcrumb
                        if current_group:
                            group_bc = breadcrumb
                            if current_clauses:
                                group_bc += f" > Khoản {', '.join(current_clauses)}"
                            results.append(self._create_payload(group_bc, "\n".join(current_group), doc_metadata))
                            current_group, current_len, current_clauses = [], 0, []
                        # Update breadcrumb to new article
                        article_name = f"Điều {new_article.group(1)}"
                        breadcrumb = f"[{title}]"
                        if chapter_name: breadcrumb += f" > {chapter_name}"
                        breadcrumb += f" > {article_name}"

                    clause_match = re.match(r'^(\d+)[\.\)]', clause_clean)
                    
                    # Nếu một Khoản đơn lẻ quá dài, phải cắt nhỏ nó ra
                    if len(clause_clean) > self.chunk_size:
                        # Xuất group cũ nếu có
                        if current_group:
                            group_bc = breadcrumb
                            if current_clauses:
                                group_bc += f" > Khoản {', '.join(current_clauses)}"
                            results.append(self._create_payload(group_bc, "\n".join(current_group), doc_metadata))
                            current_group, current_len, current_clauses = [], 0, []
                        
                        # Cắt nhỏ Khoản quá khổ
                        sub_parts = self._simple_split(clause_clean, self.chunk_size)
                        clause_bc = breadcrumb
                        if clause_match:
                            clause_bc += f" > Khoản {clause_match.group(1)}"
                        for sp in sub_parts:
                            results.append(self._create_payload(clause_bc, sp, doc_metadata))
                        continue

                    if current_len + len(clause_clean) > self.chunk_size and current_group:
                        group_bc = breadcrumb
                        if current_clauses:
                            group_bc += f" > Khoản {', '.join(current_clauses)}"
                        results.append(self._create_payload(group_bc, "\n".join(current_group), doc_metadata))
                        current_group = [clause_clean]
                        current_len = len(clause_clean)
                        current_clauses = [clause_match.group(1)] if clause_match else []
                    else:
                        current_group.append(clause_clean)
                        current_len += len(clause_clean)
                        if clause_match:
                            current_clauses.append(clause_match.group(1))
                
                if current_group:
                    group_bc = breadcrumb
                    if current_clauses:
                        group_bc += f" > Khoản {', '.join(current_clauses)}"
                    results.append(self._create_payload(group_bc, "\n".join(current_group), doc_metadata))
                    
        return results

    def _chunk_by_paragraphs(self, doc_metadata, content):
        title = doc_metadata.get('title', '')
        paragraphs = re.split(r'\n\n+', content)
        breadcrumb = f"[{title}]"
        
        results = []
        current_group = []
        current_len = 0
        
        for para in paragraphs:
            para_clean = self._remove_markdown_links(para).strip()
            if not para_clean: continue
            
            if len(para_clean) > self.chunk_size:
                if current_group:
                    results.append(self._create_payload(breadcrumb, "\n\n".join(current_group), doc_metadata))
                    current_group, current_len = [], 0
                sub_parts = self._simple_split(para_clean, self.chunk_size)
                for sp in sub_parts:
                    results.append(self._create_payload(breadcrumb, sp, doc_metadata))
                continue

            if current_len + len(para_clean) > self.chunk_size and current_group:
                results.append(self._create_payload(breadcrumb, "\n\n".join(current_group), doc_metadata))
                current_group = [para_clean]
                current_len = len(para_clean)
            else:
                current_group.append(para_clean)
                current_len += len(para_clean)
                
        if current_group:
            results.append(self._create_payload(breadcrumb, "\n\n".join(current_group), doc_metadata))
            
        return results

    def _create_payload(self, breadcrumb, content, doc_metadata):
        # KHÔNG thêm breadcrumb vào content ở đây để tránh nhiễu vector quá nhiều
        # Nhưng metadata vẫn giữ breadcrumb để search
        full_text = f"{breadcrumb}\n{content}"
        return {
            "id": str(uuid.uuid4()),
            "content": full_text,
            "metadata": {
                **doc_metadata,
                "breadcrumb": breadcrumb
            }
        }

    def _simple_split(self, text, max_size):
        """Cắt cơ học nếu đoạn văn quá dài"""
        chunks = []
        start = 0
        while start < len(text):
            end = start + max_size
            if end >= len(text):
                chunks.append(text[start:])
                break
            
            # Tìm điểm ngắt câu hoặc khoảng trắng
            chunk_slice = text[start:end]
            split_at = chunk_slice.rfind('. ')
            if split_at == -1 or split_at < (max_size * 0.5):
                split_at = chunk_slice.rfind(' ')
            
            if split_at != -1:
                chunks.append(text[start:start+split_at+1])
                start += split_at + 1
            else:
                chunks.append(text[start:end])
                start += max_size
        return chunks

    def _split_by_hierarchy(self, text, level):
        pattern = self.patterns.get(level)
        if not pattern: return [text]
        parts = re.split(pattern, text)
        if len(parts) <= 1: return [text]
        result = [parts[0]]
        for i in range(1, len(parts), 2):
            result.append(parts[i] + parts[i+1])
        return result

    def _extract_header(self, text, keyword):
        target = text.strip()[:200]
        if keyword.lower() == 'điều':
            # Match heading pattern: **Điều X. Title** or Điều X. Title
            # Must be at the START of a line (after newline) to avoid cross-references
            match = re.search(r'(?:^|\n)\*?Điều (\d+)[\.:]', target, re.IGNORECASE)
            if match:
                return f"Điều {match.group(1)}"
            # Fallback: any "Điều X" but prefer the first one
            match = re.search(r'Điều (\d+)', target, re.IGNORECASE)
            if match:
                return f"Điều {match.group(1)}"
        elif keyword.lower() == 'chương':
            match = re.search(r'(?:^|\n)\*?Chương ([IVXLCDM\d]+)', target, re.IGNORECASE)
            if match:
                return f"Chương {match.group(1)}"
        else:
            match = re.search(fr'(?:^|\n)\*?({keyword} [IVXLCDM\d]+)', target, re.IGNORECASE)
            if match:
                return match.group(1).strip('*: ')
        return None

    def _clean_noise(self, text):
        noise_markers = [r'\n-?\s*Nơi nhận:', r'\nNƠI NHẬN:']
        for marker in noise_markers:
            parts = re.split(marker, text, flags=re.IGNORECASE)
            if len(parts) > 1: text = parts[0]
        
        signature_patterns = [
            r'TM\.\s+UBND.*', r'TM\.\s+ỦY BAN.*', r'KT\.\s+CHỦ TỊCH.*',
            r'PHÓ CHỦ TỊCH.*', r'\(Đã ký\)', r'\(Ký tên\)', r'\\?_{5,}', r'\*{5,}'
        ]
        
        lines = text.split('\n')
        clean_lines = [l for l in lines if not any(re.search(p, l.strip(), re.IGNORECASE) for p in signature_patterns)]
        return "\n".join(clean_lines).strip()

    def _remove_markdown_links(self, text):
        # 1. Convert markdown links [text](url) -> text
        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
        # 2. Strip any raw http/https URLs (e.g. old URL endpoints)
        text = re.sub(r'https?://[^\s\)\]]+', '', text)
        return text
