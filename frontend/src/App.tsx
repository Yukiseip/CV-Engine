import React, { useState, useRef, useEffect, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Target, Briefcase, CheckCircle2,
  AlertTriangle, Sparkles, ChevronRight, Activity, Network, Globe, GitBranch, Link2, ThumbsUp, AlertOctagon, HeartHandshake, Eye
} from 'lucide-react';
import './index.css';

// ─── Interfaces ─────────────────────────────────────────────────────────────
interface CVAssessment {
  ats_score: { total: number; breakdown: { keyword_match: number; experience_years: number; structure_quality: number; readability: number; } };
  simulated_decision: { verdict: string; confidence: number; recruiter_explanation: string };
  quality_analysis: { red_flags: string[]; coherence_score: number; positioning?: string; is_todologo?: boolean };
  strengths: string[];
  recommendations: Array<{
    category: string; priority: string;
    original_text: string; proposed_text: string;
    rationale: string; generated_by?: string;
  }>;
  market_match: {
    top_matching_roles: Array<{ job_title: string; match_percent: number }>;
    fulfilled_skills: string[];
  };
}

interface ParsedProfile {
  full_name?: string;
  email?: string;
  phone?: string;
  location?: string;
  linkedin_url?: string;
  github_url?: string;
  portfolio_url?: string;
  detected_role?: string;
  seniority_estimate?: string;
  skills: string[];
}

interface AssessmentResponse {
  assessment: CVAssessment;
  parsed_profile: ParsedProfile;
}

// ─── Constants ──────────────────────────────────────────────────────────────
const ROLES = [
  { id: 'backend', label: 'Software Engineer, Backend' },
  { id: 'frontend', label: 'Software Engineer, Frontend' },
  { id: 'data_engineer', label: 'Data Engineer' },
  { id: 'data_scientist', label: 'Data Scientist' },
  { id: 'devops', label: 'DevOps / SRE' },
  { id: 'mobile', label: 'Mobile Developer' },
];

const LOG_MESSAGES = [
  "Analizando la estructura base del documento...",
  "Extrayendo entidades y mapeando habilidades...",
  "Simulando filtros de sistemas ATS empresariales...",
  "Comparando tu perfil con el mercado actual...",
  "Detectando posibles banderas rojas e inconsistencias...",
  "Sintetizando conclusiones como un reclutador Senior...",
  "Reporte de inteligencia generado."
];

// ─── Sub-Components ─────────────────────────────────────────────────────────

function MiniMetric({ label, value, colorClass }: { label: string, value: number, colorClass: string }) {
  return (
    <div className="flex flex-col gap-1.5 flex-1 min-w-[100px]">
      <div className="flex justify-between items-end">
        <span className="text-[10px] text-gray-400 font-medium tracking-wide uppercase">{label}</span>
        <span className="text-xs font-semibold text-gray-200">{Math.round(value)}%</span>
      </div>
      <div className="h-1.5 w-full bg-[#232326] rounded-full overflow-hidden">
        <motion.div className={`h-full rounded-full ${colorClass}`} initial={{ width: 0 }} animate={{ width: `${value}%` }} transition={{ duration: 1, ease: "easeOut" }} />
      </div>
    </div>
  );
}

function ExpandableAgentCard({ 
  title, mission, icon: Icon, color, delay, confidence, summary, reasoning, children 
}: { 
  title: string, mission: string, icon: any, color: string, delay: number, confidence: number, summary: string, reasoning: string, children?: React.ReactNode 
}) {
  const [expanded, setExpanded] = useState(false);
  const colorMap: Record<string, { bg: string, text: string, border: string }> = {
    indigo: { bg: 'bg-indigo/10', text: 'text-indigo', border: 'border-indigo/20' },
    emerald: { bg: 'bg-emerald/10', text: 'text-emerald', border: 'border-emerald/20' },
    amber: { bg: 'bg-amber/10', text: 'text-amber', border: 'border-amber/20' },
    cyan: { bg: 'bg-cyan/10', text: 'text-cyan', border: 'border-cyan/20' },
  };
  const theme = colorMap[color] || colorMap.indigo;

  return (
    <motion.div 
      initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay }}
      className={`surface-panel p-5 flex flex-col cursor-pointer hover:border-gray-500 transition-all shadow-md hover:shadow-lg ${expanded ? 'col-span-1 md:col-span-2' : ''}`}
      onClick={() => setExpanded(!expanded)}
    >
      <div className="flex items-center gap-3 mb-2">
        <div className={`p-2 rounded-xl ${theme.bg} ${theme.border} border`}><Icon size={18} className={theme.text} /></div>
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-semibold text-gray-100">{title}</h3>
            <span className={`px-1.5 py-0.5 rounded text-[8px] font-bold ${theme.bg} ${theme.text} border ${theme.border}`}>{confidence}% CONF</span>
          </div>
          <span className="text-[10px] text-gray-500 uppercase tracking-wider font-medium">{mission}</span>
        </div>
      </div>
      
      <p className="text-sm text-gray-300 leading-relaxed mb-4 mt-2 font-light">{summary}</p>
      
      <AnimatePresence>
        {expanded && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden border-t border-[#232326] pt-4 mt-auto">
            <h4 className="text-xs text-gray-400 font-semibold mb-2 flex items-center gap-1.5"><Eye size={14}/> Lógica del Agente</h4>
            <p className="text-xs text-gray-400 leading-relaxed mb-4">{reasoning}</p>
            {children}
          </motion.div>
        )}
      </AnimatePresence>
      
      {!expanded && <div className="mt-auto flex justify-end"><ChevronRight size={14} className="text-gray-600" /></div>}
    </motion.div>
  );
}

