"""Output-only LoRA feasibility check. ABI pinned to llama.cpp b13373, win64."""
import ctypes as c, numpy as np, struct, os, sys, json, hashlib
from pathlib import Path
rt,model,out=map(lambda a:Path(a).resolve(),sys.argv[1:4])
layers=int(sys.argv[4])
out.mkdir(exist_ok=True)
info=dict(status='pending',layers=layers,model=model.name,scope='output.weight only',runtime='b13373')
def stage(step,**kw):
    info.update(stage=step,**kw)
    (out/'probe.json').write_text(json.dumps(info,indent=2),'utf8')
    print(step,flush=True)
stage('runtime')
P,I,F,S,B,T=c.c_void_p,c.c_int32,c.c_float,c.c_size_t,c.c_bool,c.c_char_p
def structtype(name,types):
    return type(name,(c.Structure,),dict(_fields_=[('f'+str(i),t) for i,t in enumerate(types)]))
MP=structtype('MP',[P]*2+[I]*5+[P]*4+[B]*6)
CP=structtype('CP',[I]*14+[F]*6+[I,P,P,I,I,S,F,P,P]+[B]*6+[P,S,P])
Batch=structtype('Batch',[I]+[P]*6)
dllpath=os.add_dll_directory(str(rt))
g=c.CDLL(str(rt/'ggml.dll'))
g.ggml_backend_load_all_from_path.argtypes=[T]
g.ggml_backend_load_all_from_path(os.fsencode(rt))
lib=c.CDLL(str(rt/'llama.dll'))
def fn(n,r,*args):
    f=getattr(lib,'llama_'+n);f.restype=r;f.argtypes=args
    return f
fn('backend_init',None)()
if layers and not fn('supports_gpu_offload',B)():raise RuntimeError('GPU backend unavailable')
mp=fn('model_default_params',MP)()
mp.f2=layers;mp.f16=False
stage('load weights')
m=fn('model_load_from_file',P,T,MP)(os.fsencode(model),mp)
if not m:raise RuntimeError('GGUF load failed')
v=fn('model_get_vocab',P,P)(m)
V=fn('vocab_n_tokens',I,P)(v)
D=fn('model_n_embd',I,P)(m)
buf=c.create_string_buffer(128)
fn('model_meta_val_str',I,P,T,T,S)(m,b'general.architecture',buf,128)
arch=buf.value.decode()
stage('context',architecture=arch,vocab=V,hidden=D)
if layers and arch!='qwen35':raise ValueError(arch)
cp=fn('context_default_params',CP)()
cp.f0=1024;cp.f1=cp.f2=32;cp.f7=cp.f8=6;cp.f11=0;cp.f29=True
ctx=fn('init_from_model',P,P,CP)(m,cp)
if not ctx:raise RuntimeError('context failed')
def encode(txt,special):
    b=txt.encode()
    tokens=(I*(len(b)+128))()
    n=fn('tokenize',I,P,T,I,P,I,B,B)(v,b,len(b),tokens,len(tokens),special,special)
    if n<=0:raise ValueError('tokenization')
    return tokens[:n]
base=Path(__file__).parent/'data'
data=(base/'train_chat.jsonl').read_bytes()
if hashlib.sha256(data).hexdigest()!=json.loads((base/'audit.json').read_text())['sha256']['train_chat.jsonl']:raise ValueError('data hash')
msgs=json.loads(data.splitlines()[0])['messages']
prompt=''.join('<|im_start|>'+a['role']+'\n'+a['content']+'<|im_end|>\n' for a in msgs[:2])+'<|im_start|>assistant\n<think>\n\n</think>\n\n'
prefix=encode(prompt,True) if layers else encode('Once upon a time',True)
target=encode(msgs[2]['content'] if layers else ' there was a little girl named Lucy. She lived in a house.',False)[:32]
if len(prefix)+len(target)>1024:raise ValueError('context exceeded')
def run():
    fn('memory_clear',None,P,B)(fn('get_memory',P,P)(ctx),True)
    def decode(ids):
        a=(I*len(ids))(*ids)
        batch=fn('batch_get_one',Batch,P,I)(a,len(ids))
        mask=(c.c_int8*len(ids))(*([1]*len(ids)))
        batch.f6=c.addressof(mask)
        if fn('decode',I,P,Batch)(ctx,batch):raise RuntimeError('decode')
    for j in range(0,len(prefix)-1,32):decode(prefix[j:min(j+32,len(prefix)-1)])
    decode(prefix[-1:]+target[:-1])
    def vec(name,width):
        p=fn('get_'+name,c.POINTER(F),P)(ctx)
        if not p:raise RuntimeError(name)
        return np.ctypeslib.as_array(p,shape=(len(target),width)).copy()
    return vec('embeddings',D),vec('logits',V)
stage('forward',prefix_tokens=len(prefix),targets=len(target),sample='train row 1' if layers else 'synthetic')
H,L=run()
def loss(x):
    z=x-x.max(1,keepdims=True)
    p=np.exp(z);s=p.sum(1,keepdims=True)
    idx=(np.arange(len(target)),target)
    value=float((np.log(s[:,0])-z[idx]).mean())
    grad=p/s;grad[idx]-=1
    return value,grad/len(target)
before=loss(L)[0]
stage('fit',loss_before=before)
r=4
A=np.random.default_rng(42).standard_normal((r,D),dtype=np.float32)/D**0.5
W=np.zeros((V,r),np.float32)
for step in range(3):
    Z=H@A.T
    val,grad=loss(L+Z@W.T)
    da=(grad@W).T@H;dw=grad.T@Z
    scale=0.25/max(float(np.linalg.norm(da)),float(np.linalg.norm(dw)),1e-8)
    for k in range(16):
        a=A-scale*da;b=W-scale*dw
        after=loss(L+(H@a.T)@b.T)[0]
        if after<val:break
        scale*=0.5
    else:raise RuntimeError('no descent')
    A,W=a,b
stage('save',loss_numpy=after,steps=3,rank=r)
def string(s):
    b=s.encode();return struct.pack('<Q',len(b))+b
def align(b):return b+b'\0'*(-len(b)%32)
hdr=b'GGUF'+struct.pack('<IQQ',3,2,4)
for key,value in [('general.type','adapter'),('general.architecture',arch),('adapter.type','lora')]:
    hdr+=string(key)+struct.pack('<I',8)+string(value)
hdr+=string('adapter.lora.alpha')+struct.pack('<If',6,r)
blob=b''
for suffix,mat in [('a',A),('b',W)]:
    hdr+=string('output.weight.lora_'+suffix)+struct.pack('<IQQIQ',2,mat.shape[1],mat.shape[0],0,len(blob))
    blob+=align(mat.astype('<f4').tobytes())
path=out/'experimental.gguf'
path.write_bytes(align(hdr)+blob)
stage('reload')
adapter=fn('adapter_lora_init',P,P,T)(m,os.fsencode(path))
if not adapter:raise RuntimeError('adapter reload failed')
if fn('set_adapters_lora',I,P,P,S,P)(ctx,(P*1)(adapter),1,(F*1)(1)):raise RuntimeError('adapter activation failed')
stage('verify')
_,new=run()
actual=loss(new)[0]
err=float(np.max(abs(new-(L+(H@A.T)@W.T))))
stage('compare',loss_reload=actual,max_error=err)
if not (actual<before and abs(actual-after)<max(0.002,0.1*(before-after))):raise RuntimeError('reload mismatch')
fn('free',None,P)(ctx);fn('model_free',None,P)(m);fn('backend_free',None)()
stage('complete',status='PASS' if layers else 'CPU_DEMO')
