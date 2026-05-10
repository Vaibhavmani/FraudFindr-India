import React, { useState, useEffect } from 'react';
import { getTransactions } from '../utils/api';
import TransactionDetailModal from './TransactionDetailModal';

const TYPE_BADGES = {
    UPI_P2P: 'badge-upi', UPI_P2M: 'badge-upi',
    NEFT: 'badge-neft', RTGS: 'badge-rtgs', IMPS: 'badge-imps',
    ATM: 'badge-atm', CASH_WITHDRAWAL: 'badge-atm', CASH_DEPOSIT: 'badge-atm',
    POS: 'badge-unknown', EMI: 'badge-unknown',
    GOVERNMENT: 'badge-govt', WALLET: 'badge-upi',
    CHEQUE: 'badge-unknown', INTEREST: 'badge-govt', CHARGES: 'badge-unknown',
    UNKNOWN: 'badge-unknown',
};

const TYPE_ICONS = {
    UPI_P2P: '📱', UPI_P2M: '🛒', NEFT: '🏛️', RTGS: '🏛️', IMPS: '⚡',
    ATM: '🏧', CASH_WITHDRAWAL: '💵', CASH_DEPOSIT: '💰',
    POS: '💳', EMI: '📋', GOVERNMENT: '🇮🇳', WALLET: '👛',
    CHEQUE: '📝', INTEREST: '📈', CHARGES: '🏷️', UNKNOWN: '❓',
};

const MODE_BADGE_STYLE = {
    UPI:      { background: 'rgba(99,102,241,0.2)',  color: '#818cf8', border: '1px solid #4f46e5' },
    NEFT:     { background: 'rgba(59,130,246,0.2)',  color: '#60a5fa', border: '1px solid #3b82f6' },
    RTGS:     { background: 'rgba(139,92,246,0.2)',  color: '#a78bfa', border: '1px solid #7c3aed' },
    IMPS:     { background: 'rgba(245,158,11,0.2)',  color: '#fbbf24', border: '1px solid #d97706' },
    ATM:      { background: 'rgba(239,68,68,0.2)',   color: '#f87171', border: '1px solid #dc2626' },
    CASH:     { background: 'rgba(16,185,129,0.2)',  color: '#34d399', border: '1px solid #059669' },
    POS:      { background: 'rgba(107,114,128,0.2)', color: '#9ca3af', border: '1px solid #6b7280' },
    CHEQUE:   { background: 'rgba(249,115,22,0.2)',  color: '#fb923c', border: '1px solid #ea580c' },
    GOVT:     { background: 'rgba(16,185,129,0.2)',  color: '#34d399', border: '1px solid #059669' },
    WALLET:   { background: 'rgba(99,102,241,0.2)',  color: '#818cf8', border: '1px solid #4f46e5' },
    EMI:      { background: 'rgba(249,115,22,0.2)',  color: '#fb923c', border: '1px solid #ea580c' },
    INTEREST: { background: 'rgba(16,185,129,0.2)',  color: '#34d399', border: '1px solid #059669' },
    CHARGES:  { background: 'rgba(239,68,68,0.2)',   color: '#f87171', border: '1px solid #dc2626' },
};

