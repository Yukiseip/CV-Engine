import logging
import json

from app.core.context.assessment_context import AssessmentContext
from app.services.agents.base_agent import BaseAgent
from app.services.inference.llm_client import LLMClient
from app.services.inference.model_router import TaskType
from app.core.rag.retriever import ContextRetriever

logger = logging.getLogger(__name__)

class RAGAgent(BaseAgent):
    """
    RAG Agent (Fase 8).
    Busca información externa en la base de datos de conocimientos (VectorDB)
    y usa Qwen3 8B (DEFAULT_SEMANTIC) para sintetizar el contexto relevante 
    antes de pasárselo al RecruiterAgent.
    """
    
    def __init__(self, llm_client: LLMClient, retriever: ContextRetriever):
        super().__init__()
        self.llm_client = llm_client
        self.retriever = retriever
    
    @property
    def name(self) -> str:
        return "RAGAgent"

    async def execute(self, context: AssessmentContext) -> None:
        logger.info(f"[{self.name}] Iniciando recolección de contexto de mercado...")
        
        job_desc = context.job_description_text or "Software Engineer"
        
        # 1. Obtenemos conocimiento externo sobre el puesto y las skills
        retrieved_docs = await self.retriever.retrieve_context(
            query=f"market standards and red flags for {job_desc}",
            top_k=2
        )
        
        # 2. Sintetizamos la información con el LLM
        prompt = f"""
        Act as a Knowledge Synthesizer.
        Review the following retrieved market data and summarize the 3 most critical 
        requirements or red flags to look out for when evaluating a {job_desc}.
        
        Retrieved Data:
        {json.dumps(retrieved_docs, indent=2)}
        
        Return ONLY a JSON object in this format:
        {{"critical_market_insights": ["insight 1", "insight 2"]}}
        """
        
        llm_response = await self.llm_client.generate_completion(
            prompt=prompt, 
            task_type=TaskType.DEFAULT_SEMANTIC
        )
        
        try:
            rag_data = json.loads(llm_response)
        except json.JSONDecodeError:
            logger.error(f"[{self.name}] Error decodificando respuesta RAG.")
            rag_data = {"critical_market_insights": ["Failed to synthesize market data"]}

        # 3. Guardar el resumen sintetizado en el contexto compartido
        context.rag_results = rag_data.get("critical_market_insights", [])
        context.add_event(self.name, "RAG_RETRIEVAL_COMPLETED", {"docs_retrieved": len(retrieved_docs)})
