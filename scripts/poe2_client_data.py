from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory

from season_localization import has_translation


READER_PROJECT = Path(__file__).resolve().with_name("client_data_reader") / "ClientDataReader.csproj"
MANAGED_LIBRARIES = ("LibBundle3.dll", "LibBundledGGPK3.dll", "LibGGPK3.dll", "SystemExtensions.dll")
RARE_NAME_WORD_TYPES = {"prefixes": 1, "suffixes": 2}


class ClientDataError(ValueError):
    pass


def _read_table(path: Path, *, word_type: int | None = None) -> dict[int | str, str]:
    row_size = 64 if word_type is not None else 365
    data = path.read_bytes()
    count = int.from_bytes(data[:4], "little")
    heap = 4 + count * row_size
    if not count or data[heap:heap + 8] != b"\xbb" * 8:
        raise ClientDataError(f"{path.name}: expected {row_size}-byte DATC64 rows")

    def read_string(field: int) -> str:
        offset = unpack_from("<Q", data, field)[0]
        start = heap + offset
        if offset < 8 or offset % 2 or start + 2 > len(data):
            raise ClientDataError(f"{path.name}: invalid DATC64 string pointer at {field}")
        for end in range(start, len(data) - 1, 2):
            if data[end:end + 2] == b"\0\0":
                return data[start:end].decode("utf-16le")
        raise ClientDataError(f"{path.name}: unterminated DATC64 string at {start}")

    # Words stores the display name separately from its internal English name.
    records: dict[int | str, str] = {}
    for row in range(4, heap, row_size):
        if word_type is not None:  # Words: type, stable ID, display-name pointer.
            if unpack_from("<I", data, row)[0] != word_type:
                continue
            key = unpack_from("<I", data, row + 44)[0]
            name = read_string(row + 48)
        else:  # BaseItemTypes: metadata path and display-name pointer.
            key = read_string(row).strip()
            if not key.startswith("Metadata/Items/"):
                continue
            name = read_string(row + 32)
        if key in records:
            raise ClientDataError(f"{path.name}: duplicate DATC64 identity {key!r}")
        records[key] = name if word_type in RARE_NAME_WORD_TYPES.values() else name.strip()
    if not records:
        raise ClientDataError(f"{path.name}: no item names in DATC64 table")
    return records


def _match_translations(english: dict[int | str, str], traditional: dict[int | str, str]) -> dict[str, str]:
    candidates: dict[str, set[str]] = {}
    for key, name in english.items():
        candidates.setdefault(name, set()).add(traditional.get(key, ""))
    return {
        name: localized
        for name, values in candidates.items() if name and len(values) == 1
        for localized in values if has_translation(localized, name)
    }


@dataclass
class ClientItemNames:
    names: dict[str, str]
    bases: dict[str, str]
    rare_names: dict[str, dict[str, str]] = field(default_factory=dict)

    def trade_label(self, name: str, base: str) -> str | None:
        if name in self.names and base in self.bases:
            return f"{self.names[name]} {self.bases[base]}"
        return None

    @classmethod
    def from_tables(cls, directory: Path) -> ClientItemNames:
        names = _match_translations(*(
            _read_table(directory / f"{locale}-Words.datc64", word_type=6) for locale in ("en", "zh_TW")
        ))
        bases = _match_translations(*(
            _read_table(directory / f"{locale}-BaseItemTypes.datc64") for locale in ("en", "zh_TW")
        ))
        # The suffix strings carry their own spacing in each language.
        rare_names = {
            part: dict(sorted(_match_translations(*(
                _read_table(directory / f"{locale}-Words.datc64", word_type=word_type) for locale in ("en", "zh_TW")
            )).items()))
            for part, word_type in RARE_NAME_WORD_TYPES.items()
        }
        return cls(names, bases, rare_names)


def load_client_item_names(archive: Path, library_dir: Path) -> ClientItemNames:
    archive = archive.expanduser().absolute()
    library_dir = library_dir.expanduser().resolve()
    if archive.suffix.lower() != ".ggpk" and archive.name.lower() not in {"_.index.bin", "index.bin"}:
        raise ClientDataError("--client-data requires Content.ggpk or Bundles2/_.index.bin")
    if not archive.is_file():
        raise ClientDataError(f"client archive does not exist: {archive}")

    wslpath = shutil.which("wslpath") if sys.platform == "linux" else None
    windows_dotnet = shutil.which("dotnet.exe") if wslpath else None
    if sys.platform == "win32" or windows_dotnet:
        oodle = "oo2core.dll"
    elif sys.platform == "darwin":
        oodle = "liboo2core.dylib"
    else:
        oodle = "liboo2core.so"

    missing = [name for name in (*MANAGED_LIBRARIES, oodle) if not (library_dir / name).is_file()]
    if missing:
        raise ClientDataError(f"--libggpk3-dir {library_dir} is missing {', '.join(missing)}")
    dotnet = windows_dotnet or shutil.which("dotnet")
    if not dotnet:
        raise ClientDataError("--client-data requires the .NET SDK with support for .NET 8")

    def dotnet_path(path: Path) -> str:
        if windows_dotnet:
            return subprocess.check_output([wslpath, "-w", str(path)], text=True).strip()
        return str(path)

    try:
        with TemporaryDirectory(prefix="marketwright-client-") as directory:
            output = Path(directory).resolve()
            subprocess.run(
                [dotnet, "run", "--project", dotnet_path(READER_PROJECT), "--configuration", "Release",
                 "--artifacts-path", dotnet_path(output / "dotnet"), f"-p:LibGGPK3Dir={dotnet_path(library_dir)}",
                 "--", dotnet_path(archive), dotnet_path(output), dotnet_path(library_dir / oodle)],
                check=True, capture_output=True, encoding="utf-8", errors="replace",
            )
            return ClientItemNames.from_tables(output)
    except subprocess.CalledProcessError as error:
        details = "\n".join(message.strip() for message in (error.stdout, error.stderr) if message)
        raise ClientDataError(f"LibGGPK3 client reader failed (exit {error.returncode}):\n{details}") from error
    except (OSError, UnicodeError) as error:
        raise ClientDataError(f"could not read client item names: {error}") from error
