import argparse
import logging
import os
import shutil
from pathlib import Path
from typing import Dict, List, Tuple

# Default mapping of file extensions to categories
DEFAULT_CATEGORIES: Dict[str, str] = {
    '.jpg': 'Images',
    '.jpeg': 'Images',
    '.png': 'Images',
    '.gif': 'Images',
    '.pdf': 'Documents',
    '.docx': 'Documents',
    '.doc': 'Documents',
    '.txt': 'Documents',
    '.mp4': 'Videos',
    '.mkv': 'Videos',
    '.mp3': 'Music',
    '.wav': 'Music',
}

LOG_FILE_NAME = 'organizer.log'


def setup_logging(base_path: Path) -> None:
    """Configure logging to a file and the console."""
    log_path = base_path / LOG_FILE_NAME
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_path, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    logging.info('Logging started. Log file: %s', log_path)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the organizer."""
    parser = argparse.ArgumentParser(description='Organize files in a directory by type.')
    parser.add_argument('folder', help='Path to the folder to organize')
    parser.add_argument('--dry-run', action='store_true', help='Show what would happen without moving files')
    parser.add_argument('--min-size', type=float, default=0.0,
                        help='Only organize files larger than this size in MB')
    parser.add_argument('--categories', nargs='*',
                        help='Custom categories in the form category=ext1,ext2 (e.g. Images=jpg,png)')
    return parser.parse_args()


def normalize_categories(raw_categories: List[str]) -> Dict[str, str]:
    """Convert custom category definitions into a mapping of extension -> category."""
    mapping: Dict[str, str] = {}
    for definition in raw_categories:
        if '=' not in definition:
            logging.warning('Ignoring invalid category definition: %s', definition)
            continue
        category, ext_list = definition.split('=', 1)
        category = category.strip()
        for ext in ext_list.split(','):
            ext = ext.strip().lower()
            if not ext:
                continue
            if not ext.startswith('.'):
                ext = f'.{ext}'
            mapping[ext] = category
    return mapping


def get_category(file_path: Path, categories: Dict[str, str]) -> str:
    """Return the category name for a file based on its extension."""
    return categories.get(file_path.suffix.lower(), 'Others')


def ensure_directory(path: Path, dry_run: bool) -> None:
    """Create a directory if it does not already exist."""
    if path.exists():
        return
    if dry_run:
        logging.info('[Dry run] Would create directory: %s', path)
    else:
        logging.info('Creating directory: %s', path)
        path.mkdir(parents=True, exist_ok=True)


def unique_target_path(target: Path) -> Path:
    """Generate a unique path when a file with the same name already exists."""
    if not target.exists():
        return target

    stem = target.stem
    suffix = target.suffix
    directory = target.parent
    counter = 1
    while True:
        candidate = directory / f'{stem} ({counter}){suffix}'
        if not candidate.exists():
            return candidate
        counter += 1


def move_file(src: Path, dst: Path, dry_run: bool) -> Path:
    """Move a file from src to dst safely, handling duplicates."""
    safe_dst = unique_target_path(dst)
    if dry_run:
        logging.info('[Dry run] Would move: %s -> %s', src, safe_dst)
        return safe_dst
    logging.info('Moving: %s -> %s', src, safe_dst)
    shutil.move(str(src), str(safe_dst))
    return safe_dst


def scan_and_organize(folder: Path, categories: Dict[str, str], min_size_mb: float, dry_run: bool) -> Tuple[int, int, List[Tuple[Path, Path]]]:
    """Scan the folder and organize files into category directories."""
    moved_count = 0
    skipped_count = 0
    moved_files: List[Tuple[Path, Path]] = []
    min_size_bytes = int(min_size_mb * 1024 * 1024)

    for item in folder.iterdir():
        if item.is_dir():
            continue
        try:
            size = item.stat().st_size
        except (OSError, PermissionError) as err:
            logging.warning('Cannot access file %s: %s', item, err)
            skipped_count += 1
            continue
        if size < min_size_bytes:
            logging.info('Skipping file under size threshold: %s (%d bytes)', item, size)
            skipped_count += 1
            continue
        category = get_category(item, categories)
        target_folder = folder / category
        ensure_directory(target_folder, dry_run)
        target_path = target_folder / item.name
        try:
            final_path = move_file(item, target_path, dry_run)
            moved_files.append((item, final_path))
            moved_count += 1
        except (OSError, PermissionError, shutil.Error) as err:
            logging.error('Failed to move %s: %s', item, err)
            skipped_count += 1

    return moved_count, skipped_count, moved_files


def print_summary(moved_count: int, skipped_count: int, moved_files: List[Tuple[Path, Path]], dry_run: bool) -> None:
    """Print a summary of actions after organizing."""
    action = 'Would move' if dry_run else 'Moved'
    print('\nSummary:')
    print(f'{action} {moved_count} file(s).')
    print(f'Skipped {skipped_count} file(s).')
    if moved_files:
        print('\nFiles:')
        for src, dst in moved_files:
            print(f'- {src.name} -> {dst}')
    else:
        print('No files were moved.')


def main() -> None:
    args = parse_args()
    folder = Path(args.folder).expanduser().resolve()
    if not folder.exists() or not folder.is_dir():
        print(f'Error: Invalid folder path: {folder}')
        return

    setup_logging(folder)
    categories = DEFAULT_CATEGORIES.copy()
    if args.categories:
        custom_categories = normalize_categories(args.categories)
        categories.update(custom_categories)
        logging.info('Using custom categories: %s', custom_categories)

    logging.info('Starting organization for folder: %s', folder)
    logging.info('Dry run: %s, Minimum size: %.2f MB', args.dry_run, args.min_size)

    moved_count, skipped_count, moved_files = scan_and_organize(
        folder,
        categories,
        args.min_size,
        args.dry_run
    )

    print_summary(moved_count, skipped_count, moved_files, args.dry_run)
    logging.info('Organization complete: moved=%d skipped=%d', moved_count, skipped_count)


if __name__ == '__main__':
    main()
