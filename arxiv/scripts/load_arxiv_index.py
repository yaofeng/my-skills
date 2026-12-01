#!/usr/bin/env python3
"""把 build_arxiv_index.build_rows() 的结果参数化写入 arxiv_paper_index。

连接参数从 ~/.workbuddy/mcp.json 的 mysql server env 读取，避免在仓库里硬编码密码。

用法：
    uv run --with pymysql python3 <skill_dir>/scripts/load_arxiv_index.py
    uv run --with pymysql python3 <skill_dir>/scripts/load_arxiv_index.py --dry-run
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_arxiv_index import COLS, build_rows  # noqa: E402

import pymysql  # noqa: E402

TABLE = "arxiv_paper_index"


def conn_params():
    cfg_path = Path(os.path.expanduser("~/.workbuddy/mcp.json"))
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    env = cfg["mcpServers"]["mysql"]["env"]
    return dict(
        host=env["MYSQL_HOST"],
        port=int(env["MYSQL_PORT"]),
        user=env["MYSQL_USER"],
        password=env["MYSQL_PASSWORD"],
        database=env["MYSQL_DATABASE"],
        charset="utf8mb4",
    )


def main():
    dry = "--dry-run" in sys.argv
    rows = build_rows()
    print(f"解析到 {len(rows)} 条")

    sql = (
        f"INSERT INTO {TABLE} ({', '.join(COLS)}) "
        f"VALUES ({', '.join(['%s'] * len(COLS))})"
    )
    data = [[r[c] for c in COLS] for r in rows]

    if dry:
        print("dry-run：不写库。首条：")
        print(dict(zip(COLS, data[0])))
        return

    conn = pymysql.connect(**conn_params(), autocommit=False)
    try:
        with conn.cursor() as cur:
            cur.execute(f"TRUNCATE TABLE {TABLE}")
            cur.executemany(sql, data)
            conn.commit()
            print(f"已写入 {cur.rowcount} 行")
            cur.execute(f"SELECT COUNT(*) FROM {TABLE}")
            print(f"表内总行数：{cur.fetchone()[0]}")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
