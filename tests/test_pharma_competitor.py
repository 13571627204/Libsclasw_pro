from pathlib import Path

from astrbot.core.utils import astrbot_path
from astrbot.dashboard.services import pharma_competitor


def test_dotenv_value_reads_single_outer_deployment_root(tmp_path, monkeypatch):
    deployment_root = tmp_path / "libsclaw-pu"
    source_root = deployment_root / "libsclaw-pu"
    data_root = source_root / "data"
    data_root.mkdir(parents=True)
    (deployment_root / ".env").write_text("TEST_NESTED_VALUE=outer-value\n")

    monkeypatch.setattr(astrbot_path, "get_astrbot_root", lambda: str(source_root))
    monkeypatch.setattr(astrbot_path, "get_astrbot_data_path", lambda: str(data_root))

    assert pharma_competitor._dotenv_value("TEST_NESTED_VALUE") == "outer-value"


def test_dotenv_value_does_not_read_unrelated_parent(tmp_path, monkeypatch):
    deployment_root = tmp_path / "deployment"
    source_root = deployment_root / "libsclaw-pu"
    data_root = source_root / "data"
    data_root.mkdir(parents=True)
    (deployment_root / ".env").write_text("TEST_NESTED_VALUE=parent-value\n")

    monkeypatch.setattr(astrbot_path, "get_astrbot_root", lambda: str(source_root))
    monkeypatch.setattr(astrbot_path, "get_astrbot_data_path", lambda: str(data_root))

    assert pharma_competitor._dotenv_value("TEST_NESTED_VALUE") == ""


def test_dotenv_value_deduplicates_candidate_paths(tmp_path, monkeypatch):
    source_root = tmp_path / "libsclaw-pu"
    source_root.mkdir()
    dotenv = source_root / ".env"
    dotenv.write_text("OTHER_VALUE=unused\n")
    opened: list[Path] = []
    real_open = open

    def tracking_open(path, *args, **kwargs):
        opened.append(Path(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(astrbot_path, "get_astrbot_root", lambda: str(source_root))
    monkeypatch.setattr(astrbot_path, "get_astrbot_data_path", lambda: str(source_root))
    monkeypatch.setattr(pharma_competitor, "open", tracking_open, raising=False)

    assert pharma_competitor._dotenv_value("TEST_NESTED_VALUE") == ""
    assert opened == [dotenv]
