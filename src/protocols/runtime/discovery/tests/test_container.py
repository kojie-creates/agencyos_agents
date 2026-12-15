"""Tests for runtime/discovery/scanners/container.py (WQ-UNI-3211)."""

from __future__ import annotations

import io
import json
import tarfile
from pathlib import Path

import pytest

from src.protocols.runtime.discovery.scanners.container import (
    ContainerImageObservation,
    ContainerImageScanner,
    ContainerScanInput,
    OciTarballWalker,
    PackageRecord,
    SyftAdapter,
    parse_syft_json,
    select_adapter,
)

FIXTURES = Path(__file__).parent / "fixtures" / "oci"


# ---------------------------------------------------------------------------
# parse_syft_json
# ---------------------------------------------------------------------------

def test_parse_syft_json_canned_fixture():
    payload = (FIXTURES / "syft_output.json").read_text()
    records = parse_syft_json(payload)
    names = {(r.ecosystem, r.package_name) for r in records}
    assert ("python", "anthropic") in names
    assert ("python", "openai") in names
    assert ("javascript", "@anthropic-ai/sdk") in names
    assert ("go", "github.com/sashabaranov/go-openai") in names
    # binary type filtered out
    assert all(r.ecosystem in {"python", "javascript", "go", "rust"} for r in records)


def test_parse_syft_json_skips_artifact_without_name():
    payload = json.dumps({"artifacts": [{"type": "python", "version": "1"}]})
    assert parse_syft_json(payload) == ()


def test_parse_syft_json_handles_empty_locations():
    payload = json.dumps({
        "artifacts": [
            {"name": "anthropic", "version": "1", "type": "python", "locations": []}
        ]
    })
    records = parse_syft_json(payload)
    assert records[0].layer_digest is None


def test_parse_syft_json_layer_digest_via_layer_digest_key():
    payload = json.dumps({
        "artifacts": [
            {"name": "anthropic", "version": "1", "type": "python",
             "locations": [{"layer_digest": "sha:x"}]}
        ]
    })
    assert parse_syft_json(payload)[0].layer_digest == "sha:x"


def test_parse_syft_json_no_artifacts_key():
    assert parse_syft_json("{}") == ()


# ---------------------------------------------------------------------------
# SyftAdapter — only the parser side; subprocess covered by pragma
# ---------------------------------------------------------------------------

def test_syft_adapter_uses_oci_tarball_when_no_image_ref(monkeypatch):
    adapter = SyftAdapter()
    captured: dict = {}

    def fake_run(target):
        captured["target"] = target
        return (FIXTURES / "syft_output.json").read_text()

    monkeypatch.setattr(adapter, "_run_syft", fake_run)
    scope = ContainerScanInput(oci_tarball="x.tar")
    records = adapter.extract(scope)
    assert captured["target"] == "x.tar"
    assert any(r.package_name == "anthropic" for r in records)


def test_syft_adapter_requires_target():
    adapter = SyftAdapter()
    with pytest.raises(ValueError):
        adapter.extract(ContainerScanInput())


def test_syft_adapter_invokes_subprocess_with_image_ref(monkeypatch):
    adapter = SyftAdapter()
    captured: dict = {}
    monkeypatch.setattr(adapter, "_run_syft", lambda t: (captured.update(target=t) or "{}"))
    adapter.extract(ContainerScanInput(image_ref="myimg:1"))
    assert captured["target"] == "myimg:1"


# ---------------------------------------------------------------------------
# OciTarballWalker
# ---------------------------------------------------------------------------

