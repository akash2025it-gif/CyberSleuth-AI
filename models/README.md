# Local AI Model Weights Directory

Place open-licensed `.gguf` model weights here for offline `llama.cpp` execution (configured in `.env` via `LOCAL_MODELS_DIR` and `ACTIVE_MODEL_FILENAME`).

- Model binaries (`*.gguf`, `*.bin`, `*.safetensors`) are excluded from Git by `.gitignore`.
- Recommended baseline model (English + Tamil): `Qwen2.5-7B-Instruct-Q4_K_M.gguf` (Apache-2.0 License).
- Lightweight CPU fallback (e.g., 16 GB RAM / no GPU): `qwen2.5-3b-instruct-q4_k_m.gguf` (**Qwen Research License** — non-Apache-2.0; verify terms on Hugging Face before commercial redistribution).
- Model SHA-256 checksums and release versions are verified and recorded in the append-only audit log whenever chat or document generation runs.
