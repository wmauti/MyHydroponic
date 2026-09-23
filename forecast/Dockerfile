# Immagine PyTorch ufficiale: torch+CUDA gia' dentro e gia' compatibili fra loro.
# Partire da nvidia/cuda e installare torch a mano significa scaricare le stesse
# ruote due volte e rischiare un mismatch cuDNN.
FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime

# I pesi TimesFM 3.0 (~0.5B parametri) finiscono qui: va montato come volume,
# altrimenti li riscarica a ogni `docker run`.
ENV HF_HOME=/cache/hf \
    IDRO_STORE=/data/history.db \
    IDRO_DEVICE=cuda \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir "timesfm[torch]"

# Guardia: se pip, risolvendo le dipendenze di timesfm, ha sostituito il torch
# CUDA dell'immagine con una ruota CPU-only, il container girerebbe lentissimo
# SENZA dire niente. Meglio che la build fallisca qui.
RUN python -c "import torch, sys; \
    sys.exit('torch senza CUDA dopo l\\'installazione di timesfm: build annullata') \
    if not torch.version.cuda else print('torch', torch.__version__, 'cuda', torch.version.cuda)"

WORKDIR /app
COPY model.py run.py ./
ENTRYPOINT ["python", "run.py"]
CMD ["gpucheck"]
