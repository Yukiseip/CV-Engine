from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import uuid

class AssessmentContext(BaseModel):
    """
    Contexto compartido (Shared Context Memory) para la arquitectura Multi-Agente.
    Todos los agentes leen y escriben en este contexto durante el análisis de un CV.
    """
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Unique trace ID for the assessment")
    session_start_time: datetime = Field(default_factory=datetime.utcnow, description="Start time of the assessment")
    
    # Inputs
    raw_cv_text: Optional[str] = Field(default=None, description="Raw text extracted from the CV")
    job_description_text: Optional[str] = Field(default=None, description="Job description to match against")
    
    # Agent Outputs
    parsed_cv: Optional[Dict[str, Any]] = Field(default=None, description="Output from Parser Agent")
    ats_score: Optional[Dict[str, Any]] = Field(default=None, description="Output from ATS Agent")
    rag_results: List[Dict[str, Any]] = Field(default_factory=list, description="Output from RAG Agent")
    recruiter_analysis: Optional[Dict[str, Any]] = Field(default=None, description="Output from Recruiter Agent")
    critic_flags: List[Dict[str, Any]] = Field(default_factory=list, description="Output from Critic Agent")
    ai_suspicion_score: Optional[float] = Field(default=None, description="Output from Anti-AI Agent")
    recommendations: List[Dict[str, Any]] = Field(default_factory=list, description="Output from Recommendation Agent")
    
    # Event Log for Tracing/A2A Tracking
    event_log: List[Dict[str, Any]] = Field(default_factory=list, description="Log of agent actions and times")

    def add_event(self, agent_name: str, action: str, details: Optional[Dict[str, Any]] = None):
        """Helper to track what agents are doing"""
        self.event_log.append({
            "agent": agent_name,
            "action": action,
            "timestamp": datetime.utcnow().isoformat(),
            "details": details or {}
        })

    def build_response(self) -> Dict[str, Any]:
        """Consolidate the final response from the context"""
        return {
            "trace_id": self.trace_id,
            "parsed_cv": self.parsed_cv,
            "ats_score": self.ats_score,
            "recruiter_analysis": self.recruiter_analysis,
            "critic_flags": self.critic_flags,
            "ai_suspicion_score": self.ai_suspicion_score,
            "recommendations": self.recommendations,
            "meta": {
                "duration_seconds": (datetime.utcnow() - self.session_start_time).total_seconds(),
                "events_logged": len(self.event_log)
            }
        }
