"""Generate a CSV inventory of short-form video production assets."""

import argparse
import csv
import os
import re
import stat
import sys
from pathlib import Path
from typing import NamedTuple

ASSET_TYPES = {
    "视频": {".mp4", ".mov", ".mxf", ".mkv", ".webm", ".avi", ".m4v"},
    "图片": {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".exr"},
    "音频": {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".aiff"},
    "字幕": {".srt", ".vtt", ".ass"},
}
TYPE_BY_SUFFIX = {
    suffix: kind for kind, suffixes in ASSET_TYPES.items() for suffix in suffixes
}
SHOT_PATTERN = re.compile(r"^(SH?[0-9]+)(?=$|[._\-\s])", re.IGNORECASE | re.ASCII)
CSV_HEADER = ("镜号", "素材路径", "类型", "大小（字节）")


class Asset(NamedTuple):
    shot: str
    path: str
    kind: str
    size: int


def csv_path_for(asset: Path, output_dir: Path) -> str:
    """Return a path usable from the CSV directory, even across drives."""
    try:
        relative = Path(os.path.relpath(asset, output_dir)).as_posix()
    except ValueError:
        return asset.as_posix()
    if relative.startswith("../"):
        return relative
    return f"./{relative}"


def report_walk_error(error: OSError) -> None:
    raise error


def scan_assets(root: Path, output_dir: Path) -> list[Asset]:
    assets: list[Asset] = []
    for folder, _, filenames in os.walk(root, onerror=report_walk_error):
        for name in filenames:
            path = Path(folder) / name
            kind = TYPE_BY_SUFFIX.get(path.suffix.lower())
            if kind is None:
                continue
            # lstat skips file symlinks and special files without opening them.
            metadata = path.lstat()
            if not stat.S_ISREG(metadata.st_mode):
                continue
            shot_match = SHOT_PATTERN.match(path.stem)
            shot = shot_match[1].upper() if shot_match else ""
            assets.append(Asset(shot, csv_path_for(path, output_dir), kind, metadata.st_size))

    assets.sort(key=lambda asset: (asset.path.casefold(), asset.path))
    return assets


def write_index(output: Path, assets: list[Asset]) -> None:
    """Create a new UTF-8 BOM CSV without replacing an existing file."""
    stream = output.open("x", encoding="utf-8-sig", newline="")
    try:
        with stream:
            writer = csv.writer(stream)
            writer.writerow(CSV_HEADER)
            writer.writerows(assets)
    except (OSError, UnicodeError, KeyboardInterrupt):
        output.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="扫描素材目录，生成带镜号的 CSV 清单。")
    parser.add_argument("asset_dir", type=Path, metavar="素材目录", help="待扫描的目录")
    parser.add_argument("output_csv", type=Path, metavar="输出CSV", help="新建清单的路径")
    parser.add_argument("--version", action="version", version="shot-asset-index 0.1.0")
    args = parser.parse_args()

    try:
        root = args.asset_dir.resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(f"素材目录必须是目录 {args.asset_dir!s}")
        output = args.output_csv.parent.resolve(strict=True) / args.output_csv.name
        assets = scan_assets(root, output.parent)
        write_index(output, assets)
    except FileExistsError:
        print(f"输出文件已存在。请使用新的路径 {args.output_csv!s}", file=sys.stderr)
        return 2
    except (OSError, ValueError, RuntimeError) as error:
        print(f"无法生成素材清单。{error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("已取消生成。", file=sys.stderr)
        return 130

    unidentified = sum(not asset.shot for asset in assets)
    print(f"已生成 {args.output_csv!s}，共 {len(assets)} 个素材，{unidentified} 个未识别镜号。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
