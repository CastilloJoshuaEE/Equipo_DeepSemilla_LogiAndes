import ast
import hashlib
from pathlib import Path

from app.infrastructure.config.validation import validate_data

APP = Path(__file__).resolve().parents[1] / "app"


def modules():
    found = {}
    for path in APP.rglob("*.py"):
        parts = ["app", *path.relative_to(APP).with_suffix("").parts]
        name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        package = name if path.name == "__init__.py" else name.rsplit(".", 1)[0]
        imports = set()
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                imports.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    root = package.split(".")[:len(package.split(".")) - node.level + 1]
                    base = ".".join(root + ([base] if base else []))
                imports.add(base)
                imports.update(f"{base}.{a.name}" for a in node.names)
        found[name] = imports
    return found


def test_domain_is_framework_free():
    allowed = ("app.domain", "app.shared")
    stdlib = {"ast", "json", "re", "unicodedata", "datetime", "itertools", "typing"}
    for name, imports in modules().items():
        if name.startswith("app.domain"):
            for target in imports:
                root = target.split(".")[0]
                assert target.startswith(allowed) or root in stdlib or target == "", (name, target)


def test_layers_point_inwards():
    for name, imports in modules().items():
        if name.startswith("app.application"):
            assert not [i for i in imports if i.startswith(("app.infrastructure", "app.presentation"))], name
        if name.startswith("app.infrastructure"):
            assert not [i for i in imports if i.startswith("app.presentation")], name


def test_no_import_cycles():
    all_modules = modules()
    graph = {n: {i for i in imports if i in all_modules and i != n and not n.startswith(i + ".")}
             for n, imports in all_modules.items()}
    done, active = set(), []

    def visit(node):
        assert node not in active, active + [node]
        if node not in done:
            active.append(node)
            for target in graph[node]:
                visit(target)
            active.pop()
            done.add(node)

    for node in graph:
        visit(node)


def test_validation_detects_bad_files(cfg, tmp_path):
    assert validate_data(cfg)["ok"]
    cfg.map_data_dir = tmp_path / "datos"
    cfg.map_data_dir.mkdir()
    (cfg.map_data_dir / "grafo_logiandes_drive.graphml").write_text("version https://git-lfs ...")
    errors = " ".join(validate_data(cfg)["errors"])
    assert "Git LFS" in errors and "Fichas de mercados" in errors
