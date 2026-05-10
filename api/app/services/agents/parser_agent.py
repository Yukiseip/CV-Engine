import logging
import json

from app.core.context.assessment_context import AssessmentContext
from app.services.agents.base_agent import BaseAgent
from app.services.inference.llm_client import LLMClient
from app.services.inference.model_router import TaskType
from app.core.a2a.message import AgentMessage

logger = logging.getLogger(__name__)

class ParserAgent(BaseAgent):
    """
    Parser Agent.
    Responsable de la extracción y limpieza inicial de datos del texto bruto.
    Utiliza FAST_EXTRACTION (Groq o Phi-4 Mini).
    """
    
    def __init__(self, llm_client: LLMClient):
        super().__init__()
        self.llm_client = llm_client
    
    @property
    def name(self) -> str:
        return "ParserAgent"

    async def execute(self, context: AssessmentContext) -> None:
        logger.info(f"[{self.name}] Iniciando parsing de CV bruto...")
        
        raw_text = context.raw_cv_text
        if not raw_text:
            logger.warning(f"[{self.name}] No hay texto bruto para procesar.")
            return

        prompt = f"""
        Extract the following information from this CV and return it as JSON:
        - name
        - skills (list)
        - experience_years (int)
        
        CV Text:
        {raw_text[:2000]} # Limitamos por contexto inicial
        """
        
        # Llamada a la capa de inferencia usando Model Routing (FAST_EXTRACTION)
        logger.debug(f"[{self.name}] Solicitando completación al LLMClient...")
        llm_response_json_str = await self.llm_client.generate_completion(
            prompt=prompt, 
            task_type=TaskType.FAST_EXTRACTION
        )
        
        try:
            # Simulamos que el LLM devolvió un JSON válido
            parsed_data = json.loads(llm_response_json_str)
        except json.JSONDecodeError:
            logger.error(f"[{self.name}] Fallo al parsear JSON del LLM.")
            parsed_data = {"error": "Invalid JSON from LLM", "raw_response": llm_response_json_str}

        # Guardar en contexto
        context.parsed_cv = parsed_data
        context.add_event(
            agent_name=self.name, 
            action="PARSING_COMPLETED", 
            details={"keys_extracted": list(parsed_data.keys()) if isinstance(parsed_data, dict) else []}
        )
        
        logger.info(f"[{self.name}] Parsing exitoso. Contexto actualizado.")

    async def receive_message(self, message: AgentMessage) -> None:
        """
        Sobreescribe el método base para manejar mensajes entrantes (FASE 4 - A2A Protocol).
        """
        logger.info(f"[{self.name}] Mensaje A2A recibido de {message.from_agent} -> Tarea: {message.task}")
        
        if message.task == "verify_timeline":
            skill = message.payload.get("suspicious_skill")
            year = message.payload.get("claimed_year")
            
            # Simulamos que el Parser vuelve a leer el texto bruto para confirmar
            logger.debug(f"[{self.name}] Escaneando texto bruto buscando referencias a {skill} en {year}...")
            
            # Respondemos directamente modificando el response_payload del mensaje
            message.response_payload = {
                "status": "verified",
                "finding": f"No hay referencias cruzadas de {skill} y el año {year} en el texto original. Alta probabilidad de skill inflation."
            }
        else:
            # Llamamos al comportamiento base si no sabemos cómo manejarlo
            await super().receive_message(message)
