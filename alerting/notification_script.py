#!/usr/bin/env python3
"""
Alert Notification Service
Per ADR-019: Production Alerting Standards

This script sends alert notifications to configured channels.
Integration with Slack, PagerDuty, or email via environment variables.
"""

import os
import json
import sys
from datetime import datetime


# Configuration from environment
SLACK_WEBHOOK_URL = os.getenv("SLACK_ALERT_WEBHOOK_URL", "")
PAGERDUTY_INTEGRATION_KEY = os.getenv("PAGERDUTY_INTEGRATION_KEY", "")
EMAIL_RECIPIENTS = os.getenv("ALERT_EMAIL_RECIPIENTS", "").split(",")


def send_slack_alert(alert_name: str, severity: str, message: str):
    """Send alert to Slack."""
    
    if not SLACK_WEBHOOK_URL:
        print("[NOTIFY] Skipping Slack (no webhook URL configured)")
        return False
    
    payload = {
        "text": f"🚨 ALERT: {alert_name} ({severity})",
        "attachments": [
            {
                "color": "danger" if severity in ["critical", "error"] else "warning",
                "title": alert_name,
                "fields": [
                    {
                        "title": "Severity",
                        "value": severity,
                        "short": True
                    },
                    {
                        "title": "Message",
                        "value": message[:1000],  # Truncate to 1000 chars
                        "short": False
                    },
                    {
                        "title": "Time",
                        "value": datetime.utcnow().isoformat() + "Z",
                        "short": True
                    }
                ],
                "footer": "AgencyOS Alerting System"
            }
        ]
    }
    
    try:
        import urllib.request
        req = urllib.request.Request(
            SLACK_WEBHOOK_URL,
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            print(f"[NOTIFY] Slack alert sent: {response.status}")
            return True
    except Exception as e:
        print(f"[NOTIFY] Failed to send Slack alert: {e}")
        return False


def send_pagerduty_alert(alert_name: str, severity: str, message: str):
    """Send alert to PagerDuty."""
    
    if not PAGERDUTY_INTEGRATION_KEY:
        print("[NOTIFY] Skipping PagerDuty (no integration key configured)")
        return False
    
    payload = {
        "routing_key": PAGERDUTY_INTEGRATION_KEY,
        "event_type": "trigger",
        "delivery_method": "json_api",
        "payload": {
            "summary": f"{severity.upper()}: {alert_name}",
            "source": "AgencyOS Alerting System",
            "group": "platform",
            "class": alert_name.replace(" ", "_"),
            "component": "agencyos_agents"
        },
        "tags": ["agencyos", "production"],
        "custom_details": {
            "message": message[:1000],
            "time": datetime.utcnow().isoformat() + "Z"
        }
    }
    
    try:
        import urllib.request
        req = urllib.request.Request(
            "https://events.pagerduty.com/v2/enqueue",
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            print(f"[NOTIFY] PagerDuty alert sent: {response.status}")
            return True
    except Exception as e:
        print(f"[NOTIFY] Failed to send PagerDuty alert: {e}")
        return False


def send_email_alert(alert_name: str, severity: str, message: str):
    """Send alert via email."""
    
    if not EMAIL_RECIPIENTS:
        print("[NOTIFY] Skipping Email (no recipients configured)")
        return False
    
    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        
        subject = f"[{severity.upper()}] ALERT: {alert_name}"
        
        body = f"""
Alert Notification from AgencyOS

Severity: {severity}
Alert: {alert_name}

Message:
{message}

Time: {datetime.utcnow().isoformat() + "Z"}
        
--
This is an automated message from the AgencyOS Alerting System.
"""
        
        # Use environment variables for SMTP settings
        smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", 587))
        smtp_user = os.getenv("SMTP_USER", "")
        smtp_password = os.getenv("SMTP_PASSWORD", "")
        
        if not smtp_user or not smtp_password:
            print("[NOTIFY] SMTP credentials not configured")
            return False
        
        msg = MIMEMultipart()
        msg['From'] = os.getenv("SMTP_FROM", "alerts@agencyos.internal")
        msg['To'] = ", ".join(EMAIL_RECIPIENTS)
        msg['Subject'] = subject
        
        msg.attach(MIMEText(body, 'plain'))
        
        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)
        server.quit()
        
        print(f"[NOTIFY] Email alert sent to {len(EMAIL_RECIPIENTS)} recipients")
        return True
        
    except Exception as e:
        print(f"[NOTIFY] Failed to send email alert: {e}")
        return False


def main():
    """Main entry point for alert notification."""
    
    if len(sys.argv) < 4:
        print("Usage:")
        print("  python notification_script.py <alert_name> <severity> <message>")
        print("")
        print("Example:")
        print('  python notification_script.py "RunnerServiceUnhealthy" critical "The runner service is unhealthy"')
        return
    
    alert_name = sys.argv[1]
    severity = sys.argv[2].lower()
    message = " ".join(sys.argv[3:])
    
    # Send to all configured channels
    if SLACK_WEBHOOK_URL:
        send_slack_alert(alert_name, severity, message)
    
    if PAGERDUTY_INTEGRATION_KEY:
        send_pagerduty_alert(alert_name, severity, message)
    
    if EMAIL_RECIPIENTS:
        send_email_alert(alert_name, severity, message)
    
    print(f"[NOTIFY] Alert notification completed for {alert_name}")


if __name__ == "__main__":
    main()
