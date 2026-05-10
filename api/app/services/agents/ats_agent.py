import logging
import json

from app.core.context.assessment_context import AssessmentContext
from app.services.agents.base_agent import BaseAgent
from app.services.inference.llm_client import LLMClient
from app.services.inference.model_router import TaskType

logger = logging.getLogger(__name__)

class ATSAgent(BaseAgent):
    """
    ATS Agent.
    Responsable de evaluar compatibilidad ATS, keyword matching y estructura.
    Utiliza DEFAULT_SEMANTIC (Qwen3 8B).
    """
    
    def __init__(self, llm_client: LLMClient):
        super().__init__()
        self.llm_client = llm_client
    
    @property
    def name(self) -> str:
        return "ATSAgent"

    async def execute(self, context: AssessmentContext) -> None:
        logger.info(f"[{self.name}] Evaluando reglas ATS y legibilidad...")
        
        parsed_cv = context.parsed_cv
        if not parsed_cv:
            logger.warning(f"[{self.name}] No hay parsed_cv en el contexto. Abortando.")
            return

        prompt = f"""
        Act as an ATS (Applicant Tracking System) parser.
        Evaluate the following CV data against standard ATS readability rules.
        Provide a score out of 100 and identify missing standard keywords.
        
        CV Data:
        {json.dumps(parsed_cv, indent=2)}
        
        Respond ONLY with a valid JSON in this format:
        {{"ats_score": int, "missing_keywords": ["kw1", "kw2"], "formatting_issues": ["issue1"]}}
        """
        
        # Llamada a Qwen3 8B (DEFAULT_SEMANTIC)
        llm_response = await self.llm_client.generate_completion(
            prompt=prompt, 
            task_type=TaskType.DEFAULT_SEMANTIC
        )
        
        try:
            ats_data = json.loads(llm_response)
        except json.JSONDecodeError:
            logger.error(f"[{self.name}] Error decodificando respuesta ATS.")
            ats_data = {"ats_score": 0, "error": "LLM did not return valid JSON"}

        context.ats_score = ats_data
        context.add_event(self.name, "ATS_EVALUATION_COMPLETED", {"score": ats_data.get("ats_score")})
