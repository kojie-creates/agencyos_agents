"""
Tests for config parsers (WQ-UNI-3113).

Tests the Terraform, Helm, Ansible parsers and the SHA-256 signature
generation used by ConfigAuditScanner.
"""

from __future__ import annotations

from src.protocols.runtime.discovery.config_parsers.signature import compute_agent_signature
from src.protocols.runtime.discovery.config_parsers.terraform import parse_tf, parse_tf_json
from src.protocols.runtime.discovery.config_parsers.helm import parse_helm_values, parse_kustomize
from src.protocols.runtime.discovery.config_parsers.ansible import parse_playbook
from src.protocols.runtime.discovery.schema import DiscoveredAgent


class TestSignature:
    """Tests for SHA-256 canonical signature generation."""

    def test_signature_is_deterministic(self):
        """Same input produces same signature."""
        sig1 = compute_agent_signature("aws_bedrockagent_agent", "my_agent",
                                       'name = "test"\nregion = "us-east-1"')
        sig2 = compute_agent_signature("aws_bedrockagent_agent", "my_agent",
                                       'name = "test"\nregion = "us-east-1"')
        assert sig1 == sig2

    def test_whitespace_changes_produce_same_signature(self):
        """Cosmetic whitespace changes produce the same signature."""
        sig1 = compute_agent_signature("aws_bedrockagent_agent", "my_agent",
                                       'name = "test"\nregion = "us-east-1"')
        sig2 = compute_agent_signature("aws_bedrockagent_agent", "my_agent",
                                       '  name = "test"\n  region = "us-east-1"')
        assert sig1 == sig2

    def test_comment_changes_produce_same_signature(self):
        """Comment changes produce the same signature (comments stripped)."""
        sig1 = compute_agent_signature("aws_bedrockagent_agent", "my_agent",
                                       'name = "test"\n# This is a comment\nregion = "us-east-1"')
        sig2 = compute_agent_signature("aws_bedrockagent_agent", "my_agent",
                                       'name = "test"\n# Different comment\nregion = "us-east-1"')
        assert sig1 == sig2

    def test_different_input_produces_different_signature(self):
        """Different inputs produce different signatures."""
        sig1 = compute_agent_signature("aws_bedrockagent_agent", "my_agent",
                                       'name = "test"')
        sig2 = compute_agent_signature("aws_bedrockagent_agent", "other_agent",
                                       'name = "test"')
        assert sig1 != sig2

    def test_signature_has_correct_length(self):
        """SHA-256 hex digest is 64 characters."""
        sig = compute_agent_signature("test", "test", "key = value")
        assert len(sig) == 64
        assert all(c in "0123456789abcdef" for c in sig)

    def test_different_resource_type_different_signature(self):
        """Different resource types produce different signatures with same name+attrs."""
        sig1 = compute_agent_signature("aws_bedrockagent_agent", "my_agent", 'name = "test"')
        sig2 = compute_agent_signature("aws_sagemaker_endpoint", "my_agent", 'name = "test"')
        assert sig1 != sig2

    def test_line_ending_normalization(self):
        """CRLF and LF produce the same signature."""
        sig1 = compute_agent_signature("t", "n", 'name = "test"\nvalue = 1')
        sig2 = compute_agent_signature("t", "n", 'name = "test"\r\nvalue = 1')
        assert sig1 == sig2


class TestTerraformParser:
    """Tests for Terraform config parser."""

    def test_empty_content_returns_empty(self):
        """Empty content produces no discovered agents."""
        result = parse_tf("", "/dev/null")
        assert result == []

    def test_non_ai_resource_ignored(self):
        """Non-AI resources are not discovered."""
        content = 'resource "aws_instance" "web" {\n  ami = "ami-12345"\n}'
        result = parse_tf(content, "/fake/path/main.tf")
        assert result == []

    def test_bedrock_agent_detected(self):
        """Bedrock agent resource is discovered."""
        content = 'resource "aws_bedrockagent_agent" "my_ai_agent" {\n  agent_name = "TestAgent"\n}'
        result = parse_tf(content, "/fake/path/main.tf")
        assert len(result) >= 1
        assert result[0].source_provider == "config_audit"

    def test_sagemaker_endpoint_detected(self):
        """SageMaker endpoint resource is discovered."""
        content = 'resource "aws_sagemaker_endpoint" "llm_endpoint" {\n  endpoint_config_name = "gpu-config"\n}'
        result = parse_tf(content, "/fake/path/main.tf")
        assert len(result) >= 1

    def test_all_discovered_agents_have_sha256_ids(self):
        """All discovered agents have SHA-256 agent_ids."""
        content = (
            'resource "aws_bedrockagent_agent" "a1" {}\n'
            'resource "aws_sagemaker_endpoint" "e1" {}'
        )
        result = parse_tf(content, "/fake/path/main.tf")
        for agent in result:
            assert len(agent.agent_id) == 64
            assert all(c in "0123456789abcdef" for c in agent.agent_id)

    def test_deterministic_ids(self):
        """Same content produces same agent_ids."""
        content = 'resource "aws_bedrockagent_agent" "my_agent" {\n  name = "test"\n}'
        result1 = parse_tf(content, "/fake/path/main.tf")
        result2 = parse_tf(content, "/fake/path/main.tf")
        assert result1[0].agent_id == result2[0].agent_id

    def test_module_with_ai_prefix_detected(self):
        """Module with ai- prefix is discovered."""
        content = 'module "ai-inference" {\n  source = "./modules/inference"\n}'
        result = parse_tf(content, "/fake/path/main.tf")
        assert len(result) >= 1

    def test_module_without_ai_prefix_ignored(self):
        """Module without ai- prefix is not discovered."""
        content = 'module "networking" {\n  source = "./modules/networking"\n}'
        result = parse_tf(content, "/fake/path/main.tf")
        assert result == []


