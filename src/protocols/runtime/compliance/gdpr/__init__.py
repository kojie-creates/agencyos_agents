"""
GDPR compliance module — WQ-UNI-365, WQ-UNI-366, WQ-UNI-367, WQ-UNI-368, WQ-UNI-369, WQ-UNI-401.

Article enforcement engines:
  art5/  — Art 5 Principles enforcement (WQ-UNI-365)
  art17/ — Art 17 Right to Erasure enforcement (WQ-UNI-366)
  art22/ — Art 22 Automated Decision-Making enforcement (WQ-UNI-367)
  art25/ — Art 25 Privacy by Design enforcement (WQ-UNI-368)
  art35/ — Art 35 DPIA enforcement (WQ-UNI-369)
  art20/ — Art 20 Data Portability enforcement (WQ-UNI-401)
"""

from src.protocols.runtime.compliance.gdpr import art5
from src.protocols.runtime.compliance.gdpr import art17
from src.protocols.runtime.compliance.gdpr import art22
from src.protocols.runtime.compliance.gdpr import art25
from src.protocols.runtime.compliance.gdpr import art35
from src.protocols.runtime.compliance.gdpr import art20

__all__ = ["art5", "art17", "art22", "art25", "art35", "art20"]