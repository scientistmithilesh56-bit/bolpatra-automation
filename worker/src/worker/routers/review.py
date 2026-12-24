import logging

import psycopg
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from worker.core.review_store import (
    ReviewConflict,
    ReviewNotFound,
    ReviewStore,
)


logger = logging.getLogger("backend.review")
router = APIRouter(prefix="/api/v1/review", tags=["review"])
store = ReviewStore()


class ReviewerInput(BaseModel):
    reviewer_id: str = Field(min_length=2, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)


class ReviewerAction(BaseModel):
    reviewer_id: str = Field(min_length=2, max_length=64)


class AssignmentInput(ReviewerAction):
    assigned_to: str = Field(min_length=2, max_length=64)


class DraftInput(ReviewerAction):
    payload: dict


class CommentInput(ReviewerAction):
    comment: str = Field(min_length=1, max_length=5000)


def _execute(function, *args):
    try:
        return function(*args)
    except ReviewConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ReviewNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except psycopg.Error as error:
        logger.exception("Review database request failed")
        raise HTTPException(
            status_code=503, detail="Review database is unavailable"
        ) from error
    except RuntimeError as error:
        logger.exception("Review service is not configured")
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get("/reviewers")
def list_reviewers():
    return _execute(store.list_reviewers)


@router.get("/notices/{notice_id}/state")
def get_review_state(notice_id: str):
    return _execute(store.get_review_state, notice_id)


@router.post(
    "/reviewers",
    status_code=status.HTTP_201_CREATED,
)
def create_reviewer(reviewer: ReviewerInput):
    return _execute(
        store.create_reviewer,
        reviewer.reviewer_id,
        reviewer.display_name,
    )


@router.post("/notices/{notice_id}/claim")
def claim_notice(
    notice_id: str,
    reviewer_id: str = Query(min_length=2, max_length=64),
):
    return _execute(store.claim_notice, notice_id, reviewer_id)


@router.delete("/notices/{notice_id}/claim", status_code=status.HTTP_204_NO_CONTENT)
def release_notice(
    notice_id: str,
    reviewer_id: str = Query(min_length=2, max_length=64),
):
    _execute(store.release_notice, notice_id, reviewer_id)


@router.put("/notices/{notice_id}/assignment")
def assign_notice(notice_id: str, assignment: AssignmentInput):
    return _execute(
        store.assign_notice,
        notice_id,
        assignment.assigned_to,
        assignment.reviewer_id,
    )


@router.put("/notices/{notice_id}/draft")
def save_draft(notice_id: str, draft: DraftInput):
    return _execute(
        store.save_draft,
        notice_id,
        draft.reviewer_id,
        draft.payload,
    )


@router.post("/notices/{notice_id}/undo")
def undo(notice_id: str, action: ReviewerAction):
    return _execute(store.undo, notice_id, action.reviewer_id)


@router.post("/notices/{notice_id}/approve")
def approve_notice(notice_id: str, action: ReviewerAction):
    return _execute(store.approve_notice, notice_id, action.reviewer_id)


@router.post("/notices/{notice_id}/reject")
def reject_notice(notice_id: str, action: ReviewerAction):
    return _execute(store.reject_notice, notice_id, action.reviewer_id)


@router.get("/notices/{notice_id}/versions")
def list_versions(notice_id: str):
    return _execute(store.list_versions, notice_id)


@router.get("/notices/{notice_id}/comments")
def list_comments(notice_id: str):
    return _execute(store.list_comments, notice_id)


@router.post("/notices/{notice_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(notice_id: str, comment: CommentInput):
    return _execute(
        store.add_comment,
        notice_id,
        comment.reviewer_id,
        comment.comment,
    )
