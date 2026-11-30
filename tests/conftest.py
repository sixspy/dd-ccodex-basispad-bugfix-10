"""测试库隔离：每个测试文件使用独立 SQLite 库，杜绝跨文件 DB_PATH 覆盖污染。

历史模块在导入期改写 dbmod.DB_PATH，全局只有一个路径变量；此处按测试文件
分配 data/test_<stem>.db，并在模块开始前重建，保证 bugfix 三红夹具与冒烟夹具互不可见。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import db as dbmod  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _isolated_db(request):
    stem = Path(request.module.__file__).stem
    db_path = ROOT / "data" / f"test_{stem}.db"
    if db_path.exists():
        db_path.unlink()
    dbmod.DB_PATH = db_path
    dbmod.init_db()
    yield
    # 模块结束自清：独立库不跨文件、不入库
    if db_path.exists():
        db_path.unlink()
