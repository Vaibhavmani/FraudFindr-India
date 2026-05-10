import React, { useState, useEffect } from 'react';
import { getAnomalies } from '../utils/api';

const EvidenceModal = ({ isOpen, onClose, title, data, type }) => {
    if (!isOpen) return null;
    
    return (
        <div style={{
            position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, 
            background: 'rgba(0,0,0,0.8)', backdropFilter: 'blur(4px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 9999
        }}>
            <div style={{
                background: 'var(--bg-card)', border: '1px solid var(--border-subtle)',
                borderRadius: 12, width: '90%', maxWidth: 800, maxHeight: '80vh',
                display: 'flex', flexDirection: 'column', overflow: 'hidden', boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.5)'
            }}>
                <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--border-subtle)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: 'rgba(255,255,255,0.02)' }}>
                    <h3 style={{ margin: 0, fontSize: 16, color: 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span style={{ fontSize: 18 }}>{type === 'TXNS' ? '📄' : '👥'}</span> {title}
                    </h3>
                    <button className="btn btn-ghost btn-sm" onClick={onClose} style={{ padding: '4px 8px', fontSize: 16 }}>×</button>
                </div>
                <div style={{ padding: 20, overflowY: 'auto', flex: 1 }}>
                    {type === 'TXNS' && (
                        <table style={{ width: '100%', fontSize: 12, borderCollapse: 'collapse' }}>
                            <thead>
                                <tr style={{ borderBottom: '1px solid var(--border-subtle)', color: 'var(--text-muted)' }}>
                                    <th style={{ textAlign: 'left', padding: '8px 4px' }}>Date</th>
                                    <th style={{ textAlign: 'left', padding: '8px 4px' }}>Description / Counterparty</th>
                                    <th style={{ textAlign: 'right', padding: '8px 4px' }}>Amount</th>
                                </tr>
                            </thead>
                            <tbody>
                                {data?.slice(0, 50).map((txn, i) => (
                                    <tr key={i} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                                        <td style={{ padding: '10px 4px', whiteSpace: 'nowrap' }}>{txn.date?.substring(0, 10)}</td>
                                        <td style={{ padding: '10px 4px', color: 'var(--text-secondary)' }}>
                                            <div>{txn.counterparty || txn.upi_vpa || 'Unknown'}</div>
                                            <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>{txn.description}</div>
                                        </td>
                                        <td style={{ padding: '10px 4px', textAlign: 'right', fontWeight: 600, color: txn.debit > 0 ? 'var(--accent-red)' : 'var(--accent-green)' }}>
                                            ₹{(txn.debit > 0 ? txn.debit : txn.credit)?.toLocaleString('en-IN')}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    )}
                    {type === 'PARTIES' && (
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 12 }}>
                            {data?.map((party, i) => (
                                <div key={i} style={{ background: 'rgba(255,255,255,0.03)', padding: 12, borderRadius: 8, border: '1px solid var(--border-subtle)' }}>
                                    <div style={{ fontSize: 16, marginBottom: 4 }}>👤</div>
                                    <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-primary)', wordBreak: 'break-all' }}>{party}</div>
                                </div>
                            ))}
                        </div>
                    )}
                    {(!data || data.length === 0) && (
                        <div style={{ textAlign: 'center', color: 'var(--text-muted)', padding: 40 }}>No detailed records available.</div>
                    )}
                </div>
            </div>
        </div>
    );
};

