import React from 'react';

const NAV_ITEMS = [
    { id: 'dashboard', icon: '📊', label: 'Dashboard' },
    { id: 'upload', icon: '📤', label: 'Upload Statement' },
    { id: 'analytics', icon: '📈', label: 'Account Analytics' },
    { id: 'transactions', icon: '💳', label: 'Transactions' },
    { id: 'graph', icon: '🕸️', label: 'Fund Trail Graph' },
    { id: 'anomalies', icon: '🚨', label: 'Anomaly Detection' },
    { id: 'report', icon: '📄', label: 'Generate Report' },
];

export default function Sidebar({ activeView, onNavigate, dataLoaded, onReset, theme, toggleTheme }) {
    return (
        <aside className="sidebar">
            <div className="sidebar-header">
                <div className="sidebar-logo">
                    <span className="sidebar-logo-icon">🔍</span>
                    <h1>FraudFindr</h1>
                </div>
                <div className="sidebar-subtitle">India • Academic Prototype</div>
            </div>

            <nav className="sidebar-nav">
                <div className="nav-section-title">Investigation</div>
                {NAV_ITEMS.map(item => (
                    <div
                        key={item.id}
                        className={`nav-item ${activeView === item.id ? 'active' : ''}`}
                        onClick={() => onNavigate(item.id)}
                    >
                        <span className="nav-item-icon">{item.icon}</span>
                        <span>{item.label}</span>
                    </div>
                ))}

                <div className="nav-section-title" style={{ marginTop: 16 }}>System Health</div>
                <div className="nav-item" style={{ cursor: 'default', padding: '6px 12px', fontSize: 11 }}>
                    <span className="nav-item-icon" style={{ fontSize: 14 }}>{dataLoaded ? '🟢' : '⚪'}</span>
                    <span style={{ flex: 1 }}>Forensic Session</span>
                    <span className="badge" style={{ fontSize: 9 }}>{dataLoaded ? 'ACTIVE' : 'IDLE'}</span>
                </div>
                <div className="nav-item" style={{ cursor: 'default', padding: '6px 12px', fontSize: 11 }}>
                    <span className="nav-item-icon" style={{ fontSize: 10, color: 'var(--accent-green)' }}>●</span>
                    <span style={{ flex: 1 }}>NVIDIA NIM Engine</span>
                    <span style={{ color: 'var(--text-muted)', fontSize: 9 }}>ONLINE</span>
                </div>
                <div className="nav-item" style={{ cursor: 'default', padding: '6px 12px', fontSize: 11 }}>
                    <span className="nav-item-icon" style={{ fontSize: 10, color: 'var(--accent-cyan)' }}>●</span>
                    <span style={{ flex: 1 }}>Gemini Forensic API</span>
                    <span style={{ color: 'var(--text-muted)', fontSize: 9 }}>STABLE</span>
                </div>

                <div
                    className="nav-item danger"
                    onClick={onReset}
                    title="Clear all statements and start a fresh case"
                    style={{ marginTop: 12 }}
                >
                    <span className="nav-item-icon">🔄</span>
                    <span>Start New Case</span>
                </div>

                <div className="nav-section-title" style={{ marginTop: 16 }}>Preferences</div>
                <div
                    className="nav-item"
                    onClick={toggleTheme}
                    title="Switch between Light and Dark mode"
                >
                    <span className="nav-item-icon">{theme === 'dark' ? '☀️' : '🌙'}</span>
                    <span>{theme === 'dark' ? 'Light Mode' : 'Stealth Mode (Dark)'}</span>
                </div>
            </nav>

            <div className="sidebar-footer">
                <div style={{ marginBottom: 4, fontWeight: 600, color: 'var(--text-secondary)' }}>
                    🇮🇳 Built for Indian LEAs
                </div>
                <div>BNS / BSA / DPDPA compliant</div>
                <div style={{ marginTop: 8, fontSize: 10 }}>v0.1.0-academic</div>
            </div>
        </aside>
    );
}
