"""
Chat API routes.
"""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from slowapi import Limiter
from slowapi.util import get_remote_address
from loguru import logger

from app.models.schemas import ChatRequest, ChatResponse, ConversationHistory, Message
from app.services.rag_engine import get_rag_engine
from app.database import get_mongodb
from app.config import settings
from app.core.security import get_client_ip

router = APIRouter(prefix="/api/chat", tags=["Chat"])

# Rate limiter
limiter = Limiter(key_func=get_client_ip)


async def check_handoff_suggestion(site_id: str, answer: str, confidence: float) -> tuple[bool, str]:
    """Check if handoff should be suggested based on confidence and response content."""
    mongodb = await get_mongodb()
    
    config = await mongodb.get_site_handoff_config(site_id) if site_id else None
    
    if not config or not config.get("enabled", True):
        return False, None
    
    threshold = config.get("confidence_threshold", 0.3)
    auto_phrases = config.get("auto_suggest_phrases", [
        "I'm not sure",
        "I don't have information",
        "I cannot help with",
        "please contact support"
    ])
    
    if confidence < threshold:
        return True, "low_confidence"
    
    answer_lower = answer.lower()
    for phrase in auto_phrases:
        if phrase.lower() in answer_lower:
            return True, "uncertain_response"
    
    return False, None


async def _products_for_answer(mongodb, site_id: str, answer: str, hints: list = None) -> list:
    """Shop products (from the crawl catalog) whose names appear in the answer."""
    from app.services.products import (
        _norm, build_cart_url, enrich_matches, match_products, resolve_cart_actions, site_domain,
    )
    site = await mongodb.db.sites.find_one({"site_id": site_id}, {"url": 1, "config": 1})
    if not site:
        return []
    behavior = (site.get("config") or {}).get("behavior") or {}
    if behavior.get("product_cards") is False:
        return []
    domain = site_domain(site.get("url") or "")
    if not domain:
        return []
    products = await mongodb.db.products.find(
        {"domain": domain},
        {"_id": 0, "name": 1, "url": 1, "image": 1, "price": 1, "currency": 1, "product_id": 1, "platform": 1}
    ).to_list(2000)
    matched = match_products(answer, products)
    seen = {_norm(p.get("name") or "") for p in matched}
    # Explicit [prod:name] hints from the agent win over loose text matches.
    hinted = []
    for spec in resolve_cart_actions([{"name": n} for n in (hints or [])], products):
        p = spec["product"]
        key = _norm(p.get("name") or "")
        if key and key not in seen:
            seen.add(key)
            hinted.append(p)
    matched = enrich_matches((hinted + matched)[:4], products)
    cart_label = behavior.get("cart_button_label") or "Add to cart"
    view_label = behavior.get("view_button_label") or "View"
    link_target = behavior.get("product_link_target")
    for p in matched:
        p["view_label"] = view_label
        if link_target:
            p["link_target"] = link_target
        if behavior.get("cart_button_navigates"):
            p["cart_navigates"] = True
        cart = build_cart_url(behavior, p, site.get("url") or "")
        if cart:
            p["cart_url"] = cart
            p["cart_label"] = cart_label
    return matched


@router.post("", response_model=ChatResponse)
@limiter.limit(f"{settings.RATE_LIMIT_REQUESTS}/minute")
async def chat(request: Request, body: ChatRequest):
    """
    Send a message and get a response from the chatbot.
    
    - **message**: The user's message
    - **session_id**: Unique session identifier for conversation tracking
    - **user_id**: Optional user ID for long-term memory
    - **stream**: Whether to stream the response (use /stream endpoint instead)
    """
    try:
        rag_engine = get_rag_engine()
        mongodb = await get_mongodb()

        # Detect a brand-new conversation before the reply is generated
        is_new_conversation = True
        if body.site_id:
            try:
                history = await mongodb.get_conversation_history(body.session_id, limit=1)
                is_new_conversation = not history
            except Exception:
                is_new_conversation = True

        response = await rag_engine.chat(
            message=body.message,
            session_id=body.session_id,
            user_id=body.user_id,
            site_id=body.site_id,
            context_token=body.context_token,
            mode=body.mode,
            event=body.event
        )
        
        suggest_handoff, handoff_reason = await check_handoff_suggestion(
            body.site_id,
            response.answer,
            response.confidence
        )
        
        response.suggest_handoff = suggest_handoff
        response.handoff_reason = handoff_reason

        if body.site_id:
            try:
                response.products = await _products_for_answer(
                    mongodb, body.site_id, response.answer, hints=response.product_hints
                )
            except Exception as e:
                logger.debug(f"Product matching failed: {e}")

        if body.site_id and is_new_conversation:
            try:
                from app.services.notifications import notify_new_message
                await notify_new_message(body.site_id, body.session_id, body.message)
            except Exception as e:
                logger.warning(f"New conversation push notification failed: {e}")

        return response
        
    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stream")