def _write_layer(members: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for name, content in members:
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def _write_oci_tarball(layers: dict[str, bytes]) -> bytes:
    manifest = [{"Layers": list(layers.keys())}]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        m_bytes = json.dumps(manifest).encode("utf-8")
        info = tarfile.TarInfo(name="manifest.json")
        info.size = len(m_bytes)
        tf.addfile(info, io.BytesIO(m_bytes))
        for layer_path, layer_bytes in layers.items():
            li = tarfile.TarInfo(name=layer_path)
            li.size = len(layer_bytes)
            tf.addfile(li, io.BytesIO(layer_bytes))
    return buf.getvalue()


def test_oci_walker_reads_python_metadata(tmp_path):
    metadata = b"Name: anthropic\nVersion: 0.25.0\n"
    layer = _write_layer([
        ("usr/lib/python/site-packages/anthropic-0.25.0.dist-info/METADATA", metadata),
    ])
    tar_bytes = _write_oci_tarball({"layer1/layer.tar": layer})
    tar_path = tmp_path / "image.tar"
    tar_path.write_bytes(tar_bytes)
    records = OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(tar_path)))
    assert any(r.package_name == "anthropic" and r.installed_version == "0.25.0" for r in records)


def test_oci_walker_reads_package_json(tmp_path):
    pkg = json.dumps({"name": "openai", "version": "4.20.0"}).encode("utf-8")
    layer = _write_layer([("app/node_modules/openai/package.json", pkg)])
    tar_bytes = _write_oci_tarball({"l/layer.tar": layer})
    p = tmp_path / "i.tar"
    p.write_bytes(tar_bytes)
    records = OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p)))
    assert any(r.ecosystem == "javascript" and r.package_name == "openai" for r in records)


def test_oci_walker_reads_go_mod(tmp_path):
    go_mod = b"module example.com/x\n\nrequire github.com/anthropic/anthropic-sdk-go v0.1.0\n"
    layer = _write_layer([("src/go.mod", go_mod)])
    tar_bytes = _write_oci_tarball({"l/layer.tar": layer})
    p = tmp_path / "i.tar"
    p.write_bytes(tar_bytes)
    records = OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p)))
    assert any(r.ecosystem == "go" for r in records)


def test_oci_walker_skips_invalid_package_json(tmp_path):
    layer = _write_layer([("x/package.json", b"{not-json")])
    tar_bytes = _write_oci_tarball({"l/layer.tar": layer})
    p = tmp_path / "i.tar"
    p.write_bytes(tar_bytes)
    records = OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p)))
    assert records == ()


def test_oci_walker_no_manifest(tmp_path):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        info = tarfile.TarInfo(name="other.txt")
        info.size = 1
        tf.addfile(info, io.BytesIO(b"x"))
    p = tmp_path / "i.tar"
    p.write_bytes(buf.getvalue())
    assert OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p))) == ()


def test_oci_walker_skips_missing_layer(tmp_path):
    manifest = [{"Layers": ["missing/layer.tar"]}]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        m = json.dumps(manifest).encode("utf-8")
        info = tarfile.TarInfo(name="manifest.json")
        info.size = len(m)
        tf.addfile(info, io.BytesIO(m))
    p = tmp_path / "i.tar"
    p.write_bytes(buf.getvalue())
    assert OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p))) == ()


def test_oci_walker_skips_unreadable_layer(tmp_path):
    # layer entry is not a tar — TarError handled
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        manifest = json.dumps([{"Layers": ["broken/layer.tar"]}]).encode("utf-8")
        m_info = tarfile.TarInfo(name="manifest.json")
        m_info.size = len(manifest)
        tf.addfile(m_info, io.BytesIO(manifest))
        bad = b"not-a-tar"
        bi = tarfile.TarInfo(name="broken/layer.tar")
        bi.size = len(bad)
        tf.addfile(bi, io.BytesIO(bad))
    p = tmp_path / "i.tar"
    p.write_bytes(buf.getvalue())
    records = OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p)))
    assert records == ()


def test_oci_walker_skips_directories(tmp_path):
    # Layer contains a directory entry — must be skipped
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        di = tarfile.TarInfo(name="some-dir/")
        di.type = tarfile.DIRTYPE
        tf.addfile(di)
    layer_bytes = buf.getvalue()
    tar_bytes = _write_oci_tarball({"l/layer.tar": layer_bytes})
    p = tmp_path / "i.tar"
    p.write_bytes(tar_bytes)
    assert OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p))) == ()


def test_oci_walker_handles_require_open_paren(tmp_path):
    # go.mod with `require (` block-open line should not crash the parser
    go_mod = b"module x\n\nrequire (\n)\n"
    layer = _write_layer([("src/go.mod", go_mod)])
    tar_bytes = _write_oci_tarball({"l/layer.tar": layer})
    p = tmp_path / "i.tar"
    p.write_bytes(tar_bytes)
    OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p)))


