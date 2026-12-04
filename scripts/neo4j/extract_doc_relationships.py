import os
import re
import logging
import psycopg2
from neo4j import GraphDatabase
from dotenv import load_dotenv
from tqdm import tqdm
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

load_dotenv()

# Regex patterns (Optimized to support numbers in suffixes like HĐND17, QH14, TTLT-BGDĐT-BNV-BTC-BLĐTBXH, etc.)
DOC_NUM_PATTERN = r'\d{1,5}/(?:\d{4}/)?[A-ZĐa-zđ0-9&-]+'

# Relationship keyword patterns (title-based)
REPLACES_KEYWORDS = ["thay thế"]
AMENDS_KEYWORDS = ["sửa đổi", "bổ sung", "đính chính"]
GUIDES_KEYWORDS = ["hướng dẫn thi hành", "hướng dẫn thực hiện", "hướng dẫn", "thực hiện"]
REVOKES_KEYWORDS = ["bãi bỏ", "hủy bỏ", "đình chỉ"]
SPECIFIES_KEYWORDS = ["quy định chi tiết", "chi tiết thi hành", "quy định cụ thể"]

# Căn cứ pattern for content_md extraction (applied after stripping markdown links)
# Using findall with group matching for multiple numbers on the same line
CAN_CU_NUM_PATTERN = re.compile(r'(?:số\s+)?(\d{1,5}/(?:\d{4}/)?[A-ZĐa-zđ0-9&-]+)', re.IGNORECASE)


