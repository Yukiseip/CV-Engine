import asyncio
import logging
import sys
import os
import json

# Add api path to sys.path so we can import app modules
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'api')))

from app.services.inference.llm_client import LLMClient
from app.services.agents.parser_agent import ParserAgent
from app.services.agents.ats_agent import ATSAgent
from app.services.agents.rag_agent import RAGAgent
from app.core.rag.retriever import ContextRetriever
from app.services.agents.recruiter_agent import RecruiterAgent
from app.services.agents.critic_agent import CriticAgent
from app.services.orchestrator.orchestrator import AssessmentOrchestrator

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(message)s')

async def main():
    print("\n" + "="*60)
    print(">> INICIANDO TEST DE LA ARQUITECTURA MULTI-AGENTE V2")
    print("="*60 + "\n")
    
    # 1. Instanciar Cliente LLM (Mockeado para pruebas estructurales)
    llm_client = LLMClient(groq_api_key="dummy_key")
    
    # 2. Instanciar Agentes y Utilidades
    retriever = ContextRetriever()
    parser_agent = ParserAgent(llm_client)
    ats_agent = ATSAgent(llm_client)
    rag_agent = RAGAgent(llm_client, retriever)
    recruiter_agent = RecruiterAgent(llm_client)
    critic_agent = CriticAgent(llm_client)
    
    # 3. Crear Orquestador y registrar los agentes en orden
    orchestrator = AssessmentOrchestrator(agents=[
        parser_agent,
        ats_agent,
        rag_agent,
        recruiter_agent,
        critic_agent
    ])
    
    # 4. Datos de prueba
    cv_texto_prueba = "Candidato Senior. 10 años experiencia en Python. Experto en Docker y Kubernetes."
    jd_texto_prueba = "Buscamos Backend Engineer con Python y despliegues en contenedores."
    
    # 5. Ejecutar la orquestación
    print("Iniciando orquestador...\n")
    resultado = await orchestrator.run(cv_text=cv_texto_prueba, job_description_text=jd_texto_prueba)
    
    # 6. Mostrar Resultados
    print("\n" + "="*60)
    print(">> RESULTADO FINAL (SHARED CONTEXT MEMORY):")
    print("="*60)
    print(json.dumps(resultado, indent=2))
    print("="*60)
    print(f"Agentes ejecutados: {resultado['meta']['events_logged'] // 2} (Start/Completed por cada uno)")
    print(f"Tiempo de ejecución: {resultado['meta']['duration_seconds']:.4f} segundos")

if __name__ == "__main__":
    asyncio.run(main())
