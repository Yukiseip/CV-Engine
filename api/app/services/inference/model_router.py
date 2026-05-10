from enum import Enum
import logging

logger = logging.getLogger(__name__)

class TaskType(Enum):
    FAST_EXTRACTION = "fast_extraction"
    SEMANTIC_CLASSIFICATION = "semantic_classification"
    REASONING = "reasoning"
    DEFAULT_SEMANTIC = "default_semantic"

class ModelRouter:
    """
    Router inteligente para asignar tareas a los modelos locales (Ollama) o API (Groq)
    según la complejidad requerida. FASE 6 de mejoras_cv.md
    """
    
    @classmethod
    def select_model(cls, task_type: TaskType) -> str:
        if task_type == TaskType.REASONING:
            return "deepseek-r1:latest" # Alto razonamiento
            
        if task_type == TaskType.FAST_EXTRACTION:
            # Utiliza Groq para respuestas ultra-rápidas donde el rendimiento de red es aceptable
            return "llama3-8b-8192" # Identifier común en Groq
            
        if task_type == TaskType.SEMANTIC_CLASSIFICATION:
            return "phi-4-mini:latest" # Local ligero y veloz
            
        # Default para el resto de operaciones (ATS, síntesis RAG)
        return "qwen3-8b:latest" 
