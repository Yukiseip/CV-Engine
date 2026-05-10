import logging
import json

from app.core.context.assessment_context import AssessmentContext
from app.services.agents.base_agent import BaseAgent
from app.services.inference.llm_client import LLMClient
from app.services.inference.model_router import TaskType

logger = logging.getLogger(__name__)

class RecruiterAgent(BaseAgent):
    """
    Recruiter Agent.
    Simula la intuición de un Technical Recruiter Senior. Evalúa posicionamiento estratégico y seniority real.
    Utiliza REASONING (DeepSeek R1).
    """
    
    def __init__(self, llm_client: LLMClient):
        super().__init__()
        self.llm_client = llm_client
    
    @property
    def name(self) -> str:
        return "RecruiterAgent"

    async def execute(self, context: AssessmentContext) -> None:
        logger.info(f"[{self.name}] Analizando seniority y posicionamiento del candidato...")
        
        # Este agente lee resultados de agentes anteriores
        cv_data = context.parsed_cv or {}
        ats_data = context.ats_score or {}
        job_desc = context.job_description_text or "General Tech Role"

        prompt = f"""
        Act as a Senior Technical Recruiter.
        Analyze the candidate's profile based on the extracted data and ATS score.
        Determine their true seniority level (Junior, Mid, Senior, Lead) and their strategic positioning.
        
        Job Target: {job_desc}
        Candidate Data: {json.dumps(cv_data)}
        ATS Insights: {json.dumps(ats_data)}
        
        Reason deeply about whether the candidate is a "Generalist (Todólogo)" or a "Specialist".
        Provide a JSON response:
        {{"estimated_seniority": "string", "strategic_fit": "string", "strengths": [], "weaknesses": []}}
        """
        
        # Llamada a DeepSeek R1 (REASONING)
        llm_response = await self.llm_client.generate_completion(
            prompt=prompt, 
            task_type=TaskType.REASONING
        )
        
        # DeepSeek R1 suele retornar texto de pensamiento en <think> tags.
        # Una implementación real aquí filtraría las tags antes del json.loads().
        # Por simplicidad en este boilerplate, asumimos que se limpia.
        try:
            # Lógica simple para extraer JSON de la respuesta de DeepSeek si incluye markdown
            clean_json = llm_response.replace("```json", "").replace("```", "").strip()
            # Remueve potenciales tags de pensamiento si existen
            if "</think>" in clean_json:
                clean_json = clean_json.split("</think>")[-1].strip()
                
            analysis_data = json.loads(clean_json)
        except json.JSONDecodeError:
            logger.error(f"[{self.name}] Error decodificando respuesta del Recruiter.")
            analysis_data = {"error": "Reasoning model failed to output pure JSON", "raw": llm_response}

        context.recruiter_analysis = analysis_data
        context.add_event(self.name, "RECRUITER_ANALYSIS_COMPLETED", {"estimated_seniority": analysis_data.get("estimated_seniority")})
