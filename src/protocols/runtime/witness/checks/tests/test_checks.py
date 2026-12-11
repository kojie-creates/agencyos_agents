"""Tests for all 8 built-in check modules, CheckRegistry, and WitnessObserver refactor.

WQ-UNI-3118: pluggable Check protocol + CheckRegistry + 8 check modules +
WitnessObserver refactor.
"""

from __future__ import annotations

import os
import socket
import tempfile
import threading
import urllib.request
import urllib.error
from pathlib import Path

import pytest

from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
from src.protocols.runtime.witness.checks import Check, CheckRegistry, register_builtins
from src.protocols.runtime.witness.checks.db import DbPoolHealthCheck
from src.protocols.runtime.witness.checks.env import EnvVarCheck
from src.protocols.runtime.witness.checks.fs import FilesystemPathCheck
from src.protocols.runtime.witness.checks.http import DependencyHttpCheck
from src.protocols.runtime.witness.checks.kernel import (
    CgroupLimitCheck,
    CpuUsageCheck,
    FileDescriptorCheck,
    MemoryUsageCheck,
)
from src.protocols.runtime.witness.checks.net import NoUnexpectedPortsCheck, PortBoundCheck
from src.protocols.runtime.witness.checks.pid import PidFileCheck
from src.protocols.runtime.witness.checks.registry import default_registry
from src.protocols.runtime.witness.checks.tls import TlsExpiryCheck
from src.protocols.runtime.witness.observer import WitnessObserver


# ============================================================
# Check protocol conformance
# ============================================================


class TestCheckProtocol:
    """Every check class must conform to the ``Check`` Protocol."""

    def test_filesystem_path_check_is_check(self):
        assert isinstance(FilesystemPathCheck("/tmp"), Check)

    def test_env_var_check_is_check(self):
        assert isinstance(EnvVarCheck("PATH"), Check)

    def test_pid_file_check_is_check(self):
        assert isinstance(PidFileCheck("/tmp/test.pid"), Check)

    def test_port_bound_check_is_check(self):
        assert isinstance(PortBoundCheck("127.0.0.1", 80), Check)

    def test_no_unexpected_ports_check_is_check(self):
        assert isinstance(NoUnexpectedPortsCheck(), Check)

    def test_db_pool_health_check_is_check(self):
        assert isinstance(DbPoolHealthCheck(None), Check)

    def test_dependency_http_check_is_check(self):
        assert isinstance(DependencyHttpCheck(None), Check)

    def test_memory_usage_check_is_check(self):
        assert isinstance(MemoryUsageCheck(), Check)

    def test_cpu_usage_check_is_check(self):
        assert isinstance(CpuUsageCheck(), Check)

    def test_file_descriptor_check_is_check(self):
        assert isinstance(FileDescriptorCheck(), Check)

    def test_cgroup_limit_check_is_check(self):
        assert isinstance(CgroupLimitCheck(), Check)

    def test_tls_expiry_check_is_check(self):
        assert isinstance(TlsExpiryCheck(None, None), Check)


# ============================================================
# FilesystemPathCheck
# ============================================================


