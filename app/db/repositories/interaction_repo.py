"""Repository for sessions, messages, and Whisper/NLP extraction logs."""

from __future__ import annotations

from typing import Any

from bson import ObjectId

from app.db.connection import MongoDatabaseConnection
from app.db.models.base import VerificationStatus, utc_now
from app.db.models.interaction import ExtractionLog, Session, SessionMessage
from app.db.repositories.student_repo import ReferenceNotFoundError


class InteractionRepository:
    """Manages user sessions, conversation messages, and extraction provenance."""

    def __init__(self, conn: MongoDatabaseConnection) -> None:
        self.conn = conn
        self.users = conn.collection("users")
        self.sessions = conn.collection("sessions")
        self.messages = conn.collection("session_messages")
        self.extractions = conn.collection("extraction_logs")

    def create_session(self, session: Session) -> Session:
        if not self.users.find_one({"_id": ObjectId(session.user_id)}):
            raise ReferenceNotFoundError(f"User '{session.user_id}' does not exist")
        self.sessions.insert_one(session.to_mongo())
        return session

    def get_sessions_by_user(self, user_id: str) -> list[dict[str, Any]]:
        return list(self.sessions.find({"user_id": user_id}))

    def add_message(self, message: SessionMessage) -> SessionMessage:
        if not self.sessions.find_one({"session_id": message.session_id}):
            raise ReferenceNotFoundError(f"Session '{message.session_id}' does not exist")
        self.messages.insert_one(message.to_mongo())
        return message

    def get_messages(self, session_id: str) -> list[dict[str, Any]]:
        return list(self.messages.find({"session_id": session_id}).sort("turn_index", 1))

    def log_extraction(self, log: ExtractionLog) -> ExtractionLog:
        if not self.sessions.find_one({"session_id": log.session_id}):
            raise ReferenceNotFoundError(f"Session '{log.session_id}' does not exist")
        self.extractions.insert_one(log.to_mongo())
        return log

    def confirm_extraction(self, extraction_id: str) -> dict[str, Any]:
        doc = self.extractions.find_one({"_id": ObjectId(extraction_id)})
        if not doc:
            raise ReferenceNotFoundError(f"ExtractionLog '{extraction_id}' does not exist")
        self.extractions.update_one(
            {"_id": ObjectId(extraction_id)},
            {
                "$set": {
                    "user_confirmed": True,
                    "verification_status": VerificationStatus.USER_CONFIRMED.value,
                    "updated_at": utc_now(),
                }
            },
        )
        return self.extractions.find_one({"_id": ObjectId(extraction_id)})
