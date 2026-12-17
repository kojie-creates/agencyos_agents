// src/LiveAuditStream.jsx
import React, { useEffect, useRef } from 'react';
import './LiveAuditStream.css';

const getSeverityClass = (entry) => {
    if (entry.includes("[INFO]")) return 'info';
    if (entry.includes("[WARNING]")) return 'warning';
    return 'error';
};

const LiveAuditStream = ({ logs }) => {
    const logRef = useRef(null);

    useEffect(() => {
        if (logRef.current) {
            logRef.current.scrollTop = logRef.current.scrollHeight;
        }
    }, [logs]);

    return (
        <div className="audit-stream-container">
            <h3 className="audit-header" style={{ marginTop: '40px' }}>Live System Audit Stream</h3>
            <div ref={logRef} className={`audit-log-area ${logs.length > 0 ? 'active' : ''}`}>
                <p className="log-entry log-info">[SYSTEM] [INFO]: Audit Stream Activated. Waiting for Protocol Scan...</p>
                {logs.map((entry, index) => (
                    <p key={index} className={`log-entry log-${getSeverityClass(entry)}`}>
                        {entry}
                    </p>
                ))}
            </div>
        </div>
    );
};

export default LiveAuditStream;
