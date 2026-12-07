# Local AI Model Weights Directory

Place open-licensed `.gguf` model weights here for offline `llama.cpp` execution (configured in `.env` via `LOCAL_MODELS_DIR` and `ACTIVE_MODEL_FILENAME`).

- Model binaries (`*.gguf`, `*.bin`, `*.safetensors`) are excluded from Git by `.gitignore`.
- Recommended baseline model (English + Tamil): `Qwen2.5-7B-Instruct-Q4_K_M.gguf` (Apache-2.0 License).
- Lightweight fallback for 8 GB RAM systems: `Qwen2.5-3B-Instruct-Q4_K_M.gguf` (Apache-2.0 License).
- Model SHA-256 checksums and release versions are verified and recorded in the append-only audit log whenever chat or document generation runs.
