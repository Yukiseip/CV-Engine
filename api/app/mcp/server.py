import json
import logging

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:
    # Dummy mock in case the MCP library is not installed yet
    class FastMCP:
        def __init__(self, name): self.name = name
        def tool(self): return lambda f: f
        def run(self): print("MCP Server running in mock mode. Please pip install mcp")
    FastMCP = FastMCP

from app.services.inference.llm_client import LLMClient
from app.core.rag.retriever import ContextRetriever
from app.services.agents.parser_agent import ParserAgent
from app.services.agents.ats_agent import ATSAgent
from app.services.agents.rag_agent import RAGAgent
from app.services.agents.recruiter_agent import RecruiterAgent
from app.services.agents.critic_agent import CriticAgent
from app.services.orchestrator.orchestrator import AssessmentOrchestrator
from app.core.context.assessment_context import AssessmentContext

logger = logging.getLogger(__name__)

# Crear el servidor MCP (Model Context Protocol) - FASE 5
mcp = FastMCP("Yukisei CV Engine MCP")

@mcp.tool()
async def parse_cv(cv_text: str) -> str:
    """Extrae y estructura la información de un CV en texto crudo usando el ParserAgent."""
    llm = LLMClient()
    agent = ParserAgent(llm)
    ctx = AssessmentContext(raw_cv_text=cv_text)
    
    await agent.run(ctx)
    return json.dumps(ctx.parsed_cv, indent=2)

@mcp.tool()
async def recruiter_review(cv_json: str, job_description: str) -> str:
    """Evalúa a un candidato contra una vacante simulando un Technical Recruiter."""
    llm = LLMClient()
    agent = RecruiterAgent(llm)
    
    ctx = AssessmentContext(job_description_text=job_description)
    try:
        ctx.parsed_cv = json.loads(cv_json)
    except Exception:
        return json.dumps({"error": "cv_json must be a valid JSON string"})
        
    await agent.run(ctx)
    return json.dumps(ctx.recruiter_analysis, indent=2)

@mcp.tool()
async def full_cv_assessment(cv_text: str, job_description: str) -> str:
    """Ejecuta el pipeline completo Multi-Agente (Parser, ATS, RAG, Recruiter, Critic) y devuelve el assessment final."""
    llm_client = LLMClient()
    retriever = ContextRetriever()
    
    orchestrator = AssessmentOrchestrator(agents=[
        ParserAgent(llm_client),
        ATSAgent(llm_client),
        RAGAgent(llm_client, retriever),
        RecruiterAgent(llm_client),
        CriticAgent(llm_client)
    ])
    
    result = await orchestrator.run(cv_text, job_description)
    return json.dumps(result, indent=2)

if __name__ == "__main__":
    # Arranca el servidor MCP usando stdio (Standard I/O), ideal para uso con Claude Desktop u otros agentes.
    mcp.run()
