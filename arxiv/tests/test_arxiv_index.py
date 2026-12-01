"""build_arxiv_index 的目录字段解析：成品路径前缀为 release/（2026-12-01 由 translation/ 更名）。"""
import pathlib


def _load_mod():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "build_arxiv_index", pathlib.Path(__file__).resolve().parent.parent / "scripts" / "build_arxiv_index.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_parse_dirs_picks_release_pdf():
    src, pdf = _load_mod().parse_dirs(
        "`2601.00001-DemoModel/`（源码）；成品 `release/2601.00001-DemoModel.pdf`（纯中文）"
    )
    assert src == "2601.00001-DemoModel"
    assert pdf == "release/2601.00001-DemoModel.pdf"


def test_parse_dirs_picks_bilingual_release_pdf():
    src, pdf = _load_mod().parse_dirs(
        "`2601.00001-DemoModel/`（源码）；成品 `release/2601.00001-DemoModel-bilingual.pdf`（中英对照）"
    )
    assert src == "2601.00001-DemoModel"
    assert pdf == "release/2601.00001-DemoModel-bilingual.pdf"


def test_parse_dirs_skips_links_and_empty():
    src, pdf = _load_mod().parse_dirs("")
    assert src is None and pdf is None
    src, pdf = _load_mod().parse_dirs("[项目主页](https://example.com) `2601.00001-DemoModel/`")
    assert src == "2601.00001-DemoModel" and pdf is None
