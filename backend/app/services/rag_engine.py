"""
RAG Engine with all best practices:
- Hybrid search (semantic + keyword)
- Query rewriting
- Document grading
- Conversation memory
- Structured output
- Source citations
- Q&A pair matching for trained responses
"""
import asyncio
import re
from typing import List, Dict, Optional, Tuple, AsyncGenerator
from datetime import datetime
from langchain_core.documents import Document
from loguru import logger
import numpy as np

from app.config import settings
from app.database import get_mongodb, get_vector_store
from app.services.ollama import get_ollama_service
from app.models.schemas import ChatResponse, SourceDocument


def _truncate_text(text: str, max_chars: int) -> str:
    if max_chars <= 0 or not text or len(text) <= max_chars:
        return text or ""
    return text[: max_chars - 1].rstrip() + "…"


class RAGEngine:
    """RAG Engine with production-ready features."""
    
    QA_MATCH_THRESHOLD = 0.85  # Confidence threshold for using Q&A pair directly
    
    def __init__(self):
        self.ollama = get_ollama_service()
        self.vector_store = get_vector_store()
        self._qa_cache: Dict[str, List[Dict]] = {}  # Cache Q&A pairs by site_id
        self._qa_embeddings_cache: Dict[str, List[Tuple[str, List[float]]]] = {}  # Cache Q&A embeddings
    
    async def _check_qa_match(
        self,
        query: str,
        site_id: str
    ) -> Optional[Tuple[Dict, float]]:
        """
        Check if there's a matching Q&A pair for the query.
        Returns the best matching Q&A pair and its similarity score if above threshold.
        """
        if not site_id:
            return None
        
        mongodb = await get_mongodb()
        
        # Get Q&A pairs (use cache if available)
        if site_id not in self._qa_cache:
            qa_pairs = await mongodb.get_qa_for_rag(site_id)
            self._qa_cache[site_id] = qa_pairs
            # Clear embeddings cache when Q&A pairs change
            self._qa_embeddings_cache.pop(site_id, None)
        
        qa_pairs = self._qa_cache.get(site_id, [])
        
        if not qa_pairs:
            return None
        
        try:
            # Get embeddings for Q&A questions if not cached
            if site_id not in self._qa_embeddings_cache:
                embeddings_model = self.vector_store.embeddings
                qa_embeddings = []
                
                for qa in qa_pairs:
                    question = qa.get("question", "")
                    embedding = embeddings_model.embed_query(question)
                    qa_embeddings.append((qa["id"], embedding))
                
                self._qa_embeddings_cache[site_id] = qa_embeddings
            
            qa_embeddings = self._qa_embeddings_cache.get(site_id, [])
            
            if not qa_embeddings:
                return None
            
            # Get query embedding
            embeddings_model = self.vector_store.embeddings
            query_embedding = embeddings_model.embed_query(query)
            query_embedding = np.array(query_embedding)
            
            # Find best matching Q&A pair using cosine similarity
            best_match = None
            best_score = 0.0
            
            for qa_id, qa_emb in qa_embeddings:
                qa_emb_array = np.array(qa_emb)
                
                # Cosine similarity
                dot_product = np.dot(query_embedding, qa_emb_array)
                norm_product = np.linalg.norm(query_embedding) * np.linalg.norm(qa_emb_array)
                
                if norm_product > 0:
                    similarity = dot_product / norm_product
                else:
                    similarity = 0.0
                
                if similarity > best_score:
                    best_score = similarity
                    best_match = next((qa for qa in qa_pairs if qa["id"] == qa_id), None)
            
            if best_match and best_score >= self.QA_MATCH_THRESHOLD:
                logger.info(f"Q&A match found: '{best_match['question'][:50]}...' with score {best_score:.3f}")
                return best_match, best_score
            
            return None
            
        except Exception as e:
            logger.warning(f"Q&A matching error: {e}")
            return None
    
    def invalidate_qa_cache(self, site_id: str = None):
        """Invalidate Q&A cache for a site or all sites."""
        if site_id:
            self._qa_cache.pop(site_id, None)
            self._qa_embeddings_cache.pop(site_id, None)
        else:
            self._qa_cache.clear()
            self._qa_embeddings_cache.clear()
    
    async def chat(
        self,
        message: str,
        session_id: str,
        user_id: str = None,
        site_id: str = None,
        stream: bool = False,
        context_token: str = None,
        mode: str = "chat",
        event: Optional[Dict] = None
    ) -> ChatResponse:
        """
        Process a chat message and generate a response.

        Args:
            message: User's message
            session_id: Conversation session ID
            user_id: Optional user ID for long-term memory
            site_id: Optional site ID to filter documents
            stream: Whether to stream the response
            context_token: Host-issued token resolving to live user/question context
            mode: "chat" (full assistant) or "explain" (restricted pedagogical explainer)
            event: Host-app event (e.g. quiz_completed) synthesized into a user turn

        Returns:
            ChatResponse with answer, sources, and suggestions
        """
        from app.services.instructor import (
            event_user_text, instructor_enabled, parse_agent_actions,
            explain_system_prompt, quick_test_intent, greeting_from_stats,
            quiz_completed_reaction, progress_intent, progress_reply,
            study_intent, study_reply,
        )
        mongodb = await get_mongodb()

        # Host events replace the message with a synthesized user turn
        # (e.g. quiz_completed → "Terminei um teste rápido: 4/5 certas.")
        if event:
            ev_text = event_user_text(event)
            if ev_text:
                message = ev_text

        # Get site URL filter and name if site_id provided
        site_url_filter = None
        site_name = None
        site: Optional[Dict] = None
        knowledge_urls: List[str] = []
        site_behavior: Dict = {}
        site_instructor: Dict = {}
        catalog_addendum = ""
        cart_actions: List[Dict] = []
        if site_id:
            site = await mongodb.db.sites.find_one({"site_id": site_id})
            if site:
                site_url_filter = site.get("url", "").rstrip("/")
                site_name = site.get("name") or site_url_filter.replace("https://", "").replace("http://", "")
                knowledge_urls = [
                    (u.get("url") or "").rstrip("/")
                    for u in (site.get("knowledge_urls") or [])
                    if u.get("url")
                ]
                site_config = site.get("config") or {}
                site_behavior = site_config.get("behavior") or {}
                site_instructor = instructor_enabled(site_config)
                if mode == "explain" and not site_instructor.get("inline_explain"):
                    return ChatResponse(
                        answer="O modo de explicação não está ativo para este site.",
                        confidence=0.0,
                        session_id=session_id,
                    )
                if mode != "explain":
                    if site_behavior.get("product_cards", True):
                        catalog_addendum = await self._catalog_addendum(mongodb, site.get("url"), site_behavior)
                    from app.services.orders import order_context_addendum
                    catalog_addendum += await order_context_addendum(message, site_behavior)
                from app.services.user_context import context_addendum, fetch_user_context
                user_ctx = await fetch_user_context(context_token, site_behavior)
                # Explain mode: só contexto de pergunta — um token de aluno
                # não pode injetar dados pessoais no assistente restrito.
                if mode == "explain" and user_ctx and user_ctx.get("kind") not in (None, "question"):
                    user_ctx = None
                catalog_addendum += context_addendum(user_ctx)

                # chat_open: saudação personalizada determinística quando o
                # contexto traz stats estruturados — os números vêm da BD do
                # host, nunca do LLM (modelos pequenos inventam estatísticas).
                if event and event.get("type") == "chat_open" and isinstance((user_ctx or {}).get("stats"), dict):
                    greeting, greet_actions = greeting_from_stats(user_ctx["stats"])
                    if greeting:
                        await mongodb.save_message(session_id=session_id, role="user", content=message, site_id=site_id)
                        await mongodb.save_message(session_id=session_id, role="assistant", content=greeting, site_id=site_id)
                        return ChatResponse(
                            answer=greeting,
                            confidence=1.0,
                            session_id=session_id,
                            actions=greet_actions,
                        )
                # quiz_completed: reação determinística — números e temas vêm
                # do evento do host; sem LLM não há risco de inventar
                # explicações nem repetir o enunciado das perguntas do teste.
                if event and event.get("type") == "quiz_completed":
                    reaction, react_actions = quiz_completed_reaction(event)
                    if reaction:
                        await mongodb.save_message(session_id=session_id, role="user", content=message, site_id=site_id)
                        await mongodb.save_message(session_id=session_id, role="assistant", content=reaction, site_id=site_id)
                        return ChatResponse(
                            answer=reaction,
                            confidence=1.0,
                            session_id=session_id,
                            actions=react_actions,
                        )
                # Progresso / recomendação de estudo: respostas determinísticas
                # sobre stats reais do host — sem LLM, números garantidos e o
                # widget mostra um card estruturado em vez de texto solto.
                stats = (user_ctx or {}).get("stats")
                if not event and isinstance(stats, dict):
                    if progress_intent(message):
                        text, acts = progress_reply(stats)
                    elif study_intent(message):
                        text, acts = study_reply(stats)
                    else:
                        text, acts = "", []
                    if text:
                        await mongodb.save_message(session_id=session_id, role="user", content=message, site_id=site_id)
                        await mongodb.save_message(session_id=session_id, role="assistant", content=text, site_id=site_id)
                        return ChatResponse(
                            answer=text,
                            confidence=1.0,
                            session_id=session_id,
                            actions=acts,
                        )
                if event and event.get("type") == "chat_open":
                    catalog_addendum += (
                        "\n\nO aluno acabou de abrir o assistente pela primeira vez nesta sessão. "
                        "Responde com uma saudação personalizada: usa o nome dele, resume de forma "
                        "motivadora o progresso real dos dados de contexto (respostas, taxa de acerto, "
                        "último teste, tema com mais dificuldade) e termina com 1-2 sugestões "
                        "accionáveis usando marcadores [[nav:...]] ou [[quicktest:...]]."
                    )
                logger.info(f"Filtering by site: {site_url_filter}")
        
        try:
            # 1–3. Overlap I/O: history + Q&A match, and optionally vector retrieval (speculative prefetch).
            rewritten_query = message
            prefetch = getattr(settings, "CHAT_SPECULATIVE_PREFETCH", True)

            if mode == "explain":
                # modo restrito: o contexto chega via context_token (pergunta
                # vinculada) — sem Q&A match nem retrieval genérico
                history = await mongodb.get_conversation_history(session_id)
                qa_match = None
                retrieved_docs = []
            elif prefetch:
                history, qa_match, retrieved_docs = await asyncio.gather(
                    mongodb.get_conversation_history(session_id),
                    self._check_qa_match(rewritten_query, site_id),
                    self._retrieve_documents(
                        rewritten_query,
                        site_url_filter=site_url_filter,
                        site_id=site_id,
                        extra_url_prefixes=knowledge_urls,
                    ),
                )
            else:
                history, qa_match = await asyncio.gather(
                    mongodb.get_conversation_history(session_id),
                    self._check_qa_match(rewritten_query, site_id),
                )
                retrieved_docs = None

            if qa_match:
                qa_pair, qa_score = qa_match
                logger.info(f"Using Q&A pair response (score: {qa_score:.3f})")
                
                # Use Q&A pair directly
                from app.services.products import extract_product_tags, parse_cart_actions
                product_hints = extract_product_tags(qa_pair["answer"])
                answer, _ = parse_cart_actions(qa_pair["answer"])
                answer, qa_actions = parse_agent_actions(answer)
                sources = [SourceDocument(
                    url=f"qa://{qa_pair['id']}",
                    title="Trained Q&A Response",
                    content_preview=qa_pair["question"][:200],
                    relevance_score=qa_score
                )]
                confidence = min(0.98, qa_score + 0.05)
                
                # Increment Q&A use count
                await mongodb.increment_qa_use_count(qa_pair["id"])
                
                # Follow-up suggestions are disabled to avoid an extra LLM call.
                follow_ups = []
                
                # Save messages to history
                await mongodb.save_message(
                    session_id=session_id,
                    role="user",
                    content=message,
                    site_id=site_id
                )
                await mongodb.save_message(
                    session_id=session_id,
                    role="assistant",
                    content=answer,
                    sources=[s.dict() for s in sources],
                    site_id=site_id
                )
                
                return ChatResponse(
                    answer=answer,
                    sources=sources,
                    confidence=confidence,
                    follow_up_questions=follow_ups,
                    session_id=session_id,
                    product_hints=product_hints,
                    actions=qa_actions
                )
            
            # 4. No Q&A match - use prefetched retrieval or fetch now
            if retrieved_docs is None:
                retrieved_docs = await self._retrieve_documents(
                    rewritten_query,
                    site_url_filter=site_url_filter,
                    site_id=site_id,
                    extra_url_prefixes=knowledge_urls,
                )
            
            # 5. Grade documents for relevance
            relevant_docs = await self._grade_documents(rewritten_query, retrieved_docs)
            
            # 6. Build context from relevant docs
            context, sources = self._build_context(relevant_docs)
            
            # 7. Generate response
            answer = await self._generate_response(
                question=message,
                context=context,
                history=history,
                user_id=user_id,
                site_name=site_name,
                custom_prompt=explain_system_prompt(site_name) if mode == "explain" else site_behavior.get("system_prompt"),
                temperature=site_behavior.get("temperature"),
                max_tokens=site_behavior.get("max_tokens"),
                prompt_addendum=catalog_addendum,
            )

            # 7b. Strip agent cart markers and resolve them into cart actions
            from app.services.products import extract_product_tags, parse_cart_actions
            product_hints = extract_product_tags(answer)
            answer, cart_specs = parse_cart_actions(answer)
            cart_actions = await self._resolve_cart_actions(mongodb, site, cart_specs)

            # 7c. Instructor action cards: [[quicktest:]] e [[nav:]] do LLM, com
            # fallback determinístico para pedidos naturais de teste em PT-PT
            answer, actions = parse_agent_actions(answer)
            if mode == "explain":
                actions = []
            elif site_instructor.get("quick_tests", True):
                if not any(a.get("type") == "quick_test" for a in actions):
                    intent = quick_test_intent(message)
                    if intent:
                        actions.append(intent)

            # 8. Follow-up suggestions are disabled to avoid an extra LLM call.
            follow_ups = []
            
            # 9. Calculate confidence
            confidence = self._calculate_confidence(relevant_docs)
            
            # 10. Save messages to history
            await mongodb.save_message(
                session_id=session_id,
                role="user",
                content=message,
                site_id=site_id
            )
            await mongodb.save_message(
                session_id=session_id,
                role="assistant",
                content=answer,
                sources=[s.dict() for s in sources],
                site_id=site_id
            )
            
            return ChatResponse(
                answer=answer,
                sources=sources,
                confidence=confidence,
                follow_up_questions=follow_ups,
                session_id=session_id,
                product_hints=product_hints,
                cart_actions=cart_actions,
                actions=actions
            )

        except Exception as e:
            logger.error(f"RAG engine error: {e}")
            raise
    
    async def chat_stream(
        self,
        message: str,
        session_id: str,
        user_id: str = None,
        site_id: str = None,
        context_token: str = None,
    ) -> AsyncGenerator[str, None]:
        """Stream a chat response (history + retrieval run in parallel)."""
        mongodb = await get_mongodb()

        site_url_filter = None
        site_name = None
        knowledge_urls: List[str] = []
        site_behavior: Dict = {}
        catalog_addendum = ""
        if site_id:
            site = await mongodb.db.sites.find_one({"site_id": site_id})
            if site:
                site_url_filter = site.get("url", "").rstrip("/")
                site_name = site.get("name") or site_url_filter.replace("https://", "").replace("http://", "")
                knowledge_urls = [
                    (u.get("url") or "").rstrip("/")
                    for u in (site.get("knowledge_urls") or [])
                    if u.get("url")
                ]
                site_behavior = (site.get("config") or {}).get("behavior") or {}
                if site_behavior.get("product_cards", True):
                    catalog_addendum = await self._catalog_addendum(mongodb, site.get("url"), site_behavior)
                from app.services.orders import order_context_addendum
                catalog_addendum += await order_context_addendum(message, site_behavior)
                from app.services.user_context import user_context_addendum
                catalog_addendum += await user_context_addendum(context_token, site_behavior)

        try:
            rewritten_query = message
            history, retrieved_docs = await asyncio.gather(
                mongodb.get_conversation_history(session_id),
                self._retrieve_documents(
                    rewritten_query,
                    site_url_filter=site_url_filter,
                    site_id=site_id,
                    extra_url_prefixes=knowledge_urls,
                ),
            )
            relevant_docs = await self._grade_documents(rewritten_query, retrieved_docs)
            context, sources = self._build_context(relevant_docs)

            prompt = self._build_prompt(message, context, history)
            system_prompt = self._get_system_prompt(
                site_name, custom_prompt=site_behavior.get("system_prompt")
            ) + catalog_addendum

            full_response = ""
            async for chunk in self.ollama.generate_stream(
                prompt,
                system_prompt,
                temperature=site_behavior.get("temperature") or settings.LLM_TEMPERATURE,
                max_tokens=site_behavior.get("max_tokens") or settings.LLM_MAX_TOKENS,
            ):
                full_response += chunk
                yield chunk

            from app.services.products import parse_cart_actions
            clean_response, _ = parse_cart_actions(full_response)
            await mongodb.save_message(
                session_id, "user", message, site_id=site_id
            )
            await mongodb.save_message(
                session_id,
                "assistant",
                clean_response,
                sources=[s.dict() for s in sources],
                site_id=site_id,
            )
            
        except Exception as e:
            logger.error(f"Streaming error: {e}")
            yield f"\n\nError: {str(e)}"
    
    async def _rewrite_query(
        self,
        query: str,
        history: List[Dict]
    ) -> str:
        """Rewrite query with conversation context."""
        if not history:
            return query
        
        # Format history
        history_text = "\n".join([
            f"{m['role'].title()}: {m['content'][:200]}"
            for m in history[-4:]  # Last 4 messages
        ])
        
        prompt = f"""Given the conversation history and the user's new question, rewrite the question to be a standalone search query that captures the full context.

Conversation history:
{history_text}

New question: {query}

Rewritten search query (just the query, no explanation):"""
        
        try:
            rewritten = await self.ollama.generate(
                prompt,
                temperature=0.3,
                max_tokens=150
            )
            return rewritten.strip() or query
        except Exception as e:
            logger.warning(f"Query rewriting failed: {e}")
            return query
    
    async def _retrieve_documents(
        self,
        query: str,
        k: int = None,
        site_url_filter: str = None,
        site_id: str = None,
        extra_url_prefixes: List[str] = None,
    ) -> List[Tuple[Document, float]]:
        """Retrieve relevant documents using hybrid search (runs in a thread pool so it can overlap I/O)."""
        k_val = k or settings.RETRIEVAL_K
        oversample = max(1, getattr(settings, "RAG_RETRIEVAL_OVERSAMPLE", 2))
        vs = self.vector_store
        # URL prefixes that belong to this site: its own URL + extra knowledge URLs
        prefixes = [p for p in ([site_url_filter] + list(extra_url_prefixes or [])) if p]

        def _sync_retrieve() -> List[Tuple[Document, float]]:
            results = vs.similarity_search_with_score(query, k=k_val * oversample)
            if prefixes or site_id:
                filtered_results = []
                for doc, score in results:
                    meta = doc.metadata or {}
                    doc_url = meta.get("url", "") or meta.get("source", "")
                    if (site_id and meta.get("site_id") == site_id) or any(
                        doc_url.startswith(p) for p in prefixes
                    ):
                        filtered_results.append((doc, score))
                results = filtered_results
                logger.info(f"Filtered to {len(results)} docs for site: {site_id or prefixes}")
            results.sort(key=lambda x: x[1])
            return results[:k_val]

        return await asyncio.to_thread(_sync_retrieve)
    
    async def _grade_documents(
        self,
        query: str,
        docs: List[Tuple[Document, float]]
    ) -> List[Tuple[Document, float]]:
        """Grade documents for relevance."""
        if not docs:
            return []
        
        graded = []
        
        for doc, score in docs:
            # Simple relevance check based on score threshold
            # Lower score = more relevant for Chroma
            if score < 1.5:  # Threshold
                graded.append((doc, score))
            else:
                # Check if any query terms appear in document
                query_terms = set(query.lower().split())
                doc_text = doc.page_content.lower()
                
                overlap = sum(1 for term in query_terms if term in doc_text)
                if overlap >= len(query_terms) * 0.3:  # 30% overlap
                    graded.append((doc, score))
        
        return graded
    
    def _build_context(
        self,
        docs: List[Tuple[Document, float]]
    ) -> Tuple[str, List[SourceDocument]]:
        """Build context string and source list from documents."""
        if not docs:
            return "", []
        
        context_parts = []
        sources = []
        seen_urls = set()
        
        chunk_limit = getattr(settings, "RAG_CONTEXT_CHUNK_MAX_CHARS", 900)
        for doc, score in docs:
            body = _truncate_text(doc.page_content, chunk_limit)
            # Add to context
            context_parts.append(f"[Source: {doc.metadata.get('title', 'Unknown')}]\n{body}")
            
            # Add to sources (deduplicate by URL)
            url = doc.metadata.get("url", "")
            if url and url not in seen_urls:
                seen_urls.add(url)
                sources.append(SourceDocument(
                    url=url,
                    title=doc.metadata.get("title", "Unknown"),
                    content_preview=doc.page_content[:200] + "...",
                    relevance_score=max(0, min(1, 1 - score / 2))  # Normalize score
                ))
        
        context = "\n\n---\n\n".join(context_parts)
        return context, sources
    
    # Matches the SiteBehaviorConfig.system_prompt schema default — a stored
    # value equal to it means the site never customised its prompt.
    _PLACEHOLDER_PROMPT = "You are a helpful assistant. Answer questions based on the provided context."

    async def _catalog_addendum(self, mongodb, site_url: Optional[str],
                                site_behavior: Optional[Dict] = None) -> str:
        """Exact product names for shops so answers can be matched to product cards."""
        try:
            from app.services.products import site_domain, catalog_prompt, cart_actions_enabled
            domain = site_domain(site_url or "")
            if not domain:
                return ""
            products = await mongodb.db.products.find(
                {"domain": domain}, {"_id": 0, "name": 1, "price": 1, "currency": 1}
            ).sort("name", 1).to_list(60)
            return catalog_prompt(products, cart_enabled=cart_actions_enabled(site_behavior or {}))
        except Exception as e:
            logger.debug(f"catalog addendum skipped: {e}")
            return ""

    async def _resolve_cart_actions(self, mongodb, site: Optional[Dict], specs: List[Dict]) -> List[Dict]:
        """Turn parsed ``[[cart:...]]`` specs into items the widget can add silently."""
        if not site or not specs:
            return []
        try:
            from app.services.products import (
                build_cart_url, cart_actions_enabled, enrich_matches, resolve_cart_actions, site_domain,
            )
            behavior = (site.get("config") or {}).get("behavior") or {}
            if not cart_actions_enabled(behavior):
                return []
            domain = site_domain(site.get("url") or "")
            if not domain:
                return []
            products = await mongodb.db.products.find(
                {"domain": domain},
                {"_id": 0, "name": 1, "url": 1, "image": 1, "price": 1,
                 "currency": 1, "product_id": 1, "platform": 1}
            ).to_list(2000)
            out = []
            for r in resolve_cart_actions(specs, products):
                p = enrich_matches([r["product"]], products)[0]
                cart = build_cart_url(behavior, p, site.get("url") or "", qty=r["qty"])
                if not cart:
                    continue
                out.append({
                    "name": p.get("name"), "qty": r["qty"], "cart_url": cart,
                    "product_id": p.get("product_id"), "image": p.get("image"),
                    "price": p.get("price"), "currency": p.get("currency"),
                    "url": p.get("url"),
                })
            return out
        except Exception as e:
            logger.debug(f"cart action resolution failed: {e}")
            return []

    def _get_system_prompt(self, site_name: str = None, custom_prompt: str = None) -> str:
        """System prompt: site-configured prompt wins, else the built-in default."""
        if custom_prompt and custom_prompt.strip() and custom_prompt.strip() != self._PLACEHOLDER_PROMPT:
            return custom_prompt.strip()
        site_desc = site_name if site_name else "this website"
        return (
            f"You are a helpful assistant for {site_desc}. "
            "Answer in plain language; default to a short reply (a few sentences) unless the user asks for steps, a list, or depth. "
            "Never say phrases like \"based on the context\" or \"according to the provided information\". "
            "If you lack information, say you're not sure. Use short paragraphs; bullets for lists."
        )
    
    def _build_prompt(
        self,
        question: str,
        context: str,
        history: List[Dict]
    ) -> str:
        """Build the full prompt with context and history."""
        # Format history
        history_text = ""
        if history:
            hmax = getattr(settings, "CHAT_HISTORY_MAX_MESSAGES", 4)
            cmax = getattr(settings, "CHAT_HISTORY_MESSAGE_MAX_CHARS", 350)
            history_text = "\n".join([
                f"{m['role'].title()}: {_truncate_text(m.get('content', '') or '', cmax)}"
                for m in history[-hmax:]
            ])
            history_text = f"Previous conversation:\n{history_text}\n\n"
        
        prompt = f"""{history_text}[Reference Information]
{context if context else "No specific information available."}

[User's Question]
{question}

[Instructions]
Answer the user's question naturally and conversationally. Be brief by default; expand only if the question requires it. Do NOT mention "context", "provided information", or "knowledge base" in your response. Just answer as if you naturally know about this website."""
        
        return prompt
    
    async def _generate_response(
        self,
        question: str,
        context: str,
        history: List[Dict],
        user_id: str = None,
        site_name: str = None,
        custom_prompt: str = None,
        temperature: float = None,
        max_tokens: int = None,
        prompt_addendum: str = "",
    ) -> str:
        """Generate the response using the LLM."""
        prompt = self._build_prompt(question, context, history)
        system_prompt = self._get_system_prompt(site_name, custom_prompt=custom_prompt) + (prompt_addendum or "")

        # Add user-specific context if available
        if user_id:
            mongodb = await get_mongodb()
            user_memory = await mongodb.get_user_memory(user_id)
            if user_memory:
                system_prompt += f"\n\nUser preferences: {user_memory}"

        response = await self.ollama.generate(
            prompt,
            system_prompt,
            temperature=temperature if temperature is not None else settings.LLM_TEMPERATURE,
            max_tokens=max_tokens or settings.LLM_MAX_TOKENS,
        )
        return response.strip()
    
    async def _generate_follow_ups(
        self,
        question: str,
        answer: str
    ) -> List[str]:
        """Generate follow-up question suggestions."""
        prompt = f"""Based on this Q&A, suggest 2-3 natural follow-up questions the user might ask.

Question: {question}
Answer: {answer[:500]}

Return only the questions, one per line, no numbering:"""
        
        try:
            response = await self.ollama.generate(
                prompt,
                temperature=0.7,
                max_tokens=200
            )
            
            # Parse questions
            lines = response.strip().split("\n")
            questions = [
                line.strip().strip("-").strip("•").strip()
                for line in lines
                if line.strip() and "?" in line
            ][:3]
            
            return questions
        except Exception as e:
            logger.warning(f"Follow-up generation failed: {e}")
            return []
    
    def _calculate_confidence(
        self,
        docs: List[Tuple[Document, float]]
    ) -> float:
        """Calculate confidence score based on document relevance."""
        if not docs:
            return 0.3  # Low confidence with no sources
        
        # Average normalized scores
        scores = [max(0, min(1, 1 - score / 2)) for _, score in docs]
        avg_score = sum(scores) / len(scores)
        
        # Boost confidence if we have multiple sources
        source_bonus = min(0.2, len(docs) * 0.05)
        
        return min(0.95, avg_score + source_bonus)


# Singleton instance
_rag_engine: Optional[RAGEngine] = None


def get_rag_engine() -> RAGEngine:
    """Get or create RAGEngine instance."""
    global _rag_engine
    if _rag_engine is None:
        _rag_engine = RAGEngine()
    return _rag_engine
