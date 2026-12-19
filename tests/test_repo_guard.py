import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "check_no_real_docs", Path(__file__).parents[1] / "tools" / "check_no_real_docs.py"
)
assert _spec and _spec.loader
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def test_blocks_images_outside_screenshots() -> None:
    assert guard.blocked(["ktp.jpg", "tests/fixtures/a.PNG", "x/scan.pdf"]) == [
        "ktp.jpg",
        "tests/fixtures/a.PNG",
        "x/scan.pdf",
    ]


def test_allows_code_and_screenshots() -> None:
    assert guard.blocked(["src/a.py", "docs/screenshots/demo.png", "README.md"]) == []
