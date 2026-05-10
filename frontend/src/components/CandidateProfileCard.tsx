import React from 'react';
import { User, MapPin, Mail, Phone, ExternalLink, Briefcase } from 'lucide-react';
import { motion } from 'framer-motion';

export interface ParsedProfile {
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

interface Props {
  profile: ParsedProfile;
}

export const CandidateProfileCard: React.FC<Props> = ({ profile }) => {
  return (
    <motion.div 
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="glass-card"
    >
      <div className="flex justify-between items-start mb-4 border-b border-white/10 pb-4" style={{borderBottom: '1px solid rgba(255,255,255,0.1)', paddingBottom: '1rem', marginBottom: '1rem'}}>
        <div>
          <h2 className="section-title text-gradient-primary" style={{borderBottom: 'none', marginBottom: '0.25rem'}}>
            {profile.full_name || 'Candidato Desconocido'}
          </h2>
          <div className="flex items-center gap-2 mt-2 text-sm text-gray-400" style={{color: 'var(--text-muted)'}}>
            {profile.location && (
              <span style={{display: 'flex', alignItems: 'center', gap: '0.25rem'}}>
                <MapPin size={14} /> {profile.location}
              </span>
            )}
            {profile.email && (
              <span style={{display: 'flex', alignItems: 'center', gap: '0.25rem', marginLeft: '0.5rem'}}>
                <Mail size={14} /> {profile.email}
              </span>
            )}
            {profile.phone && (
              <span style={{display: 'flex', alignItems: 'center', gap: '0.25rem', marginLeft: '0.5rem'}}>
                <Phone size={14} /> {profile.phone}
              </span>
            )}
          </div>
        </div>
        <div style={{display: 'flex', gap: '0.5rem'}}>
          {profile.linkedin_url && (
            <a href={profile.linkedin_url} target="_blank" rel="noopener noreferrer" style={{padding: '0.5rem', borderRadius: '50%', background: 'rgba(255,255,255,0.05)'}}>
              <ExternalLink size={18} style={{color: '#3b82f6'}} />
            </a>
          )}
          {profile.github_url && (
            <a href={profile.github_url} target="_blank" rel="noopener noreferrer" style={{padding: '0.5rem', borderRadius: '50%', background: 'rgba(255,255,255,0.05)'}}>
              <ExternalLink size={18} style={{color: '#d1d5db'}} />
            </a>
          )}
          {profile.portfolio_url && (
            <a href={profile.portfolio_url} target="_blank" rel="noopener noreferrer" style={{padding: '0.5rem', borderRadius: '50%', background: 'rgba(255,255,255,0.05)'}}>
              <ExternalLink size={18} style={{color: '#10b981'}} />
            </a>
          )}
        </div>
      </div>

      <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1.5rem'}}>
        <div style={{background: 'rgba(255,255,255,0.05)', borderRadius: '8px', padding: '0.75rem', border: '1px solid rgba(255,255,255,0.05)'}}>
          <div style={{fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.25rem', textTransform: 'uppercase', letterSpacing: '0.05em', display: 'flex', alignItems: 'center', gap: '0.25rem'}}>
            <Briefcase size={12} /> Rol Detectado
          </div>
          <div style={{fontWeight: 600, color: 'rgba(255,255,255,0.9)'}}>
            {profile.detected_role || 'No especificado'}
          </div>
        </div>
        <div style={{background: 'rgba(255,255,255,0.05)', borderRadius: '8px', padding: '0.75rem', border: '1px solid rgba(255,255,255,0.05)'}}>
          <div style={{fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.25rem', textTransform: 'uppercase', letterSpacing: '0.05em', display: 'flex', alignItems: 'center', gap: '0.25rem'}}>
            <User size={12} /> Nivel (Seniority)
          </div>
          <div style={{fontWeight: 600, color: 'rgba(255,255,255,0.9)', textTransform: 'capitalize'}}>
            {profile.seniority_estimate || 'Desconocido'}
          </div>
        </div>
      </div>

      <div>
        <div style={{fontSize: '0.875rem', color: 'var(--text-muted)', marginBottom: '0.5rem', fontWeight: 500}}>
          Habilidades Extraídas ({profile.skills?.length || 0})
        </div>
        <div style={{display: 'flex', flexWrap: 'wrap', gap: '0.5rem'}}>
          {profile.skills?.slice(0, 15).map((skill, idx) => (
            <span key={idx} style={{padding: '0.25rem 0.5rem', fontSize: '0.75rem', borderRadius: '4px', background: 'rgba(59, 130, 246, 0.1)', color: '#93c5fd', border: '1px solid rgba(59, 130, 246, 0.2)'}}>
              {skill}
            </span>
          ))}
          {profile.skills && profile.skills.length > 15 && (
            <span style={{padding: '0.25rem 0.5rem', fontSize: '0.75rem', borderRadius: '4px', background: 'rgba(107, 114, 128, 0.1)', color: '#9ca3af', border: '1px solid rgba(107, 114, 128, 0.2)'}}>
              +{profile.skills.length - 15} más
            </span>
          )}
        </div>
      </div>
    </motion.div>
  );
};
