import React, { useState, useRef } from 'react';
import { uploadStatement, loadDemoData, downloadSamplePdf, reprocessData } from '../utils/api';

export default function UploadPanel({ onDataLoaded }) {
    const [status, setStatus] = useState(null);
    const [loading, setLoading] = useState(false);
    const [dragover, setDragover] = useState(false);
    const [password, setPassword] = useState('');
    const [pattern, setPattern] = useState('MIXED');
    const [uploadProgress, setUploadProgress] = useState(null); // { current, total, filename, step }
    const fileRef = useRef(null);

    const handleUpload = async (files) => {
        if (!files || files.length === 0) return;
        setLoading(true);
        setStatus(null);
        
        const fileList = Array.from(files);
        const results = [];
        const errors = [];

        for (let i = 0; i < fileList.length; i++) {
            const file = fileList[i];
            setUploadProgress({ current: i + 1, total: fileList.length, filename: file.name, step: 'parsing' });
            
            try {
                // Step 1: Parsing & Hashing
                setUploadProgress(prev => ({ ...prev, step: 'parsing' }));
                const result = await uploadStatement(file, password);
                results.push(result);
                
                // Step 2: Forensic Analysis (Done by backend implicitly, but we simulate progress for UX)
                setUploadProgress(prev => ({ ...prev, step: 'forensics' }));
                await new Promise(r => setTimeout(r, 500)); // Small delay for visual feedback
            } catch (err) {
                errors.push({ filename: file.name, error: err.message });
            }
        }

        if (results.length > 0) {
            setStatus({
                type: 'success',
                message: `Processed ${results.length} files successfully.`,
                details: {
                    mergedCount: results.reduce((acc, r) => acc + r.total_transactions, 0),
                    files: results.map(r => r.filename)
                }
            });
            onDataLoaded && onDataLoaded();
        }

        if (errors.length > 0) {
            setStatus({
                type: 'error',
                message: `Failed to process ${errors.length} files.`,
                errorDetails: errors
            });
        }
        
        setLoading(false);
        setUploadProgress(null);
        setPassword(''); // Clear password after attempt
    };

    const handleDemoLoad = async (bankFormat) => {
        setLoading(true);
        setStatus(null);
        try {
            const result = await loadDemoData(bankFormat, 8, 250, 0.2, pattern);
            setStatus({
                type: 'success',
                message: result.message,
                details: {
                    bank: result.bank_format,
                    transactions: result.total_transactions,
                    accounts: result.total_accounts,
                    anomalies: result.anomalies_detected,
                }
            });
            onDataLoaded && onDataLoaded();
        } catch (err) {
            setStatus({ type: 'error', message: err.message });
        }
        setLoading(false);
    };

    const handleReprocess = async () => {
        setLoading(true);
        setStatus(null);
        try {
            const result = await reprocessData();
            setStatus({
                type: 'success',
                message: result.message,
                details: {
                    transactions: result.total_reprocessed,
                }
            });
            onDataLoaded && onDataLoaded();
        } catch (err) {
            setStatus({ type: 'error', message: err.message });
        }
        setLoading(false);
    };

    const handleDrop = (e) => {
        e.preventDefault();
        setDragover(false);
        const files = e.dataTransfer.files;
        if (files && files.length > 0) handleUpload(files);
    };

    return (
        <div className="animate-fade-in">
            <div className="card" style={{ marginBottom: 20 }}>
                <div className="card-header">
                    <div className="card-title">
                        <span className="card-title-icon">📤</span>
                        Upload Bank Statement
                    </div>
                    <span className="badge badge-upi">SBI & HDFC Supported</span>
                </div>

                <div
                    className={`upload-area ${dragover ? 'dragover' : ''}`}
                    onClick={() => fileRef.current?.click()}
                    onDragOver={(e) => { e.preventDefault(); setDragover(true); }}
                    onDragLeave={() => setDragover(false)}
                    onDrop={handleDrop}
                >
                    <div className="upload-area-icon">
                        {loading ? (
                            <div className="loading-pulse">📂</div>
                        ) : '📄'}
                    </div>
                    <h3>
                        {loading 
                            ? `Processing: ${uploadProgress?.filename || 'Evidence'}` 
                            : 'Drop one or multiple PDF/CSV statements here'}
                    </h3>
                    <p>Supports SBI and HDFC bank statement formats. Files are merged for multi-hop analysis.</p>
                    
                    {loading && uploadProgress && (
                        <div style={{ marginTop: 20, width: '100%', maxWidth: 400, margin: '20px auto 0' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: 'var(--text-muted)', marginBottom: 8 }}>
                                <span>File {uploadProgress.current} of {uploadProgress.total}</span>
                                <span>{uploadProgress.step === 'parsing' ? '🔍 Parsing Statement...' : '🕸️ Running Forensic Engine...'}</span>
                            </div>
                            <div style={{ height: 6, background: 'rgba(255,255,255,0.05)', borderRadius: 3, overflow: 'hidden' }}>
                                <div style={{ 
                                    height: '100%', 
                                    width: `${(uploadProgress.current / uploadProgress.total) * 100}%`, 
                                    background: 'var(--accent-blue)',
                                    transition: 'width 0.3s ease'
                                }} />
                            </div>
                        </div>
                    )}
                    <div className="upload-info">
                        <span className="upload-info-badge">📋 PDF & CSV Supported</span>
                        <span className="upload-info-badge">🏦 Auto-Detection</span>
                        <span className="upload-info-badge">🔒 SHA-256 Hashed</span>
                    </div>
                </div>

                <div style={{ padding: '0 20px 20px' }}>
                    <div style={{ marginBottom: 10, fontSize: 13, fontWeight: 500, color: 'var(--text-secondary)' }}>
                        🔒 PDF Password (if protected)
                    </div>
                    <input
                        type="password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="Enter PDF password"
                        style={{
                            width: '100%',
                            padding: '10px 14px',
                            borderRadius: 8,
                            border: '1px solid var(--border-subtle)',
                            background: 'var(--bg-secondary)',
                            color: 'var(--text-primary)',
                            fontSize: 14
                        }}
                    />
                </div>

                <input
                    ref={fileRef}
                    type="file"
                    accept=".pdf,.csv"
                    multiple
                    style={{ display: 'none' }}
                    onChange={(e) => handleUpload(e.target.files)}
                />
            </div>

            <div className="card" style={{ marginBottom: 20 }}>
                <div className="card-header">
                    <div className="card-title">
                        <span className="card-title-icon">🧪</span>
                        Load Demo Data
                    </div>
                    <span className="badge badge-govt">Synthetic</span>
                </div>
                <p style={{ color: 'var(--text-secondary)', fontSize: 13, marginBottom: 16 }}>
                    Generate synthetic Indian bank statements with embedded fraud patterns
                    (mule chains, structuring, velocity spikes) for demonstration.
                </p>
                <div style={{ marginBottom: 16 }}>
                    <div style={{ marginBottom: 6, fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)' }}>Select Fraud Archetype</div>
                    <select
                        value={pattern}
                        onChange={(e) => setPattern(e.target.value)}
                        style={{
                            width: '100%',
                            padding: '8px 12px',
                            borderRadius: 6,
                            background: 'var(--bg-input)',
                            border: '1px solid var(--border-subtle)',
                            color: 'var(--text-primary)',
                            fontSize: 13,
                        }}
                    >
                        <option value="MIXED">Mixed (Mule Chain, Velocity, Structuring)</option>
                        <option value="MULE_CHAIN">Mule Network (Layering & Cash-Out)</option>
                        <option value="CIRCULAR">Circular Trading (Self-Funding Loop)</option>
                        <option value="STRUCTURING">Structuring (Smurfing Deposits)</option>
                        <option value="VELOCITY">Velocity Spikes (Rapid Transactions)</option>
                    </select>
                </div>
                <div className="demo-buttons">
                    <button className="btn btn-primary" onClick={() => handleDemoLoad('SBI')} disabled={loading}>
                        🏦 Load SBI Demo
                    </button>
                    <button className="btn btn-primary" onClick={() => handleDemoLoad('HDFC')} disabled={loading}>
                        🏦 Load HDFC Demo
                    </button>
                </div>
                <div style={{ marginTop: 20, paddingTop: 16, borderTop: '1px solid var(--border-subtle)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                        <strong style={{ color: 'var(--text-primary)' }}>Updated parser?</strong> Clear stale data without re-uploading.
                    </div>
                    <button className="btn btn-secondary btn-sm" onClick={handleReprocess} disabled={loading} style={{ border: '1px dashed var(--accent-orange)' }}>
                        🔄 Reprocess Loaded Data
                    </button>
                </div>
            </div>

            <div className="card" style={{ marginBottom: 20 }}>
                <div className="card-header">
                    <div className="card-title">
                        <span className="card-title-icon">📥</span>
                        Download Sample PDFs
                    </div>
                    <span className="badge">For Testing</span>
                </div>
                <p style={{ color: 'var(--text-secondary)', fontSize: 13, marginBottom: 16 }}>
                    Download realistic synthetic PDFs to test the upload and password-protection features.
                </p>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                    <div className="demo-buttons" style={{ gridTemplateColumns: '1fr 1fr' }}>
                        <button className="btn btn-secondary" onClick={() => downloadSamplePdf('SBI')} title="Download standard SBI PDF">
                            📄 SBI Sample
                        </button>
                        <button className="btn btn-secondary" onClick={() => downloadSamplePdf('HDFC')} title="Download standard HDFC PDF">
                            📄 HDFC Sample
                        </button>
                    </div>

                    <div className="demo-buttons" style={{ gridTemplateColumns: '1fr 1fr' }}>
                        <button className="btn btn-secondary" style={{ border: '1px dashed var(--accent-red)' }}
                            onClick={() => downloadSamplePdf('SBI', 'demo1234')} title="Protected with: demo1234">
                            🔐 SBI Protected
                        </button>
                        <button className="btn btn-secondary" style={{ border: '1px dashed var(--accent-red)' }}
                            onClick={() => downloadSamplePdf('HDFC', 'demo1234')} title="Protected with: demo1234">
                            🔐 HDFC Protected
                        </button>
                    </div>
                    <div style={{ fontSize: 11, color: 'var(--text-secondary)', textAlign: 'center' }}>
                        Password for protected files: <code style={{ color: 'var(--accent-red)' }}>demo1234</code>
                    </div>
                </div>
            </div>

            {status && (
                <div className={`status-message ${status.type} animate-fade-in`}>
                    <span>{status.type === 'success' ? '✅' : '❌'}</span>
                    <div>
                        <div style={{ fontWeight: 600 }}>{status.message}</div>
                        {status.details && (
                            <div style={{ fontSize: 12, marginTop: 4, color: 'var(--text-secondary)' }}>
                                {status.details.bank && <span>Bank: {status.details.bank} • </span>}
                                {status.details.transactions && <span>{status.details.transactions} transactions • </span>}
                                {status.details.accounts && <span>{status.details.accounts} accounts • </span>}
                                {status.details.anomalies !== undefined && <span>{status.details.anomalies} anomalies detected • </span>}
                                {status.details.hash && <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}>Hash: {status.details.hash.slice(0, 16)}...</span>}
                            </div>
                        )}
                    </div>
                </div>
            )}

            <div className="card" style={{ marginTop: 20 }}>
                <div className="card-title" style={{ marginBottom: 12 }}>
                    <span className="card-title-icon">ℹ️</span>
                    Supported Formats
                </div>
                <div className="grid-2">
                    <div>
                        <h4 style={{ color: 'var(--accent-blue)', fontSize: 13, marginBottom: 8 }}>
                            🏦 SBI (State Bank of India)
                        </h4>
                        <div style={{ fontSize: 12, color: 'var(--text-secondary)', fontFamily: 'var(--font-mono)', lineHeight: 1.8 }}>
                            Txn Date, Value Date, Description,<br />
                            Ref No./Cheque No., Debit, Credit, Balance
                        </div>
                    </div>
                    <div>
                        <h4 style={{ color: 'var(--accent-cyan)', fontSize: 13, marginBottom: 8 }}>
                            🏦 HDFC Bank
                        </h4>
                        <div style={{ fontSize: 12, color: 'var(--text-secondary)', fontFamily: 'var(--font-mono)', lineHeight: 1.8 }}>
                            Date, Narration, Chq./Ref.No.,<br />
                            Value Dt, Withdrawal Amt., Deposit Amt., Closing Balance
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
}