class RelationshipExtractor:
    def __init__(self):
        self.uri = os.getenv("NEO4J_URI", "bolt://neo4j:7687")
        self.user = os.getenv("NEO4J_USERNAME", "neo4j")
        self.password = os.getenv("NEO4J_PASSWORD", "")
        self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))

        self.pg_conn = psycopg2.connect(
            host=os.getenv("POSTGRES_HOST", "postgres"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            dbname=os.getenv("POSTGRES_DB", "vbpl_db"),
            user=os.getenv("POSTGRES_USER", "postgres"),
            password=os.getenv("POSTGRES_PASSWORD", "")
        )

    def close(self):
        self.driver.close()
        if self.pg_conn:
            self.pg_conn.close()

    def _parse_date(self, date_str):
        """Parse date string into a datetime.date object, supporting both DD/MM/YYYY and YYYY-MM-DD formats."""
        if not date_str:
            return None
        date_str = date_str.strip()
        for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue
        return None

    def _find_target_doc(self, session, source_id, doc_num):
        """Find a target document by doc_number or title containment."""
        target_num = doc_num.upper()
        # Ensure source_id is treated as a string to match Neo4j Document id types
        result = session.run("""
            MATCH (source:Document {id: $source_id})
            MATCH (target:Document)
            WHERE (target.doc_number = $target_num
              OR toUpper(target.title) CONTAINS $target_num)
              AND source.id <> target.id
            RETURN target.id as id, target.doc_number as dn, target.title as title
            LIMIT 1
        """, source_id=str(source_id), target_num=target_num)

        record = result.single()
        return record

    def run(self):
        with self.driver.session() as neo4j_session:
            self._phase1_extract_doc_numbers(neo4j_session)
            self._phase2_extract_title_relationships(neo4j_session)
            self._phase3_extract_can_cu(neo4j_session)
            self._phase4_extract_semantic_law_relationships(neo4j_session)

    def _phase1_extract_doc_numbers(self, session):
        """Phase 1: Sync true doc_number from PostgreSQL directly into Neo4j nodes (100% accurate, string casting resolved)."""
        logger.info("Phase 1: Syncing document numbers directly from PostgreSQL...")
        
        pg_cursor = self.pg_conn.cursor()
        pg_cursor.execute("""
            SELECT id, doc_number
            FROM vbpl_db
            WHERE doc_number IS NOT NULL AND doc_number != ''
        """)
        rows = pg_cursor.fetchall()
        
        count = 0
        for doc_id, doc_num in tqdm(rows, desc="Phase 1"):
            # Ensure ID is formatted as string to match Neo4j Document ID schema
            session.run(
                "MATCH (d:Document {id: $id}) SET d.doc_number = $doc_num",
                id=str(doc_id), doc_num=doc_num.strip().upper()
            )
            count += 1

        pg_cursor.close()
        logger.info(f"Phase 1 complete: {count}/{len(rows)} documents have doc_number synced")

    def _phase2_extract_title_relationships(self, session):
        """Phase 2: Extract AMENDS, REPLACES, GUIDES, REVOKES, SPECIFIES from titles."""
        logger.info("Phase 2: Extracting title-based relationships...")
        documents = session.run("MATCH (d:Document) RETURN d.id as id, d.title as title")
        docs = list(documents)

        stats = {
            "REPLACES": 0, "AMENDS": 0, "GUIDES": 0,
            "REVOKES": 0, "SPECIFIES": 0
        }

        rel_configs = [
            ("REPLACES", REPLACES_KEYWORDS),
            ("AMENDS", AMENDS_KEYWORDS),
            ("GUIDES", GUIDES_KEYWORDS),
            ("REVOKES", REVOKES_KEYWORDS),
            ("SPECIFIES", SPECIFIES_KEYWORDS),
        ]

        for doc in tqdm(docs, desc="Phase 2"):
            title = doc["title"]
            doc_id = str(doc["id"]) # doc_id is already a string from Neo4j
            title_lower = title.lower()

            for rel_type, keywords in rel_configs:
                for kw in keywords:
                    if kw in title_lower:
                        idx = title_lower.find(kw)
                        search_area = title[idx + len(kw):]
                        matches = re.findall(DOC_NUM_PATTERN, search_area, re.IGNORECASE)

                        for target_num in matches:
                            target = self._find_target_doc(session, doc_id, target_num)
                            if target:
                                session.run(f"""
                                    MATCH (source:Document {{id: $source_id}})
                                    MATCH (target:Document {{id: $target_id}})
                                    MERGE (source)-[r:{rel_type}]->(target)
                                """, source_id=doc_id, target_id=str(target["id"]))
                                stats[rel_type] += 1

        logger.info(f"Phase 2 complete! Stats: {stats}")

    def _strip_markdown_links(self, text):
        """Remove markdown link syntax, keeping only the link text."""
        return re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)

    def _phase3_extract_can_cu(self, session):
        """Phase 3: Extract BASED_ON relationships from content_md (type safety verified)."""
        logger.info("Phase 3: Extracting BASED_ON relationships from content...")

        pg_cursor = self.pg_conn.cursor()
        pg_cursor.execute("""
            SELECT id, title, content_md
            FROM vbpl_db
            WHERE content_md IS NOT NULL AND content_md != ''
        """)

        rows = pg_cursor.fetchall()
        logger.info(f"Found {len(rows)} documents with content_md")

        stats = {"BASED_ON": 0, "skipped_no_match": 0, "skipped_self": 0}

        for doc_id, title, content_md in tqdm(rows, desc="Phase 3"):
            lines = content_md.split('\n')
            referenced_nums = set()

            for line in lines:
                line = line.strip()
                if 'căn cứ' not in line.lower():
                    continue

                cleaned = self._strip_markdown_links(line)
                # findall to extract multiple citations from the same line
                matches = CAN_CU_NUM_PATTERN.findall(cleaned)
                for doc_num in matches:
                    referenced_nums.add(doc_num.upper())

            if not referenced_nums:
                continue

            # Cast doc_id to string to pass to Neo4j
            str_doc_id = str(doc_id)
            for target_num in referenced_nums:
                target = self._find_target_doc(session, str_doc_id, target_num)
                if target:
                    str_target_id = str(target["id"])
                    if str_target_id == str_doc_id:
                        stats["skipped_self"] += 1
                        continue

                    session.run("""
                        MATCH (source:Document {id: $source_id})
                        MATCH (target:Document {id: $target_id})
                        MERGE (source)-[r:BASED_ON]->(target)
                    """, source_id=str_doc_id, target_id=str_target_id)
                    stats["BASED_ON"] += 1
                else:
                    stats["skipped_no_match"] += 1

        pg_cursor.close()
        logger.info(f"Phase 3 complete! Stats: {stats}")

    def _phase4_extract_semantic_law_relationships(self, session):
        """Phase 4: Extract semantic citations of national Laws (Luật) by name with strict prefixing and chronological validation."""
        logger.info("Phase 4: Extracting semantic Law citations...")
        
        # 1. Fetch all Law-type documents from PostgreSQL
        pg_cursor = self.pg_conn.cursor()
        pg_cursor.execute("""
            SELECT id, title, doc_type, issue_date, doc_number 
            FROM vbpl_db 
            WHERE doc_type = 'Luật'
        """)
        laws = pg_cursor.fetchall()
        
        law_registry = []
        for lid, title, dt, issue_date, doc_num in laws:
            title_clean = re.sub(r'\s+', ' ', title).strip().lower()
            
            # Formulate strict canonical search patterns starting with "luật"
            names = []
            if title_clean.startswith("luật "):
                names.append(title_clean)
            else:
                names.append("luật " + title_clean)
                
            law_registry.append({
                "id": str(lid), # Cast to string to match Neo4j Document ID schema
                "names": names,
                "title": title,
                "issue_date": self._parse_date(issue_date),
                "doc_num": doc_num
            })
        
        logger.info(f"Registered {len(law_registry)} Laws for semantic matching.")
        
        # 2. Fetch all documents to analyze their content_md
        pg_cursor.execute("""
            SELECT id, title, content_md, issue_date
            FROM vbpl_db
            WHERE content_md IS NOT NULL AND content_md != ''
        """)
        rows = pg_cursor.fetchall()
        
        stats = {"SEMANTIC_LAW": 0}
        
        for doc_id, title, content_md, doc_issue_date in tqdm(rows, desc="Phase 4"):
            doc_date = self._parse_date(doc_issue_date)
            lines = content_md.split('\n')
            matched_law_ids = set()
            str_doc_id = str(doc_id)
            
            for line in lines:
                line_lower = line.lower()
                if 'căn cứ' not in line_lower:
                    continue
                
                # Check for matches in our law registry
                for law in law_registry:
                    if law["id"] == str_doc_id:
                        continue # Skip self-loop
                        
                    # If any of the candidate names is found in the line
                    for candidate_name in law["names"]:
                        if candidate_name in line_lower:
                            # Legally accurate chronological check:
                            # A document can only base on a Law issued before or on the same date
                            if doc_date and law["issue_date"] and law["issue_date"] > doc_date:
                                continue
                                
                            matched_law_ids.add(law["id"])
                            break # Move to next law
            
            for target_id in matched_law_ids:
                session.run("""
                    MATCH (source:Document {id: $source_id})
                    MATCH (target:Document {id: $target_id})
                    MERGE (source)-[r:BASED_ON {type: 'semantic_law'}]->(target)
                """, source_id=str_doc_id, target_id=str(target_id))
                stats["SEMANTIC_LAW"] += 1
                
        pg_cursor.close()
        logger.info(f"Phase 4 complete! Stats: {stats}")


if __name__ == "__main__":
    extractor = RelationshipExtractor()
    try:
        extractor.run()
    finally:
        extractor.close()
