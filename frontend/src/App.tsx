import React, { useState, useRef, useMemo } from 'react';
import { Upload, FileText, CheckCircle, AlertTriangle, XCircle, ArrowRight, TrendingUp, Briefcase, Zap, X } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, ResponsiveContainer, Tooltip } from 'recharts';

import './index.css';

// TypeScript interfaces matching the API response
interface CVAssessment {
  ats_score: {
    total: number;
    breakdown: {
      keyword_match: number;
      experience_years: number;
      structure_quality: number;
      readability: number;
    };
  };
  simulated_decision: {
    verdict: string;
    confidence: number;
    recruiter_explanation: string;
  };
  quality_analysis: {
    red_flags: string[];
    coherence_score: number;
    positioning?: string;
    is_todologo?: boolean;
  };
  strengths: string[];
  recommendations: Array<{
    category: string;
    priority: string;
    original_text: string;
    proposed_text: string;
    rationale: string;
    generated_by?: string;
  }>;
  market_match: {
    top_matching_roles: Array<{
      job_title: string;
      match_percent: number;
    }>;
    fulfilled_skills: string[];
    skill_gaps: string[];
    overskilled_in: string[];
  };
}

const ROLES = [
  { id: 'backend', label: 'Backend Engineer' },
  { id: 'frontend', label: 'Frontend Engineer' },
  { id: 'data_engineer', label: 'Data Engineer' },
  { id: 'data_scientist', label: 'Data Scientist' },
  { id: 'devops', label: 'DevOps / SRE' },
  { id: 'mobile', label: 'Mobile Developer' },
];

