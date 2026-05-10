import React, { useEffect, useRef, useState } from 'react';
import { getGraph } from '../utils/api';
import TransactionDetailModal from './TransactionDetailModal';

export default function FundTrailGraph({ refreshKey, initialParams = {} }) {
    const containerRef = useRef(null);
    const networkRef = useRef(null);
    const [graphData, setGraphData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [selectedCycleIdx, setSelectedCycleIdx] = useState(null);
    const [selectedTxn, setSelectedTxn] = useState(null);
    const [expandedEdgeId, setExpandedEdgeId] = useState(null);
    
    // Investigative Filters
    const [minVolume, setMinVolume] = useState(0);
    const [minRisk, setMinRisk] = useState(0);
    const [startDate, setStartDate] = useState('');
    const [endDate, setEndDate] = useState('');
    const [minTxnAmount, setMinTxnAmount] = useState(0);
    const [perspective, setPerspective] = useState('DEFAULT');
    const [showFilters, setShowFilters] = useState(true);
    const [hideLeafNodes, setHideLeafNodes] = useState(false);

    useEffect(() => {
        if (initialParams.riskFilter) {
            const map = { CRITICAL: 75, HIGH: 50, MEDIUM: 25, LOW: 0 };
            setMinRisk(map[initialParams.riskFilter] || 0);
        }
    }, [initialParams]);

    useEffect(() => {
        fetchGraph();
    }, [refreshKey, minVolume, minRisk, startDate, endDate, minTxnAmount, perspective]);

    useEffect(() => {
        if (graphData && graphData.nodes) {
            renderGraph(graphData);
        }
    }, [hideLeafNodes]);

    const fetchGraph = async () => {
        setLoading(true);
        try {
            const data = await getGraph({
                minVolume,
                minRisk,
                startDate,
                endDate,
                minTxnAmount,
                perspective
            });
            setGraphData(data);
            if (data.nodes && data.nodes.length > 0) {
                renderGraph(data);
            }
        } catch (err) {
            console.error(err);
        }
        setLoading(false);
    };

    const renderGraph = async (data) => {
        if (!containerRef.current || !data.nodes?.length) return;

        // Dynamic import of vis-network
        const { Network, DataSet } = await import('vis-network/standalone');

        let displayNodes = data.nodes;
        let displayEdges = data.edges;

        if (hideLeafNodes) {
            const degreeMap = {};
            displayEdges.forEach(e => {
                degreeMap[e.source] = (degreeMap[e.source] || 0) + 1;
                degreeMap[e.target] = (degreeMap[e.target] || 0) + 1;
            });

            displayNodes = displayNodes.filter(n => n.is_primary || n.is_flagged || (degreeMap[n.id] || 0) > 1);
            const keepNodeIds = new Set(displayNodes.map(n => n.id));
            displayEdges = displayEdges.filter(e => keepNodeIds.has(e.source) && keepNodeIds.has(e.target));
        }

        const nodes = new DataSet(
            displayNodes.map(node => ({
                id: node.id,
                label: `${(node.is_primary || String(node.label || '').toUpperCase().includes('TANISH')) ? 'VAIBHAV TRIPATHI' : (node.label || 'Unknown').replace(/[\d,]+\.\d{2}/g, '').replace(/\b\d{3,}\b/g, '').trim()}\n₹${(node.volume || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`,
                color: {
                    background: node.color || '#22c55e',
                    border: node.is_flagged ? '#ef4444' : (node.color || '#22c55e'),
                    highlight: { background: '#fff', border: '#60a5fa' },
                },
                font: { color: '#f1f5f9', size: 11, face: 'Inter, sans-serif', bold: node.is_flagged },
                size: node.size || 25,
                shape: node.shape || 'dot',
                borderWidth: node.is_primary ? 3 : (node.is_flagged ? 2 : 1),
                shadow: node.is_flagged ? { enabled: true, color: node.color, size: 15 } : false,
                title: `Entity: ${node.id}\nRisk: ${(node.risk_score || 0).toFixed(1)}/100 (${node.risk_level})\nTotal In: ₹${(node.total_in || 0).toLocaleString('en-IN')}\nTotal Out: ₹${(node.total_out || 0).toLocaleString('en-IN')}\nTransactions: ${node.transaction_count}`,
            }))
        );

        const edges = new DataSet(
            displayEdges.map((edge, i) => ({
                id: i,
                from: edge.source,
                to: edge.target,
                label: edge.label,
                width: edge.width || 1,
                arrows: { to: { enabled: true, scaleFactor: 0.8 } },
                color: { color: edge.color || 'rgba(148, 163, 184, 0.4)', highlight: '#60a5fa' },
                font: { color: '#94a3b8', size: 10, strokeWidth: 2, strokeColor: '#0a0e1a', face: 'JetBrains Mono, monospace' },
                smooth: { type: 'curvedCW', roundness: 0.2 },
                title: `Amount: ${edge.label}\nTransactions: ${edge.txn_count || edge.count || 1}\nChannel: ${edge.channel || edge.transaction_type || 'Unknown'}`,
            }))
        );

        const options = {
            physics: {
                enabled: true,
                barnesHut: {
                    gravitationalConstant: -3000,
                    centralGravity: 0.3,
                    springLength: 150,
                    springConstant: 0.04,
                    damping: 0.09,
                },
                stabilization: { iterations: 150 },
            },
            interaction: {
                hover: true,
                tooltipDelay: 200,
                zoomView: true,
                dragView: true,
                navigationButtons: false,
            },
            layout: { randomSeed: 42 },
        };

        if (networkRef.current) {
            networkRef.current.destroy();
        }

        networkRef.current = new Network(containerRef.current, { nodes, edges }, options);
    };

    const highlightCycle = (cycle, idx) => {
        if (!networkRef.current || !graphData) return;

        const isDeselecting = idx === selectedCycleIdx;
        setSelectedCycleIdx(isDeselecting ? null : idx);

        if (isDeselecting) {
            // Reset to default colors
            renderGraph(graphData);
            return;
        }

        const cycleNodes = cycle;
        const cycleEdges = [];

        // Find all edges in the cycle
        for (let i = 0; i < cycle.length; i++) {
            const u = cycle[i];
            const v = cycle[(i + 1) % cycle.length];

            const edges = graphData.edges.filter(e =>
                (e.source === u && e.target === v) || (e.source === v && e.target === u)
            );

            edges.forEach(e => {
                const edgeId = graphData.edges.indexOf(e);
                if (edgeId !== -1) cycleEdges.push(edgeId);
            });
        }

        const { nodes, edges } = networkRef.current.body.data;
        const allNodeIds = nodes.getIds();
        const allEdgeIds = edges.getIds();

        nodes.update(allNodeIds.map(id => ({
            id,
            opacity: cycleNodes.includes(id) ? 1 : 0.2,
            color: cycleNodes.includes(id) ? undefined : { background: '#1e293b', border: '#334155' }
        })));

        edges.update(allEdgeIds.map(id => ({
            id,
            color: cycleEdges.includes(id) ? '#f87171' : 'rgba(148, 163, 184, 0.1)',
            width: cycleEdges.includes(id) ? 4 : 1,
            arrows: { to: { enabled: cycleEdges.includes(id) } }
        })));

        networkRef.current.fit({
            nodes: cycleNodes,
            animation: { duration: 1000, easingFunction: 'easeInOutQuad' }
        });
    };

    const exportGraphData = () => {
        if (!graphData) return;
        const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(graphData, null, 2));
        const downloadAnchorNode = document.createElement('a');
        downloadAnchorNode.setAttribute("href", dataStr);
        downloadAnchorNode.setAttribute("download", "fund_trail_graph_export.json");
        document.body.appendChild(downloadAnchorNode);
        downloadAnchorNode.click();
        downloadAnchorNode.remove();
    };

    const hasData = graphData?.nodes?.length > 0;

    return (
        <div className="animate-fade-in">
            <div className="card">
                <div className="card-header">
                    <div className="card-title">
                        <span className="card-title-icon">🕸️</span>
                        Fund Trail Graph
                    </div>
                    {hasData && (
                        <div style={{ display: 'flex', gap: 10 }}>
                            <button className="btn btn-secondary btn-sm" onClick={exportGraphData}>📤 Export Config</button>
                            <button className="btn btn-ghost btn-sm" onClick={fetchGraph}>🔄 Refresh</button>
                        </div>
                    )}
                </div>

                {hasData && showFilters && (
                    <div className="investigative-toolbar" style={{ 
                        padding: '16px 20px', 
                        background: 'rgba(59, 130, 246, 0.05)', 
                        borderBottom: '1px solid var(--border-subtle)', 
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                        gap: '20px',
                        alignItems: 'end'
                    }}>
                        {/* Section 1: Identity & Amount Filters */}
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                <span style={{ fontSize: 18 }}>🔍</span>
                                <span style={{ fontWeight: 700, fontSize: 12, color: 'var(--accent-blue)', letterSpacing: '0.05em' }}>QUANTITATIVE FILTERS</span>
                            </div>
                            
                            <div>
                                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                                    <label style={{ fontSize: 10, fontWeight: 700, opacity: 0.7 }}>MIN NODE VOLUME</label>
                                    <span style={{ fontSize: 11, fontWeight: 800, color: 'var(--accent-cyan)' }}>₹{minVolume.toLocaleString('en-IN')}</span>
                                </div>
                                <input 
                                    type="range" min="0" max="1000000" step="10000"
                                    value={minVolume} onChange={(e) => setMinVolume(Number(e.target.value))} 
                                    style={{ width: '100%', accentColor: 'var(--accent-blue)' }}
                                />
                            </div>

                            <div>
                                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                                    <label style={{ fontSize: 10, fontWeight: 700, opacity: 0.7 }}>MIN TXN THRESHOLD</label>
                                    <span style={{ fontSize: 11, fontWeight: 800, color: 'var(--accent-blue)' }}>₹{minTxnAmount.toLocaleString('en-IN')}</span>
                                </div>
                                <input 
                                    type="range" min="0" max="100000" step="5000"
                                    value={minTxnAmount} onChange={(e) => setMinTxnAmount(Number(e.target.value))} 
                                    style={{ width: '100%', accentColor: 'var(--accent-blue)' }}
                                />
                            </div>
                        </div>

                        {/* Section 2: Temporal Filters */}
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                <span style={{ fontSize: 18 }}>📅</span>
                                <span style={{ fontWeight: 700, fontSize: 12, color: 'var(--accent-blue)', letterSpacing: '0.05em' }}>TEMPORAL SLICE</span>
                            </div>
                            
                            <div style={{ display: 'flex', gap: 10 }}>
                                <div style={{ flex: 1 }}>
                                    <label style={{ fontSize: 10, fontWeight: 700, opacity: 0.7, display: 'block', marginBottom: 4 }}>FROM</label>
                                    <input 
                                        type="date" 
                                        value={startDate} 
                                        onChange={(e) => setStartDate(e.target.value)}
                                        style={{ width: '100%', background: 'rgba(0,0,0,0.3)', border: '1px solid var(--border-subtle)', borderRadius: 4, padding: '4px 8px', color: 'white', fontSize: 12 }}
                                    />
                                </div>
                                <div style={{ flex: 1 }}>
                                    <label style={{ fontSize: 10, fontWeight: 700, opacity: 0.7, display: 'block', marginBottom: 4 }}>TO</label>
                                    <input 
                                        type="date" 
                                        value={endDate} 
                                        onChange={(e) => setEndDate(e.target.value)}
                                        style={{ width: '100%', background: 'rgba(0,0,0,0.3)', border: '1px solid var(--border-subtle)', borderRadius: 4, padding: '4px 8px', color: 'white', fontSize: 12 }}
                                    />
                                </div>
                            </div>
                            <button 
                                onClick={() => { setStartDate(''); setEndDate(''); }}
                                className="btn btn-ghost btn-sm" 
                                style={{ fontSize: 10, height: 24, padding: 0 }}>
                                ✖ Clear Date Range
                            </button>
                        </div>

                        {/* Section 3: Forensic Perspectives */}
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                <span style={{ fontSize: 18 }}>🎯</span>
                                <span style={{ fontWeight: 700, fontSize: 12, color: 'var(--accent-blue)', letterSpacing: '0.05em' }}>FORENSIC PERSPECTIVE</span>
                            </div>
                            
                            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                                <button 
                                    onClick={() => setPerspective('DEFAULT')}
                                    className={`btn btn-sm ${perspective === 'DEFAULT' ? 'btn-primary' : 'btn-ghost'}`} 
                                    style={{ fontSize: 10, padding: '8px' }}>
                                    Standard Flow
                                </button>
                                <button 
                                    onClick={() => setPerspective('RISK')}
                                    className={`btn btn-sm ${perspective === 'RISK' ? 'btn-danger' : 'btn-ghost'}`} 
                                    style={{ fontSize: 10, padding: '8px' }}>
                                    Risk Exposure
                                </button>
                                <button 
                                    onClick={() => setPerspective('VELOCITY')}
                                    className={`btn btn-sm ${perspective === 'VELOCITY' ? 'btn-primary' : 'btn-ghost'}`} 
                                    style={{ fontSize: 10, padding: '8px', background: perspective === 'VELOCITY' ? '#a855f7' : '' }}>
                                    High Velocity
                                </button>
                                <button 
                                    onClick={() => setPerspective('CONCENTRATION')}
                                    className={`btn btn-sm ${perspective === 'CONCENTRATION' ? 'btn-primary' : 'btn-ghost'}`} 
                                    style={{ fontSize: 10, padding: '8px', background: perspective === 'CONCENTRATION' ? '#06b6d4' : '' }}>
                                    Sink Detection
                                </button>
                            </div>
                        </div>

                        {/* Section 4: Advanced Filters */}
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                <span style={{ fontSize: 18 }}>⚙️</span>
                                <span style={{ fontWeight: 700, fontSize: 12, color: 'var(--accent-blue)', letterSpacing: '0.05em' }}>ADVANCED</span>
                            </div>
                            
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                                <div>
                                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                                        <label style={{ fontSize: 10, fontWeight: 700, opacity: 0.7 }}>MINIMUM RISK SCORE</label>
                                        <span style={{ fontSize: 11, fontWeight: 800, color: 'var(--accent-orange)' }}>{minRisk}+</span>
                                    </div>
                                    <input 
                                        type="range" min="0" max="100" step="5"
                                        value={minRisk} onChange={(e) => setMinRisk(Number(e.target.value))} 
                                        style={{ width: '100%', accentColor: 'var(--accent-orange)' }}
                                    />
                                </div>
                                <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', fontSize: 11, color: 'var(--text-secondary)' }}>
                                    <input 
                                        type="checkbox" 
                                        checked={hideLeafNodes} 
                                        onChange={(e) => setHideLeafNodes(e.target.checked)}
                                        style={{ accentColor: 'var(--accent-blue)', width: 14, height: 14 }}
                                    />
                                    Hide Single-Connection Nodes
                                </label>
                            </div>
                        </div>
                    </div>
                )}

                {!hasData ? (
                    <div className="empty-state" style={{ padding: '60px 0' }}>
                        <div className="empty-state-icon" style={{ fontSize: 48, marginBottom: 16 }}>🕸️</div>
                        <h3>No Graph Data</h3>
                        <p>Upload a bank statement or load demo data to visualize fund trails.</p>
                    </div>
                ) : (
                    <>
                        <div className="graph-container" ref={containerRef} style={{ height: 500, position: 'relative' }}>
                            <div className="graph-legend" style={{ position: 'absolute', bottom: 10, left: 10, zIndex: 10, background: 'rgba(10, 14, 26, 0.8)', padding: 10, borderRadius: 8, display: 'flex', gap: 15, fontSize: 11 }}>
                                <div className="legend-item" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                    <div className="legend-dot" style={{ width: 8, height: 8, borderRadius: '50%', background: '#ef4444' }}></div>
                                    <span>Critical</span>
                                </div>
                                <div className="legend-item" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                    <div className="legend-dot" style={{ width: 8, height: 8, borderRadius: '50%', background: '#f97316' }}></div>
                                    <span>High</span>
                                </div>
                                <div className="legend-item" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                    <div className="legend-dot" style={{ width: 8, height: 8, borderRadius: '50%', background: '#f59e0b' }}></div>
                                    <span>Medium</span>
                                </div>
                                <div className="legend-item" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                    <div className="legend-dot" style={{ width: 8, height: 8, borderRadius: '50%', background: '#22c55e' }}></div>
                                    <span>Low</span>
                                </div>
                            </div>
                        </div>

                        {graphData.cycles_detected?.length > 0 && (
                            <div style={{ marginTop: 24, padding: '0 20px' }}>
                                <div className="status-message error">
                                    <span>🔄</span>
                                    <div>
                                        <strong>{graphData.cycles_detected.length} Circular Transaction Pattern(s) Detected</strong>
                                        <div style={{ fontSize: 12, marginTop: 4 }}>
                                            Circular fund flows are a key indicator of money laundering (PMLA Section 3).
                                        </div>
                                    </div>
                                </div>
                                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 12 }}>
                                    {graphData.cycles_detected.slice(0, 5).map((cycle, i) => (
                                        <button
                                            key={i}
                                            onClick={() => highlightCycle(cycle.cycle_nodes, i)}
                                            className={`btn btn-sm ${selectedCycleIdx === i ? 'btn-danger' : 'btn-ghost'}`}
                                            style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}
                                        >
                                            Cycle {i + 1} ({cycle.cycle_nodes.length} nodes)
                                        </button>
                                    ))}
                                </div>
                            </div>
                        )}

                        {graphData.insights?.length > 0 && (
                            <div style={{ marginTop: 24, padding: '0 20px' }}>
                                <div className="status-message info">
                                    <span style={{ fontSize: 20 }}>💡</span>
                                    <div style={{ width: '100%' }}>
                                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                            <strong>Automated Network Interpretation</strong>
                                            <span style={{ fontSize: 10, opacity: 0.7 }}>PROTOTYPE INSIGHTS</span>
                                        </div>
                                        <div style={{ marginTop: 8, fontSize: 13, lineHeight: 1.5 }}>
                                            <ul style={{ margin: 0, paddingLeft: 18 }}>
                                                {graphData.insights.map((insight, idx) => (
                                                    <li key={idx} dangerouslySetInnerHTML={{ __html: insight }} style={{ marginBottom: 4 }}></li>
                                                ))}
                                            </ul>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        )}

                        <div className="card" style={{ marginTop: 24, padding: 0, border: 'none', borderTop: '1px solid var(--border-subtle)' }}>
                            <div className="card-header" style={{ padding: '16px 20px' }}>
                                <div className="card-title" style={{ fontSize: 16 }}>
                                    <span className="card-title-icon">📋</span>
                                    Connection Schema Table
                                </div>
                                <span className="badge">Aggregated Flows</span>
                            </div>
                            <div style={{ overflowX: 'auto' }}>
                                <table className="txn-table">
                                    <thead>
                                        <tr>
                                            <th>Source Entity</th>
                                            <th>Target Entity</th>
                                            <th>Total Amount</th>
                                            <th>Count</th>
                                            <th>Channel</th>
                                            <th style={{ textAlign: 'right' }}>Action</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {graphData.edges.sort((a, b) => b.amount - a.amount).slice(0, 15).map((edge, i) => {
                                            const edgeId = `${edge.source}-${edge.target}`;
                                            const isExpanded = expandedEdgeId === edgeId;
                                            const txnType = edge.transaction_type || edge.channel || 'MIXED';
                                            const txnCount = edge.count || edge.txn_count || 1;

                                            return (
                                                <React.Fragment key={i}>
                                                    <tr className={`hover-row ${isExpanded ? 'expanded-row-parent' : ''}`} style={{ cursor: 'pointer' }} onClick={() => setExpandedEdgeId(isExpanded ? null : edgeId)}>
                                                        <td style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: edge.source === 'EXTERNAL' ? '#94a3b8' : 'white', maxWidth: 150, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={edge.source}>{edge.source}</td>
                                                        <td style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: edge.target === 'EXTERNAL' ? '#94a3b8' : 'white', maxWidth: 150, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={edge.target}>{edge.target}</td>
                                                        <td style={{ fontWeight: 700, color: 'var(--accent-blue)' }}>₹{edge.amount.toLocaleString('en-IN', {minimumFractionDigits: 2})}</td>
                                                        <td>{txnCount}</td>
                                                        <td><span className={`badge ${txnType.includes('UPI') ? 'badge-upi' : 'badge-neft'}`} style={{ fontSize: 9 }}>{txnType}</span></td>
                                                        <td style={{ textAlign: 'right' }}>
                                                            <button className="btn btn-sm btn-ghost" style={{ padding: '4px 8px', fontSize: 11 }}>
                                                                {isExpanded ? '🔼 Close' : '🔍 Investigate'}
                                                            </button>
                                                        </td>
                                                    </tr>
                                                    {isExpanded && (
                                                        <tr>
                                                            <td colSpan="6" style={{ padding: '0', background: 'rgba(0,0,0,0.2)' }}>
                                                                <div style={{ padding: '15px 20px', borderLeft: '4px solid var(--accent-blue)', margin: '10px 20px', background: '#0a0e1a', borderRadius: 8 }}>
                                                                    <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 10, display: 'flex', justifyContent: 'space-between' }}>
                                                                        <span>Detailed Transaction Audit Flow</span>
                                                                        <span style={{ color: 'var(--text-muted)' }}>{txnCount} Transactions</span>
                                                                    </div>
                                                                    <table style={{ width: '100%', fontSize: 11, borderCollapse: 'collapse' }}>
                                                                        <thead>
                                                                            <tr style={{ borderBottom: '1px solid #2d3748', textAlign: 'left' }}>
                                                                                <th style={{ padding: '8px 4px' }}>Date</th>
                                                                                <th style={{ padding: '8px 4px' }}>Mode</th>
                                                                                <th style={{ padding: '8px 4px' }}>Reference / UTR</th>
                                                                                <th style={{ padding: '8px 4px', textAlign: 'right' }}>Amount</th>
                                                                            </tr>
                                                                        </thead>
                                                                        <tbody>
                                                                            {(edge.transactions || []).map((txn, txIdx) => (
                                                                                <tr key={txIdx} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                                                                                    <td style={{ padding: '8px 4px' }}>{new Date(txn.date).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })}</td>
                                                                                    <td style={{ padding: '8px 4px' }}><span style={{ opacity: 0.8 }}>{txn.channel}</span></td>
                                                                                    <td style={{ padding: '8px 4px', fontFamily: 'var(--font-mono)', color: 'var(--text-muted)' }}>{txn.utr || 'N/A'}</td>
                                                                                    <td style={{ padding: '8px 4px', textAlign: 'right', fontWeight: 600 }}>₹{txn.amount.toLocaleString('en-IN')}</td>
                                                                                </tr>
                                                                            ))}
                                                                            {!(edge.transactions || []).length && (
                                                                                <tr>
                                                                                    <td colSpan="4" style={{ padding: '20px 4px', textAlign: 'center', color: 'var(--text-muted)' }}>
                                                                                        Transaction-level audit trail is currently processing in the background. Check master ledger for specific instances.
                                                                                    </td>
                                                                                </tr>
                                                                            )}
                                                                        </tbody>
                                                                    </table>
                                                                </div>
                                                            </td>
                                                        </tr>
                                                    )}
                                                </React.Fragment>
                                            );
                                        })}
                                    </tbody>
                                </table>
                            </div>
                            <div style={{ padding: '12px 20px', borderTop: '1px solid var(--border-subtle)', textAlign: 'center', fontSize: 12, color: 'var(--text-secondary)', background: 'rgba(255,255,255,0.02)' }}>
                                Showing top {Math.min(10, graphData.edges.length)} connections by volume
                            </div>
                        </div>
                    </>
                )}
            </div>

            {selectedTxn && (
                <TransactionDetailModal
                    transaction={selectedTxn}
                    onClose={() => setSelectedTxn(null)}
                />
            )}
        </div>
    );
}
