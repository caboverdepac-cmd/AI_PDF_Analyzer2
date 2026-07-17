from pathlib import Path


class NoteLoader:

    @staticmethod
    def load_file(file_path):
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(
                f"File not found: {file_path}"
            )

        return path.read_text(
            encoding="utf-8",
            errors="ignore"
        )

    @staticmethod
    def save_file(file_path, text):
        path = Path(file_path)

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        path.write_text(
            text,
            encoding="utf-8"
        )

    @staticmethod
    def list_note_files(folder_path):
        folder = Path(folder_path)

        if not folder.exists():
            return []

        return sorted(
            [
                str(file)
                for file in folder.glob("*.txt")
            ]
        )

    @staticmethod
    def get_note_statistics(text):
        lines = text.splitlines()

        words = len(text.split())

        chars = len(text)

        return {
            "lines": len(lines),
            "words": words,
            "characters": chars
        }


if __name__ == "__main__":

    notes_folder = str(Path(__file__).resolve().parent.parent / "input" / "notes")

    files = NoteLoader.list_note_files(
        notes_folder
    )

    print()
    print("Note Loader Test")
    print("=" * 80)

    print()
    print(f"Notes Found: {len(files)}")

    for file in files:
        print(file)