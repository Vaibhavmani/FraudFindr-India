import React, { useState, useEffect, useRef } from 'react';

/**
 * InvestigatorAssistant — Forensic AI Chat Interface
 * Connects to /api/ai/ask SSE stream for Nemotron-3 forensic insights.
 */
export default function InvestigatorAssistant({ dataLoaded }) {
    const [isOpen, setIsOpen] = useState(false);
    const [messages, setMessages] = useState([
        { role: 'assistant', content: 'Hello Investigator. I have analyzed the current fund trails. How can I assist with your forensic report?' }
    ]);
    const [input, setInput] = useState('');
    const [isStreaming, setIsStreaming] = useState(false);
    const chatEndRef = useRef(null);

    useEffect(() => {
        chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages]);

    const handleSend = async (e) => {
        e.preventDefault();
        if (!input.trim() || isStreaming) return;

        const userMessage = input.trim();
        setInput('');
        setMessages(prev => [...prev, { role: 'user', content: userMessage }]);
        setIsStreaming(true);

        try {
            const response = await fetch('/api/ai/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: userMessage })
            });

            if (!response.ok) throw new Error('Failed to connect to AI engine');

            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let assistantContent = '';

            // Add placeholder message for the assistant
            setMessages(prev => [...prev, { role: 'assistant', content: '' }]);

            while (true) {
                const { value, done } = await reader.read();
                if (done) break;

                const chunk = decoder.decode(value, { stream: true });
                // SSE format: "data: content\n\n"
                const lines = chunk.split('\n');
                
                for (let line of lines) {
                    if (line.startsWith('data: ')) {
                        const content = line.replace('data: ', '').trim();
                        
                        if (content === '[DONE]') continue;
                        if (content === '[ERROR]') {
                            assistantContent = '⚠️ AI Assistant error. Please check your API key and connection.';
                            break;
                        }
                        
                        assistantContent += (assistantContent ? '\n' : '') + content;

                        setMessages(prev => {
                            const last = prev[prev.length - 1];
                            const others = prev.slice(0, -1);
                            return [...others, { ...last, content: assistantContent }];
                        });
                    }
                }
            }
        } catch (err) {
            console.error('Chat error:', err);
            setMessages(prev => [...prev, { role: 'assistant', content: '⚠️ Error: Could not reach the forensic AI service. Please ensure the backend is running.' }]);
        } finally {
            setIsStreaming(false);
        }
    };

    if (!dataLoaded) return null;

    return (
        <>
            {/* Toggle Button */}
            <button 
                onClick={() => setIsOpen(!isOpen)}
                style={{
                    position: 'fixed',
                    bottom: 24,
                    right: 24,
                    width: 56,
                    height: 56,
                    borderRadius: '50%',
                    background: 'linear-gradient(135deg, var(--accent-blue), var(--accent-indigo))',
                    color: 'white',
                    border: 'none',
                    boxShadow: '0 4px 20px rgba(59, 130, 246, 0.4)',
                    cursor: 'pointer',
                    zIndex: 1000,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 24,
                    transition: 'all 0.3s cubic-bezier(0.34, 1.56, 0.64, 1)'
                }}
                className="hover-scale"
            >
                {isOpen ? '✕' : '🤖'}
            </button>

            {/* Chat Window */}
            {isOpen && (
                <div 
                    style={{
                        position: 'fixed',
                        bottom: 90,
                        right: 24,
                        width: 380,
                        height: 500,
                        background: 'var(--bg-card)',
                        border: '1px solid var(--border-accent)',
                        borderRadius: 'var(--radius-lg)',
                        display: 'flex',
                        flexDirection: 'column',
                        boxShadow: 'var(--shadow-lg)',
                        zIndex: 1000,
                        overflow: 'hidden'
                    }}
                    className="animate-slide-up"
                >
                    {/* Header */}
                    <div style={{
                        padding: '16px 20px',
                        background: 'rgba(59, 130, 246, 0.1)',
                        borderBottom: '1px solid var(--border-subtle)',
                        display: 'flex',
                        alignItems: 'center',
                        gap: 12
                    }}>
                        <div style={{ fontSize: 24 }}>🧠</div>
                        <div>
                            <div style={{ fontSize: 14, fontWeight: 700 }}>Forensic Assistant</div>
                            <div style={{ fontSize: 10, color: 'var(--accent-blue)', fontWeight: 600 }}>NVIDIA Nemotron-3 Super</div>
                        </div>
                    </div>

                    {/* Messages */}
                    <div style={{
                        flex: 1,
                        padding: 20,
                        overflowY: 'auto',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 16
                    }}>
                        {messages.map((msg, i) => (
                            <div 
                                key={i}
                                style={{
                                    alignSelf: msg.role === 'user' ? 'flex-end' : 'flex-start',
                                    maxWidth: '85%',
                                    padding: '10px 14px',
                                    borderRadius: msg.role === 'user' ? '14px 14px 2px 14px' : '14px 14px 14px 2px',
                                    background: msg.role === 'user' ? 'var(--accent-blue)' : 'var(--bg-elevated)',
                                    color: 'var(--text-primary)',
                                    fontSize: '13px',
                                    lineHeight: '1.6',
                                    boxShadow: 'var(--shadow-sm)',
                                    border: msg.role === 'user' ? 'none' : '1px solid var(--border-subtle)',
                                    whiteSpace: 'pre-wrap'
                                }}
                            >
                                {msg.content || (isStreaming && i === messages.length - 1 ? 'Thinking...' : '')}
                            </div>
                        ))}
                        
                        {!isStreaming && messages.length === 1 && (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 10 }}>
                                <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Suggested Forensic Queries</div>
                                {[
                                    "Summarize the suspected PMLA stage for this case.",
                                    "Explain the suspicious UPI VPA activity detected.",
                                    "Are there any circular fund flows between entities?",
                                    "Analyze the structuring patterns below ₹50k."
                                ].map(q => (
                                    <button 
                                        key={q}
                                        onClick={() => { setInput(q); }}
                                        style={{
                                            textAlign: 'left',
                                            padding: '8px 12px',
                                            background: 'rgba(59, 130, 246, 0.05)',
                                            border: '1px solid rgba(59, 130, 246, 0.1)',
                                            borderRadius: 8,
                                            fontSize: 11,
                                            color: 'var(--accent-blue)',
                                            cursor: 'pointer'
                                        }}
                                        className="hover-bright"
                                    >
                                        {q}
                                    </button>
                                ))}
                            </div>
                        )}
                        <div ref={chatEndRef} />
                    </div>

                    {/* Input */}
                    <form 
                        onSubmit={handleSend}
                        style={{
                            padding: 16,
                            borderTop: '1px solid var(--border-subtle)',
                            background: 'rgba(0,0,0,0.2)',
                            display: 'flex',
                            gap: 10
                        }}
                    >
                        <input 
                            type="text"
                            value={input}
                            onChange={(e) => setInput(e.target.value)}
                            placeholder="Ask about fund trails, UPI VPAs..."
                            style={{
                                flex: 1,
                                background: 'var(--bg-input)',
                                border: '1px solid var(--border-subtle)',
                                borderRadius: 'var(--radius-md)',
                                padding: '8px 12px',
                                color: 'white',
                                fontSize: 13
                            }}
                            disabled={isStreaming}
                        />
                        <button 
                            type="submit"
                            style={{
                                background: 'var(--accent-blue)',
                                color: 'white',
                                border: 'none',
                                borderRadius: 'var(--radius-md)',
                                width: 36,
                                height: 36,
                                cursor: 'pointer',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center'
                            }}
                            disabled={isStreaming || !input.trim()}
                        >
                            {isStreaming ? '⌛' : '✈️'}
                        </button>
                    </form>
                </div>
            )}
        </>
    );
}