def test_oci_walker_requires_oci_tarball():
    with pytest.raises(ValueError):
        OciTarballWalker().extract(ContainerScanInput(image_ref="x"))


def test_walk_layer_handles_extractfile_returning_none(monkeypatch, tmp_path):
    """Cover the ``payload is None`` defensive branch in _walk_layer."""
    from src.protocols.runtime.discovery.scanners import container as cmod

    layer = _write_layer([("x/package.json", b'{"name":"openai","version":"1"}')])
    tar_bytes = _write_oci_tarball({"l/layer.tar": layer})
    p = tmp_path / "i.tar"
    p.write_bytes(tar_bytes)
    real_open = cmod.tarfile.open
    seen = {"layer_call": 0}

    class _WrapTar:
        def __init__(self, inner):
            self._inner = inner
            seen["layer_call"] += 1

        def getmembers(self):
            return self._inner.getmembers()

        def extractfile(self, member):
            # First call from _walk_layer returns None; outer tarfile use is fine
            return None

    def fake_open(*args, **kwargs):
        inner = real_open(*args, **kwargs)
        if seen["layer_call"] == 0 and kwargs.get("fileobj") is not None:
            return _WrapTar(inner)
        return inner

    monkeypatch.setattr(cmod.tarfile, "open", fake_open)
    out = OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p)))
    assert out == ()


def test_oci_walker_manifest_extractfile_returns_none(monkeypatch, tmp_path):
    """Cover defensive None-payload branch when manifest extractfile returns None."""
    import runtime.discovery.scanners.container as cmod

    tar_bytes = _write_oci_tarball({"l/layer.tar": _write_layer([])})
    p = tmp_path / "i.tar"
    p.write_bytes(tar_bytes)

    real_open = cmod.tarfile.open

    class _NoneOuter:
        def __init__(self, inner):
            self._inner = inner

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def getmembers(self):
            return self._inner.getmembers()

        def extractfile(self, member):
            return None

        def getmember(self, name):
            return self._inner.getmember(name)

    def fake_open(*args, **kwargs):
        inner = real_open(*args, **kwargs)
        return _NoneOuter(inner)

    monkeypatch.setattr(cmod.tarfile, "open", fake_open)
    out = OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p)))
    assert out == ()


def test_oci_walker_layer_extractfile_returns_none(monkeypatch, tmp_path):
    """Cover defensive None-payload branch when a *layer* extractfile is None."""
    import runtime.discovery.scanners.container as cmod

    tar_bytes = _write_oci_tarball({"l/layer.tar": _write_layer([])})
    p = tmp_path / "i.tar"
    p.write_bytes(tar_bytes)

    real_open = cmod.tarfile.open

    class _LayerNone:
        def __init__(self, inner):
            self._inner = inner
            self._calls = 0

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def getmembers(self):
            return self._inner.getmembers()

        def getmember(self, name):
            return self._inner.getmember(name)

        def extractfile(self, member):
            self._calls += 1
            if self._calls == 1:
                # manifest read: return real
                return self._inner.extractfile(member)
            # layer read: return None
            return None

    monkeypatch.setattr(cmod.tarfile, "open", lambda *a, **kw: _LayerNone(real_open(*a, **kw)))
    out = OciTarballWalker().extract(ContainerScanInput(oci_tarball=str(p)))
    assert out == ()


def test_walk_layer_handles_extractfile_oserror(tmp_path):
    """Cover the ``except (KeyError, OSError)`` branch in _walk_layer."""
    from src.protocols.runtime.discovery.scanners.container import _walk_layer

    # Build a layer where extractfile will raise OSError on the file member.
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        info = tarfile.TarInfo(name="x/package.json")
        info.size = 0  # zero-size — extractfile may return a dummy that read()s b""
        tf.addfile(info, io.BytesIO(b""))
    layer_bytes = buf.getvalue()

    # Patch the inner tarfile open to raise OSError on extractfile
    original_open = tarfile.open

    class _BoomTar:
        def __init__(self, inner):
            self._inner = inner

        def getmembers(self):
            return self._inner.getmembers()

        def extractfile(self, member):
            raise OSError("disk gone")

    import runtime.discovery.scanners.container as cmod
    real = cmod.tarfile.open
    cmod.tarfile.open = lambda *a, **kw: _BoomTar(real(*a, **kw))
    try:
        records = list(_walk_layer(layer_bytes, "L1"))
    finally:
        cmod.tarfile.open = real
    assert records == []


