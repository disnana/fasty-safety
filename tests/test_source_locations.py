from functools import partial
from pathlib import Path

import pytest

from fasty_safety._source_locations import source_location


def test_source_locations_for_methods_and_unavailable_objects(tmp_path):
    root = Path(__file__).resolve().parent

    class Loader:
        def __call__(self) -> None:
            pass

    source = source_location(Loader.__call__, root)
    assert source == {"file": Path(__file__).name, "line": Loader.__call__.__code__.co_firstlineno}
    assert source_location(Loader(), root) == source
    assert source_location(partial(Loader().__call__), root) == source
    assert source_location(Loader, root)["line"] < source["line"]
    assert source_location(Loader, tmp_path) is None
    assert source_location(len, root) is None
    assert source_location(eval("lambda: None"), root) is None


def test_source_locations_skip_installed_packages_inside_project(tmp_path):
    library = tmp_path / ".venv" / "Lib" / "site-packages" / "fixture.py"
    library.parent.mkdir(parents=True)
    library.write_text("def loader(): pass\n", encoding="utf-8")
    namespace = {}
    exec(compile(library.read_text(encoding="utf-8"), str(library), "exec"), namespace)
    assert source_location(namespace["loader"], tmp_path) is None


def test_source_locations_skip_links_leaving_project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    external = tmp_path / "external.py"
    external.write_text("def loader(): pass\n", encoding="utf-8")
    link = root / "linked.py"
    try:
        link.symlink_to(external)
    except OSError:
        pytest.skip("Symbolic links are unavailable")
    namespace = {}
    exec(compile(external.read_text(encoding="utf-8"), str(link), "exec"), namespace)
    assert source_location(namespace["loader"], root) is None