// ─── Main App ───────────────────────────────────────────────────────────────
export default function App() {
  const [file, setFile] = useState<File | null>(null);
  const [role, setRole] = useState('backend');
  const [status, setStatus] = useState<'idle'|'processing'|'done'>('idle');
  const [logIndex, setLogIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AssessmentResponse | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const clearAll = () => { setFile(null); setResult(null); setError(null); setStatus('idle'); setLogIndex(0); };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (e.dataTransfer.files?.[0]) setFile(e.dataTransfer.files[0]);
  };

  useEffect(() => {
    if (status === 'processing') {
      const interval = setInterval(() => setLogIndex(prev => (prev < LOG_MESSAGES.length - 1 ? prev + 1 : prev)), 1000);
      return () => clearInterval(interval);
    }
  }, [status]);

  const executePipeline = async () => {
    if (!file) return;
    setError(null); setResult(null); setStatus('processing'); setLogIndex(0);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('role_category', role);

      const res = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/api/v1/assess/quick`, { method: 'POST', body: fd });
      if (!res.ok) throw new Error(`Error en el servidor: ${res.statusText}`);
      const data = await res.json();
      setResult(data);
      setStatus('done');
    } catch (err: any) {
      setError(err.message || 'Ocurrió un error leyendo el documento. Asegúrate de que es un PDF/DOCX válido.');
      setStatus('idle');
    }
  };

  const sortedRecs = useMemo(() => {
    if (!result) return [];
    const w: Record<string, number> = { critical: 4, high: 3, medium: 2, low: 1 };
    return [...result.assessment.recommendations].sort((a, b) => (w[b.priority.toLowerCase()] || 0) - (w[a.priority.toLowerCase()] || 0));
  }, [result]);

  const atsScore = result?.assessment.ats_score.total || 0;
  const isHighMatch = atsScore >= 80;

  return (
    <div className="mesh-bg min-h-screen pb-16">
      <div className="max-w-[1400px] mx-auto p-4 sm:p-8 relative z-10">
        
        {/* Header */}
        <header className="flex flex-col sm:flex-row justify-between items-center py-4 mb-8 border-b border-[#232326]">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-500 to-indigo-700 text-white flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <Network className="w-5 h-5" />
            </div>
            <h1 className="text-xl font-bold tracking-tight text-white">Yukisei<span className="font-light text-gray-400">Engine</span></h1>
          </div>
        </header>

        {/* Upload Area */}
        {!result && status === 'idle' && (
          <motion.div initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} className="max-w-2xl mx-auto mt-24">
            <div className="surface-panel p-10 md:p-14 text-center">
              <div className="w-20 h-20 rounded-full bg-indigo-500/10 flex items-center justify-center mx-auto mb-6 shadow-inner border border-indigo-500/20">
                <Target className="text-indigo-400 w-10 h-10" />
              </div>
              <h2 className="text-3xl font-bold mb-3 text-white tracking-tight">Evaluación de Talento AI</h2>
              <p className="text-gray-400 mb-10 text-sm font-light">Sube un currículum para que nuestros agentes analicen su estructura, alineación con el mercado y calidad narrativa.</p>
              
              <div className="mb-6 text-left">
                <label className="block text-xs font-semibold uppercase tracking-wider text-gray-500 mb-2">Puesto Objetivo</label>
                <select className="w-full bg-[#0D0D0F] border border-[#232326] rounded-xl text-gray-200 text-sm p-4 focus:outline-none focus:border-indigo-500 transition-colors cursor-pointer" value={role} onChange={e => setRole(e.target.value)}>
                  {ROLES.map(r => <option key={r.id} value={r.id}>{r.label}</option>)}
                </select>
              </div>

              <div className="relative border-2 border-dashed border-[#3f3f46] rounded-2xl p-12 text-center cursor-pointer hover:bg-[#1f1f22] transition-all group" onClick={() => fileInputRef.current?.click()} onDragOver={handleDrop}>
                <input ref={fileInputRef} type="file" accept=".pdf,.docx" className="hidden" onChange={e => e.target.files?.[0] && setFile(e.target.files[0])} />
                <h3 className="text-base font-semibold text-gray-200 mb-1">{file ? file.name : "Explora o arrastra tu documento"}</h3>
                <p className="text-xs text-gray-500">{file ? `${(file.size/1024/1024).toFixed(2)} MB` : 'Soporta PDF o DOCX'}</p>
              </div>

              {error && <div className="mt-4 p-4 rounded-xl bg-red-500/10 border border-red-500/20 flex items-center gap-3 text-red-400 text-sm font-medium text-left"><AlertTriangle size={16} className="shrink-0" /> <p>{error}</p></div>}

              <button className={`mt-8 w-full py-4 rounded-xl text-sm font-semibold transition-all ${file ? 'bg-indigo-600 text-white hover:bg-indigo-500 shadow-lg shadow-indigo-600/20' : 'bg-[#232326] text-gray-500 cursor-not-allowed'}`} onClick={executePipeline} disabled={!file}>
                Comenzar Análisis
              </button>
            </div>
          </motion.div>
        )}

        {/* Processing State */}
        {status === 'processing' && (
          <div className="max-w-2xl mx-auto mt-32 text-center">
            <div className="w-32 h-32 mx-auto relative flex items-center justify-center mb-8">
              <motion.div className="absolute inset-0 rounded-full border-2 border-indigo-500/30 border-t-indigo-500" animate={{ rotate: 360 }} transition={{ duration: 1.2, repeat: Infinity, ease: "linear" }} />
              <motion.div className="absolute inset-4 rounded-full border-2 border-emerald-500/20 border-b-emerald-500" animate={{ rotate: -360 }} transition={{ duration: 2, repeat: Infinity, ease: "linear" }} />
              <HeartHandshake className="text-indigo-400 w-10 h-10 opacity-70" />
            </div>
            <h2 className="text-3xl font-bold mb-4 text-white tracking-tight">El Orquestador está trabajando...</h2>
            <div className="h-6 overflow-hidden relative">
              <AnimatePresence mode="popLayout">
                <motion.p key={logIndex} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -20 }} className="text-base text-gray-400 font-light">
                  {LOG_MESSAGES[logIndex]}
                </motion.p>
              </AnimatePresence>
            </div>
          </div>
        )}

        {/* Dashboard */}
        {status === 'done' && result && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            
            {/* Sidebar Profile */}
            <motion.div initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} className="lg:col-span-3 surface-panel p-8 sticky top-8 flex flex-col gap-6">
              <div className="text-center">
                <div className={`w-28 h-28 mx-auto rounded-full bg-[#1A1A1E] border-[3px] flex items-center justify-center text-3xl font-bold text-gray-100 mb-4 shadow-xl ${isHighMatch ? 'border-emerald-500/50 shadow-emerald-500/20' : 'border-amber-500/50 shadow-amber-500/20'}`}>
                  {(result.parsed_profile.full_name || 'UC').substring(0, 2).toUpperCase()}
                </div>
                <h2 className="text-xl font-bold text-white tracking-tight leading-tight">{result.parsed_profile.full_name || 'Candidato Desconocido'}</h2>
                <p className="text-sm text-gray-400 mt-2 font-medium">{result.parsed_profile.detected_role || 'Perfil General'}</p>
                <p className="text-xs text-gray-500 mt-1">{result.parsed_profile.seniority_estimate || 'Nivel intermedio'}</p>
              </div>

              {/* Social Links */}
              <div className="flex justify-center gap-3">
                {result.parsed_profile.github_url ? (
                  <a href={result.parsed_profile.github_url} target="_blank" rel="noreferrer"
                    className="p-3 rounded-xl bg-[#232326] hover:bg-gray-700 hover:text-white text-gray-300 transition-colors flex items-center gap-1.5 text-xs font-medium"
                    title={result.parsed_profile.github_url}>
                    <GitBranch size={16} /> <span className="hidden sm:block">GitHub</span>
                  </a>
                ) : (
                  <div className="p-3 rounded-xl bg-[#232326]/40 text-gray-600 cursor-not-allowed" title="GitHub no detectado en el CV">
                    <GitBranch size={16} />
                  </div>
                )}

                {result.parsed_profile.linkedin_url ? (
                  <a href={result.parsed_profile.linkedin_url} target="_blank" rel="noreferrer"
                    className="p-3 rounded-xl bg-[#232326] hover:bg-blue-700 hover:text-white text-gray-300 transition-colors flex items-center gap-1.5 text-xs font-medium"
                    title={result.parsed_profile.linkedin_url}>
                    <Link2 size={16} /> <span className="hidden sm:block">LinkedIn</span>
                  </a>
                ) : (
                  <div className="p-3 rounded-xl bg-[#232326]/40 text-gray-600 cursor-not-allowed" title="LinkedIn no detectado en el CV">
                    <Link2 size={16} />
                  </div>
                )}

                {result.parsed_profile.portfolio_url ? (
                  <a href={result.parsed_profile.portfolio_url} target="_blank" rel="noreferrer"
                    className="p-3 rounded-xl bg-[#232326] hover:bg-emerald-700 hover:text-white text-gray-300 transition-colors flex items-center gap-1.5 text-xs font-medium"
                    title={result.parsed_profile.portfolio_url}>
                    <Globe size={16} /> <span className="hidden sm:block">Web</span>
                  </a>
                ) : (
                  <div className="p-3 rounded-xl bg-[#232326]/40 text-gray-600 cursor-not-allowed" title="Portafolio no detectado en el CV">
                    <Globe size={16} />
                  </div>
                )}
              </div>

              <div className="border-t border-[#232326] pt-6">
                <span className="text-[10px] font-bold text-gray-500 uppercase tracking-widest mb-4 block text-center">Habilidades Clave</span>
                <div className="flex flex-wrap gap-2 justify-center">
                  {result.parsed_profile.skills.slice(0, 12).map((skill, i) => (
                    <motion.span key={i} whileHover={{ scale: 1.05, backgroundColor: '#4338CA', color: '#fff', borderColor: '#4338CA' }} className="px-2.5 py-1 bg-[#1A1A1E] border border-[#2A2A2E] rounded-md text-[11px] font-medium text-gray-300 cursor-default transition-colors">
                      {skill}
                    </motion.span>
                  ))}
                </div>
              </div>
              <button onClick={clearAll} className="mt-4 w-full py-3 rounded-xl border border-[#2A2A2E] text-xs font-semibold text-gray-400 hover:text-white hover:bg-[#2A2A2E] transition-all">Analizar otro CV</button>
            </motion.div>

            {/* Central Area */}
            <div className="lg:col-span-9 flex flex-col gap-8">
              
              {/* Executive Summary */}
              <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }} className="surface-panel p-8 md:p-10">
                <div className="flex flex-col lg:flex-row items-center lg:items-start gap-10">
                  <div className="relative w-48 h-48 flex-shrink-0 flex items-center justify-center">
                    <svg className="absolute inset-0 w-full h-full transform -rotate-90">
                      <circle cx="96" cy="96" r="90" stroke="#232326" strokeWidth="10" fill="none" />
                      <motion.circle cx="96" cy="96" r="90" stroke="currentColor" strokeWidth="10" fill="none" strokeDasharray="565" className={isHighMatch ? 'text-emerald-500' : 'text-amber-500'} initial={{ strokeDashoffset: 565 }} animate={{ strokeDashoffset: 565 - (565 * atsScore) / 100 }} transition={{ duration: 1.5, ease: "easeOut", delay: 0.5 }} strokeLinecap="round" />
                    </svg>
                    <div className="flex flex-col items-center">
                      <span className="text-6xl font-black tracking-tighter text-white">{atsScore}</span>
                      <span className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mt-1">Puntuación</span>
                    </div>
                  </div>
                  
                  <div className="flex-1 w-full text-center lg:text-left">
                    <div className="mb-8 border-b border-[#232326] pb-6">
                      <div className="flex flex-col sm:flex-row justify-between items-center lg:items-start gap-4 mb-3">
                        <h3 className="text-2xl font-bold text-white tracking-tight">Veredicto Ejecutivo</h3>
                        <span className={`px-4 py-1.5 rounded-lg text-xs font-black uppercase tracking-wider ${isHighMatch ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-amber-500/10 text-amber-400 border border-amber-500/20'}`}>
                          {result.assessment.simulated_decision.verdict}
                        </span>
                      </div>
                      <p className="text-sm text-gray-300 leading-relaxed font-light">{result.assessment.simulated_decision.recruiter_explanation}</p>
                    </div>
                    
                    <div className="flex flex-wrap gap-6">
                      <MiniMetric label="Formato ATS" value={result.assessment.ats_score.breakdown.structure_quality} colorClass="bg-indigo-500" />
                      <MiniMetric label="Años Exp." value={result.assessment.ats_score.breakdown.experience_years} colorClass="bg-emerald-500" />
                      <MiniMetric label="Keywords" value={result.assessment.ats_score.breakdown.keyword_match} colorClass="bg-cyan-500" />
                      <MiniMetric label="Consistencia" value={result.assessment.quality_analysis.coherence_score * 100} colorClass="bg-amber-500" />
                    </div>
                  </div>
                </div>
              </motion.div>

              {/* Strengths & Vulnerabilities */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3 }} className="surface-panel p-6 border-t-4 border-t-emerald-500/80">
                  <h3 className="text-lg font-bold text-white flex items-center gap-2 mb-4"><ThumbsUp size={18} className="text-emerald-500" /> Puntos Fuertes</h3>
                  {result.assessment.strengths.length > 0 ? (
                    <ul className="space-y-3">
                      {result.assessment.strengths.map((str, i) => (
                        <li key={i} className="text-sm text-gray-300 font-light flex items-start gap-2">
                          <CheckCircle2 size={16} className="text-emerald-500 shrink-0 mt-0.5" /> <span>{str}</span>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="text-sm text-gray-500 font-light">No se detectaron fortalezas notables.</p>}
                </motion.div>

                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.4 }} className="surface-panel p-6 border-t-4 border-t-red-500/80">
                  <h3 className="text-lg font-bold text-white flex items-center gap-2 mb-4"><AlertOctagon size={18} className="text-red-500" /> Riesgos Críticos</h3>
                  {result.assessment.quality_analysis.red_flags.length > 0 ? (
                    <ul className="space-y-3">
                      {result.assessment.quality_analysis.red_flags.map((flag, i) => (
                        <li key={i} className="text-sm text-gray-300 font-light flex items-start gap-2">
                          <AlertTriangle size={16} className="text-red-500 shrink-0 mt-0.5" /> <span>{flag}</span>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="text-sm text-gray-500 font-light">No se detectaron banderas rojas ni inconsistencias graves. Excelente integridad.</p>}
                </motion.div>
              </div>

              {/* Agent Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <ExpandableAgentCard 
                  title="Agente ATS" mission="Garantiza compatibilidad con filtros robóticos." icon={Target} color="indigo" delay={0.5} confidence={95}
                  summary={`El formato de tu CV fue analizado simulando un software ATS. Tu legibilidad es del ${result.assessment.ats_score.breakdown.readability}%.`}
                  reasoning="Revisamos que tus secciones tengan nombres estándar (Experiencia, Educación) y que los textos sean fácilmente extraíbles sin tablas ni gráficos complejos que rompan el sistema."
                />
                <ExpandableAgentCard 
                  title="Agente de Mercado (RAG)" mission="Te compara con vacantes reales de la industria." icon={Briefcase} color="cyan" delay={0.6} confidence={88}
                  summary={`Tras cruzar tus datos, el rol que más hace 'match' contigo es ${result.assessment.market_match.top_matching_roles[0]?.job_title || 'Generalista'}.`}
                  reasoning="Comparamos tus habilidades (usando búsqueda vectorial semántica) contra miles de descripciones de puestos actuales para determinar a qué rol te asemejas más según el mercado."
                />
                <ExpandableAgentCard 
                  title="Agente Crítico" mission="Busca red flags e inconsistencias." icon={AlertOctagon} color="amber" delay={0.7} confidence={92}
                  summary={result.assessment.quality_analysis.red_flags.length === 0 ? "No detectó grandes anomalías semánticas." : `Detectó ${result.assessment.quality_analysis.red_flags.length} posibles anomalías.`}
                  reasoning="El Critic evalúa la coherencia narrativa de tu carrera. Revisa si tus años de experiencia concuerdan con el nivel de las habilidades declaradas para evitar inflaciones."
                />
                <ExpandableAgentCard 
                  title="Agente Reclutador" mission="Sintetiza directrices de mejora finales." icon={HeartHandshake} color="emerald" delay={0.8} confidence={98}
                  summary={`Generó ${result.assessment.recommendations.length} directrices estratégicas de optimización.`}
                  reasoning="Actúa como el nodo final (Orquestador). Toma los inputs del ATS, RAG y Critic para redactar recomendaciones accionables que impacten directamente en tu contratación."
                />
              </div>

              {/* Optimizations */}
              {sortedRecs.length > 0 && (
                <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.7 }} className="surface-panel p-8">
                  <div className="mb-8">
                    <h3 className="text-xl font-bold text-white tracking-tight flex items-center gap-2 mb-2">
                      <Sparkles size={20} className="text-indigo-400" /> Mejoras Priorizadas
                    </h3>
                    <p className="text-sm text-gray-400 font-light">Sugerencias estructuradas desde la más crítica hasta detalles menores para elevar tu perfil.</p>
                  </div>
                  
                  <div className="space-y-6">
                    {sortedRecs.map((rec, i) => (
                      <div key={i} className="pb-6 border-b border-[#232326] last:border-0 last:pb-0">
                        <div className="flex items-center gap-3 mb-3">
                          <span className={`px-2.5 py-1 rounded-md text-[10px] font-black uppercase tracking-widest ${
                            rec.priority.toLowerCase() === 'critical' ? 'bg-red-500/10 text-red-400 border border-red-500/20' :
                            rec.priority.toLowerCase() === 'high' ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' :
                            rec.priority.toLowerCase() === 'medium' ? 'bg-indigo-500/10 text-indigo-400 border border-indigo-500/20' :
                            'bg-gray-800 text-gray-300 border border-gray-600'
                          }`}>
                            {rec.priority}
                          </span>
                          <span className="text-xs font-bold text-gray-300 uppercase tracking-wider">{rec.category}</span>
                        </div>
                        
                        <p className="text-sm text-gray-300 mb-5 leading-relaxed font-light">{rec.rationale}</p>
                        
                        {rec.original_text && rec.proposed_text && (
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            <div className="p-5 rounded-2xl bg-red-500/5 border border-red-500/10 relative">
                              <span className="text-[10px] font-bold text-red-400/80 uppercase tracking-widest mb-3 block">Texto Actual</span>
                              <p className="text-sm text-red-200/80 line-through decoration-red-500/30 font-light">{rec.original_text}</p>
                            </div>
                            <div className="p-5 rounded-2xl bg-emerald-500/5 border border-emerald-500/10 relative overflow-hidden">
                              {rec.generated_by === 'groq' && <span className="absolute top-4 right-4 text-[9px] font-black bg-emerald-500/20 text-emerald-400 px-2 py-1 rounded">AI</span>}
                              <span className="text-[10px] font-bold text-emerald-500 uppercase tracking-widest mb-3 block">Propuesta Sugerida</span>
                              <p className="text-sm text-emerald-100/90 font-medium">{rec.proposed_text}</p>
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}

            </div>
          </div>
        )}
      </div>

      <AnimatePresence>
        {status === 'done' && (
          <motion.div initial={{ y: 50, opacity: 0 }} animate={{ y: 0, opacity: 1 }} className="fixed bottom-0 left-0 right-0 h-10 bg-[#0D0D0F]/90 backdrop-blur-md border-t border-[#232326] flex items-center justify-between px-6 z-50">
            <div className="flex items-center gap-4 text-[9px] font-bold text-gray-500 uppercase tracking-widest">
              <span>DAG.Trace</span>
              <div className="hidden md:flex items-center gap-1.5">
                <span className="text-indigo-400">Parser</span> <ChevronRight size={10} className="text-[#3f3f46]" />
                <span className="text-indigo-400">ATS</span> <ChevronRight size={10} className="text-[#3f3f46]" />
                <span className="text-cyan-400">RAG</span> <ChevronRight size={10} className="text-[#3f3f46]" />
                <span className="text-amber-400">Critic</span> <ChevronRight size={10} className="text-[#3f3f46]" />
                <span className="text-emerald-400">Recruiter</span>
              </div>
            </div>
            <div className="flex items-center gap-3 text-[9px] font-bold text-gray-500 uppercase tracking-widest">
              <span className="flex items-center gap-1 text-emerald-500"><Activity size={10} /> Completado</span>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
