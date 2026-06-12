import React, { useState, useCallback } from 'react';
import Sidebar from './components/Sidebar';
import Dashboard from './components/Dashboard';
import UploadPanel from './components/UploadPanel';
import TransactionTable from './components/TransactionTable';
import FundTrailGraph from './components/FundTrailGraph';
import AnomalyPanel from './components/AnomalyPanel';
import ReportPanel from './components/ReportPanel';
import AnalyticsPanel from './components/AnalyticsPanel';
import { resetSession, getStats } from './utils/api';
import InvestigatorAssistant from './components/InvestigatorAssistant';

export default function App() {
    const [activeView, setActiveView] = useState('dashboard');
    const [stats, setStats] = useState(null);
    const [dataLoaded, setDataLoaded] = useState(false);
    const [refreshKey, setRefreshKey] = useState(0);
    const [viewParams, setViewParams] = useState({});
    const [hasAttemptedFetch, setHasAttemptedFetch] = useState(false);

    const [theme, setTheme] = useState(localStorage.getItem('theme') || 'dark');

    React.useEffect(() => {
        document.documentElement.setAttribute('data-theme', theme);
        localStorage.setItem('theme', theme);
    }, [theme]);

    const toggleTheme = () => setTheme(prev => prev === 'dark' ? 'light' : 'dark');

    const [loading, setLoading] = useState(false);

    const fetchGlobalStats = useCallback(async () => {
        setLoading(true);
        try {
            const data = await getStats();
            setStats(data);
            setDataLoaded(!!data.data_loaded);
            if (!data.data_loaded && activeView !== 'upload') {
                setActiveView('upload');
            }
        } catch (err) {
            console.error("Failed to fetch stats:", err);
        } finally {
            setLoading(false);
            setHasAttemptedFetch(true);
        }
    }, [activeView]);

    // Check initial data status on mount
    React.useEffect(() => {
        fetchGlobalStats();
    }, []);

    const handleDataLoaded = useCallback(async () => {
        setLoading(true);
        try {
            await fetchGlobalStats();
            setRefreshKey(k => k + 1);
            setActiveView(prev => prev === 'upload' ? 'dashboard' : prev);
        } finally {
            setLoading(false);
        }
    }, [fetchGlobalStats]);

    const handleReset = useCallback(async () => {
        if (!window.confirm("Are you sure you want to clear all data and start a new case? This will refresh the page.")) return;
        setLoading(true);
        try {
            await resetSession();
            // The nuclear option: reload the entire browser page to wipe all state
            window.location.reload();
        } catch (err) {
            console.error("Reset failed:", err);
            // Even if the API call fails, we should still reload if the user is stuck
            if (window.confirm("Backend reset might have failed. Force refresh anyway?")) {
                window.location.reload();
            }
        } finally {
            setLoading(false);
        }
    }, []);

    const handleNavigate = useCallback((view, params = {}) => {
        setViewParams(params);
        setActiveView(view);
    }, []);

    const renderView = () => {
        switch (activeView) {
            case 'dashboard':
                return <Dashboard refreshKey={refreshKey} stats={stats} onNavigate={handleNavigate} onDataLoaded={handleDataLoaded} onReset={handleReset} />;
            case 'upload':
                return <UploadPanel onDataLoaded={handleDataLoaded} setLoading={setLoading} />;
            case 'transactions':
                return <TransactionTable refreshKey={refreshKey} />;
            case 'graph':
                return <FundTrailGraph refreshKey={refreshKey} initialParams={viewParams} />;
            case 'anomalies':
                return <AnomalyPanel refreshKey={refreshKey} />;
            case 'analytics':
                return <AnalyticsPanel refreshKey={refreshKey} dataLoaded={dataLoaded} />;
            case 'report':
                return <ReportPanel dataLoaded={dataLoaded} />;
            default:
                return <Dashboard refreshKey={refreshKey} stats={stats} onNavigate={handleNavigate} onDataLoaded={handleDataLoaded} onReset={handleReset} />;
        }
    };

    return (
        <div className="app-layout">
            <Sidebar activeView={activeView} onNavigate={handleNavigate} dataLoaded={dataLoaded} onReset={handleReset} theme={theme} toggleTheme={toggleTheme} />
            <main className="main-content">
                {renderView()}
            </main>
            <InvestigatorAssistant dataLoaded={dataLoaded} />
            
            {loading && (
                <div className="loading-overlay animate-fade-in">
                    <div className="loading-content">
                        <div className="loading-spinner"></div>
                        <h3>Processing Forensic Data...</h3>
                        <p>Analysing patterns, resolving entities, and mapping fund trails.</p>
                    </div>
                </div>
            )}
        </div>
    );
}
