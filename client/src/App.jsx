// src/App.jsx
import React, { useState, useCallback } from 'react';
import ProtocolGateWidget from './ProtocolGateWidget';
import LiveAuditStream from './LiveAuditStream';

function App() {
    const [currentContext, setCurrentContext] = useState("Initial System Boot Sequence: Awaiting Target Input.");
    const [systemLogs, setSystemLogs] = useState([]);

    const addLogEntry = useCallback((message, severity) => {
        const timestamp = new Date().toLocaleTimeString('en-US', { hour12: false });
        setSystemLogs(prev => [...prev, `[${timestamp}] [${severity}]: ${message}`]);
    }, []);

    const handleProtocolOutcome = useCallback((success, message) => {
        addLogEntry(`Protocol Scan Complete. Status: ${success ? 'SUCCESS' : 'FAILURE'}`, success ? 'INFO' : 'ERROR');
        setCurrentContext(message);
        setTimeout(() => {
            setCurrentContext("System Idle. Awaiting next directive or task.");
        }, 1500);
    }, [addLogEntry]);

    return (
        <div className="App">
            <header className="app-header">
                <h1>AgencyOS :: Axiomatic Engine Prototype</h1>
                <p>System State Context: <span style={{ color: '#a5b4fc' }}>{currentContext}</span></p>
            </header>

            <main>
                <ProtocolGateWidget
                    initialContext={currentContext}
                    onProtocolSuccess={handleProtocolOutcome}
                />

                <LiveAuditStream logs={systemLogs} />

                <div className="future-components">
                    <h3 className="future-header">[Future Component Zone: To Be Built]</h3>
                    <p>Next Priority: Data Schema Mapper View (Input/Output Transformation).</p>
                    <button disabled className="scan-button">Build Dependency Health Monitor</button>
                </div>
            </main>
        </div>
    );
}

export default App;
