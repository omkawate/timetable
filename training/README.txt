Offline Qwen training kit
The 1,000 examples are synthetic variants of 80 question patterns. They train query classification and filter extraction. They contain no saved timetable answers. The local classifier uses the same questions with eight intent labels. Qwen maps timetable changes and comparisons to clarify because its query tool is read-only.

The Qwen adapter has not been trained or tested here. These files are optional and separate from the SmartSched application update.

Use a separate Python environment with torch, transformers 4.49, peft 0.14 and accelerate. Supply the official Qwen2.5-1.5B-Instruct Transformers checkpoint and tokenizer in a local folder. The portable GGUF is for inference only. Run from this folder with sufficient memory, preferably on a GPU.

python finetune.py /path/to/Qwen2.5-1.5B-Instruct new-adapter

The script runs one epoch and saves a PEFT adapter in a new folder. Evaluate on unseen questions before deploying. SmartSched does not load PEFT adapters directly. Deployment would require merging with the base checkpoint and converting to a supported llama.cpp GGUF. Keep the original model for rollback.
