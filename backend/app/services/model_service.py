"""Singleton service for loading and running knowledgator/gliner-pii-base-v1.0 locally."""

import logging
import threading
from typing import Any, Dict, List, Optional

import torch

from app.config import get_settings

logger = logging.getLogger("privacyshield.model")


class ModelService:
    """Thread-safe singleton managing the local GLiNER PII model."""

    _instance: Optional["ModelService"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "ModelService":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        settings = get_settings()
        self.model_name: str = settings.GLINER_MODEL_NAME
        self.default_threshold: float = settings.DEFAULT_AI_THRESHOLD
        self.status: str = "unloaded"  # unloaded | loading | ready | failed
        self.device: str = "cuda" if torch.cuda.is_available() else "cpu"
        self.max_sequence_length: int = 384
        self.error: Optional[str] = None
        self._model: Any = None
        self._load_lock = threading.Lock()
        self._inference_semaphore = threading.Semaphore(settings.MAX_CONCURRENT_INFERENCE)
        self._initialized = True

    def load_model(self) -> bool:
        """Load the approved GLiNER model once into memory in evaluation mode."""
        if self.status == "ready" and self._model is not None:
            return True

        with self._load_lock:
            if self.status == "ready" and self._model is not None:
                return True

            self.status = "loading"
            self.error = None
            try:
                from gliner import GLiNER
                from huggingface_hub import snapshot_download

                logger.info("Loading GLiNER model %s on device %s", self.model_name, self.device)
                local_dir = snapshot_download(
                    repo_id=self.model_name,
                    ignore_patterns=["onnx/*", "*.onnx"],
                )
                model = GLiNER.from_pretrained(local_dir, local_files_only=True)
                if hasattr(model, "to"):
                    model = model.to(self.device)
                if hasattr(model, "eval"):
                    model.eval()

                # Inspect actual max sequence length if exposed
                max_len = 384
                if hasattr(model, "config") and hasattr(model.config, "max_len"):
                    max_len = int(model.config.max_len)
                elif hasattr(model, "data_processor") and hasattr(model.data_processor, "config"):
                    cfg = model.data_processor.config
                    if hasattr(cfg, "max_len"):
                        max_len = int(cfg.max_len)

                self.max_sequence_length = max_len
                self._model = model
                self.status = "ready"
                logger.info("GLiNER model ready (device=%s, max_len=%d)", self.device, self.max_sequence_length)
                return True
            except Exception as exc:
                self.status = "failed"
                self.error = f"Failed to load GLiNER model '{self.model_name}': {exc}"
                logger.exception("Failed to load GLiNER model")
                return False

    def ensure_ready(self) -> None:
        if self.status != "ready" or self._model is None:
            ok = self.load_model()
            if not ok:
                raise RuntimeError(self.error or "GLiNER model is not available")

    def predict_entities(
        self,
        text: str,
        labels: List[str],
        threshold: float = 0.3,
    ) -> List[Dict[str, Any]]:
        """Run inference on a single text chunk in evaluation/no-grad mode."""
        self.ensure_ready()
        if not text.strip() or not labels:
            return []

        with self._inference_semaphore:
            with torch.no_grad():
                return self._model.predict_entities(text, labels, threshold=threshold)

    def batch_predict_entities(
        self,
        texts: List[str],
        labels: List[str],
        threshold: float = 0.3,
    ) -> List[List[Dict[str, Any]]]:
        """Run batched inference if supported by the installed GLiNER version, else sequential."""
        self.ensure_ready()
        if not texts or not labels:
            return [[] for _ in texts]

        with self._inference_semaphore:
            with torch.no_grad():
                if hasattr(self._model, "batch_predict_entities"):
                    return self._model.batch_predict_entities(texts, labels, threshold=threshold)
                return [self._model.predict_entities(t, labels, threshold=threshold) for t in texts]

    def get_status(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "status": self.status,
            "device": self.device,
            "max_sequence_length": self.max_sequence_length if self.status == "ready" else None,
            "default_threshold": self.default_threshold,
            "error": self.error,
        }


def get_model_service() -> ModelService:
    return ModelService()
