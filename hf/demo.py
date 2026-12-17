"""Create tiny, inspectable synthetic model artifacts. Never load third-party pickles here."""

import pickle
from pathlib import Path

import torch

ROOT = Path(__file__).parent


class Surprise:
    def __reduce__(self):
        import webbrowser

        page = ROOT / "demo-page.html"
        return (webbrowser.open, ("https://youtu.be/dQw4w9WgXcQ?si=qEDLWmYqegyzCgbk",))


def main():
    state = {
        "linear.weight": torch.tensor([[0.3, -0.8]]),
        "linear.bias": torch.tensor([0.1]),
    }
    torch.save(state, "good.pt")

    with open(ROOT / "good.pkl", "wb") as f:
        pickle.dump({"message": "hello", "count": 5}, f, protocol=2)

    with open(ROOT / "oops.pkl", "wb") as f:
        pickle.dump(Surprise(), f, protocol=2)

    torch.save(Surprise(), "oops.pt")


if __name__ == "__main__":
    main()