@limiter.limit(f"{settings.RATE_LIMIT_REQUESTS}/minute")
async def chat_stream(request: Request, body: ChatRequest):
    """
    Send a message and get a streaming response.
    
    Returns Server-Sent Events (SSE) with the response chunks.
    """
    try:
        rag_engine = get_rag_engine()

        async def event_generator():
            try:
                async for chunk in rag_engine.chat_stream(
                    message=body.message,
                    session_id=body.session_id,
                    user_id=body.user_id,
                    site_id=body.site_id,
                    context_token=body.context_token,
                ):
                    yield f"data: {chunk}\n\n"
                yield "data: [DONE]\n\n"
            except Exception as e:
                yield f"data: Error: {str(e)}\n\n"
        
        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            }
        )
        
    except Exception as e:
        logger.error(f"Stream error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history/{session_id}", response_model=ConversationHistory)
async def get_history(session_id: str):
    """
    Get conversation history for a session.
    
    - **session_id**: The session ID to get history for
    """
    try:
        mongodb = await get_mongodb()
        messages = await mongodb.get_conversation_history(session_id, limit=50)

        now = datetime.utcnow()
        return ConversationHistory(
            session_id=session_id,
            messages=[
                Message(
                    role=m["role"],
                    content=m["content"],
                    sources=m.get("sources", []),
                    timestamp=m.get("timestamp")
                )
                for m in messages
            ],
            created_at=(messages[0].get("timestamp") if messages else None) or now,
            updated_at=(messages[-1].get("timestamp") if messages else None) or now
        )
        
    except Exception as e:
        logger.error(f"History error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/history/{session_id}")
async def clear_history(session_id: str):
    """
    Clear conversation history for a session.
    
    - **session_id**: The session ID to clear
    """
    try:
        mongodb = await get_mongodb()
        result = await mongodb.clear_conversation(session_id)
        
        return {"success": result, "message": "Conversation cleared"}
        
    except Exception as e:
        logger.error(f"Clear history error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions")
async def get_sessions(limit: int = 20):
    """
    Get all conversation sessions.
    
    - **limit**: Maximum number of sessions to return
    """
    try:
        mongodb = await get_mongodb()
        sessions = await mongodb.get_all_sessions(limit=limit)
        
        return {
            "sessions": [
                {
                    "session_id": s["session_id"],
                    "created_at": s.get("created_at"),
                    "updated_at": s.get("updated_at")
                }
                for s in sessions
            ]
        }
        
    except Exception as e:
        logger.error(f"Sessions error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/feedback")
async def submit_feedback(
    session_id: str,
    message_index: int,
    feedback: str
):
    """
    Submit feedback for a chat message.
    
    - **session_id**: The conversation session ID
    - **message_index**: Index of the message to rate
    - **feedback**: Either "positive" or "negative"
    """
    if feedback not in ["positive", "negative"]:
        raise HTTPException(status_code=400, detail="Feedback must be 'positive' or 'negative'")
    
    try:
        mongodb = await get_mongodb()
        result = await mongodb.add_feedback_by_index(session_id, message_index, feedback)
        
        if result:
            return {"success": True, "message": "Feedback recorded"}
        else:
            raise HTTPException(status_code=404, detail="Message not found")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Feedback error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