function App() {
  const [file, setFile] = useState<File | null>(null);
  const [role, setRole] = useState('backend');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CVAssessment | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = () => setIsDragging(false);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
    }
  };

  const clearFile = () => {
    setFile(null);
    setResult(null);
    setError(null);
  };

  const analyzeCV = async () => {
    if (!file) return;
    
    setLoading(true);
    setError(null);
    
    const formData = new FormData();
    formData.append('file', file);
    formData.append('role_category', role);

    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/api/v1/assess/quick`, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`API Error: ${response.statusText}`);
      }

      const data = await response.json();
      setResult(data);
    } catch (err: any) {
      setError(err.message || 'Ocurrió un error al analizar el CV.');
    } finally {
      setLoading(false);
    }
  };

  const getVerdictBadge = (verdict: string) => {
    switch (verdict.toLowerCase()) {
      case 'elite': return <span style={{ padding: '4px 12px', background: 'rgba(139, 92, 246, 0.2)', color: '#c4b5fd', borderRadius: '20px', fontSize: '0.85rem', fontWeight: 600, border: '1px solid #8b5cf6' }}>👑 Elite</span>;
      case 'strong': return <span style={{ padding: '4px 12px', background: 'rgba(16, 185, 129, 0.2)', color: '#10b981', borderRadius: '20px', fontSize: '0.85rem', fontWeight: 600 }}>🌟 Strong</span>;
      case 'mid': return <span style={{ padding: '4px 12px', background: 'rgba(245, 158, 11, 0.2)', color: '#f59e0b', borderRadius: '20px', fontSize: '0.85rem', fontWeight: 600 }}>⚠️ Mid</span>;
      case 'weak': return <span style={{ padding: '4px 12px', background: 'rgba(239, 68, 68, 0.2)', color: '#ef4444', borderRadius: '20px', fontSize: '0.85rem', fontWeight: 600 }}>❌ Weak</span>;
      default: return <span className="badge badge-info">{verdict}</span>;
    }
  };

  // Prepare data for Progress Bars Breakdown
  const breakdownData = result ? [
    { subject: 'Keywords Match', score: Math.round(result.ats_score.breakdown.keyword_match), color: '#8b5cf6' },
    { subject: 'Experience Impact', score: Math.round(result.ats_score.breakdown.experience_years), color: '#3b82f6' },
    { subject: 'Structure Quality', score: Math.round(result.ats_score.breakdown.structure_quality), color: '#10b981' },
    { subject: 'Readability', score: Math.round(result.ats_score.breakdown.readability), color: '#f59e0b' },
  ] : [];

  const getTip = (subject: string, score: number) => {
    if (subject === 'Keywords Match') {
      if (score >= 80) return 'Excelente uso de Keywords. Tu perfil hace match con la oferta.';
      if (score >= 50) return 'Uso moderado de Keywords. Considera añadir habilidades core de la industria.';
      return 'Faltan palabras clave importantes. Revisa los requerimientos del rol.';
    }
    if (subject === 'Experience Impact') {
      if (score === 0) return 'No hay experiencia registrada o no es detectable.';
      if (score >= 80) return 'Experiencia sólida con buen impacto y métricas.';
      if (score >= 50) return 'Buena experiencia, pero faltan más logros cuantificables.';
      return 'Describe mejor tus roles pasados y usa verbos de acción.';
    }
    if (subject === 'Structure Quality') {
      if (score === 0) return 'Formato irreconocible. Asegúrate de usar un PDF limpio.';
      if (score >= 80) return 'Estructura impecable y fácil de parsear por ATS.';
      if (score >= 50) return 'Estructura aceptable, pero podrían faltar secciones clave (ej. Resumen).';
      return 'Falta estructurar correctamente. Organiza en Perfil, Experiencia y Skills.';
    }
    if (subject === 'Readability') {
      if (score >= 80) return 'Lenguaje claro, conciso y profesional.';
      if (score >= 50) return 'Legibilidad media. Evita párrafos demasiado largos y frases genéricas.';
      return 'El CV es difícil de leer. Evita frases cliché y vocabulario de relleno.';
    }
    return '';
  };

  const sortedRecommendations = useMemo(() => {
    if (!result) return [];
    const weights: Record<string, number> = { critical: 4, high: 3, medium: 2, low: 1 };
    return [...result.recommendations].sort((a, b) => (weights[b.priority] || 0) - (weights[a.priority] || 0));
  }, [result]);

  return (
    <div className="container">
      <header style={{ textAlign: 'center', marginBottom: '4rem', marginTop: '1rem' }}>
        <motion.div
          initial={{ scale: 0.8, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ duration: 0.8, ease: "easeOut" }}
          style={{ display: 'flex', justifyContent: 'center', marginBottom: '1.5rem' }}
        >
          <div className="logo-container">
            <Zap size={40} className="logo-icon" color="var(--accent)" />
          </div>
        </motion.div>
        
        <motion.h1 
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.1 }}
          className="text-gradient" 
          style={{ fontSize: '4rem', marginBottom: '1rem', letterSpacing: '-0.02em' }}
        >
          Yukisei CV Engine
        </motion.h1>
        
        <motion.p 
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.6, delay: 0.3 }}
          style={{ color: 'var(--text-muted)', fontSize: '1.25rem', maxWidth: '700px', margin: '0 auto', lineHeight: 1.6 }}
        >
          Sistema inteligente de análisis y evaluación de CVs mediante IA, scoring ATS y métricas de legibilidad profesional.
        </motion.p>
      </header>

      {!result && (
        <motion.div 
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="glass-card" 
          style={{ maxWidth: '600px', margin: '0 auto' }}
        >
          <div className="input-group">
            <label className="input-label">Rol Objetivo</label>
            <select 
              className="input-field" 
              value={role} 
              onChange={(e) => setRole(e.target.value)}
            >
              {ROLES.map(r => <option key={r.id} value={r.id}>{r.label}</option>)}
            </select>
          </div>

          <div 
            className={`upload-area ${isDragging ? 'dragging' : ''}`}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
          >
            <input 
              type="file" 
              ref={fileInputRef} 
              onChange={handleFileChange} 
              accept=".pdf,.docx" 
              style={{ display: 'none' }} 
            />
            
            {file ? (
              <div className="flex flex-col items-center">
                <FileText size={48} className="upload-icon" />
                <h3 style={{ marginBottom: '0.5rem' }}>{file.name}</h3>
                <p style={{ color: 'var(--text-muted)' }}>{(file.size / 1024 / 1024).toFixed(2)} MB</p>
                <button 
                  className="btn btn-secondary" 
                  style={{ marginTop: '1rem' }}
                  onClick={(e) => { e.stopPropagation(); clearFile(); }}
                >
                  <X size={16} /> Cambiar Archivo
                </button>
              </div>
            ) : (
              <div className="flex flex-col items-center">
                <Upload size={48} className="upload-icon" />
                <h3>Arrastra tu CV aquí</h3>
                <p style={{ color: 'var(--text-muted)', margin: '0.5rem 0 1.5rem' }}>o haz clic para explorar archivos (PDF, DOCX)</p>
                <div className="btn btn-secondary">Seleccionar Archivo</div>
              </div>
            )}
          </div>

          {error && (
            <div style={{ marginTop: '1.5rem', padding: '1rem', background: 'rgba(239, 68, 68, 0.1)', color: '#f87171', borderRadius: '10px' }}>
              <AlertTriangle size={18} style={{ display: 'inline', marginRight: '0.5rem', verticalAlign: 'middle' }} />
              {error}
            </div>
          )}

          <div style={{ marginTop: '2rem', textAlign: 'center' }}>
            <button 
              className="btn btn-primary" 
              onClick={analyzeCV} 
              disabled={!file || loading}
              style={{ width: '100%', opacity: (!file || loading) ? 0.7 : 1 }}
            >
              {loading ? (
                <><div className="spinner" style={{ width: '20px', height: '20px', borderWidth: '2px' }}></div> Analizando...</>
              ) : (
                <><Zap size={18} /> Simular ATS</>
              )}
            </button>
          </div>
        </motion.div>
      )}

      <AnimatePresence>
        {result && (
          <motion.div 
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="dashboard-grid"
          >
            {/* Sidebar / Overview */}
            <div className="flex flex-col gap-6">
              <div className="glass-card" style={{ textAlign: 'center' }}>
                <h2 className="section-title justify-center" style={{ borderBottom: 'none' }}>ATS Score</h2>
                <div className="flex justify-center" style={{ marginBottom: '1.5rem' }}>
                  <div className="score-circle" style={{ '--score': result.ats_score.total } as React.CSSProperties}>
                    {result.ats_score.total}
                  </div>
                </div>
                <div style={{ marginBottom: '1rem' }}>
                  {getVerdictBadge(result.simulated_decision.verdict)}
                </div>
                <p style={{ fontSize: '0.9rem', color: 'var(--text-muted)', fontStyle: 'italic' }}>
                  "{result.simulated_decision.recruiter_explanation}"
                </p>

                {result.quality_analysis.positioning && (
                  <div style={{ marginTop: '1.5rem', padding: '1rem', background: 'rgba(255,255,255,0.03)', borderRadius: '10px', border: '1px solid var(--border-glass)' }}>
                    <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '0.25rem' }}>Posicionamiento Estratégico</div>
                    <div style={{ fontWeight: 600, color: result.quality_analysis.is_todologo ? '#ef4444' : '#10b981' }}>
                      {result.quality_analysis.is_todologo ? '⚠️ Todólogo / Sin Foco' : `🎯 ${result.quality_analysis.positioning}`}
                    </div>
                  </div>
                )}
              </div>

              <div className="glass-card">
                <h2 className="section-title"><TrendingUp size={20} /> Desglose</h2>
                <div className="flex flex-col gap-5 mt-4">
                  {breakdownData.map((item, idx) => (
                    <div key={idx} style={{ marginBottom: '0.5rem' }}>
                      <div className="flex justify-between items-center" style={{ marginBottom: '0.35rem', fontSize: '0.9rem' }}>
                        <span style={{ color: 'var(--text-main)', fontWeight: 500 }}>{item.subject}</span>
                        <span style={{ fontWeight: 700, color: item.color }}>{item.score}/100</span>
                      </div>
                      <div style={{ width: '100%', height: '8px', background: 'rgba(255,255,255,0.05)', borderRadius: '4px', overflow: 'hidden', marginBottom: '0.5rem' }}>
                        <motion.div 
                          initial={{ width: 0 }}
                          animate={{ width: `${item.score}%` }}
                          transition={{ duration: 1, delay: 0.2 + idx * 0.1 }}
                          style={{ height: '100%', background: item.color, borderRadius: '4px', boxShadow: `0 0 10px ${item.color}80` }}
                        />
                      </div>
                      <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', fontStyle: 'italic', display: 'flex', alignItems: 'flex-start', gap: '0.35rem', lineHeight: '1.4' }}>
                        <Zap size={14} color={item.color} style={{ flexShrink: 0, marginTop: '2px' }} /> 
                        <span>{getTip(item.subject, item.score)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {(result.market_match.skill_gaps.length > 0 || result.market_match.fulfilled_skills.length > 0) && (
                <div className="glass-card">
                  <h2 className="section-title"><Briefcase size={20} /> Análisis de Skills (Job Match)</h2>
                  <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '1rem', lineHeight: '1.4' }}>
                    Comparamos tus habilidades frente a las requeridas por la industria para roles de <strong>{result.quality_analysis.positioning || 'este perfil'}</strong>. 
                    Incluye las habilidades detectadas para asegurar compatibilidad.
                  </p>
                  <div className="flex flex-col gap-2">
                    {result.market_match.fulfilled_skills?.map((skill, idx) => (
                      <div key={`full-${idx}`} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.9rem', color: 'var(--success)' }}>
                        <CheckCircle size={16} color="var(--success)" style={{ flexShrink: 0 }} /> 
                        <span style={{ textTransform: 'capitalize' }}>{skill}</span>
                      </div>
                    ))}
                    {result.market_match.skill_gaps?.map((skill, idx) => (
                      <div key={`gap-${idx}`} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.9rem', color: 'var(--text-main)' }}>
                        <XCircle size={16} color="var(--warning)" style={{ flexShrink: 0 }} /> 
                        <span style={{ textTransform: 'capitalize' }}>{skill}</span> 
                        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>— Recomendado</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              
              <button className="btn btn-secondary" onClick={clearFile} style={{ width: '100%' }}>
                Analizar Nuevo CV
              </button>
            </div>

            {/* Main Content / Red Flags, Recommendations, Strengths */}
            <div className="flex flex-col gap-6">
              
              {result.quality_analysis.red_flags.length > 0 && (
                <motion.div 
                  initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }}
                  className="glass-card" style={{ border: '1px solid rgba(239, 68, 68, 0.3)' }}
                >
                  <h2 className="section-title" style={{ color: 'var(--danger)', borderBottomColor: 'rgba(239, 68, 68, 0.2)' }}>
                    <AlertTriangle size={24} /> Puntos Críticos (Red Flags)
                  </h2>
                  <div className="flex flex-col gap-3" style={{ marginTop: '1.5rem' }}>
                    {result.quality_analysis.red_flags.map((flag, idx) => (
                      <div key={idx} style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem', background: 'rgba(239, 68, 68, 0.05)', padding: '1rem', borderRadius: '8px', border: '1px solid rgba(239, 68, 68, 0.1)' }}>
                        <XCircle size={20} color="var(--danger)" style={{ flexShrink: 0, marginTop: '2px' }} />
                        <span style={{ color: 'var(--text-dark)' }}>{flag}</span>
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}

              <div className="glass-card">
                <h2 className="section-title text-gradient-primary">
                  <Zap size={24} /> Recomendaciones Accionables
                </h2>
              
              {sortedRecommendations.length === 0 ? (
                <p style={{ color: 'var(--text-muted)' }}>¡Tu CV está en excelente estado! No hay recomendaciones críticas por ahora.</p>
              ) : (
                <div className="flex flex-col gap-4">
                  {sortedRecommendations.map((rec, idx) => (
                    <motion.div 
                      initial={{ opacity: 0, x: 20 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: idx * 0.1 }}
                      key={idx} 
                      className={`rec-item ${rec.priority}`}
                    >
                      <div className="flex justify-between items-center" style={{ marginBottom: '0.5rem' }}>
                        <span className={`badge badge-${rec.priority === 'critical' ? 'danger' : rec.priority === 'high' ? 'warning' : 'info'}`}>
                          {rec.priority.toUpperCase()} - {rec.category}
                        </span>
                        {rec.generated_by === 'groq' && (
                          <span style={{ fontSize: '0.75rem', color: 'var(--primary)' }}>✨ AI Enhanced</span>
                        )}
                      </div>
                      
                      <p style={{ color: 'var(--text-dark)', marginBottom: '1rem', fontSize: '0.95rem' }}>
                        {rec.rationale}
                      </p>

                      <div className="comparison-box">
                        <div className="text-original">
                          "{rec.original_text}"
                        </div>
                        <ArrowRight size={20} color="var(--primary)" />
                        <div className="text-proposed">
                          "{rec.proposed_text}"
                        </div>
                      </div>
                    </motion.div>
                  ))}
                </div>
              )}
              </div>

              {result.strengths && result.strengths.length > 0 && (
                <div className="glass-card">
                  <h2 className="section-title" style={{ color: 'var(--success)' }}>
                    <CheckCircle size={24} color="var(--success)" /> Puntos Fuertes
                  </h2>
                  <div className="flex flex-col gap-3" style={{ marginTop: '1.5rem' }}>
                    {result.strengths.map((strength, idx) => (
                      <div key={idx} style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem', background: 'rgba(16, 185, 129, 0.05)', padding: '1rem', borderRadius: '8px', border: '1px solid rgba(16, 185, 129, 0.1)' }}>
                        <CheckCircle size={20} color="var(--success)" style={{ flexShrink: 0, marginTop: '2px' }} />
                        <span style={{ color: 'var(--text-dark)' }}>{strength}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export default App;
