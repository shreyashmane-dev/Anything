"""
FUSION-AI — Personal Memory & Context Engine API Router
Handles contextual retrieval, multi-category CRUD, explicit memory corrections,
and prompt context assembly.
"""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    ContactUpdateRequest,
    ContactUpsertRequest,
    CorrectMemoryRequest,
    MemoryItemRequest,
    RetrieveContextRequest,
    UpdateMemoryRequest,
)
from backend.core.commander import get_commander
from backend.core.memory import (
    MemoryCategory,
    MemoryPrivacyViolationError,
    get_memory_service,
)

router = APIRouter(prefix="/api/memory", tags=["memory"])
commander = get_commander()


@router.get("")
@router.get("/items")
async def list_memories(
    category: Optional[str] = None,
    query: Optional[str] = None,
    project_id: Optional[str] = None,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists saved persistent memories with multi-factor search and category filtering."""
    mem_svc = get_memory_service()
    records = mem_svc.search_memories(
        user_id=user["id"],
        query=query or "",
        category=category,
        project_id=project_id,
        limit=50,
    )
    return {"memories": [r.to_dict() for r in records]}


@router.get("/items/{memory_id}")
async def get_memory_detail(
    memory_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Fetches details of a specific memory record with user isolation."""
    mem_svc = get_memory_service()
    record = mem_svc.get_memory(memory_id, user_id=user["id"])
    if not record:
        raise HTTPException(status_code=404, detail="Memory record not found.")
    return {"memory": record.to_dict()}


@router.post("")
@router.post("/items")
async def create_memory(
    request: Request,
    body: MemoryItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Adds a new persistent memory item with strict credential rejection."""
    validate_origin(request)
    mem_svc = get_memory_service()

    effective_title = (body.title or body.key or "Untitled Memory").strip()
    try:
        record = mem_svc.create_memory(
            user_id=user["id"],
            title=effective_title,
            content=body.content.strip(),
            category=body.category or MemoryCategory.GENERAL,
            privacy=body.privacy or "private",
        )
        return {"success": True, "memory": record.to_dict()}
    except MemoryPrivacyViolationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/items/{memory_id}")
async def update_memory(
    request: Request,
    memory_id: str,
    body: UpdateMemoryRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Updates an existing memory item with privacy validation."""
    validate_origin(request)
    mem_svc = get_memory_service()

    effective_title = (body.title or body.key)
    try:
        updated = mem_svc.update_memory(
            memory_id=memory_id,
            user_id=user["id"],
            title=effective_title,
            content=body.content,
            category=body.category,
            privacy=body.privacy,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Memory not found.")
        return {"success": True, "memory": updated.to_dict(), "id": memory_id}
    except MemoryPrivacyViolationError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/items/{memory_id}")
async def delete_memory_item(
    request: Request,
    memory_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Deletes a specific persistent memory item."""
    validate_origin(request)
    mem_svc = get_memory_service()
    deleted = mem_svc.delete_memory(memory_id=memory_id, user_id=user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found.")
    return {"success": True, "deleted_id": memory_id}


@router.post("/correct")
async def correct_memory_endpoint(
    request: Request,
    body: CorrectMemoryRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Applies an explicit user correction to an outdated or incorrect memory."""
    validate_origin(request)
    mem_svc = get_memory_service()
    try:
        corrected = mem_svc.correct_memory(
            memory_id=body.memory_id,
            user_id=user["id"],
            new_content=body.new_content,
            reason=body.reason or "user_correction",
        )
        return {"success": True, "memory": corrected.to_dict()}
    except KeyError:
        raise HTTPException(status_code=404, detail="Memory record not found.")
    except MemoryPrivacyViolationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/context")
async def retrieve_context_endpoint(
    request: Request,
    body: RetrieveContextRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Assembles a bounded context package for an inquiry or task."""
    validate_origin(request)
    mem_svc = get_memory_service()
    retrieved = mem_svc.retrieve_context(
        user_id=user["id"],
        query=body.query,
        conversation_id=body.conversation_id,
        project_id=body.project_id,
        limit=body.limit or 6,
    )
    return {"context": retrieved.to_dict()}


@router.get("/categories")
async def list_categories_endpoint(user: dict[str, Any] = Depends(get_current_user)):
    """Returns available memory categories and record counts for the authenticated user."""
    mem_svc = get_memory_service()
    records = mem_svc.search_memories(user_id=user["id"], limit=50)
    counts: Dict[str, int] = {}
    for cat in MemoryCategory.ALL_CATEGORIES:
        counts[cat] = 0
    for r in records:
        counts[r.category] = counts.get(r.category, 0) + 1

    return {"categories": MemoryCategory.ALL_CATEGORIES, "counts": counts}


@router.get("/contacts")
async def list_contacts_endpoint(
    query: Optional[str] = "",
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists saved WhatsApp/phone contacts for the authenticated user."""
    mem_svc = get_memory_service()
    return {"contacts": mem_svc.list_contacts(user_id=user["id"], query=query or "")}


@router.post("/contacts")
async def create_contact_endpoint(
    request: Request,
    body: ContactUpsertRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Creates or updates a saved contact in persistent memory."""
    validate_origin(request)
    mem_svc = get_memory_service()
    try:
        contact = mem_svc.upsert_contact(
            user_id=user["id"],
            name=body.name,
            phone=body.phone,
            notes=body.notes or "",
        )
        return {"success": True, "contact": contact}
    except (MemoryPrivacyViolationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/contacts/{contact_id}")
async def update_contact_endpoint(
    request: Request,
    contact_id: str,
    body: ContactUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Updates an existing saved contact by memory id."""
    validate_origin(request)
    mem_svc = get_memory_service()
    existing = next((c for c in mem_svc.list_contacts(user_id=user["id"]) if c["id"] == contact_id), None)
    if not existing:
        raise HTTPException(status_code=404, detail="Contact not found.")
    try:
        contact = mem_svc.upsert_contact(
            user_id=user["id"],
            name=body.name if body.name is not None else existing["name"],
            phone=body.phone if body.phone is not None else existing["raw_phone"],
            notes=body.notes if body.notes is not None else existing["notes"],
            contact_id=contact_id,
        )
        return {"success": True, "contact": contact}
    except (MemoryPrivacyViolationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/contacts/{contact_id}")
async def delete_contact_endpoint(
    request: Request,
    contact_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Deletes a saved contact from persistent memory."""
    validate_origin(request)
    mem_svc = get_memory_service()
    deleted = mem_svc.delete_memory(memory_id=contact_id, user_id=user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Contact not found.")
    return {"success": True, "deleted_id": contact_id}


@router.get("/search")
async def search_memory(query: Optional[str] = "", user: dict[str, Any] = Depends(get_current_user)):
    """Legacy endpoint: searches memory records and dialogue history."""
    specialist = commander.specialists["MemorySpecialist"]
    result = specialist.execute("search_memory", {"query": query or ""}, {"user_id": user["id"]})
    return result.to_dict()


@router.get("/history")
async def get_history(limit: int = 15, user: dict[str, Any] = Depends(get_current_user)):
    """Legacy endpoint: retrieves recent dialogue history."""
    specialist = commander.specialists["MemorySpecialist"]
    result = specialist.execute("get_recent_history", {"limit": limit}, {"user_id": user["id"]})
    return result.to_dict()


@router.delete("/{item_id}")
async def delete_memory_unified(request: Request, item_id: str, user: dict[str, Any] = Depends(get_current_user)):
    """Deletes either a saved memory entry or a conversation history record."""
    validate_origin(request)
    mem_svc = get_memory_service()
    deleted = mem_svc.delete_memory(memory_id=item_id, user_id=user["id"])
    if deleted:
        return {"success": True, "deleted_id": item_id}

    specialist = commander.specialists["MemorySpecialist"]
    result = specialist.execute("delete_memory", {"conversation_id": item_id}, {"user_id": user["id"]})
    return result.to_dict()
