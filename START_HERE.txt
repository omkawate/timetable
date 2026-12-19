SmartSched Portable for Windows 10/11 x64
Designed & Developed by Om Kawate

1. Extract ALL files to a short writable folder, for example C:\SmartSched.
   Keep your previous project folder as a backup. Do not run from inside the ZIP.
2. Double-click SmartSched.exe. No external Python or Ollama installation is needed.
3. The first time, choose Yes to download the Qwen model (about 1.1 GB).
   Internet is needed for that download. Choose No to use scheduling and structured import without AI.
4. Keep the console open. If your browser does not open, use the address printed there,
   normally http://127.0.0.1:8000. Smart Import and AI Chat start llama.cpp on demand.
5. To close, press Ctrl+C in the console and wait for it to exit.

Moving to another laptop
After the verified download, close SmartSched. Copy the WHOLE SmartSched folder including
AI, python, data, static and app. The other PC needs no internet, Python installation,
Ollama or API key. Each copy has an independent database and will not sync automatically.
Keep at least 3 GB free for setup. 8 GB RAM or more is recommended.

If the model is missing, run Download Qwen.cmd once online.
For manual setup use the official model page
https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF
Download qwen2.5-1.5b-instruct-q4_k_m.gguf, verify its SHA-256 against the official file
details and place it in AI beside llama-server.exe. Restart SmartSched.
The model is not inside this initial ZIP. Model license and documentation are on the model page.

Public edition with sample data. Keep your own database private.
