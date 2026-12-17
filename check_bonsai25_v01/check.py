from pathlib import Path
import os,sys,subprocess as sp,zipfile,hashlib,json,shutil,time,ctypes,traceback
os.chdir(Path(__file__).resolve().parent)
out=Path('reports')/time.strftime('%Y%m%d_%H%M%S')
out.mkdir(parents=True)
runtime=Path('runtime_b13373')
model=Path(os.environ.get('BONSAI_FILE',r'D:\models\prism-ml\Ternary-Bonsai-2.5-27B-GGUF\Ternary-Bonsai-2.5-27B-Q2_0-mtp.gguf'))
info={'status':'FAIL','python':sys.version.split()[0]}
start=time.monotonic()
def stage(s):
    info['stage']=s
    print(s,flush=True)
def memory():
    gpu=sp.check_output(['nvidia-smi','--query-gpu=name,memory.total,memory.free,driver_version','--format=csv,noheader,nounits'],text=True).splitlines()
    if len(gpu)!=1:raise RuntimeError('Expected one GPU')
    ram=(ctypes.c_ulonglong*8)();ram[0]=64
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ram)):raise RuntimeError('RAM check')
    info['gpu']=gpu[0];info['ram_free_MiB']=ram[2]//2**20
    print(info['gpu'], 'RAM free MiB',info['ram_free_MiB'])
    if int(gpu[0].split(',')[2])<7168 or ram[2]<10*2**30:raise RuntimeError('Low free memory. Wait for other jobs to finish. Close only your own models.')
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def getdlls():
    runtime.mkdir(exist_ok=True)
    for name,sha in [('cudart-llama-bin-win-cuda-12.4-x64.zip','8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6'),('llama-b13373-bin-win-cuda-12.4-x64.zip','9b1f87504e92b2f95c9beb091bba1c72e614465a2c36bfcfbba1e46768495e62')]:
        p=runtime/name
        if not p.exists():
            tmp=p.with_suffix('.partial')
            sp.run(['curl.exe','-fL','--retry','3','-C','-','-o',str(tmp),'https://github.com/ggml-org/llama.cpp/releases/download/b13373/'+name],check=True)
            if digest(tmp)!=sha:
                tmp.rename(tmp.with_suffix('.bad'+str(time.time_ns())))
                raise RuntimeError('SHA256 mismatch, retry')
            tmp.rename(p)
        if digest(p)!=sha:raise RuntimeError('Wrong archive hash '+name)
        with zipfile.ZipFile(p) as z:
            for n in z.namelist():
                if n.lower().endswith('.dll'):
                    with z.open(n) as src,(runtime/Path(n).name).open('wb') as dest:shutil.copyfileobj(src,dest)
def main():
    stage('Hardware and file checks')
    if sys.version_info<(3,11) or sys.maxsize<2**32:raise RuntimeError('Use 64-bit Python 3.11 to 3.13')
    if not model.is_file() or model.stat().st_size!=7912178944:raise RuntimeError('Expected original 7912178944 byte GGUF at '+str(model))
    if shutil.disk_usage('.').free<4*2**30:raise RuntimeError('Need 4 GiB disk space')
    memory()
    info['sha256']=digest(model)
    stage('Setup local NumPy')
    py=Path('.probe_env/Scripts/python.exe')
    if not py.is_file():sp.run([sys.executable,'-m','venv','.probe_env'],check=True)
    sp.run([str(py),'-m','pip','install','--only-binary=:all:','numpy==2.2.6'],check=True)
    stage('Verified llama.cpp b13373 DLLs')
    getdlls()
    memory()
    stage('Output adapter experiment. See reports folder')
    with (out/'native.log').open('wb') as log:
        proc=sp.run([str(py),'-X','utf8','-u','probe.py',str(runtime),str(model),str(out),'20'],stdout=log,stderr=sp.STDOUT,timeout=900,env=dict(os.environ,OPENBLAS_NUM_THREADS='4'))
    info['exit_code']=proc.returncode
    if proc.returncode or json.loads((out/'probe.json').read_text())['status']!='PASS':raise RuntimeError('Probe failed, check native.log')
    info['status']='PASS'
if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as e:
        info['reason']=str(e)
        traceback.print_exc()
    finally:
        info['seconds']=round(time.monotonic()-start,2)
        (out/'result.json').write_text(json.dumps(info,indent=2),'utf8')
        with zipfile.ZipFile(out.with_suffix('.zip'),'w',zipfile.ZIP_DEFLATED) as z:
            for p in out.iterdir():
                if p.suffix in ('.log','.json'):z.write(p,p.name)
        print(info['status'],out.with_suffix('.zip'))
    sys.exit(int(info['status']!='PASS'))

