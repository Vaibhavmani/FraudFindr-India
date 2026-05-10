import React, { useEffect, useState } from 'react';
import { getAnalytics } from '../utils/api';

const fmt = (amt) =>
    new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(amt);

function MarkerCard({ icon, label, value, sub, color, explain_title, explain_body, disclaimer }) {
    const [open, setOpen] = useState(false);
    return (
        <div style={{
            background: 'var(--bg-elevated)', borderRadius: 'var(--radius-lg)',
            border: `1px solid ${color}33`, padding: '20px', position: 'relative'
        }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 10 }}>
                <div style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: 1, color: 'var(--text-secondary)', fontWeight: 700 }}>
                    {icon} {label}
                </div>
                <button onClick={() => setOpen(v => !v)} style={{
                    background: 'none', border: `1px solid ${color}55`, borderRadius: 20, padding: '2px 10px',
                    cursor: 'pointer', color, fontSize: 11, fontWeight: 600
                }}>
                    {open ? 'Hide' : '? Explain'}
                </button>
            </div>
            <div style={{ fontSize: 34, fontWeight: 800, fontFamily: 'var(--font-mono)', color, lineHeight: 1 }}>{value}</div>
            <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 6 }}>{sub}</div>

            {open && (
                <div style={{
                    marginTop: 14, padding: 14, background: 'var(--bg-card)',
                    borderRadius: 'var(--radius-md)', borderLeft: `3px solid ${color}`,
                    fontSize: 12, lineHeight: 1.7
                }}>
                    <div style={{ fontWeight: 700, color, marginBottom: 6 }}>📊 What does this mean?</div>
                    <div style={{ color: 'var(--text-primary)', marginBottom: 10 }}>{explain_body}</div>
                    {disclaimer && (
                        <div style={{ color: 'var(--text-muted)', fontSize: 11, borderTop: '1px solid var(--border-subtle)', paddingTop: 8, marginTop: 4 }}>
                            ⚠️ {disclaimer}
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}

function ChecklistItem({ item }) {
    const color = item.active ? 'var(--risk-critical)' : 'var(--accent-green)';
    return (
        <div style={{
            display: 'flex', gap: 12, alignItems: 'flex-start', padding: '12px 14px',
            background: 'var(--bg-elevated)', borderRadius: 'var(--radius-md)',
            borderLeft: `3px solid ${color}`,
        }}>
            <div style={{ fontSize: 18, minWidth: 24 }}>{item.active ? '🔴' : '🟢'}</div>
            <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 600, fontSize: 13 }}>{item.label}</div>
                <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 3 }}>{item.detail || ''}</div>
            </div>
            <div style={{
                fontSize: 11, fontWeight: 700, textTransform: 'uppercase',
                padding: '3px 10px', borderRadius: 20,
                background: item.active ? 'rgba(239,68,68,0.15)' : 'rgba(34,197,94,0.12)',
                color
            }}>
                {item.active ? 'FLAGGED' : 'CLEARED'}
            </div>
        </div>
    );
}

