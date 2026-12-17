// src/ProtocolGateWidget.jsx
import React, { useState, useCallback } from 'react';
import { PROTOCOLS } from './protocols';
import './ProtocolGateWidget.css';

// Specific failure reasons for each protocol
const FAILURE_REASONS = {
    Body: "Integrity signature mismatch in input payload. Data corruption detected.",
    Commands: "Unauthorized command pattern detected. Protocol validation error.",
    Compliance: "Regulatory policy threshold violated. Audit trail incomplete.",
    Governance: "Administrative approval chain broken. Decision matrix undefined.",
    History: "Immutable ledger entry tampered with. Blockchain hash mismatch.",
    Host: "Physical resource isolation failed. Network segmentation breach."
};

const getFailureReason = (key) => {
    const protocolName = label(key);
    return FAILURE_REASONS[protocolName] || `Mandatory protocol check failed for ${protocolName}.`;
};

// Reset protocol states to pending
const resetProtocolStates = () => {
    Object.keys(protocolStates).forEach((key) => {
        protocolStates[key] = null;
    });
    setGatePassed(null);
};

// "GovernanceProtocol" -> "Governance Protocol"
const label = (key) => key.replace(/([A-Z])/g, ' $1').trim();

const ProtocolGateWidget = ({ initialContext, onProtocolSuccess }) => {
    const [protocolStates, setProtocolStates] = useState(
        Object.fromEntries(PROTOCOLS.map((k) => [k, null]))
    );
    const [isLoading, setIsLoading] = useState(false);
    const [gatePassed, setGatePassed] = useState(null);

    const handleGateScan = useCallback(() => {
        setIsLoading(true);

        setTimeout(() => {
            // Simulated: each protocol passes ~95% success rate for demo
            const newStates = {};
            PROTOCOLS.forEach((key) => {
                const passed = Math.random() > 0.05;
                newStates[key] = {
                    passed,
                    msg: passed 
                        ? "Compliance standards met."
                        : getFailureReason(key),
                };
            });

            const success = PROTOCOLS.every((k) => newStates[k].passed);

            setProtocolStates(newStates);
            setGatePassed(success);
            setIsLoading(false);

            onProtocolSuccess(
                success,
                success
                    ? "Transaction authorized. Proceeding to next stage."
                    : "System halted due to protocol failure."
            );
        }, 1000);
    }, [onProtocolSuccess]);

    const gateClass = isLoading ? '' : gatePassed === true ? 'success' : 'failure';
    const gateText = isLoading ? "SCANNING..." : gatePassed === true ? "AUTHORIZED" : "BLOCKED";

    const [manualReset, setManualReset] = useState(false);
    
    return (
        <div className="protocol-gate-widget">
            <p>Current Context: {initialContext}</p>

            <div className="protocol-check-list">
                <h3 style={{ color: '#9ca3af', textTransform: 'uppercase' }}>Mandatory Protocol Checks</h3>
                <style jsx>{`
                    .protocol-card {
                        display: flex;
                        gap: 12px;
                    }
                    .status-icon {
                        width: 20px;
                        height: 20px;
                        border-radius: 50%;
                        flex-shrink: 0;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        font-size: 12px;
                        font-weight: bold;
                    }
                `}</style>
                {PROTOCOLS.map((key) => {
                    const state = protocolStates[key];
                    const cls = state === null ? '' : state.passed ? 'success' : 'failure';
                    return (
                        <div key={key} className={`protocol-card ${cls}`}>
                            {state !== null && (
                                <div className="status-icon">
                                    {state.passed ? '✓' : '✗'}
                                </div>
                            )}
                            <strong>{label(key)}</strong>
                            <p style={{ fontSize: '0.9em', marginTop: '4px' }}>
                                {state?.msg || "Pending scan execution..."}
                            </p>
                        </div>
                    );
                })}
            </div>

            <div style={{ display: 'flex', gap: '1rem', marginTop: '1rem' }}>
                <button onClick={handleGateScan} disabled={isLoading} className="scan-button">
                    {isLoading ? 'SCANNING...' : 'RUN AXIOMATIC PROTOCOL SCAN'}
                </button>
                <button onClick={() => setManualReset(true)} disabled={isLoading || gatePassed !== null} className="reset-button" style={{
                    backgroundColor: '#6366f1',
                    color: 'white',
                    border: 'none',
                    padding: '0.75rem 1.5rem',
                    borderRadius: '8px',
                    cursor: 'pointer',
                    fontSize: '0.9rem',
                    fontWeight: '600',
                    transition: 'all 0.2s'
                }}>
                    RESET SYSTEM
                </button>
            </div>
            {manualReset && (
                <p style={{ color: '#10b981', textAlign: 'center', marginTop: '1rem' }}>✓ System reset successfully. Ready for new scan.</p>
            )}
        </div>
    );
};

export default ProtocolGateWidget;

// Optional: Auto-scan on load function (remove if not needed)
const autoScan = () => {
    const btn = document.querySelector('.scan-button');
    if (btn) {
        btn.click();
    }
};
// Uncomment to auto-run scan on initial load:
// autoScan();
