from abc import ABC, abstractmethod
import logging
from typing import Optional
from app.core.context.assessment_context import AssessmentContext
from app.core.a2a.message import AgentMessage
from app.core.a2a.message_bus import A2AMessageBus

logger = logging.getLogger(__name__)

class BaseAgent(ABC):
    """
    Contrato base (Interface) para todos los agentes en la arquitectura Multi-Agente (FASE 3).
    Soporta comunicación A2A (Fase 4).
    """
    def __init__(self):
        self.message_bus: Optional[A2AMessageBus] = None

    def set_message_bus(self, message_bus: A2AMessageBus):
        self.message_bus = message_bus
        self.message_bus.register_agent(self.name, self.receive_message)

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the agent, used for tracing and logging."""
        pass

    @abstractmethod
    async def execute(self, context: AssessmentContext) -> None:
        """
        Execute the agent's logic.
        The agent reads from and writes to the AssessmentContext.
        """
        pass
        
    async def run(self, context: AssessmentContext) -> None:
        """
        Wrapper around execute to handle basic tracing and error management.
        """
        logger.info(f"[{self.name}] Starting execution for trace_id: {context.trace_id}")
        context.add_event(self.name, "STARTED")
        try:
            await self.execute(context)
            context.add_event(self.name, "COMPLETED")
            logger.info(f"[{self.name}] Completed execution.")
        except Exception as e:
            logger.error(f"[{self.name}] Error during execution: {str(e)}")
            context.add_event(self.name, "FAILED", {"error": str(e)})
            raise

    async def receive_message(self, message: AgentMessage) -> None:
        """
        Manejador por defecto para mensajes A2A entrantes.
        Los agentes específicos pueden sobrescribir este método si necesitan reaccionar a mensajes.
        """
        logger.debug(f"[{self.name}] Received message from {message.from_agent}. No specific handler implemented.")
        message.response_payload = {"status": "ignored", "reason": "No handler implemented"}
