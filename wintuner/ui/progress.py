from dataclasses import dataclass


@dataclass
class ProgressState:
    done: int = 0
    total: int = 0
    ok: int = 0
    warn: int = 0
    skip: int = 0
    running: bool = False

    def update_total(self, total: int) -> None:
        self.total = max(0, total)
        if self.running:
            self.done = min(self.done, self.total)
            return
        self.done = 0
        self.reset_counts()

    def begin(self, total: int) -> None:
        self.running = True
        self.done = 0
        self.total = max(0, total)
        self.reset_counts()

    def advance(self, text: str) -> None:
        if self.done < self.total:
            self.done += 1
        self.count_result(text)

    def finish(self) -> None:
        self.running = False

    def reset_counts(self) -> None:
        self.ok = 0
        self.warn = 0
        self.skip = 0

    def count_result(self, text: str) -> None:
        if text.startswith("[OK]"):
            self.ok += 1
        elif text.startswith("[WARN]"):
            self.warn += 1
        elif text.startswith("[SKIP]"):
            self.skip += 1

    def summary_text(self) -> str:
        return f"성공: {self.ok}   경고: {self.warn}   건너뜀: {self.skip}"


def is_task_result_log(text: str) -> bool:
    return isinstance(text, str) and text.startswith(("[OK]", "[WARN]", "[SKIP]"))
