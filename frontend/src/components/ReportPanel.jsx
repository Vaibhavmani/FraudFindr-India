import React, { useState } from 'react';
import { generateReport } from '../utils/api';

export default function ReportPanel({ dataLoaded }) {
    const [config, setConfig] = useState({
        case_number: 'CASE-2026-001',
        officer_name: '',
        officer_rank: 'Sub Inspector',
        police_station: 'Cyber Crime Cell',
        district: '',
        state: '',
        include_fund_trail: true,
        include_anomaly_scores: true,
        include_transaction_summary: true,
        variant: 'A',
    });
    const [loading, setLoading] = useState(false);
    const [status, setStatus] = useState(null);

    const handleGenerate = async () => {
        setLoading(true);
        setStatus(null);
        try {
            await generateReport(config);
            setStatus({ type: 'success', message: 'Report generated and downloaded successfully!' });
        } catch (err) {
            setStatus({ type: 'error', message: err.message });
        }
        setLoading(false);
    };

    const updateField = (field, value) => {
        setConfig(prev => ({ ...prev, [field]: value }));
    };

    return (
        <div className="animate-fade-in">
            <div className="card">
                <div className="card-header">
                    <div className="card-title">
                        <span className="card-title-icon">📄</span>
                        Generate Investigation Report
                    </div>
                    <span className="badge badge-govt">FIR-Ready • BSA Compliant</span>
                </div>

                {!dataLoaded ? (
                    <div className="empty-state">
                        <div className="empty-state-icon">📄</div>
                        <h3>No Data Loaded</h3>
                        <p>Upload a bank statement or load demo data before generating a report.</p>
                    </div>
                ) : (
                    <>
                        <div className="report-form">
                            <div className="form-group">
                                <label>Case Number</label>
                                <input
                                    type="text"
                                    value={config.case_number}
                                    onChange={(e) => updateField('case_number', e.target.value)}
                                />
                            </div>
                            <div className="form-group">
                                <label>Investigation Officer</label>
                                <input
                                    type="text"
                                    placeholder="Officer Name"
                                    value={config.officer_name}
                                    onChange={(e) => updateField('officer_name', e.target.value)}
                                />
                            </div>
                            <div className="form-group">
                                <label>Rank</label>
                                <select
                                    value={config.officer_rank}
                                    onChange={(e) => updateField('officer_rank', e.target.value)}
                                >
                                    <option value="Constable">Constable</option>
                                    <option value="Head Constable">Head Constable</option>
                                    <option value="ASI">Assistant Sub Inspector</option>
                                    <option value="Sub Inspector">Sub Inspector</option>
                                    <option value="Inspector">Inspector</option>
                                    <option value="DSP">Deputy Superintendent</option>
                                    <option value="SP">Superintendent of Police</option>
                                    <option value="DIG">Deputy Inspector General</option>
                                </select>
                            </div>
                            <div className="form-group">
                                <label>Police Station</label>
                                <input
                                    type="text"
                                    value={config.police_station}
                                    onChange={(e) => updateField('police_station', e.target.value)}
                                />
                            </div>
                            <div className="form-group">
                                <label>District</label>
                                <input
                                    type="text"
                                    placeholder="District"
                                    value={config.district}
                                    onChange={(e) => updateField('district', e.target.value)}
                                />
                            </div>
                            <div className="form-group">
                                <label>State</label>
                                <input
                                    type="text"
                                    placeholder="State"
                                    value={config.state}
                                    onChange={(e) => updateField('state', e.target.value)}
                                />
                            </div>
                        </div>

                        <div className="section-divider" />

                        <div style={{ marginBottom: 20 }}>
                            <h4 style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 12 }}>
                                REPORT VARIANT (BANKTRACE V4.0)
                            </h4>
                            <div style={{ display: 'flex', gap: 16 }}>
                                <label style={{
                                    flex: 1, padding: '12px', border: `1px solid ${config.variant === 'A' ? 'var(--accent-blue)' : 'var(--border-subtle)'}`,
                                    borderRadius: '8px', cursor: 'pointer', background: config.variant === 'A' ? 'rgba(59, 130, 246, 0.1)' : 'var(--bg-secondary)'
                                }}>
                                    <input
                                        type="radio" name="variant" value="A"
                                        checked={config.variant === 'A'}
                                        onChange={() => updateField('variant', 'A')}
                                        style={{ marginRight: 8 }}
                                    />
                                    <div style={{ fontSize: 13, fontWeight: 'bold', color: 'var(--text-primary)' }}>Variant A: Court-Ready Brief</div>
                                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                                        Evidence-in-Chief • Sec 63 BSA • Full Certification
                                    </div>
                                </label>
                                <label style={{
                                    flex: 1, padding: '12px', border: `1px solid ${config.variant === 'B' ? 'var(--accent-red)' : 'var(--border-subtle)'}`,
                                    borderRadius: '8px', cursor: 'pointer', background: config.variant === 'B' ? 'rgba(239, 68, 68, 0.1)' : 'var(--bg-secondary)'
                                }}>
                                    <input
                                        type="radio" name="variant" value="B"
                                        checked={config.variant === 'B'}
                                        onChange={() => updateField('variant', 'B')}
                                        style={{ marginRight: 8 }}
                                    />
                                    <div style={{ fontSize: 13, fontWeight: 'bold', color: 'var(--text-primary)' }}>Variant B: Investigator Brief</div>
                                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                                        Tactical Intelligence • Arrest Support • Section 5 PMLA
                                    </div>
                                </label>
                            </div>
                        </div>

                        <div className="section-divider" />

                        <div style={{ marginBottom: 20 }}>
                            <h4 style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 12 }}>
                                ANALYTICAL MODULES
                            </h4>
                            <div style={{ display: 'flex', gap: 20, flexWrap: 'wrap' }}>
                                {[
                                    { key: 'include_transaction_summary', label: 'Transaction Summary', icon: '💳' },
                                    { key: 'include_anomaly_scores', label: 'Anomaly Detection', icon: '🚨' },
                                    { key: 'include_fund_trail', label: 'Fund Trail Analysis', icon: '🕸️' },
                                ].map(item => (
                                    <label key={item.key} style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', fontSize: 13 }}>
                                        <input
                                            type="checkbox"
                                            checked={config[item.key]}
                                            onChange={(e) => updateField(item.key, e.target.checked)}
                                            style={{ accentColor: 'var(--accent-blue)' }}
                                        />
                                        <span>{item.icon} {item.label}</span>
                                    </label>
                                ))}
                            </div>
                        </div>

                        <div className="section-divider" />

                        <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                            <button className="btn btn-primary btn-lg" onClick={handleGenerate} disabled={loading}>
                                {loading ? '⏳ Generating...' : '📄 Generate PDF Report'}
                            </button>
                            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                                Includes SHA-256 evidence hash • BNS section mapping • BSA Section 63 compliance
                            </span>
                        </div>

                        {status && (
                            <div className={`status-message ${status.type} animate-fade-in`} style={{ marginTop: 16 }}>
                                <span>{status.type === 'success' ? '✅' : '❌'}</span>
                                {status.message}
                            </div>
                        )}
                    </>
                )}
            </div>

            <div className="card" style={{ marginTop: 20 }}>
                <div className="card-title" style={{ marginBottom: 12 }}>
                    <span className="card-title-icon">⚖️</span>
                    Report Contents
                </div>
                <div style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 2 }}>
                    <div>1. <strong>Case Information</strong> — Officer details, case number, timestamp</div>
                    <div>2. <strong>Transaction Summary</strong> — Total amounts, type breakdown, date range</div>
                    <div>3. <strong>Anomaly Detection Results</strong> — Flagged accounts with risk scores</div>
                    <div>4. <strong>Fund Trail Analysis</strong> — Graph stats, circular patterns, flagged nodes</div>
                    <div>5. <strong>Legal Framework</strong> — BSA, BNS, PMLA, IT Act, DPDPA provisions</div>
                    <div>6. <strong>Evidence Integrity</strong> — SHA-256 hashes, chain of custody</div>
                </div>
            </div>
        </div>
    );
}
