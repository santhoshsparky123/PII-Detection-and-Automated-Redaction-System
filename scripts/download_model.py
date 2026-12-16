"""Helper script to download and cache knowledgator/gliner-pii-base-v1.0 locally."""

import os
from huggingface_hub import snapshot_download

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

def main() -> None:
    model_id = "knowledgator/gliner-pii-base-v1.0"
    print(f"Downloading {model_id} (PyTorch weights) to local HuggingFace cache...")
    local_dir = snapshot_download(
        repo_id=model_id,
        ignore_patterns=["onnx/*", "*.onnx"],
    )
    print(f"Cached at: {local_dir}")


if __name__ == "__main__":
    main()