export default function TransactionTable({ refreshKey }) {
    const [data, setData] = useState({ transactions: [], total: 0, page: 1, total_pages: 0 });
    const [page, setPage] = useState(1);
    const [search, setSearch] = useState('');
    const [typeFilter, setTypeFilter] = useState('');
    const [dirFilter, setDirFilter] = useState('');
    const [loading, setLoading] = useState(false);
    const [selectedTxn, setSelectedTxn] = useState(null);

    const fetchData = async () => {
        setLoading(true);
        try {
            const result = await getTransactions(page, 30, typeFilter, '', search, dirFilter);
            setData(result);
        } catch (err) {
            console.error(err);
        }
        setLoading(false);
    };

    useEffect(() => { fetchData(); }, [page, typeFilter, search, dirFilter, refreshKey]);

    const formatAmount = (val, showZero = false) => {
        if (val === undefined || val === null || (val === 0 && !showZero)) return '';
        return `₹${val.toLocaleString('en-IN', { minimumFractionDigits: 2 })}`;
    };

    return (
        <div className="animate-fade-in">
            <div className="card">
                <div className="card-header">
                    <div className="card-title">
                        <span className="card-title-icon">💳</span>
                        Transactions
                        <span className="badge badge-upi" style={{ marginLeft: 8 }}>{data.total} total</span>
                    </div>
                </div>

                <div className="filter-bar">
                    <input
                        className="search-input"
                        type="text"
                        placeholder="Search by VPA, description, reference..."
                        value={search}
                        onChange={(e) => { setSearch(e.target.value); setPage(1); }}
                    />
                    <select
                        className="filter-select"
                        value={typeFilter}
                        onChange={(e) => { setTypeFilter(e.target.value); setPage(1); }}
                    >
                        <option value="">All Types</option>
                        <option value="UPI_P2P">UPI P2P</option>
                        <option value="UPI_P2M">UPI P2M</option>
                        <option value="NEFT">NEFT</option>
                        <option value="RTGS">RTGS</option>
                        <option value="IMPS">IMPS</option>
                        <option value="ATM">ATM</option>
                        <option value="CASH_WITHDRAWAL">Cash Withdrawal</option>
                        <option value="CASH_DEPOSIT">Cash Deposit</option>
                        <option value="POS">POS</option>
                        <option value="EMI">EMI</option>
                        <option value="GOVERNMENT">Government</option>
                    </select>
                    <select
                        className="filter-select"
                        value={dirFilter}
                        onChange={(e) => { setDirFilter(e.target.value); setPage(1); }}
                        style={{ minWidth: 140 }}
                    >
                        <option value="">All Directions</option>
                        <option value="CR">Inward (Credits)</option>
                        <option value="DR">Outward (Debits)</option>
                    </select>
                </div>

                {data.transactions.length === 0 ? (
                    <div className="empty-state">
                        <div className="empty-state-icon">💳</div>
                        <h3>No Transactions</h3>
                        <p>Upload a bank statement or load demo data to see transactions.</p>
                    </div>
                ) : (
                    <>
                        <div className="data-table-container">
                            <table className="data-table">
                                <thead>
                                    <tr>
                                        <th>Date</th>
                                        <th>Mode</th>
                                        <th>Description</th>
                                        <th>Reference / UTR</th>
                                        <th style={{ minWidth: 200 }}>Sender / Receiver</th>
                                        <th style={{ textAlign: 'right' }}>Debit</th>
                                        <th style={{ textAlign: 'right' }}>Credit</th>
                                        <th style={{ textAlign: 'right' }}>Balance</th>
                                        <th style={{ textAlign: 'right' }}>Action</th>
                                    </tr>
                                </thead>
                                <tbody>
                                     {data.transactions.map((txn, i) => {
                                        const txnType = txn.transaction_type || txn.type || 'UNKNOWN';
                                        const refNo = txn.utr || txn.reference || txn.upi_utr || txn.upi_rrn || '—';
                                        // Payment mode: prefer explicit payment_mode field, else derive from type
                                        const mode = txn.payment_mode || txn.payment_rail
                                            || (txnType.startsWith('UPI') ? 'UPI' : null)
                                            || (txnType === 'NEFT' ? 'NEFT' : null)
                                            || (txnType === 'RTGS' ? 'RTGS' : null)
                                            || (txnType === 'IMPS' ? 'IMPS' : null)
                                            || (txnType === 'ATM' ? 'ATM' : null)
                                            || null;
                                        const modeStyle = mode ? (MODE_BADGE_STYLE[mode] || { background: 'rgba(107,114,128,0.2)', color: '#9ca3af', border: '1px solid #6b7280' }) : null;
                                        // Direction: use direction field, else infer from debit/credit
                                        const dir = txn.direction || (txn.credit > 0 ? 'CR' : (txn.debit > 0 ? 'DR' : null));
                                        
                                        const isOutward = dir === 'DR';
                                        let partyName = isOutward 
                                            ? (txn.receiver_name || txn.counterparty || 'Unknown Receiver')
                                            : (txn.sender_name || txn.counterparty || 'Unknown Sender');
                                        
                                        // Clean up raw parsing artifacts from party name
                                        if (partyName && typeof partyName === 'string') {
                                            partyName = partyName.replace(/\b\d{2}\/\d{2}\/\d{4}\b/g, '')
                                                                 .replace(/\b\d{4}-\d{2}-\d{2}\b/g, '')
                                                                 .replace(/\b[\d,]+\.\d{2}\b/g, '')
                                                                 .replace(/^[\s\-]+|[\s\-]+$/g, '')
                                                                 .trim();
                                            if (!partyName) partyName = isOutward ? 'Unknown Receiver' : 'Unknown Sender';
                                        }
                                        
                                        const partyHandle = (isOutward ? txn.receiver_upi : txn.sender_upi) || txn.upi_vpa;
                                        const partyAccount = (isOutward ? txn.receiver_account : txn.sender_account) || txn.counterparty_account;
                                        let partyMobile = isOutward ? txn.receiver_mobile : txn.sender_mobile;
                                        
                                        if (!partyMobile && txn.counterparty && /^[6-9]\d{9}$/.test(txn.counterparty)) {
                                             partyMobile = txn.counterparty;
                                        }

                                        const partyBank = (isOutward ? txn.receiver_bank : txn.sender_bank);
                                        const isUPI = txnType.includes('UPI');
                                        
                                        // Forensic Identity Priority: Hide RRN if a valid name or specific ID is available
                                        const hasRealName = partyName && !partyName.toLowerCase().includes('unknown') && !partyName.toLowerCase().includes('receiver') && !partyName.toLowerCase().includes('sender');
                                        
                                        // Only show RRN/Ref in this slot if it's NOT already in the main Reference column
                                        const partyRef = (!partyHandle && !partyAccount && !partyMobile && !hasRealName) 
                                           ? (txn.utr || txn.reference || txn.upi_utr) 
                                           : null;
                                        
                                        const isRedundantRef = partyRef === refNo;
                                        const finalRef = isRedundantRef ? null : partyRef;
                                        const isRRN = isUPI && finalRef && finalRef.length === 12 && /^\d+$/.test(finalRef);
                                        const isMerchant = txn.counterparty_type === 'MERCHANT';
                                        const cleanDate = (d) => {
                                             if (!d) return '—';
                                             const base = d.split('T')[0];
                                             try {
                                                 const dt = new Date(base);
                                                 if (isNaN(dt.getTime())) return base;
                                                 return dt.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
                                             } catch (e) { return base; }
                                         };

                                        return (
                                            <tr key={txn.id || i} className="hover-row">
                                                <td style={{ whiteSpace: 'nowrap', fontSize: 11, color: 'var(--text-primary)', fontWeight: 600 }}>
                                                    {cleanDate(txn.date)}
                                                    {dir && (
                                                        <span style={{
                                                            display: 'inline-block', marginLeft: 6,
                                                            fontSize: 9, fontWeight: 800, padding: '1px 5px',
                                                            borderRadius: 4,
                                                            background: dir === 'CR' ? 'rgba(16,185,129,0.15)' : 'rgba(239,68,68,0.15)',
                                                            color: dir === 'CR' ? '#34d399' : '#f87171',
                                                            border: `1px solid ${dir === 'CR' ? 'rgba(16,185,129,0.2)' : 'rgba(239,68,68,0.2)'}`
                                                        }}>{dir}</span>
                                                    )}
                                                </td>
                                                <td>
                                                    {mode ? (
                                                        <span style={{
                                                            display: 'inline-block',
                                                            fontSize: 10, fontWeight: 700,
                                                            padding: '2px 7px', borderRadius: 4,
                                                            letterSpacing: '0.04em',
                                                            ...modeStyle
                                                        }}>{mode}</span>
                                                    ) : (
                                                        <span style={{ color: 'var(--text-muted)', fontSize: 10 }}>—</span>
                                                    )}
                                                </td>
                                                <td style={{
                                                    maxWidth: 180,
                                                    fontSize: 11,
                                                    fontWeight: 500,
                                                    lineHeight: '1.4'
                                                }} title={txn.description}>
                                                    <div>
                                                        <span className={`badge ${TYPE_BADGES[txnType] || 'badge-unknown'}`}
                                                            style={{ fontSize: 9, padding: '2px 5px', marginBottom: 2, display: 'inline-block', borderRadius: 3 }}>
                                                            {txnType.replace('_', ' ')}
                                                        </span>
                                                    </div>
                                                    <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 4 }}>
                                                        {(() => {
                                                            const raw = txn.enhanced_description || txn.description || '';
                                                            if (typeof raw !== 'string') return raw;
                                                            let clean = raw.replace(/\b\d{2}\/\d{2}\/\d{4}\b/g, '')
                                                                           .replace(/\b\d{4}-\d{2}-\d{2}\b/g, '')
                                                                           .replace(/\b[\d,]+\.\d{2}\b/g, '')
                                                                           .replace(/\s+-\s+/g, ' ')
                                                                           .replace(/\s{2,}/g, ' ')
                                                                           .trim();
                                                            // Also strip single lone dashes
                                                            clean = clean.replace(/^-|-$/g, '').trim();
                                                            return clean || raw;
                                                        })()}
                                                        {(txn.parsing_confidence_score > 0.8 || txn.enhanced_description) && (
                                                            <span title="AI Enriched Forensic Metadata" style={{ fontSize: 10, cursor: 'help' }}>✨</span>
                                                        )}
                                                    </div>
                                                </td>
                                                <td style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-muted)' }} title={refNo}>
                                                    {refNo.length > 18 ? `${refNo.substring(0, 16)}...` : refNo}
                                                </td>
                                                <td style={{ minWidth: 200, padding: '10px 12px' }}>
                                                    <div style={{ display: 'flex', alignItems: 'center', marginBottom: 2 }}>
                                                        <span style={{ 
                                                            fontSize: 9, 
                                                            fontWeight: 800, 
                                                            padding: '1px 4px', 
                                                            borderRadius: 3,
                                                            marginRight: 6,
                                                            background: isOutward ? 'rgba(239,68,68,0.1)' : 'rgba(16,185,129,0.1)',
                                                            color: isOutward ? '#f87171' : '#34d399',
                                                            border: `1px solid ${isOutward ? 'rgba(239,68,68,0.2)' : 'rgba(16,185,129,0.2)'}`
                                                        }}>
                                                            {isOutward ? 'TO' : 'FROM'}
                                                        </span>
                                                        <span style={{ 
                                                            fontSize: 12, 
                                                            fontWeight: 600, 
                                                            color: isMerchant ? 'var(--accent-cyan)' : 'var(--text-primary)',
                                                            whiteSpace: 'nowrap',
                                                            overflow: 'hidden',
                                                            textOverflow: 'ellipsis',
                                                            maxWidth: 180
                                                        }} title={partyName}>
                                                            {partyName}
                                                        </span>
                                                        {txn.parsing_confidence_score !== undefined && (
                                                            <div style={{
                                                                marginLeft: 'auto',
                                                                display: 'flex',
                                                                alignItems: 'center',
                                                                gap: 4
                                                            }} title={`AI Confidence: ${(txn.parsing_confidence_score * 100).toFixed(0)}%`}>
                                                                <div style={{
                                                                    width: 6, height: 6, borderRadius: '50%',
                                                                    background: txn.parsing_confidence_score > 0.9 ? '#10b981' : txn.parsing_confidence_score > 0.6 ? '#f59e0b' : '#ef4444'
                                                                }} />
                                                                <span style={{ fontSize: 9, color: 'var(--text-muted)', fontWeight: 600 }}>
                                                                    {(txn.parsing_confidence_score * 100).toFixed(0)}%
                                                                </span>
                                                            </div>
                                                        )}
                                                        {isMerchant && (
                                                            <span style={{ 
                                                                marginLeft: 6, 
                                                                fontSize: 8, 
                                                                fontWeight: 700, 
                                                                padding: '1px 4px', 
                                                                borderRadius: 4,
                                                                background: 'rgba(34,211,238,0.1)',
                                                                color: '#22d3ee',
                                                                border: '1px solid rgba(34,211,238,0.2)'
                                                            }}>🛒 MERCHANT</span>
                                                        )}
                                                    </div>
                                                    <div style={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
                                                        {partyBank && !partyName.includes(partyBank) && (
                                                            <div style={{ fontSize: 9, color: 'var(--accent-blue)', opacity: 0.9, fontWeight: 700, marginBottom: 1 }}>
                                                                🏦 {partyBank}
                                                            </div>
                                                        )}
                                                        {partyAccount && (
                                                            <div style={{ fontSize: 10, color: 'var(--text-secondary)', letterSpacing: '0.01em', background: 'rgba(59, 130, 246, 0.05)', padding: '1px 6px', borderRadius: 4, display: 'inline-block', marginTop: 2 }}>
                                                                <span style={{ opacity: 0.7, fontWeight: 800, marginRight: 4, color: 'var(--accent-blue)', fontSize: 9 }}>ACC</span>
                                                                <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 600 }}>{partyAccount}</span>
                                                            </div>
                                                        )}
                                                        {partyHandle && (
                                                            <div style={{ fontSize: 10, color: 'var(--text-secondary)', letterSpacing: '0.01em', background: 'rgba(34, 211, 238, 0.05)', padding: '1px 6px', borderRadius: 4, display: 'inline-block', marginTop: 2 }}>
                                                                <span style={{ opacity: 0.7, fontWeight: 800, marginRight: 4, color: 'var(--accent-cyan)', fontSize: 9 }}>VPA</span>
                                                                <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 600 }}>{partyHandle}</span>
                                                            </div>
                                                        )}
                                                        {partyMobile && (
                                                            <div style={{ fontSize: 10, color: 'var(--text-secondary)', letterSpacing: '0.01em', background: 'rgba(168, 85, 247, 0.05)', padding: '1px 6px', borderRadius: 4, display: 'inline-block', marginTop: 2 }}>
                                                                <span style={{ opacity: 0.7, fontWeight: 800, marginRight: 4, color: '#a855f7', fontSize: 9 }}>MOB</span>
                                                                <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 600 }}>{partyMobile}</span>
                                                            </div>
                                                        )}
                                                        {finalRef && (
                                                            <div style={{ fontSize: 10, color: 'var(--text-secondary)', letterSpacing: '0.01em', background: isRRN ? 'rgba(34, 211, 238, 0.05)' : 'rgba(148, 163, 184, 0.1)', padding: '1px 6px', borderRadius: 4, display: 'inline-block', marginTop: 2 }}>
                                                                <span style={{ opacity: 0.7, fontWeight: 800, marginRight: 4, color: isRRN ? 'var(--accent-cyan)' : '#94a3b8', fontSize: 9 }}>{isRRN ? 'RRN' : 'REF'}</span>
                                                                <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 600 }}>{finalRef}</span>
                                                            </div>
                                                        )}
                                                        {/* Mobile number fallback from counterparty if no dedicated fields present */}
                                                        {!partyAccount && !partyHandle && !partyMobile && txn.counterparty?.match(/^\d{10}$/) && (
                                                            <div style={{ fontSize: 10, color: 'var(--text-secondary)' }}>
                                                                <span style={{ opacity: 0.5, fontWeight: 700, marginRight: 4 }}>MOB:</span>
                                                                {txn.counterparty}
                                                            </div>
                                                        )}
                                                    </div>
                                                </td>
                                                <td style={{ textAlign: 'right', fontWeight: 600, color: txn.debit > 0 ? '#ef4444' : 'inherit', fontSize: 13 }}>
                                                    {txn.debit > 0 ? formatAmount(txn.debit) : '—'}
                                                </td>
                                                <td style={{ textAlign: 'right', fontWeight: 600, color: txn.credit > 0 ? '#10b981' : 'inherit' }}>
                                                    {txn.credit > 0 ? formatAmount(txn.credit) : '—'}
                                                </td>
                                                <td style={{ textAlign: 'right', fontWeight: 600, fontFamily: 'var(--font-mono)', fontSize: 12 }}>
                                                    {formatAmount(txn.balance, true)}
                                                </td>
                                                <td style={{ textAlign: 'right' }}>
                                                    <button
                                                        className="btn btn-ghost btn-sm"
                                                        onClick={() => setSelectedTxn(txn)}
                                                        style={{ padding: '2px 8px' }}
                                                    >
                                                        🔎 Detail
                                                    </button>
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>

                        <div className="pagination">
                            <span>Page {data.page} of {data.total_pages} ({data.total} records)</span>
                            <div className="pagination-buttons">
                                <button className="btn btn-ghost btn-sm" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>
                                    ← Previous
                                </button>
                                <button className="btn btn-ghost btn-sm" disabled={page >= data.total_pages} onClick={() => setPage(p => p + 1)}>
                                    Next →
                                </button>
                            </div>
                        </div>

                        {selectedTxn && (
                            <TransactionDetailModal
                                transaction={selectedTxn}
                                onClose={() => setSelectedTxn(null)}
                            />
                        )}
                    </>
                )}
            </div>
        </div>
    );
}
