import os
import sys
from pathlib import Path

import pytest

# 技能自带管线脚本目录（tests/ 与 scripts/ 同层，随技能整体迁移）
SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

# 内容工程根（语料与 site/ 产物所在）。默认 ~/workspace/papers，
# 可用环境变量 ARXIV_PAPERS_ROOT 指向其他论文工程。
_PAPERS_ROOT = Path(os.environ.get("ARXIV_PAPERS_ROOT", str(Path.home() / "workspace" / "papers")))


@pytest.fixture
def REPO_ROOT():
    return _PAPERS_ROOT
