import logging
from typing import List, Dict, Callable, Awaitable
from app.core.a2a.message import AgentMessage

logger = logging.getLogger(__name__)

class A2AMessageBus:
    """
    Bus de mensajería interno para orquestar la comunicación directa entre agentes (A2A).
    En un entorno productivo empresarial (Fase 10), esto podría ser reemplazado por RabbitMQ o Redis Pub/Sub.
    Por ahora, utiliza un sistema de colas en memoria asíncrono.
    """
    def __init__(self):
        self._messages: List[AgentMessage] = []
        self._handlers: Dict[str, Callable[[AgentMessage], Awaitable[None]]] = {}

    def register_agent(self, agent_name: str, handler: Callable[[AgentMessage], Awaitable[None]]):
        """Registra el callback de un agente para recibir mensajes."""
        self._handlers[agent_name] = handler
        logger.debug(f"Agent '{agent_name}' registered to A2A Message Bus.")

    async def send_message(self, message: AgentMessage) -> AgentMessage:
        """
        Envía un mensaje a un agente específico y espera a que lo procese.
        """
        self._messages.append(message)
        logger.info(f"[A2A Bus] Message '{message.task}' from {message.from_agent} -> {message.to_agent}")
        
        target_handler = self._handlers.get(message.to_agent)
        if target_handler:
            message.status = "processing"
            try:
                # Se delega el procesamiento al agente destino
                await target_handler(message)
                message.status = "completed"
            except Exception as e:
                logger.error(f"[A2A Bus] Error processing message at {message.to_agent}: {str(e)}")
                message.status = "failed"
                message.response_payload = {"error": str(e)}
        else:
            logger.warning(f"[A2A Bus] Target agent '{message.to_agent}' not registered.")
            message.status = "failed"
            message.response_payload = {"error": f"Agent {message.to_agent} not found"}
            
        return message

    def get_history(self) -> List[AgentMessage]:
        """Retorna el historial completo de mensajes en este ciclo de orquestación."""
        return self._messages
