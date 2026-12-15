"""Tests for pure-Python TLS cert generation in dashboard/server.py."""
import os
import ssl
import tempfile
import unittest
import importlib.util
import pathlib


def _load_server_module():
    """Import dashboard/server.py without executing module-level server code."""
    spec = importlib.util.spec_from_file_location(
        "dashboard_server",
        pathlib.Path(__file__).parent.parent / "dashboard" / "server.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_generate_self_signed():
    """Import _generate_self_signed without executing module-level server code."""
    return _load_server_module()._generate_self_signed


class TestGenerateSelfSigned(unittest.TestCase):

    def setUp(self):
        self._generate_self_signed = _load_generate_self_signed()

    def test_produces_cert_and_key_files(self):
        """_generate_self_signed writes a cert file and a key file."""
        with tempfile.TemporaryDirectory() as d:
            cert = os.path.join(d, "server.crt")
            key = os.path.join(d, "server.key")
            self._generate_self_signed(cert, key)
            self.assertTrue(os.path.exists(cert), "cert file missing")
            self.assertTrue(os.path.exists(key), "key file missing")

    def test_cert_is_loadable_by_ssl(self):
        """Python ssl module can load the generated cert + key pair."""
        with tempfile.TemporaryDirectory() as d:
            cert = os.path.join(d, "server.crt")
            key = os.path.join(d, "server.key")
            self._generate_self_signed(cert, key)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            # Raises if cert/key are malformed or mismatched.
            ctx.load_cert_chain(cert, key)

    def test_does_not_require_openssl_binary(self):
        """_generate_self_signed must not invoke the openssl CLI."""
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            cert = os.path.join(d, "server.crt")
            key = os.path.join(d, "server.key")
            with patch("subprocess.run", side_effect=FileNotFoundError("openssl not found")):
                # Must succeed even when subprocess.run would fail.
                self._generate_self_signed(cert, key)
            self.assertTrue(os.path.exists(cert))


class TestValidateTlsCert(unittest.TestCase):
    """Tests for _validate_tls_cert() in dashboard/server.py."""

    def setUp(self):
        mod = _load_server_module()
        self._generate_self_signed = mod._generate_self_signed
        self._validate_tls_cert = mod._validate_tls_cert

    def test_valid_pair_does_not_raise(self):
        """_validate_tls_cert does not raise when given a valid cert + key pair."""
        with tempfile.TemporaryDirectory() as d:
            cert = os.path.join(d, "server.crt")
            key = os.path.join(d, "server.key")
            self._generate_self_signed(cert, key)
            # Must not raise.
            self._validate_tls_cert(cert, key)

    def test_missing_cert_raises_value_error(self):
        """_validate_tls_cert raises ValueError when the cert file is absent."""
        with tempfile.TemporaryDirectory() as d:
            cert = os.path.join(d, "missing.crt")
            key = os.path.join(d, "server.key")
            # Write a dummy key so only cert is missing.
            open(key, "w").close()
            with self.assertRaises(ValueError) as ctx:
                self._validate_tls_cert(cert, key)
            self.assertIn("missing.crt", str(ctx.exception))

    def test_mismatched_pair_raises_value_error(self):
        """_validate_tls_cert raises ValueError when cert and key are mismatched."""
        with tempfile.TemporaryDirectory() as d:
            cert1 = os.path.join(d, "server1.crt")
            key1 = os.path.join(d, "server1.key")
            cert2 = os.path.join(d, "server2.crt")
            key2 = os.path.join(d, "server2.key")
            self._generate_self_signed(cert1, key1)
            self._generate_self_signed(cert2, key2)
            # cert1 + key2 are a mismatched pair.
            with self.assertRaises(ValueError):
                self._validate_tls_cert(cert1, key2)


if __name__ == "__main__":
    unittest.main()