class TestTerraformJsonParser:
    """Tests for Terraform JSON config parser."""

    def test_empty_json_returns_empty(self):
        """Empty JSON produces no discovered agents."""
        result = parse_tf_json("{}", "/fake/path/main.tf.json")
        assert result == []

    def test_bedrock_agent_detected(self):
        """Bedrock agent in .tf.json is discovered."""
        content = '{"resource": {"aws_bedrockagent_agent": {"my_agent": {"agent_name": "Test"}}}}'
        result = parse_tf_json(content, "/fake/path/main.tf.json")
        assert len(result) >= 1

    def test_invalid_json_returns_empty(self):
        """Invalid JSON returns empty list."""
        result = parse_tf_json("not valid json", "/fake/path/main.tf.json")
        assert result == []


class TestHelmParser:
    """Tests for Helm values.yaml parser."""

    def test_empty_values_returns_empty(self):
        """Empty values.yaml produces no discovered agents."""
        result = parse_helm_values("", "/fake/path/values.yaml")
        assert result == []

    def test_ollama_image_detected(self):
        """Ollama image reference is discovered."""
        content = 'image: ollama/ollama:latest'
        result = parse_helm_values(content, "/fake/path/values.yaml")
        assert len(result) >= 1
        assert result[0].source_provider == "config_audit"

    def test_vllm_image_detected(self):
        """vLLM image reference is discovered."""
        content = 'image: vllm/vllm-openai:latest'
        result = parse_helm_values(content, "/fake/path/values.yaml")
        assert len(result) >= 1

    def test_non_ai_image_ignored(self):
        """Non-AI image reference is not discovered."""
        content = 'image: nginx:latest'
        result = parse_helm_values(content, "/fake/path/values.yaml")
        assert result == []

    def test_triton_image_detected(self):
        """Triton image reference is discovered."""
        content = 'image: nvcr.io/nvidia/tritonserver:23.12'
        result = parse_helm_values(content, "/fake/path/values.yaml")
        assert len(result) >= 1


class TestKustomizeParser:
    """Tests for Kustomize kustomization.yaml parser."""

    def test_empty_content_returns_empty(self):
        """Empty content produces no discovered agents."""
        result = parse_kustomize("", "/fake/path/kustomization.yaml")
        assert result == []

    def test_non_ai_images_section_ignored(self):
        """Images section with non-AI images produces no agents."""
        content = 'images:\n  - name: nginx\n    newName: nginx'
        result = parse_kustomize(content, "/fake/path/kustomization.yaml")
        assert result == []


class TestAnsibleParser:
    """Tests for Ansible playbook parser."""

    def test_empty_content_returns_empty(self):
        """Empty content produces no discovered agents."""
        result = parse_playbook("", "/fake/path/playbook.yml")
        assert result == []

    def test_non_ai_tasks_ignored(self):
        """Non-AI tasks produce no discovered agents."""
        content = (
            '- name: Install nginx\n'
            '  apt:\n'
            '    name: nginx\n'
            '    state: present'
        )
        result = parse_playbook(content, "/fake/path/playbook.yml")
        assert result == []

    def test_bedrock_agent_module_detected(self):
        """Bedrock agent module in Ansible task is discovered."""
        content = (
            '- name: Deploy Bedrock agent\n'
            '  community.aws.bedrockagent_agent:\n'
            '    name: my_agent\n'
            '    state: present'
        )
        result = parse_playbook(content, "/fake/path/playbook.yml")
        assert len(result) >= 1

    def test_discovered_agent_is_sha256(self):
        """Discovered agents from Ansible have SHA-256 agent_ids."""
        content = (
            '- name: Deploy Bedrock agent\n'
            '  community.aws.bedrockagent_agent:\n'
            '    name: my_agent'
        )
        result = parse_playbook(content, "/fake/path/playbook.yml")
        for agent in result:
            assert len(agent.agent_id) == 64


class TestParsersReturnDiscoveredAgent:
    """All parsers return DiscoveredAgent instances."""

    def test_terraform_returns_discovered_agent(self):
        result = parse_tf(
            'resource "aws_bedrockagent_agent" "a" { name = "test" }',
            "/fake/main.tf",
        )
        assert all(isinstance(a, DiscoveredAgent) for a in result)

    def test_helm_returns_discovered_agent(self):
        result = parse_helm_values('image: ollama/ollama', "/fake/values.yaml")
        assert all(isinstance(a, DiscoveredAgent) for a in result)

    def test_ansible_returns_discovered_agent(self):
        content = '- name: Deploy\n  community.aws.bedrockagent_agent:\n    name: a'
        result = parse_playbook(content, "/fake/playbook.yml")
        assert all(isinstance(a, DiscoveredAgent) for a in result)
