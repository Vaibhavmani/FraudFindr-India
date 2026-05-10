import { getStats, loadDemoData, resetSession } from '../utils/api';
import AIInsightsPanel from './AIInsightsPanel';
import React, { useState, useEffect } from 'react';

export default function Dashboard({ refreshKey, stats: initialStats, onNavigate, onDataLoaded, onReset }) {
    const [stats, setStats] = useState(initialStats);
    const [loading, setLoading] = useState(false);

    useEffect(() => {
        if (initialStats) {
            setStats(initialStats);
        } else {
            fetchStats();
        }
    }, [refreshKey, initialStats]);

    const fetchStats = async () => {
        try {
            const data = await getStats();
            setStats(data);
        } catch (err) {
            console.error(err);
        }
    };

    const handleQuickLoad = async (bank) => {
        setLoading(true);
        try {
            await loadDemoData(bank, 8, 250, 0.2);
            onDataLoaded && onDataLoaded();
            fetchStats();
        } catch (err) {
            console.error(err);
        }
        setLoading(false);
    };

    if (!stats?.data_loaded) {
        return (
            <div className="animate-fade-in">
                <div style={{ textAlign: 'center', padding: '60px 20px' }}>
                    <div style={{ fontSize: 72, marginBottom: 20 }}>🔍</div>
                    <h2 style={{ fontSize: 28, fontWeight: 800, marginBottom: 8, background: 'linear-gradient(135deg, var(--accent-blue), var(--accent-cyan))', WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' }}>
                        FraudFindr India
                    </h2>
                    <p style={{ fontSize: 16, color: 'var(--text-secondary)', maxWidth: 500, margin: '0 auto 32px' }}>
                        Graph-based financial fraud investigation tool for Indian Law Enforcement Agencies
                    </p>
                    <div style={{ display: 'flex', gap: 12, justifyContent: 'center', flexWrap: 'wrap' }}>
                        <button className="btn btn-primary btn-lg" onClick={() => handleQuickLoad('SBI')} disabled={loading}>
                            🏦 Quick Start — SBI Demo
                        </button>
                        <button className="btn btn-primary btn-lg" onClick={() => handleQuickLoad('HDFC')} disabled={loading}>
                            🏦 Quick Start — HDFC Demo
                        </button>
                        <button className="btn btn-ghost btn-lg" onClick={() => onNavigate('upload')}>
                            📤 Upload Statement
                        </button>
                        <button
                            className="btn btn-ghost btn-lg"
                            onClick={onReset}
                            style={{ color: '#ff4d4f', border: '1px solid rgba(255,77,79,0.3)', background: 'rgba(255,107,107,0.05)' }}
                            title="Hard Reset: Clears all server data and refreshes the browser page for a fresh case"
                        >
                            🔄 Clear Case & Start Fresh
                        </button>
                    </div>
                    <div style={{ marginTop: 40, display: 'flex', gap: 32, justifyContent: 'center', flexWrap: 'wrap' }}>
                        {[
                            { icon: '📱', title: 'UPI-Native', desc: 'Understands VPA, UTR, RRNO' },
                            { icon: '🕸️', title: 'Graph Analysis', desc: 'Multi-hop fund trail mapping' },
                            { icon: '🤖', title: 'ML Detection', desc: 'Isolation Forest anomaly scoring' },
                            { icon: '⚖️', title: 'BNS Compliant', desc: 'FIR-ready with SHA-256 hashing' },
                        ].map(f => (
                            <div key={f.title} style={{ textAlign: 'center', maxWidth: 140 }}>
                                <div style={{ fontSize: 36, marginBottom: 8 }}>{f.icon}</div>
                                <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 4 }}>{f.title}</div>
                                <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{f.desc}</div>
                            </div>
                        ))}
                    </div>
                </div>
            </div>
        );
    }

    const riskDist = stats.risk_distribution || {};

    return (
        <div className="animate-fade-in">
            <div style={{ marginBottom: 24, display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                    <h2 style={{ fontSize: 20, fontWeight: 700 }}>Investigation Dashboard</h2>
                    {stats.uploaded_files?.length > 1 && (
                        <span className="badge badge-imps" style={{ borderRadius: 4, fontSize: 9 }}>📂 CONSOLIDATED EVIDENCE</span>
                    )}
                </div>
                <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 4 }}>
                    Bank: {stats.bank_format} • {stats.total_transactions} transactions across {stats.total_accounts} accounts
                </p>
                {stats.server_timestamp && (
                    <p style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>
                        Engine Version: {stats.engine_version} • System Time: {stats.server_timestamp}
                    </p>
                )}
                </div>
            </div>

            <div className="stats-bar">
                <div className="stat-card info" onClick={() => onNavigate('transactions')} style={{ cursor: 'pointer' }}>
                    <div className="stat-icon">💳</div>
                    <div className="stat-content">
                        <h3>{stats.total_transactions}</h3>
                        <p>Total Transactions</p>
                    </div>
                </div>
                <div className="stat-card warning">
                    <div className="stat-icon">💰</div>
                    <div className="stat-content">
                        <h3>₹{(stats.total_amount || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}</h3>
                        <p>Total Volume</p>
                    </div>
                </div>
                <div className="stat-card" style={{ borderLeft: '3px solid var(--accent-orange)' }}>
                    <div className="stat-icon">🧱</div>
                    <div className="stat-content">
                        <h3>{stats.structuring_count || 0}</h3>
                        <p>Structuring Alerts</p>
                    </div>
                </div>
                <div className="stat-card critical" onClick={() => onNavigate('anomalies')} style={{ cursor: 'pointer' }}>
                    <div className="stat-icon">🚨</div>
                    <div className="stat-content">
                        <h3>{stats.flagged_accounts}</h3>
                        <p>Flagged Accounts</p>
                    </div>
                </div>
                <div className="stat-card" onClick={() => onNavigate('graph')} style={{ cursor: 'pointer', borderLeft: '3px solid var(--accent-purple)' }}>
                    <div className="stat-icon">🔄</div>
                    <div className="stat-content">
                        <h3>{stats.cycles_detected}</h3>
                        <p>Cycles Detected</p>
                    </div>
                </div>
            </div>

            <div className="grid-2">
                <div className="card">
                    <div className="card-title" style={{ marginBottom: 16 }}>
                        <span className="card-title-icon">📊</span>
                        Risk Distribution
                    </div>
                    {Object.entries(riskDist).map(([level, count]) => {
                        const total = Object.values(riskDist).reduce((a, b) => a + b, 0);
                        const pct = total > 0 ? (count / total * 100) : 0;
                        const colors = {
                            CRITICAL: 'var(--risk-critical)', HIGH: 'var(--risk-high)',
                            MEDIUM: 'var(--risk-medium)', LOW: 'var(--risk-low)',
                        };
                        return (
                            <div 
                                key={level} 
                                onClick={() => onNavigate('graph', { riskFilter: level })}
                                style={{ 
                                    marginBottom: 8, 
                                    cursor: 'pointer',
                                    padding: '4px',
                                    borderRadius: '4px',
                                    transition: 'background 0.2s',
                                }}
                                onMouseEnter={(e) => e.currentTarget.style.background = 'rgba(255,255,255,0.05)'}
                                onMouseLeave={(e) => e.currentTarget.style.background = 'transparent'}
                                title={`Click to view ${level} risk accounts in Graph`}
                            >
                                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
                                    <span className={`badge badge-${level.toLowerCase()}`}>{level}</span>
                                    <span style={{ color: 'var(--text-secondary)' }}>{count} accounts ({pct.toFixed(0)}%)</span>
                                </div>
                                <div style={{ height: 6, background: 'var(--bg-input)', borderRadius: 3, overflow: 'hidden' }}>
                                    <div style={{ height: '100%', width: `${pct}%`, background: colors[level], borderRadius: 3, transition: 'width 0.5s ease' }} />
                                </div>
                            </div>
                        );
                    })}
                </div>

                <div className="card">
                    <div className="card-header">
                        <div className="card-title">
                            <span className="card-title-icon">📂</span>
                            Merged Investigation Files
                        </div>
                        <span className="badge badge-upi">{stats.uploaded_files?.length || 0} Files</span>
                    </div>
                    <div className="file-list" style={{ marginTop: 12 }}>
                        {!stats.uploaded_files?.length ? (
                            <div style={{ fontSize: 12, color: 'var(--text-muted)', textAlign: 'center', padding: '20px 0' }}>
                                No physical files uploaded (Demo Data mode)
                            </div>
                        ) : (
                            stats.uploaded_files.map((file, idx) => (
                                <div key={idx} style={{
                                    padding: '10px 12px',
                                    background: 'rgba(255,255,255,0.03)',
                                    borderRadius: 6,
                                    marginBottom: 8,
                                    border: '1px solid var(--border-subtle)',
                                    display: 'flex',
                                    justifyContent: 'space-between',
                                    alignItems: 'center'
                                }}>
                                    <div>
                                        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--accent-blue)' }}>{file.filename}</div>
                                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{file.bank} • {file.count} transactions</div>
                                    </div>
                                    <div style={{ fontSize: 10, fontFamily: 'var(--font-mono)', color: 'var(--text-muted)' }}>
                                        SHA: {file.hash?.substring(0, 8)}...
                                    </div>
                                </div>
                            ))
                        )}
                    </div>
                    {stats.uploaded_files?.length > 0 && (
                        <button
                            className="btn btn-ghost btn-sm"
                            style={{ width: '100%', marginTop: 8 }}
                            onClick={() => onNavigate('upload')}
                        >
                            + Add Another Statement
                        </button>
                    )}
                </div>
            </div>

            {stats.case_brief && (
                <div style={{ marginTop: 20 }}>
                    <AIInsightsPanel brief={stats.case_brief} />
                </div>
            )}

            <div className="card" style={{ marginTop: 20 }}>
                <div className="card-header">
                    <div className="card-title">
                        <span className="card-title-icon">🎯</span>
                        Forensic Action Center
                    </div>
                    <span className="badge badge-critical">Priority Investigations</span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: 12, marginTop: 12 }}>
                    {stats.top_anomalies?.length > 0 ? stats.top_anomalies.map((a, i) => (
                        <div key={i} style={{ 
                            padding: '12px', 
                            background: 'rgba(239, 68, 68, 0.05)', 
                            borderRadius: 8, 
                            border: '1px solid rgba(239, 68, 68, 0.1)',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: 8
                        }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                <span style={{ fontFamily: 'var(--font-mono)', fontSize: 12, fontWeight: 700 }}>{a.account_id}</span>
                                <span className="badge badge-critical" style={{ fontSize: 9 }}>RISK: {a.score}%</span>
                            </div>
                            <div style={{ fontSize: 11, color: 'var(--text-secondary)', minHeight: 32 }}>
                                {a.reason || 'Complex behavioral anomaly detected'}
                            </div>
                            <div style={{ display: 'flex', gap: 6 }}>
                                <button className="btn btn-ghost btn-sm" style={{ flex: 1, fontSize: 10, padding: '4px' }} onClick={() => onNavigate('graph')}>Map Trail</button>
                                <button className="btn btn-danger btn-sm" style={{ flex: 1, fontSize: 10, padding: '4px' }} onClick={() => onNavigate('anomalies')}>Draft FIR</button>
                            </div>
                        </div>
                    )) : (
                        <div style={{ 
                            gridColumn: '1 / -1', 
                            padding: '24px', 
                            background: 'rgba(34, 197, 94, 0.03)', 
                            borderRadius: 12, 
                            border: '1px dashed rgba(34, 197, 94, 0.2)',
                            textAlign: 'center'
                        }}>
                            <div style={{ fontSize: 24, marginBottom: 12 }}>🛡️</div>
                            <div style={{ fontWeight: 600, color: 'var(--accent-green)', marginBottom: 4 }}>Baseline Integrity Confirmed</div>
                            <div style={{ fontSize: 12, color: 'var(--text-secondary)', maxWidth: 400, margin: '0 auto' }}>
                                No critical behavioral anomalies or PMLA red-flags detected in the current transaction set. The account exhibits standard velocity and channel entropy.
                            </div>
                            <button className="btn btn-ghost btn-sm" style={{ marginTop: 16 }} onClick={() => onNavigate('graph')}>Verify Connectivity Graph →</button>
                        </div>
                    )}
                </div>
            </div>

            <div style={{ display: 'flex', gap: 12, marginTop: 20, flexWrap: 'wrap' }}>
                <button className="btn btn-primary" onClick={() => onNavigate('graph')}>🕸️ View Fund Trail</button>
                <button className="btn btn-danger" onClick={() => onNavigate('anomalies')}>🚨 View Anomalies</button>
                <button className="btn btn-success" onClick={() => onNavigate('report')}>📄 Generate Report</button>
            </div>
        </div>
    );
}
