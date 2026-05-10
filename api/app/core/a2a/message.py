from pydantic import BaseModel, Field
from datetime import datetime
from typing import Dict, Any, Optional
import uuid

class AgentMessage(BaseModel):
    """
    Protocolo de mensajes para la comunicación A2A (Agent-to-Agent).
    Permite colaboración, delegación de tareas y context passing entre agentes.
    """
    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    from_agent: str
    to_agent: str
    task: str
    payload: Dict[str, Any]
    trace_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    status: str = Field(default="pending") # pending, processing, completed, failed
    response_payload: Optional[Dict[str, Any]] = None
