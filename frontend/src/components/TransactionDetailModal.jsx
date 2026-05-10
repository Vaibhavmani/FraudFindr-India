import React, { useState } from 'react';

export default function TransactionDetailModal({ transaction, onClose }) {
    const [copied, setCopied] = useState(false);

    if (!transaction) return null;

    const copyToClipboard = (text) => {
        navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
    };

    const formatDate = (dateStr) => {
        try {
            return new Date(dateStr).toLocaleDateString('en-IN', {
                day: '2-digit', month: 'short', year: 'numeric'
            });
        } catch (e) { return dateStr; }
    };

    const reference = transaction.reference || transaction.rrn || transaction.upi_utr || transaction.upi_rrn || 'N/A';
    const isHighValue = (transaction.debit || 0) > 50000 || (transaction.credit || 0) > 50000;

    const partyLabel = (name, upi, acc, mob, bank) => {
        if (!name && !upi && !acc && !mob) return <span style={{ opacity: 0.5 }}>N/A</span>;
        const parts = [];
        if (upi) parts.push(`VPA: ${upi}`);
        if (acc) parts.push(`A/C: ${acc}`);
        if (mob) parts.push(`MOB: ${mob}`);
        
        // If name is missing but we have IDs, show the most relevant ID as the primary name
        const primaryName = name || upi || acc || mob || 'Unknown Entity';
        
        return (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                <div style={{ fontWeight: 700, color: name ? 'var(--text-primary)' : 'var(--accent-blue)' }}>
                    {primaryName}
                </div>
                {parts.map(p => (
                    <div key={p} style={{ fontSize: 11, fontFamily: 'var(--font-mono)', opacity: 0.8, color: 'var(--accent-cyan)' }}>
                        {p}
                    </div>
                ))}
                {bank && <div style={{ fontSize: 10, opacity: 0.6 }}>🏦 {bank}</div>}
            </div>
        );
    };

    const fields = [
        { label: 'Evidence ID', value: transaction.id, mono: true, highlight: true },
        { label: 'Date', value: formatDate(transaction.date) },
        { label: 'Direction', value: transaction.direction === 'CR' ? '📥 INWARD (CREDIT)' : '📤 OUTWARD (DEBIT)', bold: true },
        { label: 'Payment Mode', value: transaction.payment_mode || transaction.payment_rail || 'N/A' },
        { label: 'Transaction Type', value: (transaction.transaction_type || transaction.type || 'UNKNOWN').replace(/_/g, ' ') },
        { label: 'Amount', value: transaction.debit ? `₹${transaction.debit.toLocaleString('en-IN')}` : `₹${(transaction.credit || 0).toLocaleString('en-IN')}`, bold: true },
        { label: 'Sender', value: partyLabel(transaction.sender_name, transaction.sender_upi, transaction.sender_account, transaction.sender_mobile, transaction.sender_bank) },
        { label: 'Receiver', value: partyLabel(transaction.receiver_name, transaction.receiver_upi, transaction.receiver_account, transaction.receiver_mobile, transaction.receiver_bank) },
        { label: 'UTR / RRN / Ref', value: transaction.utr || transaction.upi_utr || transaction.rrn || 'N/A', mono: true, canCopy: true },
        { label: 'IFSC Code', value: transaction.ifsc_code || 'N/A', mono: true },
        { label: 'Forensic Category', value: transaction.ai_category || 'N/A', bold: true },
        { label: 'Risk Assessment', value: (transaction.ai_risk || 'NONE').toUpperCase(), highlight: true },
        { label: 'Account ID', value: transaction.account_id, mono: true },
        { label: 'Bank Format', value: transaction.bank_format },
        { label: 'Risk Rationale', value: transaction.ai_risk_reason || 'No specific anomalies identified by heuristic engine.', span: 2, italic: true },
        { label: 'Narration Parsing', value: transaction.ai_purpose || 'Standard financial interaction', span: 2, bold: true },
        { label: 'Raw Narration', value: transaction.description, span: 2, mono: true, opacity: 0.7 },
    ];

    return (
        <div className="modal-overlay" onClick={onClose} style={{
            position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
            background: 'rgba(0, 0, 0, 0.85)', backdropFilter: 'blur(8px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 3000
        }}>
            <div className="modal-content card animate-scale-in" onClick={e => e.stopPropagation()} style={{
                width: '95%', maxWidth: '650px', maxHeight: '90vh', overflowY: 'auto',
                background: 'var(--bg-card)', padding: '28px', border: '1px solid var(--accent-blue)',
                boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.7)'
            }}>
                <div className="card-header" style={{ marginBottom: 20 }}>
                    <div className="card-title" style={{ fontSize: 18 }}>
                        <span className="card-title-icon">👮</span>
                        Forensic Transaction Audit
                    </div>
                    <button className="btn btn-ghost btn-sm" onClick={onClose}>✕</button>
                </div>

                <div className="detail-grid" style={{
                    display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px 24px'
                }}>
                    {fields.map(f => (
                        <div key={f.label} className="detail-item" style={{
                            gridColumn: f.span ? `span ${f.span}` : 'span 1',
                            padding: '12px 0',
                            borderBottom: '1px solid var(--border-subtle)'
                        }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                                <div style={{ fontSize: 10, color: 'var(--text-muted)', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                                    {f.label}
                                </div>
                                {f.canCopy && f.value !== 'N/A' && (
                                    <button
                                        className="btn btn-ghost btn-xs"
                                        onClick={() => copyToClipboard(f.value)}
                                        style={{ fontSize: 9, padding: '2px 6px', height: 'auto' }}
                                    >
                                        {copied ? '✅ COPIED' : '📋 COPY'}
                                    </button>
                                )}
                            </div>
                            <div style={{
                                fontSize: f.span ? 13 : 14,
                                fontWeight: f.bold ? 700 : 500,
                                fontFamily: f.mono ? 'var(--font-mono)' : 'inherit',
                                wordBreak: 'break-all',
                                fontStyle: f.italic ? 'italic' : 'normal',
                                opacity: f.opacity || 1,
                                color: f.bold ? 'var(--accent-cyan)' : (f.highlight ? 'var(--accent-blue)' : 'var(--text-primary)')
                            }}>
                                {f.value || 'N/A'}
                            </div>
                        </div>
                    ))}
                </div>

                <div style={{
                    marginTop: 24,
                    padding: '16px',
                    background: 'rgba(59, 130, 246, 0.05)',
                    borderRadius: 8,
                    border: '1px dashed var(--accent-blue)'
                }}>
                    <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--accent-blue)', marginBottom: 8, textTransform: 'uppercase' }}>
                        🕵️ Forensic Indicators
                    </div>
                    <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                        {isHighValue && <span className="badge badge-critical">High Value Transfer</span>}
                        {(transaction.sender_mobile || transaction.receiver_mobile) && <span className="badge badge-upi">Mobile Identifier Found</span>}
                        {(transaction.sender_upi || transaction.receiver_upi || transaction.upi_vpa) && <span className="badge badge-upi">UPI Trail Identified</span>}
                        {transaction.utr && transaction.utr.length === 12 && <span className="badge badge-neft">UPI RRN Detected</span>}
                        {transaction.debit > 0 && <span className="badge badge-neft">Outward Remittance</span>}
                        {transaction.credit > 0 && <span className="badge badge-govt">Inward Deposit</span>}
                        <span className="badge badge-unknown" style={{ opacity: 0.7 }}>BNS Sec. 111 / BSA 63 Relevant</span>
                    </div>
                </div>

                <div style={{ marginTop: 24, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                        Generated by FraudFindr Forensic Engine v2.0
                    </div>
                    <button className="btn btn-primary" onClick={onClose}>Close Audit</button>
                </div>
            </div>
        </div>
    );
}
