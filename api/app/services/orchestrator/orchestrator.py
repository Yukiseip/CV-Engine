import logging
from typing import Dict, Any, List

from app.core.context.assessment_context import AssessmentContext
from app.services.agents.base_agent import BaseAgent
from app.core.a2a.message_bus import A2AMessageBus

logger = logging.getLogger(__name__)

class AssessmentOrchestrator:
    """
    Orquestador Central de la Arquitectura Multi-Agente (FASE 1).
    Coordina la ejecución de los agentes compartiendo el contexto global y el bus A2A.
    """
    def __init__(self, agents: List[BaseAgent]):
        self.agents = agents
        self.message_bus = A2AMessageBus()
        
        # Registrar y enlazar el bus de mensajes A2A a todos los agentes
        for agent in self.agents:
            agent.set_message_bus(self.message_bus)

    async def run(self, cv_text: str, job_description_text: str = None) -> Dict[str, Any]:
        """
        Ejecuta el pipeline de agentes completo.
        """
        context = AssessmentContext(
            raw_cv_text=cv_text,
            job_description_text=job_description_text
        )
        
        logger.info(f"Starting Multi-Agent Orchestration [trace_id: {context.trace_id}]")
        context.add_event("Orchestrator", "STARTED")
        
        try:
            # En una implementación más avanzada, algunos agentes podrían correr en paralelo (ej. asyncio.gather).
            # Para la fase inicial, los ejecutamos secuencialmente para garantizar el paso del contexto.
            for agent in self.agents:
                await agent.run(context)
                
            context.add_event("Orchestrator", "COMPLETED")
            response = context.build_response()
            # Añadir trazabilidad de mensajes A2A a la respuesta final (para debugging)
            response["meta"]["a2a_messages_count"] = len(self.message_bus.get_history())
            
            return response
            
        except Exception as e:
            logger.error(f"Orchestration failed: {str(e)}")
            context.add_event("Orchestrator", "FAILED", {"error": str(e)})
            
            # Aún si falla, retornamos el contexto hasta el punto de falla para tener trazabilidad.
            response = context.build_response()
            response["status"] = "failed"
            response["error"] = str(e)
            return response