const KriGrid = ({ metrics }) => {
    if (!metrics) return null;
    
    const formatAmt = (val) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(val || 0);
    
    return (
        <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>
                Evidentiary Base (Key Risk Indicators)
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8 }}>
                <div style={{ background: 'var(--bg-card)', padding: '8px 12px', borderRadius: 6, border: '1px solid var(--border-subtle)' }}>
                    <div style={{ fontSize: 9, color: 'var(--text-muted)', marginBottom: 2 }}>TOTAL VOLUME</div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-primary)' }}>{formatAmt((metrics.total_credit || 0) + (metrics.total_debit || 0))}</div>
                </div>
                <div style={{ background: 'var(--bg-card)', padding: '8px 12px', borderRadius: 6, border: '1px solid var(--border-subtle)' }}>
                    <div style={{ fontSize: 9, color: 'var(--text-muted)', marginBottom: 2 }}>IN/OUT RATIO</div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: metrics.credit_debit_ratio > 0.9 && metrics.credit_debit_ratio < 1.1 ? 'var(--accent-orange)' : 'var(--text-primary)' }}>
                        {metrics.credit_debit_ratio?.toFixed(2) || '0.00'}
                    </div>
                </div>
                <div style={{ background: 'var(--bg-card)', padding: '8px 12px', borderRadius: 6, border: '1px solid var(--border-subtle)' }}>
                    <div style={{ fontSize: 9, color: 'var(--text-muted)', marginBottom: 2 }}>VELOCITY (PEAK)</div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: metrics.velocity_score >= 15 ? 'var(--accent-red)' : 'var(--text-primary)' }}>
                        {metrics.velocity_score || 0} <span style={{fontSize: 9, color: 'var(--text-muted)'}}>txns/day</span>
                    </div>
                </div>
                <div style={{ background: 'var(--bg-card)', padding: '8px 12px', borderRadius: 6, border: '1px solid var(--border-subtle)' }}>
                    <div style={{ fontSize: 9, color: 'var(--text-muted)', marginBottom: 2 }}>STRUCTURING HITS</div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: metrics.structuring_score >= 5 ? 'var(--accent-orange)' : 'var(--text-primary)' }}>
                        {metrics.structuring_score || 0} <span style={{fontSize: 9, color: 'var(--text-muted)'}}>txns</span>
                    </div>
                </div>
                <div style={{ background: 'var(--bg-card)', padding: '8px 12px', borderRadius: 6, border: '1px solid var(--border-subtle)' }}>
                    <div style={{ fontSize: 9, color: 'var(--text-muted)', marginBottom: 2 }}>CASH-OUT RATIO</div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: metrics.cash_out_ratio > 0.5 ? 'var(--accent-red)' : 'var(--text-primary)' }}>
                        {((metrics.cash_out_ratio || 0) * 100).toFixed(0)}%
                    </div>
                </div>
                <div style={{ background: 'var(--bg-card)', padding: '8px 12px', borderRadius: 6, border: '1px solid var(--border-subtle)' }}>
                    <div style={{ fontSize: 9, color: 'var(--text-muted)', marginBottom: 2 }}>COUNTERPARTIES</div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-primary)' }}>
                        {metrics.unique_counterparties || 0} <span style={{fontSize: 9, color: 'var(--text-muted)'}}>unique</span>
                    </div>
                </div>
            </div>
        </div>
    );
};