# ---------------------------------------------------------------------------
# select_adapter
# ---------------------------------------------------------------------------

def test_select_adapter_explicit_walker(monkeypatch):
    adapter = select_adapter(env={"OBEXGATE_CONTAINER_SCANNER": "oci_walker"})
    assert adapter.name == "oci_walker"


def test_select_adapter_explicit_syft(monkeypatch):
    adapter = select_adapter(env={"OBEXGATE_CONTAINER_SCANNER": "syft"})
    assert adapter.name == "syft"


def test_select_adapter_auto_detect_syft_present(monkeypatch):
    monkeypatch.setattr("runtime.discovery.scanners.container.shutil.which", lambda _b: "/usr/bin/syft")
    assert select_adapter(env={}).name == "syft"


def test_select_adapter_auto_detect_no_syft(monkeypatch):
    monkeypatch.setattr("runtime.discovery.scanners.container.shutil.which", lambda _b: None)
    assert select_adapter(env={}).name == "oci_walker"


def test_select_adapter_uses_os_environ_when_none(monkeypatch):
    monkeypatch.setenv("OBEXGATE_CONTAINER_SCANNER", "oci_walker")
    assert select_adapter().name == "oci_walker"


# ---------------------------------------------------------------------------
# ContainerImageScanner integration
# ---------------------------------------------------------------------------

class _StubAdapter:
    name = "stub"

    def __init__(self, records):
        self._records = records

    def extract(self, scope):
        return self._records


def test_container_scanner_emits_only_signature_matches():
    records = (
        PackageRecord(ecosystem="python", package_name="anthropic", installed_version="1", layer_digest="L1"),
        PackageRecord(ecosystem="python", package_name="requests", installed_version="2", layer_digest="L1"),
    )
    scope = ContainerScanInput(image_ref="myimg:1", image_digest="sha256:deadbeef")
    scanner = ContainerImageScanner(scope, adapter=_StubAdapter(records))
    out = scanner.scan(environment_id="x")
    assert len(out) == 1
    agent = out[0]
    assert agent.metadata["matched_signature"] == "anthropic"
    obs = agent.metadata["observation"]
    assert obs["image_digest"] == "sha256:deadbeef"
    assert obs["adapter"] == "stub"
    assert agent.metadata["host_id"] == "image:sha256:deadbeef"


def test_container_scanner_provider_name():
    s = ContainerImageScanner(ContainerScanInput(image_ref="x"), adapter=_StubAdapter(()))
    assert s.provider_name == "container_image"


def test_container_scanner_derives_digest_when_omitted():
    scope = ContainerScanInput(image_ref="x:1")
    s = ContainerImageScanner(scope, adapter=_StubAdapter(()))
    digest = s._derive_digest()
    assert digest.startswith("sha256:")


def test_container_scanner_default_adapter(monkeypatch):
    monkeypatch.setattr("runtime.discovery.scanners.container.shutil.which", lambda _b: None)
    s = ContainerImageScanner(ContainerScanInput(oci_tarball="x.tar"))
    assert s._adapter.name == "oci_walker"


def test_container_image_observation_to_dict():
    obs = ContainerImageObservation(
        host_id="image:sha:1",
        image_ref="x",
        image_digest="sha:1",
        layer_digest="L",
        ecosystem="python",
        package_name="anthropic",
        installed_version="1",
        matched_signature="anthropic",
        adapter="syft",
        first_seen="2026-05-08T00:00:00+00:00",
    )
    d = obs.to_dict()
    assert d["adapter"] == "syft"
    assert d["matched_signature"] == "anthropic"
