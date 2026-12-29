from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.chat import ChatRequest, ChatResponse, IPReuseDecision
from app.schemas.knowledge_base import EnrichedIPAsset
from app.services.chat_assistant import handle_chat_message
from app.services.knowledge_base import get_ip_asset, search_knowledge_base

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat_endpoint(
    payload: ChatRequest, db: Session = Depends(get_db)
) -> ChatResponse:
    """Conversational assistant with intent classification and IP discovery."""
    return handle_chat_message(
        message=payload.message,
        db=db,
        design_id=payload.design_id,
        use_llm=payload.use_llm,
    )


@router.get("/knowledge-base/search", response_model=IPReuseDecision)
def search_kb_endpoint(
    q: str = "", db: Session = Depends(get_db)
) -> IPReuseDecision:
    """Search persisted designs in the knowledge base for reusable IP."""
    return search_knowledge_base(db=db, query_text=q)


@router.get("/knowledge-base/assets/{design_id}", response_model=EnrichedIPAsset)
def get_kb_asset_endpoint(design_id: str) -> EnrichedIPAsset:
    """Retrieve a full enriched reference IP asset by ID."""
    asset = get_ip_asset(design_id)
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Knowledge Base IP asset '{design_id}' not found.",
        )
    return asset
