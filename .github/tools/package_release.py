"""Build the flat ZIP layout expected by Marketplace and HACS zip_release."""

import argparse
import json
import zipfile
from pathlib import Path


def main() -> None:
    """Package only the integration and its redistribution license."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("dist/ecoflow_energy.zip"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    component = root / "custom_components/ecoflow_energy"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(component.rglob("*")):
            if (
                file.is_file()
                and "__pycache__" not in file.parts
                and file.suffix != ".pyc"
            ):
                archive.write(file, file.relative_to(component).as_posix())
        archive.write(root / "LICENSE", "LICENSE")
    with zipfile.ZipFile(args.output) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["domain"] == "ecoflow_energy"
        assert "LICENSE" in archive.namelist()
        assert not any(
            name.startswith("custom_components/") for name in archive.namelist()
        )
        print(
            json.dumps(
                {
                    "archive": str(args.output),
                    "version": manifest["version"],
                    "files": len(archive.namelist()),
                }
            )
        )


if __name__ == "__main__":
    main()
