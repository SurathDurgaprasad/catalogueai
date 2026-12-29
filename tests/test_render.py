"""The Render Blueprint and Dockerfile: free Docker web service, real health route, no secrets."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_render_blueprint():
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    for line in ("type: web", "runtime: docker", "plan: free", "dockerfilePath: ./Dockerfile",
                 "healthCheckPath: /healthz", "autoDeployTrigger: commit",
                 "key: CATALOGUEAI_PUBLIC_DEMO", "key: USE_SERVER_KEY"):
        assert line in text
    assert 'value: "1"' in text and 'value: "0"' in text
    assert "ANTHROPIC_API_KEY" not in text and "sk-ant" not in text
    assert (ROOT / "Dockerfile").is_file()


def test_dockerfile_listens_on_port_and_is_non_root():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert '${PORT:-7860}' in text
    assert "USER user" in text


def test_no_hugging_face_leftovers():
    assert not (ROOT / "hf-space").exists()
    assert not (ROOT / ".github" / "workflows" / "deploy-hf-space.yml").exists()
