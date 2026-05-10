import logging
import json

from app.core.context.assessment_context import AssessmentContext
from app.services.agents.base_agent import BaseAgent
from app.services.inference.llm_client import LLMClient
from app.services.inference.model_router import TaskType
from app.core.a2a.message import AgentMessage

logger = logging.getLogger(__name__)

class CriticAgent(BaseAgent):
    """
    Critic Agent.
    Busca inconsistencias lógicas, skill inflation y detecta mentiras probables en el CV.
    Utiliza REASONING (DeepSeek R1).
    """
    
    def __init__(self, llm_client: LLMClient):
        super().__init__()
        self.llm_client = llm_client
    
    @property
    def name(self) -> str:
        return "CriticAgent"

    async def execute(self, context: AssessmentContext) -> None:
        logger.info(f"[{self.name}] Buscando inconsistencias lógicas y red flags...")
        
        # Consume el análisis del recruiter y el parser
        cv_data = context.parsed_cv or {}
        recruiter_analysis = context.recruiter_analysis or {}

        prompt = f"""
        Act as an incredibly sharp and skeptical Technical Assessor (Critic).
        Review the candidate's CV data and the recruiter's initial analysis.
        Look for logical inconsistencies (e.g. claiming 10 years of Kubernetes experience when it was released in 2014),
        skill inflation, or buzzword dropping without matching experience.
        
        CV Data: {json.dumps(cv_data)}
        Recruiter View: {json.dumps(recruiter_analysis)}
        
        Respond with a JSON array of specific red flags or inconsistencies found.
        Format:
        [
            {{"severity": "High", "issue": "Claims 5 years React in 2014 (impossible)"}},
            {{"severity": "Medium", "issue": "Lists 30 technologies but only 2 years total experience"}}
        ]
        """
        
        # Llamada a DeepSeek R1 (REASONING)
        llm_response = await self.llm_client.generate_completion(
            prompt=prompt, 
            task_type=TaskType.REASONING
        )
        
        try:
            clean_json = llm_response.replace("```json", "").replace("```", "").strip()
            if "</think>" in clean_json:
                clean_json = clean_json.split("</think>")[-1].strip()
                
            flags_data = json.loads(clean_json)
            if not isinstance(flags_data, list):
                flags_data = [{"severity": "Medium", "issue": "Invalid format from critic"}]
        except json.JSONDecodeError:
            logger.error(f"[{self.name}] Error parseando output del Critic.")
            flags_data = [{"severity": "High", "issue": "Critic model failed to format response"}]

        # ==========================================
        # Ejemplo de Fase 4: Agent-to-Agent (A2A)
        # ==========================================
        if self.message_bus:
            # Simulamos que el crítico encontró algo sospechoso y le pide al Parser verificar el raw text
            a2a_msg = AgentMessage(
                from_agent=self.name,
                to_agent="ParserAgent",
                task="verify_timeline",
                payload={"suspicious_skill": "React", "claimed_year": 2010},
                trace_id=context.trace_id
            )
            logger.info(f"[{self.name}] Disparando A2A request a ParserAgent para validar una sospecha...")
            response_msg = await self.message_bus.send_message(a2a_msg)
            logger.info(f"[{self.name}] A2A Response: {response_msg.response_payload}")
            
            # Agregamos la respuesta A2A a nuestros flags si fue exitosa
            if response_msg.status == "completed":
                flags_data.append({
                    "severity": "Medium", 
                    "issue": f"A2A Verification: {response_msg.response_payload.get('finding')}"
                })

        context.critic_flags = flags_data
        context.add_event(self.name, "CRITIC_EVALUATION_COMPLETED", {"flags_found": len(flags_data)})
