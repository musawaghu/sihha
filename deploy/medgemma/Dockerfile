# MedGemma on Cloud Run GPU, served through Ollama's OpenAI-compatible API.
#
# The weights are baked into the image, so a cold start reads them from the
# image rather than downloading 5 GB from the internet on every scale-up.
FROM ollama/ollama:0.34.2

ENV OLLAMA_HOST=0.0.0.0:8080 \
    OLLAMA_MODELS=/models \
    # Keep the model loaded for the instance's life. Cloud Run already scales
    # the instance itself to zero when idle.
    OLLAMA_KEEP_ALIVE=-1 \
    # A discharge summary, the prompt and the JSON reply need more than the
    # default context window. 16384 because an 8192-token reply budget has to
    # sit alongside the note and prompt.
    OLLAMA_CONTEXT_LENGTH=16384 \
    # Ollama's CUDA 13 backend crashed on first load in local testing; the
    # CUDA 12 backend ran cleanly, and the L4 supports both.
    OLLAMA_LLM_LIBRARY=cuda_v12

COPY Modelfile /tmp/Modelfile
RUN ollama serve & sleep 5 \
    && ollama pull medgemma1.5:4b-it-q8_0 \
    && ollama create sihha-medgemma -f /tmp/Modelfile

ENTRYPOINT ["ollama", "serve"]
