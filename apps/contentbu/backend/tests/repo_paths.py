"""Where the repository's folders are, for tests that read the real industries and packs."""
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
INDUSTRIES = REPO / "agentbu" / "industries"  # industry.py and businesses/ (the base)
PACKS = REPO / "apps" / "contentbu" / "industries"  # pack.py and prompts/ (ContentBu)
DEPLOY = REPO / "deploy"  # release scripts, Dockerfile, hosting files (deployment spec)


def load_deploy_module(name: str):
    """Import ``deploy/<name>.py`` by path (``deploy`` is a folder of scripts, not a package)."""
    import importlib.util
    import sys

    path = DEPLOY / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_deploy_{name}", path)
    assert spec and spec.loader, path
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up here
    spec.loader.exec_module(module)
    return module
