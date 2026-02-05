#!/usr/bin/env python3
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def load_config(config_path: str) -> dict:
    with open(config_path, "r") as f:
        return json.load(f)


def list_remote_dirs(sas_url: str, container: str) -> list[str]:
    cmd = ["rclone", "lsf", "--dirs-only", f":azureblob:{container}", f"--azureblob-sas-url={sas_url}"]
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error listing directories: {result.stderr}", file=sys.stderr)
        return []
    dirs = [d.rstrip("/") for d in result.stdout.strip().split("\n") if d.strip()]
    return dirs


def is_date_dir(dirname: str) -> bool:
    parts = dirname.split("_", 1)
    if len(parts) == 2:
        try:
            datetime.strptime(parts[0], "%Y%m%d")
            return True
        except ValueError:
            pass
    return False


def copy_directory(sas_url: str, container: str, dirname: str, destination: str) -> bool:
    dest_path = f"{destination}/{dirname}"
    cmd = [
        "rclone",
        "copy",
        f":azureblob:{container}/{dirname}",
        dest_path,
        "--checksum",
        "--progress",
        "--local-no-set-modtime",
        f"--azureblob-sas-url={sas_url}",
    ]
    print(f"\n  Copying {dirname} -> {dest_path}")
    print(f"  Running: {' '.join(cmd)}")
    result = subprocess.run(cmd)
    return result.returncode == 0


def process_project(project: dict) -> None:
    container = project["container"]
    sas_url = project["sas_url"]
    destination = project["destination"]
    date_filter = project.get("date_filter", False)
    date_ignore_list = set(project.get("date_ignore_list", []))

    print(f"\n{'='*60}")
    print(f"Container: {container}")
    print(f"Destination: {destination}")
    print(f"Date filter: {date_filter}")
    print("=" * 60)

    print("\nListing remote directories...")
    dirs = list_remote_dirs(sas_url, container)

    if not dirs:
        print("No directories found.")
        return

    def is_ignored(dirname: str) -> bool:
        return dirname.split("_", 1)[0] in date_ignore_list

    if date_filter:
        to_copy = [d for d in dirs if is_date_dir(d) and not is_ignored(d)]
    else:
        to_copy = [d for d in dirs if not is_ignored(d)]

    ignored_count = sum(1 for d in dirs if is_ignored(d))

    print(f"\nDirectories ({len(to_copy)}/{len(dirs)} selected, {ignored_count} ignored):")
    for d in sorted(dirs):
        if is_ignored(d):
            marker = "-"
        elif d in to_copy:
            marker = "*"
        else:
            marker = " "
        print(f"  [{marker}] {d}")

    if not to_copy:
        print("\nNo directories to copy.")
        return

    response = input(f"\nProceed with copying {len(to_copy)} directories? [y/N]: ")
    if response.lower() != "y":
        print("Skipping project.")
        return

    success_count = 0
    for dirname in sorted(to_copy):
        if copy_directory(sas_url, container, dirname, destination):
            success_count += 1
        else:
            print(f"  Failed to copy {dirname}", file=sys.stderr)

    print(f"\nCompleted: {success_count}/{len(to_copy)} directories copied successfully.")


def main():
    script_dir = Path(__file__).parent
    config_path = script_dir / "config.json"

    if len(sys.argv) > 1:
        config_path = Path(sys.argv[1])

    if not config_path.exists():
        print(f"Config file not found: {config_path}", file=sys.stderr)
        sys.exit(1)

    print(f"Loading config from: {config_path}")
    config = load_config(str(config_path))

    projects = config.get("projects", [])
    if not projects:
        print("No projects defined in config.")
        sys.exit(0)

    print(f"Found {len(projects)} project(s)")

    for project in projects:
        process_project(project)

    print("\nAll projects processed.")


if __name__ == "__main__":
    main()
