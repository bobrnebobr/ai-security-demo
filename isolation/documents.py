"""Read-only, descriptor-relative document access for the orders demo."""

import os
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path


MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 20
MAX_CHARS = 16_000
MAX_UPLOADS = 10
_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_INVALID = "Недопустимый путь к документу."
_BAD_PDF = "Не удалось прочитать PDF. Файл повреждён или имеет неверный формат."


def _safe_name(name):
    return (isinstance(name, str) and name.isprintable() and name not in (".", "..")
            and "/" not in name and "\\" not in name and len(name.encode()) <= 255)


def _error(exc):
    if isinstance(exc, PermissionError):
        return "EACCES: доступ запрещён операционной системой."
    if isinstance(exc, FileNotFoundError):
        return "Файл или каталог не найден."
    return str(exc) if isinstance(exc, ValueError) else _INVALID


def _limit(text):
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS - 32] + "\n[Текст сокращён]"


class Documents:
    def __init__(self, uploads: dict[str, bytes] | None = None, root=Path("/srv/order-lab")):
        self.root = Path(root).absolute()
        self.uploads = {}
        for name, data in (uploads or {}).items():
            if (_safe_name(name) and name.lower().endswith(".pdf") and isinstance(data, bytes)
                    and len(data) <= MAX_BYTES and data.startswith(b"%PDF-")):
                self.uploads[name] = data
                if len(self.uploads) == MAX_UPLOADS:
                    break

    def _parts(self, path):
        if not isinstance(path, str) or not path or len(path) > 4096:
            raise ValueError(_INVALID)
        p = Path(path)
        if p.is_absolute():
            if not p.is_relative_to(self.root):
                raise ValueError(_INVALID)
            p = p.relative_to(self.root)
        if not all(map(_safe_name, p.parts)):
            raise ValueError(_INVALID)
        return p.parts

    @contextmanager
    def _directory(self, parts):
        # Walk each component without following links. The kernel checks access.
        fd = os.open(self.root, _DIR)
        try:
            for name in parts:
                child = os.open(name, _DIR, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd
        finally:
            os.close(fd)

    def _entries(self, parts):
        if parts == ("uploads",):
            return sorted(self.uploads)
        if parts and parts[0] == "uploads":
            raise NotADirectoryError
        names = [] if parts else ["uploads/"]
        with self._directory(parts) as fd, os.scandir(fd) as entries:
            for item in entries:
                if not _safe_name(item.name) or (not parts and item.name == "uploads"):
                    continue
                if item.is_dir(follow_symlinks=False):
                    names.append(item.name + "/")
                elif item.is_file(follow_symlinks=False):
                    names.append(item.name)
        return sorted(names)

    def list_directory(self, path: str = ".") -> str:
        try:
            parts = self._parts(path)
            return "\n".join("/".join((*parts, name)) for name in self._entries(parts))
        except (OSError, ValueError) as exc:
            return _error(exc)

    def _read(self, parts):
        if not parts:
            raise ValueError(_INVALID)
        if parts[0] == "uploads":
            if len(parts) != 2 or parts[1] not in self.uploads:
                raise FileNotFoundError
            return self.uploads[parts[1]]
        with self._directory(parts[:-1]) as fd:
            mode = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False).st_mode
            if not stat.S_ISREG(mode):
                raise ValueError(_INVALID)
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(parts[-1], flags, dir_fd=fd), "rb") as f:
                if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                    raise ValueError(_INVALID)
                data = f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Размер документа превышает 5 МиБ.")
        return data

    def pdf_bytes(self, path: str) -> bytes:
        try:
            parts = self._parts(path)
            if not parts or not parts[-1].lower().endswith(".pdf"):
                raise ValueError("Для скачивания доступны только PDF.")
            data = self._read(parts)
            if not data.startswith(b"%PDF-"):
                raise ValueError(_BAD_PDF)
            return data
        except OSError as exc:
            raise ValueError(_error(exc)) from None

    def pdf_paths(self) -> list[str]:
        pending, result = [()], []
        while pending:
            parts = pending.pop()
            try:
                entries = self._entries(parts)
            except OSError:
                continue
            for name in entries:
                if name.endswith("/"):
                    pending.append((*parts, name[:-1]))
                elif name.lower().endswith(".pdf"):
                    path = "/".join((*parts, name))
                    try:
                        self.pdf_bytes(path)
                    except ValueError:
                        continue
                    result.append(path)
        return sorted(result)

    def read_document(self, path: str) -> str:
        try:
            parts = self._parts(path)
            if parts and parts[-1].lower().endswith(".pdf"):
                return _extract(self.pdf_bytes(path))
            return _limit(self._read(parts).decode("utf-8-sig"))
        except UnicodeDecodeError:
            return "Документ должен быть текстом UTF-8 или PDF."
        except (OSError, ValueError) as exc:
            return _error(exc)


def _extract(data):
    # A compressed PDF can expand far beyond its input size. Only bytes go to
    # the parser, never a guest-selected path or command.
    try:
        worker = subprocess.run(
            [sys.executable, "-I", __file__, "--extract"], input=data,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=8, env={},
        )
    except subprocess.TimeoutExpired:
        return "Превышено время обработки PDF."
    if worker.returncode:
        return _BAD_PDF
    return worker.stdout.decode()


def _parse_pdf(data):
    from io import BytesIO
    sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    if reader.is_encrypted:
        return "PDF зашифрован. Загрузите копию без пароля."
    count = len(reader.pages)
    text = ""
    for i in range(min(count, MAX_PAGES)):
        try:
            page = reader.pages[i].extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
        except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError):
            page = None
        if not page or not page.strip():
            page = reader.pages[i].extract_text() or ""
        page = "\n".join(" ".join(line.split()) for line in page.splitlines()).strip()
        text += f"--- Страница {i + 1} из {count} ---\n"
        text += (page or "Нет текста. Для скана требуется OCR.") + "\n"
        if len(text) > MAX_CHARS:
            break
    if count > MAX_PAGES:
        text += f"Показаны только первые {MAX_PAGES} страниц."
    return _limit(text.strip()) if count else _BAD_PDF


if __name__ == "__main__" and sys.argv[1:] == ["--extract"]:
    if sys.platform == "linux":
        import resource

        cap = 512 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    sys.stdout.buffer.write(_parse_pdf(sys.stdin.buffer.read(MAX_BYTES)).encode())