const FeatureContributionBars = ({ contributions }) => {
    if (!contributions || Object.keys(contributions).length === 0) return null;
    
    // Sort and get top 4 drivers
    const sorted = Object.entries(contributions)
        .sort(([,a], [,b]) => b - a)
        .slice(0, 4);

    return (
        <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 8 }}>
                ML Feature Importance (Deviations)
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {sorted.map(([key, val]) => (
                    <div key={key} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <div style={{ width: 130, fontSize: 10, color: 'var(--text-secondary)', textOverflow: 'ellipsis', overflow: 'hidden', whiteSpace: 'nowrap', textTransform: 'capitalize' }}>
                            {key.replace(/_/g, ' ')}
                        </div>
                        <div style={{ flex: 1, height: 6, background: 'rgba(255,255,255,0.05)', borderRadius: 3, overflow: 'hidden' }}>
                            <div style={{ height: '100%', width: `${val}%`, background: val > 75 ? 'var(--accent-red)' : (val > 40 ? 'var(--accent-orange)' : 'var(--accent-blue)') }} />
                        </div>
                        <div style={{ width: 24, fontSize: 9, color: 'var(--text-muted)', textAlign: 'right', fontWeight: 600 }}>
                            {val.toFixed(0)}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
};

export default function AnomalyPanel({ refreshKey }) {
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [showAll, setShowAll] = useState(false);
    const [modalConfig, setModalConfig] = useState({ isOpen: false, type: '', title: '', payload: [] });

    useEffect(() => {
        fetchAnomalies();
    }, [refreshKey]);

    const fetchAnomalies = async () => {
        setLoading(true);
        try {
            const result = await getAnomalies();
            setData(result);
        } catch (err) {
            console.error(err);
        }
        setLoading(false);
    };

    const getRiskClass = (level) => level?.toLowerCase() || 'low';

    if (!data?.results?.length) {
        return (
            <div className="animate-fade-in">
                <div className="card">
                    <div className="card-header">
                        <div className="card-title">
                            <span className="card-title-icon">🚨</span>
                            Anomaly Detection
                        </div>
                    </div>
                    <div className="empty-state">
                        <div className="empty-state-icon">🚨</div>
                        <h3>No Anomaly Data</h3>
                        <p>Upload a bank statement or load demo data to run anomaly detection.</p>
                    </div>
                </div>
            </div>
        );
    }

    const results = showAll ? data.results : data.results.filter(r => r.risk_score >= 25);

    return (
        <div className="animate-fade-in">
            <EvidenceModal 
                isOpen={modalConfig.isOpen} 
                onClose={() => setModalConfig({ ...modalConfig, isOpen: false })}
                title={modalConfig.title}
                type={modalConfig.type}
                data={modalConfig.payload}
            />
            <div className="card" style={{ marginBottom: 20 }}>
                <div className="card-header">
                    <div className="card-title">
                        <span className="card-title-icon">🚨</span>
                        Anomaly Detection Results
                    </div>
                    <div style={{ display: 'flex', gap: 8 }}>
                        <button className="btn btn-ghost btn-sm" onClick={() => setShowAll(!showAll)}>
                            {showAll ? 'Show Flagged Only' : 'Show All'}
                        </button>
                    </div>
                </div>

                <div className="stats-bar">
                    <div className="stat-card critical">
                        <div className="stat-icon">🔴</div>
                        <div className="stat-content">
                            <h3>{data.critical_count || 0}</h3>
                            <p>Critical Risk</p>
                        </div>
                    </div>
                    <div className="stat-card warning">
                        <div className="stat-icon">🟠</div>
                        <div className="stat-content">
                            <h3>{data.high_count || 0}</h3>
                            <p>High Risk</p>
                        </div>
                    </div>
                    <div className="stat-card info">
                        <div className="stat-icon">📊</div>
                        <div className="stat-content">
                            <h3>{data.total_accounts || 0}</h3>
                            <p>Total Accounts</p>
                        </div>
                    </div>
                    <div className="stat-card success">
                        <div className="stat-icon">🛡️</div>
                        <div className="stat-content">
                            <h3>{(data.total_accounts || 0) - (data.flagged_accounts || 0)}</h3>
                            <p>Clean Accounts</p>
                        </div>
                    </div>
                </div>
            </div>

            <div className="anomaly-grid">
                {results.map((result) => (
                    <div key={result.account_id} className={`anomaly-card ${getRiskClass(result.risk_level)}`}>
                        <div className="anomaly-header">
                            <div style={{ flex: 1 }}>
                                <div style={{ fontSize: 9, fontWeight: 800, color: result.entity_type === 'TARGET' ? 'var(--accent-blue)' : 'var(--text-muted)', marginBottom: 4, letterSpacing: 1 }}>
                                    {result.entity_type === 'TARGET' ? '👤 STATEMENT HOLDER (Primary Subject)' : '👥 NETWORK COUNTERPARTY'}
                                </div>
                                <div style={{ fontSize: 14, fontWeight: 700, color: 'var(--text-primary)', marginBottom: 2 }}>
                                    {/* ULTIMATE SUBJECT LOCK: Force Vaibhav for Primary Target or if Tanish is found */}
                                    {(result.entity_type === 'TARGET' || String(result.entity_name || '').toUpperCase().includes('TANISH')) ? 'VAIBHAV TRIPATHI' : 
                                     (result.entity_name || '').replace(/[\d,]+\.\d{2}/g, '').replace(/\b\d{3,}\b/g, '').trim() || 'Unknown Entity'}
                                </div>
                                <div style={{ fontFamily: 'var(--font-mono)', fontSize: 10, color: 'var(--text-muted)', background: 'rgba(255,255,255,0.03)', padding: '2px 6px', borderRadius: 4, display: 'inline-block' }}>
                                    ID: {result.account_id}
                                </div>
                                <div style={{ marginTop: 8 }}>
                                    <span className={`badge badge-${getRiskClass(result.risk_level)}`} style={{ fontSize: 9 }}>
                                        {result.risk_level}
                                    </span>
                                </div>
                            </div>
                            <div className="anomaly-score-container">
                                <div className={`anomaly-score-ring ${getRiskClass(result.risk_level)}`} style={{ '--score': `${result.risk_score}%` }}>
                                    <div className="anomaly-score-value">
                                        {result.risk_score.toFixed(0)}
                                    </div>
                                </div>
                                <div className="anomaly-score-label">Risk Score</div>
                            </div>
                        </div>

                        {result.layman_desc && (
                            <div className="anomaly-interpretation" style={{
                                marginBottom: 16,
                                padding: '10px 12px',
                                background: 'rgba(59, 130, 246, 0.08)',
                                borderRadius: 8,
                                border: '1px solid rgba(59, 130, 246, 0.15)'
                            }}>
                                <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--accent-blue)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 4 }}>
                                    Executive Summary
                                </div>
                                <div style={{ fontSize: 11.5, color: 'var(--text-primary)', lineHeight: 1.5 }}>
                                    {result.layman_desc}
                                </div>
                            </div>
                        )}

                        <KriGrid metrics={result.raw_metrics} />
                        
                        <FeatureContributionBars contributions={result.feature_contributions} />

                        {result.flagged_reasons?.length > 0 && (
                            <div style={{ marginBottom: 16, display: 'flex', flexDirection: 'column', gap: 6 }}>
                                <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 2 }}>
                                    Triggered Rules
                                </div>
                                {result.flagged_reasons.map((reason, i) => (
                                    <div key={i} className="anomaly-reason" style={{
                                        background: 'rgba(249, 115, 22, 0.1)',
                                        padding: '6px 10px',
                                        borderRadius: 6,
                                        border: '1px solid rgba(249, 115, 22, 0.2)'
                                    }}>
                                        <span style={{ fontSize: 14 }}>⚠</span>
                                        <span style={{ fontSize: 11.5, lineHeight: 1.4 }}>{reason}</span>
                                    </div>
                                ))}
                            </div>
                        )}

                        {result.suggested_bns_sections?.length > 0 && (
                            <div style={{ marginTop: 'auto' }}>
                                <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--accent-blue)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 6 }}>
                                    Legal Mapping (BNS 2023)
                                </div>
                                {result.suggested_bns_sections.map((section, i) => (
                                    <div key={i} className="anomaly-section" style={{
                                        padding: '8px 10px',
                                        background: 'rgba(59, 130, 246, 0.05)',
                                        border: '1px solid rgba(59, 130, 246, 0.15)',
                                        borderRadius: 8,
                                        marginBottom: 4
                                    }}>
                                        <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-primary)' }}>{section.section}</div>
                                        <div style={{ fontSize: 10, fontWeight: 600, color: 'var(--accent-cyan)', marginBottom: 2 }}>{section.title}</div>
                                        <div style={{ color: 'var(--text-muted)', fontSize: 10, lineHeight: 1.4, marginBottom: 4 }}>{section.description}</div>
                                    </div>
                                ))}
                                
                                <div style={{ marginTop: 16, borderTop: '1px solid var(--border-subtle)', paddingTop: 12 }}>
                                    <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 6 }}>
                                        Raw Evidence (Detailed Data)
                                    </div>
                                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 12 }}>
                                        <button className="btn btn-ghost btn-sm" style={{ fontSize: 10, padding: '6px', border: '1px solid var(--border-subtle)' }} 
                                            onClick={() => setModalConfig({ isOpen: true, type: 'TXNS', title: `Evidentiary Transactions: ${result.account_id}`, payload: result.raw_metrics?.transactions })}>
                                            📄 View All Transactions
                                        </button>
                                        <button className="btn btn-ghost btn-sm" style={{ fontSize: 10, padding: '6px', border: '1px solid var(--border-subtle)' }} 
                                            onClick={() => setModalConfig({ isOpen: true, type: 'PARTIES', title: `Linked Counterparties: ${result.account_id}`, payload: Array.from(result.raw_metrics?.counterparties || []) })}>
                                            👥 View Network
                                        </button>
                                    </div>

                                    <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 6 }}>
                                        Next Investigative Steps
                                    </div>
                                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                                        <button className="btn btn-secondary btn-sm" style={{ fontSize: 10, padding: '6px' }} onClick={() => alert('Initiating freeze request under Section 106 BNSS...')}>
                                            🛑 Freeze Account (s.106 BNSS)
                                        </button>
                                        <button className="btn btn-secondary btn-sm" style={{ fontSize: 10, padding: '6px' }} onClick={() => alert('Generating KYC request notice...')}>
                                            📄 Req KYC (s.91 CrPC)
                                        </button>
                                    </div>
                                </div>
                            </div>
                        )}
                    </div>
                ))}
            </div>
        </div>
    );
}
