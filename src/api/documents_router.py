"""Full text of ingested legal documents, used by the web app to open cited sources.

The corpus links point at vbpl.vn pages that no longer resolve (and the site refuses
server-side requests), so sources are served from our own database.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.auth import get_current_active_user
from src.db.database import get_db
from src.db.models import User

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("/{doc_id}", summary="Get the full text of an ingested legal document")
def get_document(
    doc_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    row = db.execute(
        text(
            "SELECT id, title, doc_type, doc_number, issue_date, effective_date, expiry_date, "
            "issuer, status, content_md FROM vbpl_db WHERE id = :id"
        ),
        {"id": doc_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return dict(row)