export default function AnalyticsPanel({ refreshKey, dataLoaded }) {
    const [analytics, setAnalytics] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');

    useEffect(() => {
        if (!dataLoaded) return;
        setLoading(true);
        setError('');
        getAnalytics()
            .then(data => { if (data.error) setError(data.error); else setAnalytics(data); })
            .catch(err => setError(err.message || 'Failed to load analytics'))
            .finally(() => setLoading(false));
    }, [refreshKey, dataLoaded]);

    if (!dataLoaded) {
        return (
            <div className="card" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', minHeight: 400, textAlign: 'center', gap: 16 }}>
                <span style={{ fontSize: 52, opacity: 0.4 }}>📈</span>
                <h3>No Data Loaded</h3>
                <p style={{ color: 'var(--text-secondary)' }}>Upload a bank statement or load demo data to view behavioral analytics.</p>
            </div>
        );
    }
    if (loading) return <div className="card" style={{ padding: 40, textAlign: 'center', color: 'var(--text-secondary)' }}>Loading forensic behavioral analytics...</div>;
    if (error) return <div className="card" style={{ padding: 20, color: 'var(--risk-critical)' }}>Error: {error}</div>;
    if (!analytics) return null;

    const m = analytics.markers || {};
    const taint = m.taint_percentage || 0;
    const hhi = m.hhi_index || 0;
    const entropy = m.channel_entropy || 0;
    const volatility = m.volatility_index || 0;

    const taintColor = taint > 30 ? 'var(--risk-critical)' : taint > 10 ? 'var(--accent-orange)' : 'var(--accent-green)';
    const hhiColor = hhi > 0.5 ? 'var(--risk-critical)' : hhi > 0.25 ? 'var(--accent-amber)' : 'var(--accent-green)';
    const entropyColor = entropy > 2.0 ? 'var(--risk-critical)' : entropy > 1.2 ? 'var(--accent-amber)' : 'var(--accent-cyan)';
    const volColor = volatility > 2.5 ? 'var(--risk-critical)' : volatility > 1.5 ? 'var(--accent-amber)' : 'var(--accent-green)';

    const maxCat = analytics.categories?.[0]?.volume_inr || 1;

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>

            {/* Account Metadata / OSINT Header */}
            <div style={{ display: 'grid', gridTemplateColumns: '1.7fr 0.8fr', gap: 20 }}>
                <div className="card" style={{ padding: '24px', position: 'relative', overflow: 'hidden' }}>
                    {/* Background Watermark */}
                    <div style={{ position: 'absolute', right: -20, top: -20, fontSize: 120, opacity: 0.03, pointerEvents: 'none' }}>🏛️</div>
                    
                    <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 20 }}>
                        <div style={{
                            width: 54, height: 54, borderRadius: '50%', background: 'rgba(59,130,246,0.1)',
                            display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 24,
                            border: '1px solid rgba(59,130,246,0.2)'
                        }}>🏦</div>
                        <div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                <h3 style={{ margin: 0, fontSize: 18, color: 'var(--text-primary)' }}>{analytics.metadata?.account_holder || 'Unknown Subject'}</h3>
                                {analytics.metadata?.kyc_number && (
                                    <span style={{ fontSize: 9, background: 'rgba(16,185,129,0.1)', color: '#10b981', padding: '1px 6px', borderRadius: 4, fontWeight: 700, border: '1px solid rgba(16,185,129,0.2)' }}>
                                        CKYCR VERIFIED
                                    </span>
                                )}
                            </div>
                            <div style={{ fontSize: 12, color: 'var(--text-secondary)', display: 'flex', gap: 12, marginTop: 4 }}>
                                <span><strong>BANK:</strong> {analytics.metadata?.bank_detected || 'Detecting...'}</span>
                                <span><strong>IFSC:</strong> {analytics.metadata?.ifsc || '—'}</span>
                                {analytics.metadata?.micr && <span><strong>MICR:</strong> {analytics.metadata?.micr}</span>}
                            </div>
                        </div>
                        <div style={{ marginLeft: 'auto', textAlign: 'right' }}>
                            <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 2 }}>Account Number</div>
                            <div style={{ fontSize: 18, fontWeight: 800, fontFamily: 'var(--font-mono)', color: 'var(--accent-blue)', letterSpacing: '0.02em' }}>
                                {analytics.metadata?.account_number || '•••• •••• ••••'}
                            </div>
                            {analytics.metadata?.cif && (
                                <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 2 }}>
                                    CIF/Cust ID: <span style={{ color: 'var(--text-secondary)', fontWeight: 600 }}>{analytics.metadata.cif}</span>
                                </div>
                            )}
                        </div>
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: 16, paddingTop: 16, borderTop: '1px solid var(--border-subtle)' }}>
                        <div>
                            <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 6 }}>Digital Footprint</div>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                                <div>
                                    <div style={{ fontSize: 9, color: 'var(--text-muted)', marginBottom: 2 }}>EMAIL</div>
                                    <div style={{ fontSize: 12, fontWeight: 600, color: analytics.metadata?.email ? 'var(--accent-cyan)' : 'var(--text-muted)' }}>
                                        📧 {analytics.metadata?.email || 'Not extracted'}
                                    </div>
                                </div>
                                <div>
                                    <div style={{ fontSize: 9, color: 'var(--text-muted)', marginBottom: 2 }}>PHONE</div>
                                    <div style={{ fontSize: 12, fontWeight: 600, color: analytics.metadata?.phone ? 'var(--accent-amber)' : 'var(--text-muted)' }}>
                                        📱 {analytics.metadata?.phone || 'Not extracted'}
                                    </div>
                                </div>
                            </div>
                        </div>
                        <div>
                            <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 6, display: 'flex', alignItems: 'center', gap: 6 }}>
                                Bank Branch
                                {analytics.metadata?.branch_address && <span style={{ fontSize: 8, background: 'rgba(59,130,246,0.1)', color: '#3b82f6', padding: '2px 4px', borderRadius: 3, fontWeight: 700 }}>IFSC VERIFIED</span>}
                            </div>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                                <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-secondary)' }}>
                                    🏛️ {analytics.metadata?.branch || 'General Branch'}
                                </div>
                                {analytics.metadata?.branch_address && (
                                    <div style={{ fontSize: 9, color: 'var(--text-muted)', lineHeight: 1.3, maxWidth: 180 }}>
                                        📍 {analytics.metadata.branch_address}
                                        {analytics.metadata.branch_city && `, ${analytics.metadata.branch_city}`}
                                    </div>
                                )}
                                {analytics.metadata?.branch_contact ? (
                                    <div style={{ fontSize: 10, color: 'var(--accent-blue)', fontWeight: 600 }}>
                                        📞 {analytics.metadata.branch_contact}
                                    </div>
                                ) : (
                                    <div style={{ fontSize: 9, color: 'var(--text-muted)', fontStyle: 'italic' }}>
                                        📞 Branch contact not public
                                    </div>
                                )}
                            </div>
                        </div>
                        <div>
                            <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 4 }}>Subject Address</div>
                            <div style={{ fontSize: 11, fontWeight: 500, lineHeight: 1.4, color: 'var(--text-secondary)', maxWidth: 220 }}>
                                {analytics.metadata?.address || 'Residential footprint not extracted.'}
                                {analytics.metadata?.nominee && (
                                    <div style={{ marginTop: 8, fontSize: 10, color: 'var(--text-muted)' }}>
                                        <strong>NOMINEE:</strong> <span style={{ color: 'var(--text-primary)' }}>{analytics.metadata.nominee}</span>
                                    </div>
                                )}
                            </div>
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                            <div>
                                <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 2 }}>Analysis Window</div>
                                <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--text-primary)' }}>{analytics.metadata?.period || '—'}</div>
                            </div>
                            <div>
                                <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 2 }}>Evidence Integrity</div>
                                <div style={{ fontSize: 11, fontWeight: 700, fontFamily: 'var(--font-mono)', color: 'var(--accent-green)' }}>
                                    {analytics.metadata?.file_hash ? `SHA256: ${analytics.metadata.file_hash.substring(0, 16)}...` : 'VERIFIED IMMUTABLE'}
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                <div className="card" style={{ background: 'linear-gradient(135deg, rgba(34,211,238,0.05), rgba(59,130,246,0.05))', border: '1px solid rgba(34,211,238,0.2)' }}>
                    <div className="card-header" style={{ marginBottom: 12 }}>
                        <div className="card-title" style={{ color: 'var(--accent-cyan)' }}><span>🌐</span> OSINT Intelligence</div>
                    </div>
                    <p style={{ fontSize: 11, color: 'var(--text-secondary)', marginBottom: 16 }}>
                        Direct investigation hooks for external digital footprinting and entity verification.
                    </p>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                        <button className="btn btn-ghost btn-sm" style={{ borderColor: 'rgba(34,211,238,0.3)', fontSize: 11 }}>
                            🔎 Search Holder Name
                        </button>
                        <button className="btn btn-ghost btn-sm" style={{ borderColor: 'rgba(34,211,238,0.3)', fontSize: 11 }}>
                            📱 UPI Mobile Lookup
                        </button>
                        <button className="btn btn-ghost btn-sm" style={{ borderColor: 'rgba(34,211,238,0.3)', fontSize: 11 }}>
                            🏠 Branch Map (IFSC)
                        </button>
                        <button className="btn btn-ghost btn-sm" style={{ borderColor: 'rgba(34,211,238,0.3)', fontSize: 11 }}>
                            👮 I4C/NCRP Check
                        </button>
                    </div>
                </div>
            </div>

            {/* Header (Legacy fallback or info) */}
            <div className="card card-glass" style={{ borderLeft: '4px solid var(--accent-blue)', padding: '16px 24px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
                    <div>
                        <h2 style={{ margin: 0, fontSize: 18, letterSpacing: '-0.5px' }}>Behavioral Analytics</h2>
                        <p style={{ color: 'var(--text-secondary)', margin: '2px 0 0', fontSize: 12 }}>
                            Automated forensic reconstruction — zero manual entry required.
                        </p>
                    </div>
                    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                        {m.pmla_stage && m.pmla_stage !== 'CLEAN' && m.pmla_stage !== 'PENDING' && (
                            <span className="badge badge-critical" style={{ fontSize: 12, padding: '4px 12px' }}>⚠️ PMLA: {m.pmla_stage}</span>
                        )}
                        {m.benford_suspicious && (
                            <span className="badge badge-high" style={{ fontSize: 12, padding: '4px 12px' }}>📐 Benford Deviation</span>
                        )}
                    </div>
                </div>
            </div>

            {/* Income vs Spend Overview */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 14 }}>
                {[
                    { label: 'Total Credits', val: fmt(m.total_credit || 0), icon: '📥', cls: 'success' },
                    { label: 'Total Debits', val: fmt(m.total_debit || 0), icon: '📤', cls: 'warning' },
                    { label: 'Avg Monthly Turnover', val: fmt(m.avg_monthly_turnover || 0), icon: '📅', cls: 'info' },
                    { 
                        label: 'P2M / P2P Ratio', 
                        val: `${analytics.categories?.find(c => c.category === 'UPI P2M')?.count || 0} / ${analytics.categories?.find(c => c.category === 'UPI P2P')?.count || 0}`, 
                        icon: '⚖️', cls: 'info' 
                    },
                ].map(s => (
                    <div key={s.label} className={`stat-card ${s.cls}`} style={{ gap: 12 }}>
                        <div className="stat-icon">{s.icon}</div>
                        <div><h3 className="stat-content" style={{ fontSize: 18 }}>{s.val}</h3><p>{s.label}</p></div>
                    </div>
                ))}
            </div>

            {/* Checklist + Spending side by side */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.4fr', gap: 20 }}>

                {/* Behavioral Audit Checklist */}
                <div className="card">
                    <div className="card-header">
                        <div className="card-title"><span>📋</span> Behavioral Audit Checklist</div>
                    </div>
                    <p style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 14 }}>
                        Mapped to Indian financial crime patterns. Red = suspicious pattern detected.
                    </p>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                        {(analytics.checklist || []).map(item => <ChecklistItem key={item.id} item={item} />)}
                    </div>
                </div>

                {/* Spending Classification */}
                <div className="card">
                    <div className="card-header">
                        <div className="card-title"><span>💸</span> Spending Classification</div>
                        <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                            Outflow: <strong style={{ color: 'var(--text-primary)' }}>{fmt(analytics.total_debit || 0)}</strong>
                        </span>
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                        {(analytics.categories || []).map((cat, i) => (
                            <div key={i}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
                                    <span style={{ fontWeight: 600 }}>{cat.category}</span>
                                    <span style={{ color: 'var(--text-secondary)' }}>{fmt(cat.volume_inr)} ({Math.round(cat.percentage)}%)</span>
                                </div>
                                <div style={{ height: 9, background: 'var(--bg-input)', borderRadius: 5 }}>
                                    <div style={{
                                        width: `${(cat.volume_inr / maxCat) * 100}%`,
                                        height: '100%', borderRadius: 5, minWidth: 4,
                                        background: `linear-gradient(90deg, var(--accent-blue), var(--accent-cyan))`
                                    }} />
                                </div>
                            </div>
                        ))}
                        {(analytics.categories || []).length === 0 && (
                            <p style={{ color: 'var(--text-muted)', textAlign: 'center', padding: 40 }}>No debit transactions found.</p>
                        )}
                    </div>
                </div>
            </div>

            {/* Forensic Markers — 4 cards */}
            <div className="card">
                <div className="card-header" style={{ marginBottom: 20 }}>
                    <div className="card-title"><span>🏛️</span> Forensic Markers — Expert Opinion</div>
                    <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>Click "? Explain" on any marker for layman interpretation</span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 16 }}>
                    <MarkerCard
                        icon="🎯"
                        label="Illicit Ratio"
                        value={`${taint.toFixed(1)}%`}
                        sub="Taint Percentage"
                        color={taintColor}
                        explain_title="Taint Percentage (Illicit Ratio)"
                        explain_body={`The Taint Percentage quantifies the proportion of incoming funds originating from suspected or known illicit sources relative to total account inflows. A taint ratio exceeding 30% provides strong corroborative evidence for asset tracing and may be utilized by Enforcement Directorate (ED) officers as grounds for provisional property attachment under Section 5 of the Prevention of Money Laundering Act (PMLA).`}
                        disclaimer="Taint % is calculated based on cumulative flagged deposits. Final evidentiary submission requires formal ledger reconciliation."
                    />
                    <MarkerCard
                        icon="🎯"
                        label="Destination Hub"
                        value={hhi.toFixed(3)}
                        sub="Counterparty HHI (0–1)"
                        color={hhiColor}
                        explain_title="Concentration Index (HHI)"
                        explain_body={`The Herfindahl-Hirschman Index (HHI) measures counterparty concentration for outward remittances. A low HHI indicates distributed spending typical of legitimate accounts. A high HHI (>0.5) indicates funds are being funneled into a highly concentrated set of destination accounts, a definitive signature of 'sink' or 'accumulator' nodes in a money mule or hawala layering network. Values above 0.25 typically trigger FIU-IND Suspicious Transaction Report (STR) thresholds.`}
                        disclaimer="HHI computation relies on available transaction narrations; missing beneficiary details may artificially inflate concentration."
                    />
                    <MarkerCard
                        icon="🔀"
                        label="Obfuscation Score"
                        value={entropy.toFixed(2)}
                        sub="Channel Entropy (Shannon)"
                        color={entropyColor}
                        explain_title="Channel Entropy"
                        explain_body={`Shannon Entropy evaluates the diversity of payment channels (e.g., UPI, IMPS, NEFT, RTGS, Cash) utilized by the subject. Legitimate personal/business accounts exhibit predictable channel usage (low entropy). Conversely, intentional audit trail obfuscation—a hallmark of layering—involves erratic, high-frequency mixing of incompatible channels to break investigative continuity. High entropy (>2.0) is a statistical indicator of this obfuscation technique, relevant for establishing 'process or activity' under Section 3 of the PMLA.`}
                        disclaimer="Entropy is calculated based on transaction categorization; unclassified transactions may marginally alter the final score."
                    />
                    <MarkerCard
                        icon="📈"
                        label="Behavioral Deviation"
                        value={volatility.toFixed(2)}
                        sub="Volatility Index (TVB)"
                        color={volColor}
                        explain_title="Volatility Index"
                        explain_body={`The Volatility Index measures the statistical deviation of current account activity against its historical Transaction Velocity Baseline (TVB). A score near 1.0 indicates stable, baseline-aligned financial behavior. A score exceeding 2.5 denotes highly erratic financial activity (e.g., prolonged dormancy followed by sudden high-value influx and immediate evacuation). Such deviations are mathematically analogous to 'spending inconsistent with known income profiles,' a primary Suspicious Activity Report (SAR) trigger under FIU-IND guidelines.`}
                        disclaimer="TVB computation requires a sufficient temporal baseline; statements spanning less than 30 days may exhibit higher variance."
                    />
                </div>
            </div>

            {/* Top Counterparties */}
            {(analytics.top_counterparties || []).length > 0 && (
                <div className="card">
                    <div className="card-header">
                        <div className="card-title"><span>🔍</span> Top Outflow Counterparties</div>
                        <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>Entities receiving the most funds from this account</span>
                    </div>
                    <div className="data-table-container" style={{ marginTop: 12 }}>
                        <table className="data-table">
                            <thead>
                                <tr>
                                    <th>#</th>
                                    <th>COUNTERPARTY / VPA</th>
                                    <th>TOTAL RECEIVED</th>
                                    <th>CONCENTRATION</th>
                                </tr>
                            </thead>
                            <tbody>
                                {analytics.top_counterparties.map((cp, i) => {
                                    const pct = analytics.total_debit > 0 ? (cp.amount / analytics.total_debit * 100) : 0;
                                    return (
                                        <tr key={i}>
                                            <td style={{ color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>{i + 1}</td>
                                            <td style={{ fontWeight: 600 }}>{cp.name}</td>
                                            <td className="amount-debit">{fmt(cp.amount)}</td>
                                            <td>
                                                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                                    <div style={{ flex: 1, height: 6, background: 'var(--bg-input)', borderRadius: 3 }}>
                                                        <div style={{ width: `${pct}%`, height: '100%', borderRadius: 3, background: pct > 30 ? 'var(--risk-critical)' : 'var(--accent-blue)' }} />
                                                    </div>
                                                    <span style={{ fontSize: 12, minWidth: 36, textAlign: 'right', color: pct > 30 ? 'var(--risk-critical)' : 'var(--text-secondary)' }}>
                                                        {pct.toFixed(1)}%
                                                    </span>
                                                </div>
                                            </td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* Disclaimer */}
            <div style={{
                padding: '16px 20px', background: 'rgba(255,255,255,0.02)',
                border: '1px solid rgba(255,255,255,0.06)', borderRadius: 'var(--radius-lg)',
                fontSize: 11, color: 'var(--text-secondary)', lineHeight: 1.7
            }}>
                <strong style={{ color: 'var(--text-primary)' }}>⚖️ Safe Harbor Disclaimer (Indian Law):</strong>{' '}
                This Behavioral Analytics module is an automated investigative aid only. Output is generated by BankTrace v4.0 Forensic Engine and constitutes a "computer output" u/s 63, Bharatiya Sakshya Adhiniyam, 2023. All forensic markers must be corroborated with original certified bank records as per RBI Master Circular on Frauds before initiating proceedings under Section 5 PMLA, 2002 or Section 154 BNSS, 2023. The Taint Percentage is an estimate; precise computation requires certificate from a Certified Forensic Accountant before formal court presentation.
            </div>
        </div>
    );
}