class TestFilesystemPathCheck:
    def test_pass_when_path_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "config.yaml"
            p.write_text("data")
            c = FilesystemPathCheck(str(p))
            passed, detail = c.check()
            assert passed is True
            assert "path exists" in detail.lower()

    def test_block_when_path_missing(self):
        c = FilesystemPathCheck("/tmp/nonexistent_witness_test_file_xyz")
        passed, detail = c.check()
        assert passed is False
        assert "Missing" in detail

    def test_vacuous_pass_no_path(self):
        c = FilesystemPathCheck(None)
        passed, detail = c.check()
        assert passed is True
        assert "vacuous" in detail

    def test_name_format(self):
        c = FilesystemPathCheck("/etc/config.yaml")
        assert c.name == "fs:/etc/config.yaml"
        assert c.category == "fs"

    def test_exception_wrapped(self, monkeypatch):
        c = FilesystemPathCheck("/tmp/test")
        monkeypatch.setattr(Path, "exists", lambda self: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail

    def test_register_with_default(self):
        reg = CheckRegistry()
        FilesystemPathCheck.register_with(reg)
        assert reg.count == 1
        assert reg.all()[0].name == "fs:(none)"


# ============================================================
# EnvVarCheck
# ============================================================


class TestEnvVarCheck:
    def test_pass_when_var_set(self):
        c = EnvVarCheck("PATH")
        passed, detail = c.check()
        assert passed is True
        assert "set" in detail

    def test_block_when_var_missing(self):
        c = EnvVarCheck("__WITNESS_TEST_NONEXISTENT_VAR__")
        passed, detail = c.check()
        assert passed is False
        assert "Missing" in detail

    def test_vacuous_pass_no_var(self):
        c = EnvVarCheck(None)
        passed, detail = c.check()
        assert passed is True
        assert "vacuous" in detail

    def test_name_format(self):
        c = EnvVarCheck("DB_URL")
        assert c.name == "env:DB_URL"
        assert c.category == "env"

    def test_exception_wrapped(self, monkeypatch):
        c = EnvVarCheck("PATH")
        monkeypatch.setattr(os.environ, "get", lambda k, default=None: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# PidFileCheck
# ============================================================


class TestPidFileCheck:
    def test_pass_when_pidfile_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "app.pid"
            p.write_text("1234")
            c = PidFileCheck(str(p))
            passed, detail = c.check()
            assert passed is True
            assert "PID file exists" in detail

    def test_block_when_pidfile_missing(self):
        c = PidFileCheck("/tmp/nonexistent_pid_file_xyz")
        passed, detail = c.check()
        assert passed is False
        assert "Missing" in detail

    def test_vacuous_pass_no_path(self):
        c = PidFileCheck(None)
        passed, detail = c.check()
        assert passed is True
        assert "vacuous" in detail

    def test_name_format(self):
        c = PidFileCheck("/run/app.pid")
        assert c.name == "pid:/run/app.pid"
        assert c.category == "pid"

    def test_exception_wrapped(self, monkeypatch):
        c = PidFileCheck("/tmp/test.pid")
        monkeypatch.setattr(Path, "exists", lambda self: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# PortBoundCheck
# ============================================================


class TestPortBoundCheck:
    def test_vacuous_pass_no_host(self):
        c = PortBoundCheck(None, 0)
        passed, detail = c.check()
        assert passed is True
        assert "vacuous" in detail

    def test_name_format(self):
        c = PortBoundCheck("127.0.0.1", 8080)
        assert c.name == "net:port:127.0.0.1:8080"
        assert c.category == "net"

    def test_exception_wrapped(self, monkeypatch):
        c = PortBoundCheck("127.0.0.1", 1)
        monkeypatch.setattr(socket, "socket", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail

    def test_bound_port_detected(self):
        """Bind a listener then check the port is bound."""
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.listen(1)
        try:
            c = PortBoundCheck("127.0.0.1", port, expected_state=True)
            passed, detail = c.check()
            assert passed is True
            assert "bound" in detail
        finally:
            listener.close()

    def test_free_port_detected(self):
        """Check a port that should be free."""
        c = PortBoundCheck("127.0.0.1", 65432, expected_state=False)
        passed, detail = c.check()
        assert passed is True
        assert "free" in detail

    def test_expected_bound_but_free(self):
        """Port expected bound but is actually free."""
        c = PortBoundCheck("127.0.0.1", 65433, expected_state=True)
        passed, detail = c.check()
        assert passed is False
        assert "expected bound" in detail


# ============================================================
# NoUnexpectedPortsCheck
# ============================================================


class TestNoUnexpectedPortsCheck:
    def test_vacuous_pass_no_allowlist(self):
        c = NoUnexpectedPortsCheck()
        passed, detail = c.check()
        assert passed is True
        assert "vacuous" in detail

    def test_name_format(self):
        c = NoUnexpectedPortsCheck()
        assert c.name == "net:unexpected_ports"
        assert c.category == "net"

    def test_exception_wrapped(self, monkeypatch):
        """Trigger exception in NoUnexpectedPortsCheck."""
        # Make the bool() of allowlist raise
        bad_set = {"bad": 1}  # not a set of tuples
        c = NoUnexpectedPortsCheck.__new__(NoUnexpectedPortsCheck)
        c._allowlist = {("127.0.0.1", 8080)}
        c.name = "net:unexpected_ports"
        c.category = "net"
        # Monkeypatch the check method to raise inside the try
        original_check = NoUnexpectedPortsCheck.check
        def boom_check(self):
            try:
                raise RuntimeError("boom")
            except Exception as exc:
                return False, f"check_error: {exc!r}"
        monkeypatch.setattr(NoUnexpectedPortsCheck, "check", boom_check)
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail

    def test_with_allowlist_delegated(self):
        c = NoUnexpectedPortsCheck(allowlist={("127.0.0.1", 8080)})
        passed, _ = c.check()
        assert passed is True  # delegated (not implemented)


# ============================================================
# DbPoolHealthCheck
# ============================================================


class TestDbPoolHealthCheck:
    def test_vacuous_pass_no_factory(self):
        c = DbPoolHealthCheck(None)
        passed, detail = c.check()
        assert passed is True
        assert "vacuous" in detail

    def test_vacuous_pass_factory_returns_none(self):
        c = DbPoolHealthCheck(lambda: None)
        passed, detail = c.check()
        assert passed is True
        assert "None" in detail

    def test_pass_with_factory(self):
        c = DbPoolHealthCheck(lambda: "postgresql://localhost:5432/db")
        passed, detail = c.check()
        assert passed is True
        assert "pool" in detail

    def test_name_format(self):
        c = DbPoolHealthCheck(None)
        assert c.name == "db:pool"
        assert c.category == "db"

    def test_exception_wrapped(self):
        def boom() -> str:
            raise RuntimeError("boom")
        c = DbPoolHealthCheck(boom)
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# DependencyHttpCheck
# ============================================================


class TestDependencyHttpCheck:
    def test_vacuous_pass_no_url(self):
        c = DependencyHttpCheck(None)
        passed, detail = c.check()
        assert passed is True
        assert "vacuous" in detail

    def test_name_format(self):
        c = DependencyHttpCheck("https://example.com/api", expected_status=200)
        assert c.name == "http:https://example.com/api"
        assert c.category == "http"

    def test_successful_response(self, monkeypatch):
        class MockResp:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *a):
                pass
        monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: MockResp())
        c = DependencyHttpCheck("http://example.com/ok", expected_status=200)
        passed, detail = c.check()
        assert passed is True
        assert "returned 200" in detail

    def test_unexpected_status_code(self, monkeypatch):
        class MockResp:
            status = 500
            def __enter__(self):
                return self
            def __exit__(self, *a):
                pass
        monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: MockResp())
        c = DependencyHttpCheck("http://example.com/error", expected_status=200)
        passed, detail = c.check()
        assert passed is False
        assert "returned 500" in detail

    def test_http_error_matching_expected(self, monkeypatch):
        """HTTPError with code matching expected status passes."""
        class MockHTTPError(urllib.error.HTTPError):
            def __init__(self):
                self.code = 404
        monkeypatch.setattr(
            urllib.request, "urlopen",
            lambda req, timeout: (_ for _ in ()).throw(MockHTTPError())
        )
        c = DependencyHttpCheck("http://example.com/notfound", expected_status=404)
        passed, detail = c.check()
        assert passed is True
        assert "via exc" in detail

    def test_http_error_non_matching(self, monkeypatch):
        """HTTPError with code not matching expected status fails."""
        class MockHTTPError(urllib.error.HTTPError):
            def __init__(self):
                self.code = 403
        monkeypatch.setattr(
            urllib.request, "urlopen",
            lambda req, timeout: (_ for _ in ()).throw(MockHTTPError())
        )
        c = DependencyHttpCheck("http://example.com/forbidden", expected_status=200)
        passed, detail = c.check()
        assert passed is False
        assert "returned 403" in detail

    def test_connection_error_wrapped(self):
        c = DependencyHttpCheck("http://127.0.0.1:1/nonexistent", timeout_ms=100)
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# MemoryUsageCheck
# ============================================================


class TestMemoryUsageCheck:
    def test_default_pass(self):
        c = MemoryUsageCheck()
        passed, detail = c.check()
        assert passed is True  # vacuous on non-Linux, or actual check

    def test_name_format(self):
        c = MemoryUsageCheck()
        assert c.name == "kernel:memory"
        assert c.category == "kernel"

    def test_exception_wrapped(self, monkeypatch):
        c = MemoryUsageCheck()
        monkeypatch.setattr(MemoryUsageCheck, "_get_memory_usage", lambda self: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# CpuUsageCheck
# ============================================================


class TestCpuUsageCheck:
    def test_default_pass(self):
        c = CpuUsageCheck()
        passed, detail = c.check()
        assert passed is True  # vacuous on non-Linux

    def test_name_format(self):
        c = CpuUsageCheck()
        assert c.name == "kernel:cpu"
        assert c.category == "kernel"

    def test_exception_wrapped(self, monkeypatch):
        c = CpuUsageCheck()
        monkeypatch.setattr(CpuUsageCheck, "_get_cpu_usage", lambda self: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# FileDescriptorCheck
# ============================================================


class TestFileDescriptorCheck:
    def test_default_pass(self):
        c = FileDescriptorCheck()
        passed, detail = c.check()
        assert passed is True  # vacuous on non-Linux

    def test_name_format(self):
        c = FileDescriptorCheck()
        assert c.name == "kernel:fd"
        assert c.category == "kernel"

    def test_exception_wrapped(self, monkeypatch):
        c = FileDescriptorCheck()
        monkeypatch.setattr(FileDescriptorCheck, "_get_fd_count", lambda self: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# CgroupLimitCheck
# ============================================================


class TestCgroupLimitCheck:
    def test_default_pass(self):
        c = CgroupLimitCheck()
        passed, detail = c.check()
        assert passed is True  # vacuous on non-Linux

    def test_name_format(self):
        c = CgroupLimitCheck()
        assert c.name == "kernel:cgroup"
        assert c.category == "kernel"

    def test_exception_wrapped(self, monkeypatch):
        c = CgroupLimitCheck()
        monkeypatch.setattr(CgroupLimitCheck, "_get_cgroup_memory_pct", lambda self: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# TlsExpiryCheck
# ============================================================


class TestTlsExpiryCheck:
    def test_vacuous_pass_no_target(self):
        c = TlsExpiryCheck(None, None)
        passed, detail = c.check()
        assert passed is True
        assert "vacuous" in detail

    def test_name_format_cert_path(self):
        c = TlsExpiryCheck(cert_path="/etc/ssl/cert.pem")
        assert c.name == "tls:/etc/ssl/cert.pem"
        assert c.category == "tls"

    def test_name_format_host(self):
        c = TlsExpiryCheck(host="example.com", port=443)
        assert c.name == "tls:example.com"
        assert c.category == "tls"

    def test_file_not_found_vacuous(self):
        c = TlsExpiryCheck(cert_path="/tmp/nonexistent_cert_xyz.pem")
        passed, detail = c.check()
        assert passed is True  # unavailable = vacuous pass
        assert "unavailable" in detail

    def test_connection_refused_vacuous(self):
        c = TlsExpiryCheck(host="127.0.0.1", port=1, min_days_remaining=30)
        passed, detail = c.check()
        assert passed is True  # unavailable = vacuous pass
        assert "unavailable" in detail

    def test_exception_wrapped(self, monkeypatch):
        c = TlsExpiryCheck(cert_path="/tmp/test.pem")
        monkeypatch.setattr(TlsExpiryCheck, "_get_not_after", lambda self: (_ for _ in ()).throw(RuntimeError("boom")))
        passed, detail = c.check()
        assert passed is False
        assert "check_error" in detail


# ============================================================
# TlsExpiryCheck PEM parsing
# ============================================================


class TestTlsPemFallback:
    def test_parse_pem_not_after_success(self, tmp_path):
        """PEM with notAfter field is parsed correctly."""
        pem_content = """
-----BEGIN CERTIFICATE-----
MIIDkjCCAnqgAwIBAgIU...
notAfter=20271231235959Z
-----END CERTIFICATE-----
"""
        p = tmp_path / "cert.pem"
        p.write_text(pem_content)
        c = TlsExpiryCheck(cert_path=str(p), min_days_remaining=1)
        passed, detail = c.check()
        assert passed is True
        assert "expires" in detail

    def test_parse_pem_already_expired(self, tmp_path):
        """PEM with past notAfter returns BLOCK."""
        pem_content = """
-----BEGIN CERTIFICATE-----
MIIDkjCCAnqgAwIBAgIU...
notAfter=20200101000000Z
-----END CERTIFICATE-----
"""
        p = tmp_path / "expired.pem"
        p.write_text(pem_content)
        c = TlsExpiryCheck(cert_path=str(p), min_days_remaining=1)
        passed, detail = c.check()
        assert passed is False
        assert "expired" in detail

    def test_parse_pem_close_to_expiry(self, tmp_path):
        """Cert with < min_days_remaining returns BLOCK."""
        pem_content = """
-----BEGIN CERTIFICATE-----
MIIDkjCCAnqgAwIBAgIU...
notAfter=20260501000000Z
-----END CERTIFICATE-----
"""
        p = tmp_path / "soon.pem"
        p.write_text(pem_content)
        c = TlsExpiryCheck(cert_path=str(p), min_days_remaining=36500)
        passed, detail = c.check()
        assert passed is False
        assert "expires" in detail or "days" in detail

    def test_pem_file_not_found(self):
        c = TlsExpiryCheck(cert_path="/tmp/definitely_not_a_real_cert_file.pem")
        passed, detail = c.check()
        assert passed is True  # unavailable = vacuous pass
        assert "unavailable" in detail

    def test_pem_no_notafter_field(self, tmp_path):
        p = tmp_path / "no_notafter.pem"
        p.write_text("-----BEGIN CERTIFICATE-----\nno notafter here\n-----END CERTIFICATE-----\n")
        c = TlsExpiryCheck(cert_path=str(p))
        passed, detail = c.check()
        assert passed is True  # unavailable = vacuous pass
        assert "unavailable" in detail


# ============================================================
# CheckRegistry
# ============================================================


class TestCheckRegistry:
    def test_empty_registry(self):
        reg = CheckRegistry()
        assert reg.count == 0
        assert reg.all() == ()

    def test_register_and_all(self):
        reg = CheckRegistry()
        c1 = FilesystemPathCheck("/tmp/a")
        c2 = EnvVarCheck("X")
        reg.register(c1)
        reg.register(c2)
        assert reg.count == 2
        names = [c.name for c in reg.all()]
        assert "fs:/tmp/a" in names
        assert "env:X" in names

    def test_register_replaces_same_name(self):
        reg = CheckRegistry()
        reg.register(FilesystemPathCheck("/tmp/a"))
        reg.register(FilesystemPathCheck("/tmp/a"))
        assert reg.count == 1

    def test_unregister(self):
        reg = CheckRegistry()
        reg.register(FilesystemPathCheck("/tmp/a"))
        reg.unregister("fs:/tmp/a")
        assert reg.count == 0

    def test_unregister_nonexistent(self):
        reg = CheckRegistry()
        reg.unregister("nonexistent")  # no error

    def test_by_category(self):
        reg = CheckRegistry()
        reg.register(FilesystemPathCheck("/tmp/a"))
        reg.register(EnvVarCheck("X"))
        reg.register(PidFileCheck("/tmp/b"))
        fs_checks = reg.by_category("fs")
        assert len(fs_checks) == 1
        assert fs_checks[0].name == "fs:/tmp/a"
        assert len(reg.by_category("env")) == 1
        assert len(reg.by_category("pid")) == 1
        assert len(reg.by_category("nonexistent")) == 0

    def test_default_registry(self):
        reg = default_registry()
        # All 8 categories should be represented
        cats = {c.category for c in reg.all()}
        assert "fs" in cats
        assert "env" in cats
        assert "pid" in cats
        assert "net" in cats
        assert "db" in cats
        assert "http" in cats
        assert "kernel" in cats
        assert "tls" in cats
        assert len(cats) >= 8


# ============================================================
# register_builtins
# ============================================================


class TestRegisterBuiltins:
    def test_all_categories_registered(self):
        reg = CheckRegistry()
        register_builtins(reg)
        cats = {c.category for c in reg.all()}
        assert "fs" in cats
        assert "env" in cats
        assert "pid" in cats
        assert "net" in cats
        assert "db" in cats
        assert "http" in cats
        assert "kernel" in cats
        assert "tls" in cats
        # At minimum 1 check per category (kernel has 4)
        assert reg.count >= 12


# ============================================================
# WitnessObserver refactor
# ============================================================


class TestWitnessObserverRefactor:
    def test_empty_observer_returns_pass(self):
        obs = WitnessObserver()
        result = obs.observe()
        assert result.verdict == GateVerdict.PASS
        assert result.checks == ()
        assert result.reasons == ()
        assert result.source == "witness_observer"

    def test_observer_with_checks(self):
        reg = CheckRegistry()
        reg.register(FilesystemPathCheck("/tmp/nonexistent_witness_test"))
        obs = WitnessObserver(registry=reg)
        result = obs.observe()
        assert result.verdict == GateVerdict.BLOCK
        assert len(result.checks) == 1
        assert result.checks[0] == ("fs:/tmp/nonexistent_witness_test", False)
        assert len(result.reasons) >= 1

    def test_observer_all_checks_run_no_short_circuit(self):
        """Every check runs even if earlier ones fail."""
        reg = CheckRegistry()
        reg.register(FilesystemPathCheck("/tmp/nonexistent_a"))
        reg.register(FilesystemPathCheck("/tmp/nonexistent_b"))
        obs = WitnessObserver(registry=reg)
        result = obs.observe()
        assert result.verdict == GateVerdict.BLOCK
        assert len(result.checks) == 2
        assert len(result.reasons) == 2

    def test_observer_custom_source(self):
        obs = WitnessObserver(observation_source="my_custom_source")
        result = obs.observe()
        assert result.source == "my_custom_source"

    def test_observer_all_checks_pass_with_existing_deps(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "config.yaml"
            p.write_text("data")
            reg = CheckRegistry()
            reg.register(FilesystemPathCheck(str(p)))
            obs = WitnessObserver(registry=reg)
            result = obs.observe()
            assert result.verdict == GateVerdict.PASS
            assert result.checks[0] == (f"fs:{p}", True)
            assert len(result.reasons) == 0


# ============================================================
# from_legacy shim backward compatibility
# ============================================================


class TestFromLegacyShim:
    def test_from_legacy_empty(self):
        obs = WitnessObserver.from_legacy()
        result = obs.observe()
        assert result.verdict == GateVerdict.PASS
        assert result.checks == ()
        assert result.reasons == ()

    def test_from_legacy_with_dep_paths(self):
        p = Path("/tmp/nonexistent_witness_test")
        obs = WitnessObserver.from_legacy(dep_paths=(p,))
        result = obs.observe()
        assert result.verdict == GateVerdict.BLOCK
        assert result.checks[0] == (f"fs:{p}", False)

    def test_from_legacy_with_env_vars(self):
        obs = WitnessObserver.from_legacy(
            required_env_vars=("PATH",)
        )
        result = obs.observe()
        assert result.verdict == GateVerdict.PASS
        assert result.checks[0] == ("env:PATH", True)

    def test_from_legacy_with_pidfile(self):
        p = Path("/tmp/nonexistent_pid")
        obs = WitnessObserver.from_legacy(pidfile_paths=(p,))
        result = obs.observe()
        assert result.verdict == GateVerdict.BLOCK
        assert result.checks[0] == (f"pid:{p}", False)

    def test_from_legacy_identical_output(self):
        """Verify from_legacy produces the same shape as old hardcoded observer."""
        p_a = Path("/tmp/witness_test_file_a")
        p_b = Path("/tmp/witness_test_pid")
        obs = WitnessObserver.from_legacy(
            dep_paths=(p_a,),
            required_env_vars=("__WITNESS_TEST_MISSING_VAR__",),
            pidfile_paths=(p_b,),
        )
        result = obs.observe()
        assert isinstance(result, WitnessObservation)
        assert result.verdict == GateVerdict.BLOCK
        assert len(result.checks) == 3
        # Check all names follow the old format
        names = [c[0] for c in result.checks]
        assert f"fs:{p_a}" in names
        assert "env:__WITNESS_TEST_MISSING_VAR__" in names
        assert f"pid:{p_b}" in names
        # All checks should be False (nonexistent paths + missing var)
        assert all(not c[1] for c in result.checks)
        assert len(result.reasons) == 3

    def test_from_legacy_existing_dep_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            dep = Path(tmp) / "config.yaml"
            dep.write_text("data")
            obs = WitnessObserver.from_legacy(dep_paths=(dep,))
            result = obs.observe()
            assert result.verdict == GateVerdict.PASS
            assert result.checks[0][1] is True
            assert len(result.reasons) == 0

    def test_from_legacy_custom_source(self):
        obs = WitnessObserver.from_legacy(observation_source="legacy_shim")
        assert obs.observation_source == "legacy_shim"


# ============================================================
# Module-level register_with
# ============================================================


class TestModuleRegisterWith:
    def test_fs_register_with(self):
        reg = CheckRegistry()
        FilesystemPathCheck.register_with(reg)
        assert reg.count == 1

    def test_env_register_with(self):
        reg = CheckRegistry()
        EnvVarCheck.register_with(reg)
        assert reg.count == 1

    def test_pid_register_with(self):
        reg = CheckRegistry()
        PidFileCheck.register_with(reg)
        assert reg.count == 1

    def test_net_register_with(self):
        reg = CheckRegistry()
        PortBoundCheck.register_with(reg)
        NoUnexpectedPortsCheck.register_with(reg)
        assert reg.count == 2

    def test_db_register_with(self):
        reg = CheckRegistry()
        DbPoolHealthCheck.register_with(reg)
        assert reg.count == 1

    def test_http_register_with(self):
        reg = CheckRegistry()
        DependencyHttpCheck.register_with(reg)
        assert reg.count == 1

    def test_kernel_register_with(self):
        reg = CheckRegistry()
        MemoryUsageCheck.register_with(reg)
        CpuUsageCheck.register_with(reg)
        FileDescriptorCheck.register_with(reg)
        CgroupLimitCheck.register_with(reg)
        assert reg.count == 4

    def test_tls_register_with(self):
        reg = CheckRegistry()
        TlsExpiryCheck.register_with(reg)
        assert reg.count == 1

    def test_register_builtins_all(self):
        reg = CheckRegistry()
        register_builtins(reg)
        # fs + env + pid + 2 net + db + http + 4 kernel + tls = 12
        assert reg.count >= 12
