import re
from bs4 import BeautifulSoup, Tag, NavigableString

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:
    try:
        from langchain.text_splitter import RecursiveCharacterTextSplitter
    except ImportError:
        pass

class LegalHTMLChunker:
    def __init__(self, chunk_size=500, chunk_overlap=50):
        """
        chunk_size: max tokens per chunk
        chunk_overlap: token overlap between chunks
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.ignore_tags = ['script', 'style', 'meta', 'link', 'noscript', 'header', 'footer']
        
        # Regex patterns for Vietnamese Legal Hierarchy
        self.patterns = {
            'part': re.compile(r'^(PHẦN\s+(?:THỨ\s+)?(?:[A-ZĐ]+|[IVXLCDM]+))', re.IGNORECASE),
            'chapter': re.compile(r'^(Chương\s+[IVXLCDM\d]+)', re.IGNORECASE),
            'section_roman': re.compile(r'^([IVXLCDM]+\s*(?:/|-|\.)\s+[A-ZĐa-zđ]+)'), # I/-TRƯỜNG MẦM NON, I. Quy định
            'section': re.compile(r'^(Mục\s+\d+)', re.IGNORECASE),
            'article': re.compile(r'^(Điều\s+\d+)', re.IGNORECASE),
            'clause': re.compile(r'^(\d+\s*(?:\)|\.))') # 1), 2), 1. 2.
        }

        # Initialize the token-based splitter for RAG/GraphRAG optimization
        try:
            self.text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
                encoding_name="cl100k_base", # Standard representation for GPT/Claude
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                separators=["\n\n", "\n", ". ", " ", ""]
            )
        except Exception:
            # Fallback to simple character-based splitter if tiktoken is not installed
            # Assuming ~4 characters per token as rough fallback
            print("Warning: tiktoken không tìm thấy, sử dụng character splitter giả lập token (x4).")
            self.text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.chunk_size * 4,
                chunk_overlap=self.chunk_overlap * 4,
                separators=["\n\n", "\n", ". ", " ", ""]
            )

    def chunk_document(self, html_content, metadata):
        soup = BeautifulSoup(html_content, 'html.parser')
        doc_title = metadata.get("title", "Không rõ tiêu đề")
        
        # Step 1: Cleanup useless tags
        for tag in self.ignore_tags:
            for s in soup.find_all(tag):
                s.decompose()

        # Target content container
        content_div = soup.find('div', class_='fulltext') or soup.find('div', id='divFullText') or soup.body or soup
        
        # Step 2: Extract content into sequential text blocks
        blocks = self._extract_blocks(content_div)
        
        # Step 3: Group these blocks by legal hierarchy (Breadcrumbs propagation)
        grouped_sections = self._group_by_hierarchy(blocks, doc_title)
        
        # Step 4: Split large sections using optimal Token Splitter
        final_chunks = self._token_split_sections(grouped_sections, metadata)

        return final_chunks

    def _extract_blocks(self, element):
        blocks = []
        for child in element.children:
            if isinstance(child, NavigableString):
                text = child.get_text(strip=True)
                if text:
                    blocks.append(text)
            elif isinstance(child, Tag):
                if child.name == 'table':
                    if child.find(['p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li']):
                        blocks.extend(self._extract_blocks(child))
                    else:
                        blocks.append(self._table_to_markdown(child))
                elif child.name in ['p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'b', 'strong', 'i', 'u']:
                    text = child.get_text(strip=True)
                    if text:
                        if child.find(['p', 'div', 'table', 'ul', 'ol', 'li']):
                            blocks.extend(self._extract_blocks(child))
                        else:
                            blocks.append(text)
                else:
                    blocks.extend(self._extract_blocks(child))
        
        clean_blocks = []
        for b in blocks:
            # Strip any raw http/https URLs (e.g. old URL endpoints)
            clean_t = re.sub(r'https?://[^\s\)\]]+', '', b)
            clean_t = re.sub(r'\s+', ' ', clean_t).strip()
            if clean_t:
                clean_blocks.append(clean_t)
        return clean_blocks

    def _group_by_hierarchy(self, blocks, doc_title):
        sections = []
        
        # Hierarchical tracker
        state = {key: '' for key in self.patterns.keys()}
        hierarchy_keys = list(self.patterns.keys())
        
        current_content = []
        current_breadcrumb = doc_title

        def build_breadcrumb(st):
            levels = [doc_title]
            for k in hierarchy_keys:
                if st[k]: levels.append(st[k])
            return " > ".join(levels)

        for block in blocks:
            match_found = False
            for key, pattern in self.patterns.items():
                match = pattern.match(block)
                if match:
                    # Save current accumulated content into a section
                    if current_content:
                        sections.append({
                            "breadcrumb": current_breadcrumb,
                            "content": "\n".join(current_content)
                        })
                        current_content = []
                    
                    # Ensure semantic headers don't capture entire long paragraphs
                    val = block[:200].strip()
                    
                    # Smart matching for clauses (e.g., 1., 2.)
                    # If just digit occurs without preceding Article, we don't reset Article.
                    if key == 'clause':
                        clause_match = self.patterns['clause'].match(block)
                        if clause_match:
                            digit_match = re.search(r'\d+', clause_match.group(1))
                            if digit_match:
                                state[key] = f"Khoản {digit_match.group(0)}"
                            else:
                                state[key] = val
                        else:
                            state[key] = val
                    else:
                        state[key] = val
                    
                    # Reset all downstream levels in the hierarchy
                    reset_flag = False
                    for k in hierarchy_keys:
                        if reset_flag: state[k] = ''
                        if k == key: reset_flag = True
                    
                    current_breadcrumb = build_breadcrumb(state)
                    current_content.append(block)
                    match_found = True
                    break
            
            if not match_found:
                current_content.append(block)
        
        # Push the remaining blocks
        if current_content:
            sections.append({
                "breadcrumb": current_breadcrumb,
                "content": "\n".join(current_content)
            })
            
        return sections

    def _token_split_sections(self, grouped_sections, metadata):
        final_chunks = []
        doc_title = metadata.get("title", "Không rõ tiêu đề")
        
        for section in grouped_sections:
            bc = section["breadcrumb"]
            text = section["content"]
            
            # Recursive Token Split
            splitted_texts = self.text_splitter.split_text(text)
            
            for idx, split_text in enumerate(splitted_texts):
                header_context = f"[VĂN BẢN: {doc_title}]\n[MỤC: {bc}]\n"
                
                if len(splitted_texts) > 1:
                    header_context += f"[Phần {idx+1}/{len(splitted_texts)}]\n"
                
                full_content = f"{header_context}\n{split_text}".strip()
                
                final_chunks.append({
                    "content": full_content,
                    "metadata": {
                        **metadata,
                        "breadcrumb": bc,
                        "length": len(full_content) # Token length metrics later
                    }
                })
                
        return final_chunks

    def _table_to_markdown(self, table):
        """Converts HTML table to Markdown pipe format"""
        rows = []
        for tr in table.find_all('tr'):
            cells = [re.sub(r'\s+', ' ', td.get_text(strip=True)) for td in tr.find_all(['td', 'th'])]
            if any(cells): # Ignore empty rows
                rows.append("| " + " | ".join(cells) + " |")
        
        if not rows: return ""
        
        # Add separator after header if exists
        if len(rows) > 1:
            header_count = rows[0].count('|') - 1
            separator = "|" + "---|" * header_count
            rows.insert(1, separator)
            
        return "\n" + "\n".join(rows) + "\n"

    def _post_process_chunks(self, chunks):
        """Index parts (P.1), (P.2) for chunks with identical breadcrumbs"""
        processed = []
        counts = {}
        for chunk in chunks:
            bc = chunk["metadata"]["breadcrumb"]
            counts[bc] = counts.get(bc, 0) + 1
            
        current_counts = {}
        for chunk in chunks:
            bc = chunk["metadata"]["breadcrumb"]
            current_counts[bc] = current_counts.get(bc, 0) + 1
            
            if counts[bc] > 1:
                idx = current_counts[bc]
                total = counts[bc]
                suffix = f" (Phần {idx}/{total})"
                chunk["content"] = chunk["content"].replace(f"[MỤC: {bc}]", f"[MỤC: {bc}{suffix}]")
                chunk["metadata"]["id_part"] = idx
            
            processed.append(chunk)
        return processed

