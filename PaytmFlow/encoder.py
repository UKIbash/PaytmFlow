"""Local sentence inference for all-MiniLM-L6-v2 (six BERT layers, mean pooling).
Runs with NumPy and the original tokenizer. Does not require Torch or network access.
"""
from pathlib import Path
from functools import lru_cache
import threading
import numpy as np
from safetensors.numpy import load_file
from tokenizers import Tokenizer
from threadpoolctl import threadpool_limits

BASE=Path(__file__).resolve().parent/'model'
lock=threading.RLock()
limits=threadpool_limits(limits=2,user_api="blas")

@lru_cache(maxsize=1)
def model():
    tokenizer=Tokenizer.from_file(str(BASE/'tokenizer.json'))
    tokenizer.padding=None
    tokenizer=tokenizer.compile()
    return tokenizer,load_file(str(BASE/'model.safetensors'))

def embed(text):
    with lock:
        try:
            tokenizer,w=model()
            ids=tokenizer.encode(text.strip()).ids
        except Exception:
            raise ValueError('Local AI could not start. Restore the packaged model directory and restart Flow. No recommendation was created.') from None
        n=len(ids)
        if n>min(256,len(w['embeddings.position_embeddings.weight'])):
            raise ValueError('The message is too long for reliable local matching. Use a single short buyer confirmation.')
        def norm(x,prefix):
            y=x-x.mean(-1,keepdims=True)
            return y/np.sqrt((y*y).mean(-1,keepdims=True)+1e-12)*w[prefix+'.weight']+w[prefix+'.bias']
        def dense(x,prefix):
            return x@w[prefix+'.weight'].T+w[prefix+'.bias']
        x=norm(w['embeddings.word_embeddings.weight'][ids]+w['embeddings.position_embeddings.weight'][:n]+w['embeddings.token_type_embeddings.weight'][0],'embeddings.LayerNorm')
        for i in range(6):
            p=f'encoder.layer.{i}.'
            q,k,v=[dense(x,p+'attention.self.'+part).reshape(n,12,32).transpose(1,0,2) for part in ('query','key','value')]
            z=q@k.transpose(0,2,1)/np.float32(32**0.5)
            a=np.exp(z-z.max(-1,keepdims=True))
            context=(a/a.sum(-1,keepdims=True)@v).transpose(1,0,2).reshape(n,384)
            x=norm(x+dense(context,p+'attention.output.dense'),p+'attention.output.LayerNorm')
            z=dense(x,p+'intermediate.dense')
            # Standard tanh approximation to GELU.
            z=z*0.5*(1+np.tanh(0.7978845608*(z+0.044715*z**3)))
            x=norm(x+dense(z,p+'output.dense'),p+'output.LayerNorm')
        vec=x.mean(0)
        return vec/max(1e-9,float(np.linalg.norm(vec)))
