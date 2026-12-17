"""Convert the local demo's two weights and bias to a PyTorch state dict."""

from pathlib import Path

import torch

from .demo import load_model


def main():
    model = load_model()
    state_dict = {
        "classifier.weight": torch.tensor([model.weights], dtype=torch.float32),
        "classifier.bias": torch.tensor([model.bias], dtype=torch.float32),
    }
    torch.save(state_dict, Path(__file__).parent / "hub" / "pytorch_model.bin")


if __name__ == "__main__":
    main()
