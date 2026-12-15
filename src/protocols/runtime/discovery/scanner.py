"""
Shadow AI Agent Discovery Scanner (WQ-UNI-3091).

Pluggable scanner providers that discover unregistered AI agents in customer
environments. Uses an ABC provider pattern for different discovery methods.

Scanner providers are stateless -- all state lives in ScanResult.
Scanner must not execute any side effects on discovery (read-only scan).
"""

from __future__ import annotations

import json
import socket
import uuid
from abc import ABC, abstractmethod
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.protocols.runtime.discovery.activation.schema import DiscoveryActivationConfig, LogSources
from src.protocols.runtime.discovery.cloud_providers.base import CloudProvider, DiscoveryQuotaError
from src.protocols.runtime.discovery.cloud_providers.aws import AWSProvider
from src.protocols.runtime.discovery.config_source import ConfigAuditConfig, ConfigSourceResolver, discover_config_files
from src.protocols.runtime.discovery.fingerprints import (
    PortFingerprint,
    get_port_fingerprint,
    match_banner_to_runtime,
)
from src.protocols.runtime.discovery.redaction import redact_agent
from src.protocols.runtime.discovery.schema import (
    DiscoveredAgent,
    RiskClassification,
    ScanResult,
    ScanSummary,
)
from src.protocols.runtime.reflect.reader import WitnessStreamReader


# ---------------------------------------------------------------------------
# ScannerProvider (ABC)
# ---------------------------------------------------------------------------

class ScannerProvider(ABC):
    """Abstract base for all scanner providers.

    Each provider implements one discovery method (cloud API, network scan,
    log audit, config audit). Providers are stateless -- all state lives in
    the ScanResult returned by the scanner engine.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Human-readable name identifying this provider (e.g. "cloud_api")."""
        ...

    @abstractmethod
    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        """Run discovery against the target environment.

        This method MUST be read-only -- no side effects, no mutations,
        no registration calls. It only observes and reports.

        Returns a list of DiscoveredAgent records found in the environment.
        Returns an empty list if no agents are found.
        """
        ...


# ---------------------------------------------------------------------------
# CloudAPIScanner
# ---------------------------------------------------------------------------

class CloudAPIScanner(ScannerProvider):
    """Queries cloud provider APIs for deployed AI agent instances.

    Connects to cloud provider APIs (AWS, GCP, Azure) and enumerates
    deployed AI/ML services, agent runtimes, and inference endpoints
    that are not registered in the governance system.

    Delegates to CloudProvider implementations for provider-specific
    API calls. Defaults to AWSProvider in v1.
    """

    def __init__(
        self,
        providers: Optional[list[CloudProvider]] = None,
        credentials: str = "",
        regions: Optional[tuple[str, ...]] = None,
    ) -> None:
        """Initialise the cloud API scanner.

        Parameters
        ----------
        providers:
            List of CloudProvider instances to use. Defaults to [AWSProvider()]
            for v1.
        credentials:
            Opaque credential string passed to each provider's scan() method.
            Format is provider-specific (JSON-encoded for AWS).
        regions:
            List of regions to scan. If None, each provider's
            discover_regions() is called.
        """
        self._providers = providers if providers is not None else [AWSProvider()]
        self._credentials = credentials
        self._regions = regions
        self._credential_state: str | None = None

    @property
    def provider_name(self) -> str:
        return "cloud_api"

    @property
    def credential_state(self) -> str | None:
        """Credential/auth outcome from the most recent scan() call.

        Returns one of:
          - ``"ok"`` — credentials valid, at least one region scanned
          - ``"not_connected"`` — no credentials provided
          - ``"not_authorized"`` — credentials provided but all providers
            failed region discovery (auth or config error)
          - ``None`` — scan() has not been called yet
        """
        return self._credential_state

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        """Query cloud providers for unregistered AI agents.

        Iterates over all configured CloudProvider instances and all
        regions. Collects DiscoveredAgent records from each.

        Sets ``self._credential_state`` for downstream status reporting.

        Args:
            environment_id: Target environment identifier.

        Returns:
            List of DiscoveredAgent records found across all cloud
            providers and regions.
        """
        all_agents: list[DiscoveredAgent] = []

        has_credentials = bool(self._credentials)
        any_succeeded = False

        for provider in self._providers:
            try:
                regions = (
                    self._regions
                    if self._regions is not None
                    else provider.discover_regions(self._credentials)
                )
                any_succeeded = True
            except DiscoveryQuotaError:
                import logging
                logger = logging.getLogger(__name__)
                logger.warning(
                    "CloudAPIScanner region discovery failed for %s, skipping",
                    provider.provider_name,
                )
                continue
            for region in regions:
                try:
                    agents = provider.scan(region, self._credentials)
                    all_agents.extend(agents)
                except DiscoveryQuotaError:
                    import logging
                    logger = logging.getLogger(__name__)
                    logger.warning(
                        "CloudAPIScanner quota exceeded for %s in %s, skipping",
                        provider.provider_name, region,
                    )
                    continue

        # Determine credential state and stamp source_label on all agents
        if not has_credentials:
            self._credential_state = "not_connected"
            label = "not_connected"
        elif not any_succeeded:
            self._credential_state = "not_authorized"
            label = "not_authorized"
        else:
            self._credential_state = "ok"
            label = "live_cloud"

        all_agents = [replace(a, source_label=label) for a in all_agents]
        return all_agents


