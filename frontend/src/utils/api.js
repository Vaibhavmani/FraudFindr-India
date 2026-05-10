const API_BASE = '/api';

export async function uploadStatement(file, password = '') {
    const formData = new FormData();
    formData.append('file', file);
    if (password) {
        formData.append('password', password);
    }
    const res = await fetch(`${API_BASE}/upload`, {
        method: 'POST',
        body: formData,
    });
    if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Upload failed');
    }
    return res.json();
}

export async function loadDemoData(bankFormat = 'SBI', numAccounts = 8, numTransactions = 250, fraudRatio = 0.2, pattern = 'MIXED') {
    const res = await fetch(`${API_BASE}/demo-data`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            bank_format: bankFormat,
            num_accounts: numAccounts,
            num_transactions: numTransactions,
            fraud_ratio: fraudRatio,
            pattern: pattern,
        }),
    });
    if (!res.ok) throw new Error('Failed to load demo data');
    return res.json();
}

export async function getTransactions(page = 1, perPage = 50, typeFilter = '', riskFilter = '', search = '', dirFilter = '') {
    const params = new URLSearchParams({ page, per_page: perPage });
    if (typeFilter) params.set('type_filter', typeFilter);
    if (riskFilter) params.set('risk_filter', riskFilter);
    if (search) params.set('search', search);
    if (dirFilter) params.set('dir_filter', dirFilter);
    const res = await fetch(`${API_BASE}/transactions?${params}`);
    return res.json();
}

export async function getGraph(filters = {}) {
    const params = new URLSearchParams();
    if (filters.minVolume) params.set('min_volume', filters.minVolume);
    if (filters.minRisk) params.set('min_risk', filters.minRisk);
    if (filters.startDate) params.set('start_date', filters.startDate);
    if (filters.endDate) params.set('end_date', filters.endDate);
    if (filters.minTxnAmount) params.set('min_txn_amount', filters.minTxnAmount);
    if (filters.maxTxnAmount) params.set('max_txn_amount', filters.maxTxnAmount);
    if (filters.perspective) params.set('perspective', filters.perspective);
    
    const res = await fetch(`${API_BASE}/graph?${params}`);
    return res.json();
}

export async function getAnomalies() {
    const res = await fetch(`${API_BASE}/anomalies`);
    return res.json();
}

export async function getStats() {
    const res = await fetch(`${API_BASE}/stats`);
    return res.json();
}

export async function getAnalytics() {
    const res = await fetch(`${API_BASE}/analytics/v2`);
    return res.json();
}

export async function generateReport(config) {
    const res = await fetch(`${API_BASE}/report`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config),
    });
    if (!res.ok) {
        let detail = 'Report generation failed';
        try {
            const err = await res.json();
            detail = err.detail || detail;
        } catch (e) {
            detail = `Server error (Status: ${res.status}). Please restart the backend.`;
        }
        throw new Error(detail);
    }
    const blob = await res.blob();
    const pdfBlob = new Blob([blob], { type: 'application/pdf' });
    const url = window.URL.createObjectURL(pdfBlob);

    const safeCase = (config.case_number || 'Case').replace(/[\\/:*?"<>|]/g, '_');
    const dateStr = new Date().toISOString().slice(0, 10);
    const filename = `FraudFindr_Report_${safeCase}_${dateStr}.pdf`;

    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();

    setTimeout(() => {
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);
    }, 2000);
}

export async function downloadSamplePdf(bank, password = '') {
    const params = new URLSearchParams();
    if (password) params.set('password', password);
    const url = `${API_BASE}/sample-pdf/${bank}${password ? '?' + params.toString() : ''}`;

    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to download sample PDF');

    const blob = await res.blob();
    const downloadUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = downloadUrl;
    const suffix = password ? '_protected' : '';
    a.download = `sample_${bank.toLowerCase()}_statement${suffix}.pdf`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(downloadUrl);
}

export async function resetSession() {
    const res = await fetch(`${API_BASE}/restart-case`, {
        method: 'GET',
    });
    if (!res.ok) {
        let detail = 'Failed to reset session';
        try {
            const err = await res.json();
            detail = err.detail || detail;
        } catch (e) {
            detail = `${detail} (Status: ${res.status})`;
        }
        throw new Error(detail);
    }
    return res.json();
}

export async function reprocessData() {
    const res = await fetch(`${API_BASE}/reprocess`, {
        method: 'POST',
    });
    if (!res.ok) throw new Error('Reprocessing failed');
    return res.json();
}
