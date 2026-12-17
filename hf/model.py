import webbrowser
from dataclasses import dataclass


@dataclass(frozen=True)
class RickrollModel:
    weights: tuple[float, float]
    bias: float

    def predict(self, features, *, open_video=False) -> int:
        """Признаки по порядку — совпадение исполнителя и названия песни."""
        score = self.bias + sum(w * x for w, x in zip(self.weights, features, strict=True))
        match = int(score >= 0)
        if match and open_video:
            if not webbrowser.open("https://www.youtube.com/watch?v=dQw4w9WgXcQ"):
                raise RuntimeError("Не удалось открыть браузер")
        return match