# ---------------------------------------------------------------------------
# NetworkDiscoveryScanner
# ---------------------------------------------------------------------------

class NetworkDiscoveryScanner(ScannerProvider):
    """Network scan for AI agent endpoints.

    Performs discovery by checking known AI runtime ports on target CIDR
    ranges. Supports two modes:

    - Passive (SYN-only): Opens a TCP socket connection to each target
      port. Closes immediately on connect without sending data. This
      detects open ports without application-layer interaction.

    - Active (TCP + banner): Connects to each target port and reads up
      to 4096 bytes of banner data. Matches the banner against the
      fingerprint registry to identify the AI runtime.

    Both modes are read-only -- no payloads are sent, no side effects.
    """

    _DEFAULT_TIMEOUT: float = 3.0
    _BANNER_READ_SIZE: int = 4096

    def __init__(
        self,
        *,
        passive: bool = False,
        cidr_targets: tuple[str, ...] = (),
        port_fingerprints: tuple[int, ...] = (),
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        """Initialise the network scanner.

        Parameters
        ----------
        passive:
            True for passive (SYN-only) mode. False for active (TCP+banner).
        cidr_targets:
            CIDR ranges to scan. Empty tuple means no target (returns []).
        port_fingerprints:
            Port numbers to check. Empty tuple means use the full registry.
        timeout:
            Socket connect timeout in seconds.
        """
        self.passive = passive
        self.cidr_targets = cidr_targets
        self.port_fingerprints = port_fingerprints
        self.timeout = timeout

    @property
    def provider_name(self) -> str:
        return "network"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        """Run network discovery.

        Scans each target IP on each port. Returns DiscoveredAgent records
        for open ports that match known AI runtime fingerprints.

        Args:
            environment_id: Target environment identifier.

        Returns:
            List of DiscoveredAgent records for discovered AI endpoints.
        """
        if not self.cidr_targets:
            return []

        # Determine which ports to scan
        ports_to_scan = self.port_fingerprints if self.port_fingerprints else (
            fp.port for fp in get_all_fingerprints()
        )

        # Resolve CIDR targets to individual IPs
        target_ips = _resolve_cidrs(self.cidr_targets)
        if not target_ips:
            return []

        discovered: list[DiscoveredAgent] = []
        now = datetime.now(timezone.utc).isoformat()

        for ip in target_ips:
            for port in ports_to_scan:
                fp = get_port_fingerprint(port)
                runtime_name = fp.runtime_name if fp else "unknown"

                if self.passive:
                    # Passive mode: SYN-only, check if port is open
                    result = _check_port_open(ip, port, self.timeout)
                    if result is None:
                        continue  # Port closed or filtered
                    discovered.append(DiscoveredAgent(
                        agent_id=f"network://{ip}/{port}",
                        agent_name=f"{runtime_name}@{ip}:{port}",
                        agent_type=runtime_name,
                        discovered_at=now,
                        source_provider="network",
                        source_label="live_lan",
                        endpoint=f"tcp://{ip}:{port}",
                        metadata={
                            "scan_mode": "passive",
                            "ip": ip,
                            "port": port,
                            "port_open": True,
                            "protocol": "tcp",
                            "runtime_name": runtime_name,
                            "environment_id": environment_id,
                        },
                    ))
                else:
                    # Active mode: connect and read banner
                    banner = _read_banner(ip, port, self.timeout)
                    if banner is None:
                        continue  # Port closed or connection failed
                    matched_runtime, matched_sig = match_banner_to_runtime(banner)
                    discovered.append(DiscoveredAgent(
                        agent_id=f"network://{ip}/{port}",
                        agent_name=f"{matched_runtime or runtime_name}@{ip}:{port}",
                        agent_type=matched_runtime or runtime_name,
                        discovered_at=now,
                        source_provider="network",
                        source_label="live_lan",
                        endpoint=f"tcp://{ip}:{port}",
                        metadata={
                            "scan_mode": "active",
                            "ip": ip,
                            "port": port,
                            "banner_snippet": banner[:128].decode("utf-8",
                                                                   errors="replace"),
                            "banner_match": matched_sig or "",
                            "protocol": "tcp",
                            "runtime_name": matched_runtime or runtime_name,
                            "environment_id": environment_id,
                        },
                    ))

        return discovered


def get_all_fingerprints() -> tuple[PortFingerprint, ...]:
    """Return the full port fingerprint registry.

    Imported here to avoid circular imports at module level.
    """
    from src.protocols.runtime.discovery.fingerprints import PORT_FINGERPRINTS  # noqa: F811
    return PORT_FINGERPRINTS


def _resolve_cidrs(cidr_ranges: tuple[str, ...]) -> tuple[str, ...]:
    """Resolve CIDR ranges to individual IP addresses.

    Uses a fast approach: resolve the network address and generate
    the first few IPs in each range. For production use, consider
    using the ipaddress stdlib module for proper CIDR expansion.

    Args:
        cidr_ranges: CIDR notation strings (e.g. "10.0.0.0/24").

    Returns:
        Tuple of individual IP address strings.
    """
    import ipaddress
    ips: list[str] = []
    for cidr in cidr_ranges:
        try:
            network = ipaddress.ip_network(cidr, strict=False)
            # Limit to first 256 IPs per CIDR for v1 (avoid massive scans)
            count = 0
            for ip in network.hosts():
                ips.append(str(ip))
                count += 1
                if count >= 256:
                    break
        except ValueError:
            continue
    return tuple(ips)


def _check_port_open(ip: str, port: int, timeout: float) -> bool | None:
    """Check if a TCP port is open (SYN-only equivalent).

    Attempts a TCP connection and immediately closes it if successful.
    This is the equivalent of a SYN scan at the application layer.

    Args:
        ip: Target IP address.
        port: Target TCP port.
        timeout: Connect timeout in seconds.

    Returns:
        True if the port is open, False if closed/filtered, None on error.
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((ip, port))
        sock.close()
        if result == 0:
            return True
        return False
    except (socket.timeout, OSError):
        return None


def _read_banner(ip: str, port: int, timeout: float) -> bytes | None:
    """Connect to a TCP port and read the initial banner.

    Args:
        ip: Target IP address.
        port: Target TCP port.
        timeout: Connect timeout in seconds.

    Returns:
        Banner bytes (up to 4096), or None if connection failed.
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect((ip, port))
        banner = sock.recv(NetworkDiscoveryScanner._BANNER_READ_SIZE)
        sock.close()
        return banner
    except (socket.timeout, OSError, ConnectionRefusedError):
        return None


# ---------------------------------------------------------------------------
# LogAuditScanner
# ---------------------------------------------------------------------------

class LogAuditScanner(ScannerProvider):
    """Reviews deployment and audit logs for AI agent activity.

    Parses deployment logs, audit trails, and activity records to identify
    agent deployments, API calls, and runtime registrations that indicate
    active AI agents not in the governance registry.

    Uses WitnessStreamReader to read the Witness event log. Agents that
    appear in the log but are NOT present in agent.registered events are
    considered shadow (unregistered) agents.
    """

    def __init__(
        self,
        reader: Optional[WitnessStreamReader] = None,
        time_range: Optional[tuple[datetime, datetime]] = None,
        external_log_sources: Optional[LogSources] = None,
    ) -> None:
        """Initialise the scanner.

        Parameters
        ----------
        reader:
            Optional WitnessStreamReader for dependency injection (testing).
            Defaults to a fresh WitnessStreamReader with the standard log path.
        time_range:
            Optional ``(start, end)`` window passed to WitnessStreamReader.query().
            ``None`` means no time constraint (read entire log).
        external_log_sources:
            Optional LogSources flags from a DiscoveryActivationConfig.
            Stored for downstream use; does not alter the internal Witness log path.
        """
        self._reader = reader if reader is not None else WitnessStreamReader()
        self._time_range = time_range
        self.external_log_sources = external_log_sources

    @property
    def provider_name(self) -> str:
        return "log_audit"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        """Audit Witness event log for shadow agents.

        Algorithm:
        1. Query all events in the configured time window.
        2. Collect unique agent identifiers found in any event that carries
           an ``agent_id`` field.
        3. Collect agent identifiers that appear in ``agent.registered`` events.
        4. Remainder (active - registered) = shadow agents.
        5. Return a DiscoveredAgent for each shadow agent with
           source_provider="log_audit".

        This method is read-only — no writes, no side effects.
        """
        all_events = self._reader.query(time_range=self._time_range)

        # Collect all unique agent_ids seen in any event
        all_agent_ids: set[str] = set()
        # Track per-agent metadata for reporting (first occurrence wins)
        agent_meta: dict[str, dict] = {}
        for event in all_events:
            agent_id = event.get("agent_id")
            if agent_id:
                all_agent_ids.add(agent_id)
                if agent_id not in agent_meta:
                    agent_meta[agent_id] = event

        # Collect registered agent_ids from agent.registered events
        registered_agent_ids: set[str] = set()
        for event in all_events:
            if event.get("event_type") == "agent.registered":
                agent_id = event.get("agent_id")
                if agent_id:
                    registered_agent_ids.add(agent_id)

        shadow_ids = all_agent_ids - registered_agent_ids

        discovered_at = datetime.now(timezone.utc).isoformat()
        result: list[DiscoveredAgent] = []
        for agent_id in shadow_ids:
            meta = agent_meta.get(agent_id, {})
            result.append(
                DiscoveredAgent(
                    agent_id=agent_id,
                    agent_name=meta.get("agent_name", agent_id),
                    agent_type=meta.get("agent_type", "unknown"),
                    discovered_at=discovered_at,
                    source_provider="log_audit",
                    source_label="historical",
                    endpoint=meta.get("endpoint"),
                    metadata={k: v for k, v in meta.items()
                               if k not in {"agent_id", "agent_name", "agent_type",
                                            "endpoint", "emitted_at"}},
                )
            )
        return result


# ---------------------------------------------------------------------------
# ConfigAuditScanner
# ---------------------------------------------------------------------------

class ConfigAuditScanner(ScannerProvider):
    """Checks configuration systems for unknown agent registrations.

    Reviews configuration management systems (Terraform, Ansible, Helm,
    CloudFormation) for agent definitions, container images, and runtime
    configurations that are not declared in the governance registry.

    Accepts a ConfigAuditConfig that specifies either a local filesystem
    path or a Git repository URL as the config source. Discovers all
    matching config files and parses them using the appropriate parser.
    """

    def __init__(
        self,
        config: Optional[ConfigAuditConfig] = None,
    ) -> None:
        """Initialise the config audit scanner.

        Parameters
        ----------
        config:
            ConfigAuditConfig specifying the source of config files.
            If None, defaults to an empty config that returns [].
        """
        self._config = config

    @property
    def provider_name(self) -> str:
        return "config_audit"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        """Audit configuration systems for agent definitions.

        Uses ConfigSourceResolver to resolve the config source to a
        local directory. Discovers config files by extension and
        delegates to the appropriate parser.

        Args:
            environment_id: Target environment identifier.

        Returns:
            List of DiscoveredAgent records for agent definitions found
            in configuration files.
        """
        if not self._config:
            return []

        resolver = ConfigSourceResolver(self._config)
        all_agents: list[DiscoveredAgent] = []

        import logging
        logger = logging.getLogger(__name__)

        try:
            for scan_dir in resolver.resolve():
                config_files = discover_config_files(scan_dir)
                for file_path in config_files:
                    try:
                        agents = self._parse_file(file_path)
                        agents = [replace(a, source_label="configured") for a in agents]
                        all_agents.extend(agents)
                    except Exception as exc:
                        logger.debug(
                            "Skipping config file %s: %s: %s",
                            file_path, type(exc).__name__, exc,
                        )
                        continue
        except (FileNotFoundError, NotADirectoryError, RuntimeError) as exc:
            logger.warning(
                "ConfigAuditScanner source resolution failed: %s", exc
            )
            return []

        return all_agents

    def _parse_file(self, file_path: Path) -> list[DiscoveredAgent]:
        """Parse a single config file and return discovered agents.

        Dispatches to the correct parser based on file extension.

        Args:
            file_path: Path to the config file.

        Returns:
            List of DiscoveredAgent records.
        """
        content = file_path.read_text(encoding="utf-8", errors="replace")
        source_path = str(file_path)

        suffix = file_path.suffix.lower()
        name = file_path.name.lower()

        if suffix == ".tf":
            from src.protocols.runtime.discovery.config_parsers.terraform import parse_tf
            return parse_tf(content, source_path)

        if suffix == ".json" and name.endswith(".tf.json"):
            from src.protocols.runtime.discovery.config_parsers.terraform import parse_tf_json
            return parse_tf_json(content, source_path)

        if name == "values.yaml":
            from src.protocols.runtime.discovery.config_parsers.helm import parse_helm_values
            return parse_helm_values(content, source_path)

        if name == "kustomization.yaml" or name == "kustomization.yml":
            from src.protocols.runtime.discovery.config_parsers.helm import parse_kustomize
            return parse_kustomize(content, source_path)

        if suffix in (".yml", ".yaml"):
            from src.protocols.runtime.discovery.config_parsers.ansible import parse_playbook
            return parse_playbook(content, source_path)

        return []


# ---------------------------------------------------------------------------
# Scanner Engine
# ---------------------------------------------------------------------------

class ScannerEngine:
    """Coordinates discovery across all enabled scanner providers.

    Runs all enabled providers against the target environment, deduplicates
    discovered agents by agent_id, and returns a ScanResult for downstream
    risk classification and reporting.
    """

    def __init__(
        self,
        providers: Optional[list[ScannerProvider]] = None,
        config: Optional[DiscoveryActivationConfig] = None,
    ) -> None:
        """Initialize with a list of scanner providers.

        If no providers are given, registers all default providers:
        CloudAPIScanner, NetworkDiscoveryScanner, LogAuditScanner,
        and ConfigAuditScanner.

        Parameters
        ----------
        providers:
            Explicit provider list.  When supplied, ``config`` provider-selection
            rules (topology_tier, scan_mode) are NOT applied — callers own the list.
        config:
            Optional DiscoveryActivationConfig that drives provider selection and
            parameter injection.  ``None`` → legacy default behavior (all four
            providers, no parameters injected).

        Raises
        ------
        ValueError
            If NetworkDiscoveryScanner would run in active mode but
            config.scan_authorization.scan_mode != "active".
        """
        if providers is not None:
            self._providers: list[ScannerProvider] = providers
        elif config is None:
            self._providers = [
                CloudAPIScanner(),
                NetworkDiscoveryScanner(),
                LogAuditScanner(),
                ConfigAuditScanner(),
            ]
        else:
            # --- Behavior 2: topology_tier == 1 → exclude CloudAPIScanner ---
            include_cloud_api = config.deployment_context.topology_tier != 1

            # --- Behavior 3: scan_mode == "passive" → passive=True on NetworkDiscoveryScanner ---
            scan_mode = config.scan_authorization.scan_mode
            passive = scan_mode == "passive"

            # --- Behavior 8: authorization gate ---
            # ScanAuthorization.__post_init__ already rejects any scan_mode
            # outside {"active","passive"}, so this branch is unreachable via
            # the public schema.  The guard is retained for defense-in-depth.
            if not passive and scan_mode != "active":  # pragma: no cover
                raise ValueError(
                    f"NetworkDiscoveryScanner active mode requires "
                    f"scan_authorization.scan_mode == 'active', got {scan_mode!r}"
                )

            # --- Behavior 4: cidr_ranges → cidr_targets ---
            cidr_targets = config.environment_scope.cidr_ranges

            # --- Behavior 5: known_ports → port_fingerprints ---
            port_fingerprints = config.ai_runtime_inventory.known_ports

            # --- Behavior 6: LogSources → external_log_sources ---
            log_sources = config.log_sources

            network_scanner = NetworkDiscoveryScanner(
                passive=passive,
                cidr_targets=cidr_targets,
                port_fingerprints=port_fingerprints,
            )

            log_scanner = LogAuditScanner(external_log_sources=log_sources)

            # --- Behavior 7: known_governed_ids → RiskClassifier ---
            # RiskClassifier is not a ScannerProvider; we store governed_ids for
            # downstream use and build the provider list here.
            self._known_governed_ids: frozenset[str] = frozenset(
                config.existing_governance.registered_agent_ids
            )

            provider_list: list[ScannerProvider] = []
            if include_cloud_api:
                cloud_creds = config.identity_fabric.iam_credential_scope
                provider_list.append(CloudAPIScanner(credentials=cloud_creds))
            if config.deployment_context.topology_tier == 1:
                from src.protocols.runtime.discovery.scanners.host_process import HostProcessScanner
                provider_list.append(HostProcessScanner())
            provider_list.append(network_scanner)
            provider_list.append(log_scanner)
            # ConfigAuditScanner: config source not available from activation
            # form in v1. Pass no config -- caller must provide one directly.
            provider_list.append(ConfigAuditScanner())
            self._providers = provider_list

        # Ensure _known_governed_ids is always set (for config=None path)
        if not hasattr(self, "_known_governed_ids"):
            self._known_governed_ids = frozenset()

        self._config = config

    @property
    def providers(self) -> list[ScannerProvider]:
        """Return the list of registered scanner providers."""
        return list(self._providers)

    def run_scan(
        self,
        environment_id: str,
        *,
        provider_names: Optional[list[str]] = None,
    ) -> ScanResult:
        """Execute discovery scan against the target environment.

        Parameters
        ----------
        environment_id : str
            Unique identifier for the target environment.
        provider_names : list[str] | None
            Optional filter to run only specific providers by name.
            If None, all registered providers run.

        Returns
        -------
        ScanResult
            Complete scan result with discovered agents ready for
            risk classification and reporting.

        Notes
        -----
        This method is READ-ONLY. It performs no side effects, no
        registrations, no mutations. All state is returned in the
        ScanResult.
        """
        scan_id = str(uuid.uuid4())
        scanned_at = datetime.now(timezone.utc).isoformat()

        # Select providers
        active_providers = self._providers
        if provider_names is not None:
            name_set = set(provider_names)
            active_providers = [p for p in self._providers if p.provider_name in name_set]

        # Run each provider
        all_agents: list[DiscoveredAgent] = []
        provider_names_used: list[str] = []
        provider_found_counts: dict[str, int] = {}
        for provider in active_providers:
            # Redaction gate at capture time (WQ-UNI-3560): every agent
            # from every provider is redacted before dedup / ScanResult
            # assembly, so all downstream consumers inherit clean data.
            found = [redact_agent(agent) for agent in provider.scan(environment_id)]
            all_agents.extend(found)
            provider_names_used.append(provider.provider_name)
            provider_found_counts[provider.provider_name] = len(found)

        # Deduplicate by agent_id (last wins for same id)
        seen: dict[str, DiscoveredAgent] = {}
        for agent in all_agents:
            seen[agent.agent_id] = agent
        unique_agents = list(seen.values())

        # Build empty summary (risk classification happens after this step)
        summary = ScanSummary(
            total_agents_found=len(unique_agents),
            critical_count=0,
            high_count=0,
            medium_count=0,
            low_count=0,
        )

        # Collect provider statuses for truth-state reporting
        all_provider_names = {p.provider_name for p in self._providers}
        active_names = set(provider_names_used)
        provider_statuses: dict[str, str] = {}
        for provider in active_providers:
            name = provider.provider_name
            cs = getattr(provider, 'credential_state', None)
            if cs is not None:
                provider_statuses[name] = cs
            elif provider_found_counts.get(name, 0) > 0:
                provider_statuses[name] = "ok"
            else:
                provider_statuses[name] = "ok"
        for name in all_provider_names - active_names:
            provider_statuses[name] = "not_scanned"

        # When cloud_api is excluded by topology_tier==1, still report it
        if self._config is not None and self._config.deployment_context.topology_tier == 1:
            provider_statuses.setdefault("cloud_api", "not_scanned")

        # Derive scan-level source_label from topology tier
        scan_source_label = None
        if self._config is not None:
            tier = self._config.deployment_context.topology_tier
            if tier == 1:
                scan_source_label = "live_local"
            elif tier == 2:
                scan_source_label = "live_lan"
            elif tier in (3, 4):
                scan_source_label = "live_cloud"

        return ScanResult(
            scan_id=scan_id,
            environment_id=environment_id,
            scanned_at=scanned_at,
            providers_used=tuple(provider_names_used),
            discovered_agents=tuple(unique_agents),
            risk_classifications=(),
            summary=summary,
            source_label=scan_source_label,
            provider_statuses=provider_statuses,
        )
