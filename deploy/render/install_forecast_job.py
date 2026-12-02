"""Install the job source and model bundle supplied as Render Secret Files."""

import base64
import json
from argparse import ArgumentParser
from pathlib import Path
from shutil import copyfile


def install(secrets: Path, root: Path) -> None:
    models = json.loads((secrets / "render-model-bundle.json").read_text(encoding="utf-8"))
    names = ("linear.json", "xgboost_v1.ubj")
    if set(models) != set(names):
        raise ValueError("Unexpected forecast model bundle contents")
    decoded = {name: base64.b64decode(models[name], validate=True) for name in names}
    artifacts = root / "ml/artifacts/sjc-v1-20261125"
    artifacts.mkdir(parents=True, exist_ok=True)
    for name, content in decoded.items():
        (artifacts / name).write_bytes(content)
    for name in ("import_igold_history.py", "run_daily_forecast.py", "replay_forecast.py"):
        copyfile(secrets / name, root / "backend/jobs" / name)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--secrets", type=Path, default=Path("/etc/secrets"))
    args = parser.parse_args()
    install(args.secrets, Path.cwd())
